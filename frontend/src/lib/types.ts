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
  lyzr_configured?: boolean;
  gemini_configured?: boolean;
  timestamp?: string;
}
