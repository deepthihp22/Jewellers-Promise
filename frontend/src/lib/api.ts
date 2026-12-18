import {
  AnalyticsOverviewResponse,
  ApiHealthResponse,
  AuthPrincipal,
  BackendDigitalTwinInspection,
  BackendInventoryRecord,
  BackendJobCard,
  BackendLedgerEntry,
  CadModelRecord,
  CadRoleKind,
  CustomerRecord,
  DashboardSummaryResponse,
  DigitalTwinDocumentKind,
  DigitalTwinDocumentRecord,
  ExchangeQuoteResponse,
  ExchangeTransactionCreateResponse,
  ExchangeTransactionRecord,
  FindingCategory,
  GoldRateRecord,
  InvoiceRecord,
  LedgerCheckpoint,
  LedgerVerifyResponse,
  OrderRecord,
  OrderStatus,
  PaymentMethod,
  PublicVerifyResponse,
  ShopAuthResponse,
  AnalyticsFinding,
} from './types';

function resolveApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, '');
  if (configured) {
    return /\/api\/v1$/i.test(configured) ? configured : `${configured}/api/v1`;
  }
  if (process.env.NODE_ENV !== 'production') {
    return 'http://localhost:8000/api/v1';
  }
  return '';
}

export const API_BASE_URL = resolveApiBaseUrl();

function requireApiBaseUrl(): string {
  if (!API_BASE_URL) {
    throw new ApiError(
      0,
      'Backend API URL is not configured. Set NEXT_PUBLIC_API_URL in your deployment environment variables.',
      'API_URL_NOT_CONFIGURED'
    );
  }
  return API_BASE_URL;
}

export const APP_BASE_URL =
  process.env.NEXT_PUBLIC_APP_URL?.replace(/\/$/, '') ||
  (typeof window !== 'undefined' ? window.location.origin : '');

export function notifyAuthInvalid(detail?: string): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('jp:auth-invalid', { detail }));
  }
}

export type ApiErrorKind =
  | 'NETWORK'
  | 'TIMEOUT'
  | 'AUTH'
  | 'FORBIDDEN'
  | 'VALIDATION'
  | 'SERVER'
  | 'API';

export class ApiError extends Error {
  status: number;
  errorCode: string;
  detail: string;
  kind: ApiErrorKind;

  constructor(
    status: number,
    detail: string,
    errorCode = 'API_ERROR',
    kind?: ApiErrorKind
  ) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.errorCode = errorCode;
    this.kind = kind || classifyApiError(status, errorCode);
  }
}

function classifyApiError(status: number, errorCode: string): ApiErrorKind {
  if (errorCode === 'TIMEOUT') return 'TIMEOUT';
  if (status === 0) return 'NETWORK';
  if (status === 401) return 'AUTH';
  if (status === 403) return 'FORBIDDEN';
  if (status === 422 || status === 400) return 'VALIDATION';
  if (status >= 500) return 'SERVER';
  return 'API';
}

const TRANSIENT_STATUSES = new Set([502, 503, 504]);
const PUBLIC_AUTH_PATHS = new Set([
  '/auth/login',
  '/auth/register',
  '/auth/forgot-password',
  '/auth/reset-password',
]);

