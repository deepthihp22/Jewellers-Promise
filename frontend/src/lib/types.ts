export type UserRole = 'owner' | 'manager' | 'staff' | 'karigar' | 'customer' | 'auditor';

export type WeightUnit = 'g' | 'mg' | 'tola' | 'sovereign';
export type PurityFormat = 'FRACTION' | 'PERCENT' | 'MILLE';
export type DeductionType = 'MELTING' | 'TANKA_SOLDER' | 'IMPURITY' | 'HANDLING' | 'OTHER';

export interface DeductionItem {
  id: string;
  label: string;
  deduction_type: DeductionType;
  mode: 'PERCENT' | 'INR';
  value: number;
  amount_inr: number;
  disclosed_to_customer: boolean;
  reason: string;
}

export interface ExchangeReceipt {
  id: string;
  transaction_code: string;
  customer_display_name: string;
  item_description: string;
  gross_weight: number;
  weight_unit: WeightUnit;
  gross_weight_g: number;
  stone_weight_g: number;
  other_non_gold_weight_g: number;
  net_gold_weight_g: number;
  tested_purity_fraction: number;
  hallmark_claimed_karat: string;
  fine_gold_content_g: number;
  applicable_rate_per_gram: number;
  rate_status: 'LIVE' | 'CACHED' | 'MANUAL' | 'DEMO';
  indicative_gold_value_inr: number;
  deductions: DeductionItem[];
  deductions_total_inr: number;
  other_disclosed_charges_inr: number;
  net_settlement_inr: number;
  verification_token: string;
  certificate_code: string;
  payload_sha256: string;
  is_demo: boolean;
  created_at: string;
}

export type JobStatus =
  | 'DRAFT'
  | 'AWAITING_CONFIRMATION'
  | 'ISSUED'
  | 'IN_PROGRESS'
  | 'RETURNED'
  | 'RECONCILIATION'
  | 'SETTLED'
  | 'DISPUTED';

export interface JobEvent {
  id: string;
  event_type: string;
  from_status: JobStatus | null;
  to_status: JobStatus;
  actor_name: string;
  actor_role: UserRole;
  note: string;
  created_at: string;
}

export type ThreeLockStatus = 'PASS' | 'WARNING' | 'FAIL';

export interface LockVerificationResult {
  lock_name: 'Shape Lock' | 'Volume Lock' | 'Metal Lock';
  result_label: string;
  measured_value: string;
  expected_value: string;
  tolerance: string;
  status: ThreeLockStatus;
  explanation: string;
  score_pct: number;
}

export interface DeviationSummary {
  min_deviation_mm: number;
  max_deviation_mm: number;
  mean_abs_deviation_mm: number;
  rms_deviation_mm: number;
  within_tolerance_pct: number;
  missing_material_pct: number;
  excess_material_pct: number;
  tolerance_mm: number;
}

export interface MeshModelMetadata {
  file_name: string;
  format: 'STL' | 'OBJ' | 'PROCEDURAL_DEMO';
  source_kind: 'CAD_DESIGN' | 'ACTUAL_SCAN' | 'SIMULATED_DEMO';
  dimensions_mm: { x: number; y: number; z: number };
  volume_cm3: number;
  vertex_count: number;
  triangle_count: number;
  uploaded_at: string;
}

export interface DigitalTwinInspection {
  inspection_id: string;
  job_id: string;
  job_code: string;
  cad_model: MeshModelMetadata;
  as_made_model: MeshModelMetadata;
  deviation: DeviationSummary;
  shape_lock: LockVerificationResult;
  volume_lock: LockVerificationResult;
  metal_lock: LockVerificationResult;
  overall_status: ThreeLockStatus;
  engine_source: 'BACKEND_API' | 'LOCAL_ENGINE';
  inspected_at: string;
  report_hash: string;
  confirmed_by?: string;
  confirmed_at?: string;
}

export interface KarigarJobCard {
  id: string;
  job_code: string;
  karigar_name: string;
  design_name: string;
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  quantity: number;
  issued_gold_g: number;
  expected_min_g: number;
  expected_max_g: number;
  wastage_allowance_g: number;
  labour_rate_inr: number;
  returned_piece_g: number | null;
  recovered_scrap_g: number | null;
  documented_process_loss_g: number | null;
  signed_variance_g: number | null;
  status: JobStatus;
  due_date: string;
  handover_confirmed_at: string | null;
  return_confirmed_at: string | null;
  settlement_note: string | null;
  is_demo: boolean;
  events: JobEvent[];
  digital_twin_inspection?: DigitalTwinInspection | null;
}

