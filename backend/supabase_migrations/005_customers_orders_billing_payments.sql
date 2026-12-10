-- ============================================================================
-- JEWELERS PROMISE — Migration 005: Orders, Invoices, Payments & Refunds
-- ============================================================================

-- 1. orders (Module: Order Management)
CREATE TABLE IF NOT EXISTS orders (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  order_code TEXT NOT NULL,
  customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  karigar_job_card_id UUID REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  inventory_item_id UUID REFERENCES inventory_items(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  metal_type TEXT NOT NULL DEFAULT 'GOLD' CHECK (metal_type IN ('GOLD', 'SILVER', 'PLATINUM')),
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  estimated_weight_g NUMERIC(12, 4) NOT NULL CHECK (estimated_weight_g > 0),
  wastage_allowance_g NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (wastage_allowance_g >= 0),
  quoted_rate_per_gram_inr NUMERIC(14, 2) NOT NULL CHECK (quoted_rate_per_gram_inr > 0),
  due_date TEXT,
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
    status IN ('DRAFT', 'CONFIRMED', 'IN_PRODUCTION', 'READY', 'COMPLETED', 'CANCELLED')
  ),
  notes TEXT,
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, order_code)
);

CREATE TRIGGER trg_orders_updated
  BEFORE UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 2. order_events (Append-only order history)
CREATE TABLE IF NOT EXISTS order_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  actor_role TEXT,
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. invoices (Module: Billing & Invoices)
CREATE TABLE IF NOT EXISTS invoices (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_number TEXT NOT NULL,
  customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  order_id UUID REFERENCES orders(id) ON DELETE SET NULL,
  supply_scope TEXT NOT NULL DEFAULT 'INTRA_STATE' CHECK (supply_scope IN ('INTRA_STATE', 'INTER_STATE')),
  billing_mode TEXT NOT NULL DEFAULT 'STANDARD_NEW_JEWELLERY' CHECK (
    billing_mode IN ('STANDARD_NEW_JEWELLERY', 'SECOND_HAND_MARGIN_RULE_32_5')
  ),
  subtotal_inr NUMERIC(14, 2) NOT NULL CHECK (subtotal_inr >= 0),
  discount_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (discount_inr >= 0),
  taxable_value_inr NUMERIC(14, 2) NOT NULL CHECK (taxable_value_inr >= 0),
  cgst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (cgst_inr >= 0),
  sgst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (sgst_inr >= 0),
  igst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (igst_inr >= 0),
  gst_total_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (gst_total_inr >= 0),
  gst_policy_version TEXT NOT NULL,
  gross_total_inr NUMERIC(14, 2) NOT NULL CHECK (gross_total_inr >= 0),
  exchange_credit_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (exchange_credit_inr >= 0),
  net_payable_inr NUMERIC(14, 2) NOT NULL,
  paid_amount_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (paid_amount_inr >= 0),
  refunded_amount_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (refunded_amount_inr >= 0),
  outstanding_balance_inr NUMERIC(14, 2) NOT NULL,
  status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (
    status IN ('ISSUED', 'PARTIALLY_PAID', 'PAID', 'REFUNDED', 'CANCELLED')
  ),
  notes TEXT,
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, invoice_number)
);

CREATE TRIGGER trg_invoices_updated
  BEFORE UPDATE ON invoices
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 4. invoice_items
CREATE TABLE IF NOT EXISTS invoice_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  inventory_item_id UUID REFERENCES inventory_items(id) ON DELETE SET NULL,
  description TEXT NOT NULL,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  gold_weight_g NUMERIC(12, 4) NOT NULL CHECK (gold_weight_g > 0),
  wastage_g NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (wastage_g >= 0),
  applicable_rate_per_gram_inr NUMERIC(14, 2) NOT NULL CHECK (applicable_rate_per_gram_inr > 0),
  rate_status TEXT NOT NULL DEFAULT 'DEMO',
  making_charge_type TEXT NOT NULL CHECK (making_charge_type IN ('PER_GRAM', 'PERCENTAGE', 'FLAT', 'NONE')),
  making_charge_value NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (making_charge_value >= 0),
  making_charges_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (making_charges_inr >= 0),
  other_charges_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (other_charges_inr >= 0),
  stone_value_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (stone_value_inr >= 0),
  line_taxable_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (line_taxable_inr >= 0),
  line_gst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (line_gst_inr >= 0),
  line_total_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (line_total_inr >= 0),
  calculation_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. payments (Append-only payments & refunds)
CREATE TABLE IF NOT EXISTS payments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  payment_code TEXT NOT NULL,
  entry_kind TEXT NOT NULL CHECK (entry_kind IN ('PAYMENT', 'REFUND')),
  payment_method TEXT NOT NULL CHECK (
    payment_method IN ('CASH', 'UPI_RECORDED', 'CARD_RECORDED', 'BANK_TRANSFER', 'CHEQUE', 'EXCHANGE_CREDIT')
  ),
  amount_inr NUMERIC(14, 2) NOT NULL CHECK (amount_inr > 0),
  reference_note TEXT,
  idempotency_key TEXT,
  authorized_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, payment_code)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_invoice_idempotency
  ON payments (store_id, invoice_id, idempotency_key)
  WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_orders_store_customer ON orders(store_id, customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_invoices_store_customer ON invoices(store_id, customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id, created_at ASC);

-- Append-only triggers
DROP TRIGGER IF EXISTS trg_order_events_append_only ON order_events;
CREATE TRIGGER trg_order_events_append_only
  BEFORE UPDATE OR DELETE ON order_events
  FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();

DROP TRIGGER IF EXISTS trg_payments_append_only ON payments;
CREATE TRIGGER trg_payments_append_only
  BEFORE UPDATE OR DELETE ON payments
  FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();

-- Row Level Security
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE order_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments ENABLE ROW LEVEL SECURITY;

CREATE POLICY orders_tenant ON orders FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY order_events_tenant ON order_events FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY invoices_tenant ON invoices FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY invoice_items_tenant ON invoice_items FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY payments_tenant ON payments FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