function isPublicAuthPath(path: string): boolean {
  const clean = path.split('?')[0];
  return PUBLIC_AUTH_PATHS.has(clean);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function makeIdempotencyKey(prefix = 'idem'): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function apiFetch<T>(
  path: string,
  options: {
    method?: string;
    token?: string | null;
    body?: unknown;
    idempotencyKey?: string;
    timeoutMs?: number;
    maxRetries?: number;
    signal?: AbortSignal;
  } = {}
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }
  if (options.idempotencyKey) {
    headers['Idempotency-Key'] = options.idempotencyKey;
  }

  const baseUrl = requireApiBaseUrl();
  const timeoutMs = options.timeoutMs ?? 25_000;
  const maxRetries = options.maxRetries ?? (method === 'GET' ? 2 : 0);

  let lastError: unknown;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort('timeout'), timeoutMs);
    const onExternalAbort = () => controller.abort('cancelled');
    if (options.signal) {
      if (options.signal.aborted) {
        clearTimeout(timer);
        throw new ApiError(0, 'Request cancelled.', 'CANCELLED', 'NETWORK');
      }
      options.signal.addEventListener('abort', onExternalAbort, { once: true });
    }

    try {
      const res = await fetch(`${baseUrl}${path}`, {
        method,
        headers,
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
        signal: controller.signal,
      });

      if (res.status === 204) {
        return undefined as T;
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        // Retry only safe GET requests on temporary gateway/outage responses (502/503/504).
        // Never clear or reset auth on 5xx, 403, or network failures.
        if (TRANSIENT_STATUSES.has(res.status) && attempt < maxRetries) {
          await sleep(500 * Math.pow(2, attempt));
          continue;
        }
        // Only treat 401 as session invalid when a Bearer token was actually sent
        // to a protected endpoint.
        if (res.status === 401 && options.token && !isPublicAuthPath(path)) {
          notifyAuthInvalid(data.detail);
        }
        const fallbackDetail =
          res.status === 502 || res.status === 503 || res.status === 504
            ? `Service temporarily unavailable (HTTP ${res.status}). Your session is preserved — please retry.`
            : `Request failed (${res.status})`;
        throw new ApiError(
          res.status,
          data.detail || fallbackDetail,
          data.error_code || (TRANSIENT_STATUSES.has(res.status) ? 'GATEWAY_ERROR' : 'API_ERROR')
        );
      }
      return data as T;
    } catch (err) {
      if (err instanceof ApiError) {
        throw err;
      }
      const isTimeout =
        err instanceof DOMException && err.name === 'AbortError' && controller.signal.reason === 'timeout';
      const isCancelled =
        err instanceof DOMException && err.name === 'AbortError' && controller.signal.reason === 'cancelled';
      if (isCancelled) {
        throw new ApiError(0, 'Request cancelled.', 'CANCELLED', 'NETWORK');
      }
      lastError = new ApiError(
        0,
        isTimeout
          ? 'Request timed out while contacting the backend. Your session is preserved — please retry.'
          : 'Unable to reach the backend server. Your session is preserved — please retry.',
        isTimeout ? 'TIMEOUT' : 'NETWORK_ERROR',
        isTimeout ? 'TIMEOUT' : 'NETWORK'
      );
      if (attempt < maxRetries) {
        await sleep(500 * Math.pow(2, attempt));
        continue;
      }
      throw lastError;
    } finally {
      clearTimeout(timer);
      if (options.signal) {
        options.signal.removeEventListener('abort', onExternalAbort);
      }
    }
  }
  throw lastError instanceof Error
    ? lastError
    : new ApiError(0, 'Unable to reach the backend server.', 'NETWORK_ERROR', 'NETWORK');
}

// Health & Shopkeeper Auth
export async function fetchApiHealth(): Promise<ApiHealthResponse> {
  return apiFetch<ApiHealthResponse>('/health');
}

export async function registerShopApi(payload: {
  shop_name: string;
  owner_name: string;
  mobile_number: string;
  password: string;
  city: string;
  state: string;
  email?: string;
  gstin?: string;
}): Promise<ShopAuthResponse> {
  return apiFetch<ShopAuthResponse>('/auth/register', {
    method: 'POST',
    body: payload,
  });
}

export async function loginShopApi(identifier: string, password: string): Promise<ShopAuthResponse> {
  return apiFetch<ShopAuthResponse>('/auth/login', {
    method: 'POST',
    body: { identifier, password },
  });
}

export async function logoutShopApi(token: string): Promise<void> {
  await apiFetch('/auth/logout', { method: 'POST', token });
}

export async function forgotPasswordApi(identifier: string): Promise<{ status: string; message: string }> {
  return apiFetch('/auth/forgot-password', {
    method: 'POST',
    body: { identifier },
  });
}

export async function resetPasswordApi(
  reset_token: string,
  new_password: string
): Promise<{ status: string; shop_code: string }> {
  return apiFetch('/auth/reset-password', {
    method: 'POST',
    body: { reset_token, new_password },
  });
}

export async function fetchMe(token: string): Promise<AuthPrincipal> {
  return apiFetch<AuthPrincipal>('/auth/me', { token });
}

export async function setMyPin(token: string, pin: string): Promise<void> {
  return apiFetch<void>('/auth/pin', {
    method: 'POST',
    token,
    body: { pin },
  });
}

// Dashboard & Gold Rates
export async function fetchDashboardSummary(token: string): Promise<DashboardSummaryResponse> {
  return apiFetch<DashboardSummaryResponse>('/dashboard/summary', { token });
}