export type InventoryLifecycle = 'IN_STOCK' | 'AT_KARIGAR' | 'UNDER_REPAIR' | 'SOLD' | 'MELTED';
export type HuidStatus =
  | 'NOT_PROVIDED'
  | 'FORMAT_VALID'
  | 'EXTERNAL_VERIFICATION_PENDING'
  | 'EXTERNALLY_VERIFIED'
  | 'VERIFICATION_UNAVAILABLE'
  | 'VERIFICATION_FAILED';

export interface InventoryItem {
  id: string;
  sku: string;
  name: string;
  category: string;
  metal_type: 'GOLD' | 'SILVER' | 'PLATINUM';
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  purity_fineness: number;
  gross_weight_g: number;
  stone_weight_g: number;
  net_weight_g: number;
  huid: string | null;
  huid_status: HuidStatus;
  supplier: string;
  purchase_cost_inr: number | null;
  location: string;
  lifecycle_status: InventoryLifecycle;
  is_demo: boolean;
  history: { from_status: string | null; to_status: string; note: string; at: string }[];
}

export interface LedgerEntry {
  id: string;
  sequence_no: number;
  event_type: string;
  entity_type: string;
  entity_id: string;
  actor_name: string;
  actor_role: UserRole;
  description: string;
  payload: Record<string, unknown>;
  payload_sha256: string;
  previous_hash: string;
  record_hash: string;
  signing_key_id: string;
  created_at: string;
  is_demo: boolean;
}

export interface ApiHealthResponse {
  status: string;
  service?: string;
  db_mode?: string;
  demo_mode?: boolean;
  gst_policy_version?: string;
  timestamp?: string;
}

// ============================================================================
// Authoritative Backend API Contracts (/api/v1/*)
// ============================================================================

export interface AuthPrincipal {
  user_id: string;
  email: string;
  full_name: string;
  store_id: string;
  store_name?: string | null;
  shop_code?: string | null;
  role: UserRole;
  auth_mode: 'SUPABASE_JWT' | 'SHOP_AUTH_JWT' | 'DEMO_SIGNED_TOKEN';
}

export interface ShopAuthResponse {
  access_token: string;
  token_type: 'bearer';
  shop_code?: string;
  store_name?: string;
  principal: AuthPrincipal;
}

export type CadModelStatus = 'QUEUED' | 'PROCESSING' | 'READY' | 'FAILED';
export type CadRoleKind = 'CAD_MASTER' | 'AS_MADE';
export type LockCheckStatus =
  | 'PASS'
  | 'WARNING'
  | 'FAIL'
  | 'AWAITING_DATA'
  | 'AWAITING_REFERENCE_MODEL'
  | 'INVALID_MESH';

export interface CadModelRecord {
  id: string;
  store_id: string;
  job_id?: string | null;
  role_kind: CadRoleKind;
  original_filename: string;
  original_format: string;
  file_size_bytes: number;
  status: CadModelStatus;
  error_message?: string | null;
  metadata?: {
    unit_system?: string;
    source_units?: string;
    dimensions_mm?: { x?: number | null; y?: number | null; z?: number | null } | null;
    volume_cm3?: number | null;
    estimated_volume_cm3?: number | null;
    volume_method?: 'EXACT' | 'REPAIRED' | 'ESTIMATED' | 'UNAVAILABLE';
    volume_confidence?: 'HIGH' | 'MEDIUM' | 'LOW' | 'NONE';
    is_example?: boolean;
    surface_area_mm2?: number | null;
    is_watertight?: boolean;
    is_winding_consistent?: boolean;
    degenerate_faces?: number;
    boundary_edges?: number;
    non_manifold_edges?: number;
    connected_components?: number;
    repaired?: boolean;
    repair_attempted?: boolean;
    repair_actions?: string[];
    mesh_diagnostics?: string;
    file_sha256?: string;
    idempotency_key?: string;
    mesh_valid?: boolean;
    vertex_count?: number | null;
    triangle_count?: number | null;
    component_count?: number;
    components?: string[];
    unit_note?: string;
  } | null;
  created_at: string;
  updated_at: string;
}

export interface DigitalTwinLockItem {
  lock_name: 'Shape Lock' | 'Volume Lock' | 'Metal Lock';
  status: LockCheckStatus;
  result_label: string;
  measured_value: string;
  expected_value: string;
  explanation: string;
}

export type DigitalTwinDocumentKind = 'MATERIAL_CERTIFICATE' | 'ASSAY_REPORT';

export interface DigitalTwinDocumentRecord {
  id: string;
  store_id: string;
  job_id?: string | null;
  document_kind: DigitalTwinDocumentKind;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  verification_status: 'UPLOADED' | 'VERIFIED' | 'REJECTED';
  verification_notes?: string | null;
  created_at: string;
}

export interface BackendDigitalTwinInspection {
  id: string;
  store_id: string;
  job_id?: string | null;
  cad_model_id: string;
  as_made_model_id?: string | null;
  tolerance_mm: string;
  deviation?: {
    min_deviation_mm: number;
    max_deviation_mm: number;
    mean_abs_deviation_mm: number;
    rms_deviation_mm: number;
    within_tolerance_pct: number;
    exceeds_tolerance_pct: number;
    tolerance_mm: number;
    cad_volume_cm3: number | null;
    as_made_volume_cm3: number | null;
    alignment_method: string;
    limitations: string;
  } | null;
  shape_lock: DigitalTwinLockItem;
  volume_lock: DigitalTwinLockItem;
  metal_lock: DigitalTwinLockItem;
  overall_status: LockCheckStatus;
  heatmap_glb_path?: string | null;
  setup_config?: {
    expected_volume_cm3?: number | null;
    permitted_volume_deviation_pct?: number | null;
    expected_metal_type?: 'GOLD' | 'SILVER' | 'PLATINUM' | null;
    expected_purity?: string | null;
    material_certificate_id?: string | null;
    assay_report_id?: string | null;
    inspection_setup?: boolean;
  } | null;
  report_hash: string;
  created_at: string;
}

export interface GoldRateRecord {
  id: string;
  store_id: string;
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  rate_per_gram: string;
  provider: string;
  status: 'LIVE' | 'CACHED' | 'MANUAL' | 'DEMO';
  effective_at: string;
  expires_at?: string | null;
  override_reason?: string | null;
  is_stale?: boolean;
}

export interface DashboardSummaryResponse {
  store_id: string;
  total_gold_exchanged_g: string;
  total_exchange_value_inr: string;
  transaction_count: number;
  active_job_cards: number;
  pending_reconciliations: number;
  inventory_counts: Record<string, number>;
  recent_activity: Array<{
    id: string;
    event_type: string;
    description: string;
    created_at: string;
  }>;
  monthly_trend: Array<{
    month: string;
    exchange: number;
    jobs: number;
  }>;
  demo_data_present: boolean;
}

export interface BackendDeductionResult {
  label: string;
  deduction_type: DeductionType;
  percentage_of_gold_value: string;
  amount_inr: string;
  disclosed_to_customer: boolean;
  reason: string;
}

export interface ExchangeQuoteResponse {
  original_gross_weight_g: string;
  removed_non_gold_weight_g: string;
  net_gold_weight_g: string;
  tested_purity_fraction: string;
  fine_gold_content_g: string;
  applicable_rate_per_gram_inr: string;
  indicative_gold_value_inr: string;
  deductions: BackendDeductionResult[];
  deductions_total_inr: string;
  other_disclosed_charges_inr: string;
  net_exchange_value_inr: string;
  rounding_rule: string;
  purity_conversion_rule: string;
  calculation_steps: string[];
  paired_billing?: {
    gold_weight_g: string;
    gold_value_inr: string;
    making_charges_inr: string;
    other_disclosed_charges_inr: string;
    taxable_value_inr: string;
    cgst_inr: string;
    sgst_inr: string;
    igst_inr: string;
    total_gst_inr: string;
    gross_invoice_total_inr: string;
    exchange_credit_inr: string;
    final_payable_amount_inr: string;
    gst_policy_version: string;
    calculation_steps: string[];
  } | null;
}

export interface ExchangeTransactionRecord {
  id: string;
  store_id: string;
  transaction_code: string;
  customer_display_name: string;
  transaction_type: string;
  status: string;
  gross_payable_inr: string;
  gst_total_inr: string;
  exchange_credit_inr: string;
  net_settlement_inr: string;
  notes?: string | null;
  is_demo: number | boolean;
  created_at: string;
}