export async function fetchGoldRates(
  token: string
): Promise<{ items: GoldRateRecord[]; is_demo: boolean }> {
  return apiFetch('/rates', { token });
}

export async function postManualGoldRatesBatch(
  token: string,
  payload: {
    rate_24k: string;
    rate_22k?: string;
    rate_18k?: string;
    effective_date?: string;
    override_reason?: string;
  }
): Promise<{ items: GoldRateRecord[]; is_demo: boolean }> {
  return apiFetch('/rates/manual/batch', {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function postManualGoldRate(
  token: string,
  payload: {
    purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
    rate_per_gram: string;
    override_reason: string;
  }
): Promise<GoldRateRecord> {
  return apiFetch<GoldRateRecord>('/rates/manual', {
    method: 'POST',
    token,
    body: payload,
  });
}

// Gold Exchange
export async function postExchangeQuote(
  payload: Record<string, unknown>,
  token?: string
): Promise<ExchangeQuoteResponse> {
  return apiFetch<ExchangeQuoteResponse>('/exchange/quote', {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function postExchangeTransaction(
  token: string,
  payload: Record<string, unknown>,
  idempotencyKey: string
): Promise<ExchangeTransactionCreateResponse> {
  return apiFetch<ExchangeTransactionCreateResponse>('/exchange/transactions', {
    method: 'POST',
    token,
    idempotencyKey,
    body: payload,
  });
}

export async function fetchExchangeTransactions(
  token: string
): Promise<{ items: ExchangeTransactionRecord[]; total: number; demo_data_included: boolean }> {
  return apiFetch('/exchange/transactions', { token });
}

export async function fetchExchangeTransaction(
  token: string,
  id: string
): Promise<Record<string, unknown>> {
  return apiFetch(`/exchange/transactions/${encodeURIComponent(id)}`, { token });
}

// Inventory
export async function fetchInventory(
  token: string,
  params?: { search?: string; status?: string; karat?: string; category?: string }
): Promise<{ items: BackendInventoryRecord[]; total: number; demo_data_included: boolean }> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set('search', params.search);
  if (params?.status && params.status !== 'ALL') qs.set('status', params.status);
  if (params?.karat && params.karat !== 'ALL') qs.set('karat', params.karat);
  if (params?.category) qs.set('category', params.category);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/inventory${query}`, { token });
}

export async function createInventoryItemApi(
  token: string,
  payload: {
    sku: string;
    name: string;
    category: string;
    metal_type?: 'GOLD' | 'SILVER' | 'PLATINUM';
    purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
    purity_fineness?: string;
    gross_weight_g: string;
    stone_weight_g: string;
    huid?: string | null;
    supplier?: string | null;
    purchase_cost_inr?: string | null;
    location: string;
    lifecycle_status?: string;
  }
): Promise<{ item: BackendInventoryRecord; huid_check: Record<string, unknown> }> {
  return apiFetch('/inventory', { method: 'POST', token, body: payload });
}

export async function patchInventoryStatusApi(
  token: string,
  itemId: string,
  payload: { lifecycle_status: string; note?: string }
): Promise<BackendInventoryRecord> {
  return apiFetch(`/inventory/${encodeURIComponent(itemId)}/status`, {
    method: 'PATCH',
    token,
    body: payload,
  });
}

// Karigar Jobs
export async function fetchJobs(
  token: string,
  params?: { status?: string; search?: string; limit?: number; offset?: number }
): Promise<{ items: BackendJobCard[]; total: number; demo_data_included: boolean }> {
  const qs = new URLSearchParams();
  if (params?.status && params.status !== 'ALL') qs.set('status', params.status);
  if (params?.search) qs.set('search', params.search);
  if (params?.limit) qs.set('limit', String(params.limit));
  if (params?.offset) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/jobs${query}`, { token });
}

export async function createJobCardApi(
  token: string,
  payload: {
    karigar_name: string;
    karigar_user_id?: string | null;
    inventory_item_id?: string | null;
    design_name: string;
    purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
    quantity?: number;
    issued_gold_g: string;
    expected_min_g: string;
    expected_max_g: string;
    wastage_allowance_g: string;
    labour_rate_inr: string;
    due_date?: string | null;
    request_confirmation?: boolean;
  }
): Promise<BackendJobCard> {
  return apiFetch('/jobs', { method: 'POST', token, body: payload });
}

export async function submitJobConfirmationApi(
  token: string,
  jobId: string,
  payload: {
    pin: string;
    handover_type?: 'ISSUE_HANDOVER' | 'INTERMEDIATE_HANDOVER' | 'RETURN_HANDOVER';
    handover_ref?: string;
    note?: string;
  }
): Promise<BackendJobCard> {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}/confirmations`, {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function recordIntermediateHandoverApi(
  token: string,
  jobId: string,
  payload: { stage_name: string; alloy_weight_g?: string; note?: string }
): Promise<BackendJobCard> {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}/intermediate-handover`, {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function recordJobReturnApi(
  token: string,
  jobId: string,
  payload: {
    returned_piece_g: string;
    recovered_scrap_g: string;
    documented_process_loss_g: string;
    measurement_source?: 'MANUAL' | 'CAMERA_READ' | 'MEASURED' | 'IMPORTED' | 'SIMULATED';
    note?: string;
  }
): Promise<BackendJobCard> {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}/return`, {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function reconcileJobApi(
  token: string,
  jobId: string,
  payload?: { gold_rate_per_gram_inr?: string; tolerance_g?: string; note?: string }
): Promise<BackendJobCard> {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}/reconcile`, {
    method: 'POST',
    token,
    body: payload || {},
  });
}

export async function settleOrDisputeJobApi(
  token: string,
  jobId: string,
  resolution: 'SETTLED' | 'DISPUTED',
  note?: string
): Promise<BackendJobCard> {
  const path = resolution === 'SETTLED' ? 'settle' : 'dispute';
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}/${path}`, {
    method: 'POST',
    token,
    body: resolution === 'SETTLED' ? { resolution, note } : { note },
  });
}

// Customers
export async function fetchCustomers(
  token: string,
  search?: string
): Promise<{ items: CustomerRecord[]; total: number }> {
  const qs = search ? `?search=${encodeURIComponent(search)}` : '';
  return apiFetch(`/customers${qs}`, { token });
}

export async function createCustomerApi(
  token: string,
  payload: { display_name: string; phone?: string | null; preferred_language: 'en' | 'kn' | 'hi' | 'ta' }
): Promise<CustomerRecord> {
  return apiFetch('/customers', { method: 'POST', token, body: payload });
}

export async function updateCustomerApi(
  token: string,
  customerId: string,
  payload: { display_name?: string; phone?: string; preferred_language?: 'en' | 'kn' | 'hi' | 'ta' }
): Promise<CustomerRecord> {
  return apiFetch(`/customers/${encodeURIComponent(customerId)}`, {
    method: 'PATCH',
    token,
    body: payload,
  });
}

// Orders
export async function fetchOrders(
  token: string,
  params?: { status?: string; customer_id?: string; search?: string }
): Promise<{ items: OrderRecord[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.status && params.status !== 'ALL') qs.set('status', params.status);
  if (params?.customer_id) qs.set('customer_id', params.customer_id);
  if (params?.search) qs.set('search', params.search);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/orders${query}`, { token });
}

export async function createOrderApi(
  token: string,
  payload: {
    customer_id: string;
    title: string;
    metal_type: 'GOLD' | 'SILVER' | 'PLATINUM';
    purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
    estimated_weight_g: string;
    wastage_allowance_g: string;
    quoted_rate_per_gram_inr: string;
    inventory_item_id?: string | null;
    karigar_job_card_id?: string | null;
    due_date?: string | null;
    notes?: string | null;
    confirm_immediately?: boolean;
  }
): Promise<OrderRecord> {
  return apiFetch('/orders', { method: 'POST', token, body: payload });
}

export async function updateOrderApi(
  token: string,
  orderId: string,
  payload: { status?: OrderStatus; note?: string; due_date?: string; notes?: string }
): Promise<OrderRecord> {
  return apiFetch(`/orders/${encodeURIComponent(orderId)}`, {
    method: 'PATCH',
    token,
    body: payload,
  });
}

// Billing, Invoices, Payments & Refunds
export async function fetchInvoices(
  token: string,
  params?: { customer_id?: string; status?: string }
): Promise<{ items: InvoiceRecord[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.customer_id) qs.set('customer_id', params.customer_id);
  if (params?.status && params.status !== 'ALL') qs.set('status', params.status);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/billing/invoices${query}`, { token });
}

export async function fetchInvoice(token: string, invoiceId: string): Promise<InvoiceRecord> {
  return apiFetch(`/billing/invoices/${encodeURIComponent(invoiceId)}`, { token });
}

export async function createInvoiceApi(
  token: string,
  payload: {
    customer_id: string;
    order_id?: string | null;
    supply_scope: 'INTRA_STATE' | 'INTER_STATE';
    billing_mode: 'STANDARD_NEW_JEWELLERY' | 'SECOND_HAND_MARGIN_RULE_32_5';
    items: Array<{
      inventory_item_id?: string | null;
      description: string;
      purity_karat: '24K' | '22K' | '18K' | '14K' | '9K';
      gold_weight_g: string;
      wastage_g: string;
      applicable_rate_per_gram_inr: string;
      rate_status: 'LIVE' | 'CACHED' | 'MANUAL' | 'DEMO';
      making_charge_type: 'PER_GRAM' | 'PERCENTAGE' | 'FLAT' | 'NONE';
      making_charge_value: string;
      other_charges_inr: string;
      stone_value_inr: string;
      original_purchase_cost_for_margin_inr?: string | null;
    }>;
    discount_inr: string;
    exchange_credit_inr: string;
    notes?: string | null;
  }
): Promise<InvoiceRecord> {
  return apiFetch('/billing/invoices', { method: 'POST', token, body: payload });
}

export async function recordInvoicePaymentApi(
  token: string,
  invoiceId: string,
  payload: { payment_method: PaymentMethod; amount_inr: string; reference_note?: string },
  idempotencyKey: string
): Promise<InvoiceRecord> {
  return apiFetch(`/billing/invoices/${encodeURIComponent(invoiceId)}/payments`, {
    method: 'POST',
    token,
    idempotencyKey,
    body: payload,
  });
}

export async function recordInvoiceRefundApi(
  token: string,
  invoiceId: string,
  payload: { payment_method: PaymentMethod; amount_inr: string; reason: string },
  idempotencyKey: string
): Promise<InvoiceRecord> {
  return apiFetch(`/billing/invoices/${encodeURIComponent(invoiceId)}/refunds`, {
    method: 'POST',
    token,
    idempotencyKey,
    body: payload,
  });
}

// Ledger
export async function fetchLedgerRecords(
  token: string,
  limit = 100,
  offset = 0
): Promise<{ items: BackendLedgerEntry[]; total: number }> {
  return apiFetch(`/ledger/records?limit=${limit}&offset=${offset}`, { token });
}

export async function appendLedgerRecordApi(
  token: string,
  payload: {
    event_type: string;
    entity_type: string;
    entity_id: string;
    description: string;
    payload: Record<string, unknown>;
  }
): Promise<BackendLedgerEntry> {
  return apiFetch('/ledger/records', { method: 'POST', token, body: payload });
}

export async function verifyLedgerChainApi(token: string): Promise<LedgerVerifyResponse> {
  return apiFetch('/ledger/verify', { token });
}

export async function createLedgerCheckpointApi(token: string): Promise<LedgerCheckpoint> {
  return apiFetch('/ledger/checkpoints', { method: 'POST', token });
}

export async function fetchLedgerCheckpoints(
  token: string
): Promise<{ items: LedgerCheckpoint[]; total: number }> {
  return apiFetch('/ledger/checkpoints', { token });
}

// Verification (Public & Revocation)
export async function fetchPublicVerification(token: string): Promise<PublicVerifyResponse> {
  return apiFetch(`/verify/${encodeURIComponent(token)}`);
}

export async function revokeVerificationSessionApi(
  token: string,
  sessionId: string
): Promise<{ status: string; session_id: string; revoked_at: string }> {
  return apiFetch(`/verify/${encodeURIComponent(sessionId)}/revoke`, {
    method: 'POST',
    token,
  });
}

// Analytics & Reconciliation
export async function fetchAnalyticsOverview(
  token: string,
  since?: string,
  until?: string
): Promise<AnalyticsOverviewResponse> {
  const qs = new URLSearchParams();
  if (since) qs.set('since', since);
  if (until) qs.set('until', until);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/analytics/overview${query}`, { token });
}

export async function fetchAnalyticsReconciliation(
  token: string,
  params?: {
    category?: FindingCategory;
    severity?: 'LOW' | 'MEDIUM' | 'HIGH';
    since?: string;
    until?: string;
    limit?: number;
    offset?: number;
  }
): Promise<{ store_id: string; items: AnalyticsFinding[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.category) qs.set('category', params.category);
  if (params?.severity) qs.set('severity', params.severity);
  if (params?.since) qs.set('since', params.since);
  if (params?.until) qs.set('until', params.until);
  if (params?.limit) qs.set('limit', String(params.limit));
  if (params?.offset) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/analytics/reconciliation${query}`, { token });
}

// 3D Digital Twin CAD Upload, Conversion & Comparison
export async function uploadCadModelApi(
    token: string,
    file: File,
    roleKind: CadRoleKind,
    jobId?: string,
    onProgress?: (pct: number) => void,
    unitSystem: 'mm' | 'cm' | 'in' = 'mm',
    idempotencyKey?: string
  ): Promise<CadModelRecord> {
    const form = new FormData();
    form.append('file', file);
    form.append('role_kind', roleKind);
    form.append('unit_system', unitSystem);
    if (jobId) form.append('job_id', jobId);

  const baseUrl = requireApiBaseUrl();
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${baseUrl}/digital-twin/models/upload`);
    xhr.timeout = 120_000;
    xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    if (idempotencyKey) {
      xhr.setRequestHeader('Idempotency-Key', idempotencyKey);
    }
    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && onProgress) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data as CadModelRecord);
        } else {
          if (xhr.status === 401) {
            notifyAuthInvalid(data.detail);
          }
          const msg =
            data.detail ||
            (TRANSIENT_STATUSES.has(xhr.status)
              ? `Service temporarily unavailable (HTTP ${xhr.status}). Your session is preserved — please retry.`
              : `Upload failed (${xhr.status})`);
          reject(new ApiError(xhr.status, msg, data.error_code));
        }
      } catch {
        reject(new ApiError(xhr.status, `Upload failed (${xhr.status})`));
      }
    };
    xhr.ontimeout = () =>
      reject(
        new ApiError(
          0,
          'CAD upload timed out. Your session is preserved — please retry.',
          'TIMEOUT',
          'TIMEOUT'
        )
      );
    xhr.onerror = () =>
      reject(
        new ApiError(
          0,
          'Network error while uploading CAD file. Your session is preserved — please retry.',
          'NETWORK_ERROR',
          'NETWORK'
        )
      );
    xhr.send(form);
  });
}