export interface ExchangeTransactionCreateResponse {
  transaction: ExchangeTransactionRecord;
  breakdown: ExchangeQuoteResponse;
  paired_billing?: ExchangeQuoteResponse['paired_billing'];
  certificate: {
    certificate_code: string;
    payload_sha256: string;
    signing_key_id: string;
  } | null;
  qr_verification: {
    verification_token: string;
    verification_url: string;
    expires_at: string;
    session_id?: string;
  } | null;
}

export interface BackendInventoryRecord {
  id: string;
  store_id: string;
  sku: string;
  name: string;
  category: string;
  metal_type: 'GOLD' | 'SILVER' | 'PLATINUM';
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  purity_fineness: string;
  gross_weight_g: string;
  stone_weight_g: string;
  net_weight_g: string;
  huid: string | null;
  huid_status: HuidStatus;
  supplier: string | null;
  purchase_cost_inr: string | null;
  location: string;
  lifecycle_status: InventoryLifecycle;
  is_demo: number | boolean;
  created_at: string;
  updated_at: string;
  history?: Array<{
    id?: string;
    from_status: string | null;
    to_status: string;
    note: string;
    created_at: string;
  }>;
}

export interface BackendJobConfirmation {
  id: string;
  party_role: string;
  actor_id: string;
  actor_name: string;
  handover_type: string;
  handover_ref: string;
  note?: string | null;
  confirmed_at: string;
}

export interface BackendJobReconciliation {
  expected_fine_gold_g?: string;
  accounted_fine_gold_g?: string;
  fine_gold_variance_g?: string;
  signed_variance_g?: string;
  wastage_allowance_g?: string;
  excess_variance_g?: string;
  estimated_variance_inr?: string;
  investigation_flag?: boolean;
  status_label?: string;
  explanation?: string;
}

export interface BackendJobCard {
  id: string;
  store_id: string;
  job_code: string;
  karigar_name: string;
  karigar_user_id?: string | null;
  inventory_item_id?: string | null;
  design_name: string;
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  issued_purity_fraction: string;
  quantity: number;
  issued_gold_g: string;
  expected_min_g: string;
  expected_max_g: string;
  wastage_allowance_g: string;
  labour_rate_inr: string;
  due_date?: string | null;
  status: JobStatus;
  returned_piece_g?: string | null;
  recovered_scrap_g?: string | null;
  documented_process_loss_g?: string | null;
  signed_variance_g?: string | null;
  settlement_note?: string | null;
  is_demo: number | boolean;
  created_at: string;
  updated_at: string;
  confirmations?: BackendJobConfirmation[];
  reconciliation?: BackendJobReconciliation | null;
  events?: Array<{
    id: string;
    event_type: string;
    from_status: JobStatus | null;
    to_status: JobStatus;
    actor_role: UserRole;
    note: string;
    created_at: string;
  }>;
}

export interface CustomerRecord {
  id: string;
  store_id: string;
  display_name: string;
  phone_masked: string | null;
  preferred_language: 'en' | 'kn' | 'hi' | 'ta';
  created_at: string;
  updated_at: string;
}

export type OrderStatus = 'DRAFT' | 'CONFIRMED' | 'IN_PRODUCTION' | 'READY' | 'COMPLETED' | 'CANCELLED';

export interface OrderRecord {
  id: string;
  store_id: string;
  order_code: string;
  customer_id: string;
  customer_display_name?: string;
  karigar_job_card_id?: string | null;
  inventory_item_id?: string | null;
  title: string;
  metal_type: 'GOLD' | 'SILVER' | 'PLATINUM';
  purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
  estimated_weight_g: string;
  wastage_allowance_g: string;
  quoted_rate_per_gram_inr: string;
  due_date?: string | null;
  status: OrderStatus;
  notes?: string | null;
  created_at: string;
  updated_at: string;
  events?: Array<{
    id: string;
    event_type: string;
    from_status: string | null;
    to_status: string;
    actor_role: string;
    note: string;
    created_at: string;
  }>;
}

export type PaymentMethod =
  | 'CASH'
  | 'UPI_RECORDED'
  | 'CARD_RECORDED'
  | 'BANK_TRANSFER'
  | 'CHEQUE'
  | 'EXCHANGE_CREDIT';

export interface InvoicePaymentRecord {
  id: string;
  payment_code: string;
  entry_kind: 'PAYMENT' | 'REFUND';
  payment_method: PaymentMethod;
  amount_inr: string;
  reference_note?: string | null;
  created_at: string;
}

export interface InvoiceLineItemRecord {
  id: string;
  description: string;
  purity_karat: string;
  gold_weight_g: string;
  wastage_g: string;
  applicable_rate_per_gram_inr: string;
  making_charge_type: string;
  making_charges_inr: string;
  other_charges_inr: string;
  stone_value_inr: string;
  line_taxable_inr: string;
  line_gst_inr: string;
  line_total_inr: string;
}

export interface InvoiceRecord {
  id: string;
  store_id: string;
  invoice_number: string;
  customer_id: string;
  order_id?: string | null;
  supply_scope: 'INTRA_STATE' | 'INTER_STATE';
  billing_mode: 'STANDARD_NEW_JEWELLERY' | 'SECOND_HAND_MARGIN_RULE_32_5';
  subtotal_inr: string;
  discount_inr: string;
  taxable_value_inr: string;
  cgst_inr: string;
  sgst_inr: string;
  igst_inr: string;
  gst_total_inr: string;
  gst_policy_version: string;
  gross_total_inr: string;
  exchange_credit_inr: string;
  net_payable_inr: string;
  paid_amount_inr: string;
  refunded_amount_inr: string;
  outstanding_balance_inr: string;
  status: 'ISSUED' | 'PARTIALLY_PAID' | 'PAID' | 'REFUNDED' | 'CANCELLED';
  notes?: string | null;
  created_at: string;
  updated_at: string;
  items?: InvoiceLineItemRecord[];
  payments?: InvoicePaymentRecord[];
}

export interface BackendLedgerEntry {
  id: string;
  store_id: string;
  sequence_no: number;
  event_type: string;
  entity_type: string;
  entity_id: string;
  actor_id?: string | null;
  actor_role?: UserRole | null;
  description: string;
  canonical_payload?: string;
  payload_sha256: string;
  previous_hash: string;
  record_hash: string;
  signature_b64: string;
  signing_key_id: string;
  created_at: string;
}

export interface LedgerVerifyResponse {
  valid: boolean;
  total_records: number;
  broken_sequence: number | null;
  reason: string;
  disclaimer: string;
}

export interface LedgerCheckpoint {
  id: string;
  sequence_no: number;
  head_hash: string;
  signature_b64: string;
  signing_key_id: string;
  created_at: string;
}

export interface PublicVerifyResponse {
  status: 'VALID' | 'REVOKED' | 'EXPIRED' | 'MODIFIED' | 'INVALID';
  session_id?: string;
  certificate_code?: string;
  store_name?: string;
  issued_at?: string;
  expires_at?: string;
  revoked_at?: string;
  transaction_code?: string;
  reason?: string;
  summary?: {
    gross_weight_g?: string;
    net_gold_weight_g?: string;
    tested_purity_fraction?: string;
    fine_gold_content_g?: string;
    deductions_total_inr?: string;
    net_settlement_inr?: string;
  };
  cryptographic_proof?: {
    hash_matches: boolean;
    signature_valid: boolean;
    signing_key_id?: string;
    key_status?: string;
    security_meaning: string;
  };
}

export type FindingCategory =
  | 'GOLD_DISCREPANCY'
  | 'INVENTORY_ANOMALY'
  | 'KARIGAR_RECONCILIATION'
  | 'PAYMENT_RECONCILIATION'
  | 'LEDGER_CONSISTENCY';

export interface AnalyticsFinding {
  finding_id: string;
  store_id: string;
  category: FindingCategory;
  severity: 'LOW' | 'MEDIUM' | 'HIGH';
  affected_record_type: string;
  affected_record_id: string;
  expected_value?: string | null;
  actual_value?: string | null;
  difference?: string | null;
  explanation: string;
  evidence_references: string[];
  detection_rule: string;
  rule_version: string;
  detected_at: string;
  suggested_action: string;
}

export interface AnalyticsOverviewResponse {
  store_id: string;
  total_exchange_transactions: number;
  total_old_gold_net_g: string;
  total_exchange_settlement_inr: string;
  total_invoices: number;
  total_invoiced_net_inr: string;
  total_collected_inr: string;
  total_refunded_inr: string;
  total_outstanding_inr: string;
  total_inventory_items: number;
  total_karigar_jobs: number;
  flagged_karigar_jobs: number;
  findings_by_severity: Record<string, number>;
  findings_by_category: Record<string, number>;
}