export async function retryCadModelApi(token: string, modelId: string): Promise<CadModelRecord> {
  return apiFetch(`/digital-twin/models/${encodeURIComponent(modelId)}/retry`, {
    method: 'POST',
    token,
  });
}

export interface ExampleInspectionDefaults {
  tolerance_mm: number;
  expected_volume_cm3: number;
  permitted_volume_deviation_pct: number;
  expected_metal_type: 'GOLD' | 'SILVER' | 'PLATINUM';
  expected_purity: string;
  alloy_code: string;
  measured_mass_g: number;
}

export async function loadExampleCadModelsApi(
  token: string,
  roleKind: 'BOTH' | 'CAD_MASTER' | 'AS_MADE' = 'BOTH'
): Promise<{
  models: { CAD_MASTER?: CadModelRecord; AS_MADE?: CadModelRecord };
  inspection_defaults: ExampleInspectionDefaults;
}> {
  try {
    return await apiFetch('/digital-twin/examples/load', {
      method: 'POST',
      token,
      body: { role_kind: roleKind },
      timeoutMs: 60_000,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      throw new ApiError(
        404,
        'Example CAD asset endpoint (/api/v1/digital-twin/examples/load) is not available on the running backend server. Restart or redeploy the backend to load the latest routes.',
        'ENDPOINT_NOT_FOUND'
      );
    }
    throw err;
  }
}

export async function fetchCadModels(
  token: string,
  params?: { job_id?: string; role_kind?: CadRoleKind }
): Promise<{ items: CadModelRecord[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.job_id) qs.set('job_id', params.job_id);
  if (params?.role_kind) qs.set('role_kind', params.role_kind);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/digital-twin/models${query}`, { token });
}

export async function fetchCadModel(token: string, modelId: string): Promise<CadModelRecord> {
  return apiFetch(`/digital-twin/models/${encodeURIComponent(modelId)}`, { token });
}

export async function fetchAuthenticatedGlbUrl(token: string, path: string): Promise<string> {
  const baseUrl = requireApiBaseUrl();
  const maxRetries = 2;
  let lastErr: unknown;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort('timeout'), 45_000);
    try {
      const res = await fetch(`${baseUrl}${path}`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        if (TRANSIENT_STATUSES.has(res.status) && attempt < maxRetries) {
          await sleep(600 * Math.pow(2, attempt));
          continue;
        }
        if (res.status === 401) {
          notifyAuthInvalid(errBody.detail);
        }
        throw new ApiError(
          res.status,
          errBody.detail || `Failed to load 3D model (${res.status})`,
          errBody.error_code
        );
      }
      const blob = await res.blob();
      return URL.createObjectURL(blob);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      const isTimeout =
        err instanceof DOMException && err.name === 'AbortError' && controller.signal.reason === 'timeout';
      lastErr = new ApiError(
        0,
        isTimeout
          ? 'Timed out while loading 3D model. Your session is preserved — please retry.'
          : 'Network error while loading 3D model. Your session is preserved — please retry.',
        isTimeout ? 'TIMEOUT' : 'NETWORK_ERROR',
        isTimeout ? 'TIMEOUT' : 'NETWORK'
      );
      if (attempt < maxRetries) {
        await sleep(600 * Math.pow(2, attempt));
        continue;
      }
      throw lastErr;
    } finally {
      clearTimeout(timer);
    }
  }
  throw lastErr instanceof Error
    ? lastErr
    : new ApiError(0, 'Failed to load 3D model.', 'NETWORK_ERROR', 'NETWORK');
}

export async function uploadDigitalTwinDocumentApi(
  token: string,
  file: File,
  documentKind: DigitalTwinDocumentKind,
  jobId?: string
): Promise<DigitalTwinDocumentRecord> {
  const baseUrl = requireApiBaseUrl();
  const form = new FormData();
  form.append('file', file);
  form.append('document_kind', documentKind);
  if (jobId) form.append('job_id', jobId);

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort('timeout'), 45_000);
  try {
    const res = await fetch(`${baseUrl}/digital-twin/documents/upload`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
      signal: controller.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401) {
        notifyAuthInvalid(data.detail);
      }
      throw new ApiError(
        res.status,
        data.detail || `Document upload failed (${res.status})`,
        data.error_code
      );
    }
    return data as DigitalTwinDocumentRecord;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    throw new ApiError(
      0,
      'Unable to upload document right now. Your session is preserved — please retry.',
      'NETWORK_ERROR',
      'NETWORK'
    );
  } finally {
    clearTimeout(timer);
  }
}

export async function deleteDigitalTwinDocumentApi(token: string, docId: string): Promise<void> {
  return apiFetch(`/digital-twin/documents/${encodeURIComponent(docId)}`, {
    method: 'DELETE',
    token,
  });
}

export async function fetchDigitalTwinDocuments(
  token: string,
  params?: { job_id?: string; document_kind?: DigitalTwinDocumentKind }
): Promise<{ items: DigitalTwinDocumentRecord[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.job_id) qs.set('job_id', params.job_id);
  if (params?.document_kind) qs.set('document_kind', params.document_kind);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiFetch(`/digital-twin/documents${query}`, { token });
}

export async function runDigitalTwinCompareApi(
  token: string,
  payload: {
    cad_model_id: string;
    as_made_model_id?: string | null;
    job_id?: string | null;
    tolerance_mm: number;
    alloy_code?: string | null;
    measured_mass_g?: number | null;
    expected_volume_cm3?: number | null;
    permitted_volume_deviation_pct?: number;
    expected_metal_type?: 'GOLD' | 'SILVER' | 'PLATINUM' | null;
    expected_purity?: string | null;
    material_certificate_id?: string | null;
    assay_report_id?: string | null;
    inspection_setup?: boolean;
  }
): Promise<BackendDigitalTwinInspection> {
  return apiFetch('/digital-twin/compare', {
    method: 'POST',
    token,
    body: payload,
  });
}

export async function fetchDigitalTwinInspections(
  token: string,
  jobId?: string
): Promise<{ items: BackendDigitalTwinInspection[]; total: number }> {
  const qs = jobId ? `?job_id=${encodeURIComponent(jobId)}` : '';
  return apiFetch(`/digital-twin/inspections${qs}`, { token });
}
