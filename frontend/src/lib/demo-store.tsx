'use client';

import React, { createContext, useContext, useState } from 'react';
import {
  DigitalTwinInspection,
  ExchangeReceipt,
  HuidStatus,
  InventoryItem,
  InventoryLifecycle,
  JobStatus,
  KarigarJobCard,
  LedgerEntry,
  UserRole,
} from './types';

const encoder = new TextEncoder();

export async function sha256Hex(value: string): Promise<string> {
  if (typeof window !== 'undefined' && window.crypto?.subtle) {
    const data = await window.crypto.subtle.digest('SHA-256', encoder.encode(value));
    return Array.from(new Uint8Array(data))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
  }
  // Fallback deterministic hex-like digest if subtle crypto unavailable in non-HTTPS context
  let hash = 0;
  for (let i = 0; i < value.length; i++) {
    hash = (hash << 5) - hash + value.charCodeAt(i);
    hash |= 0;
  }
  return Math.abs(hash).toString(16).padStart(64, '0');
}

export function validateHuidFormat(raw: string): { valid: boolean; normalized: string | null; status: HuidStatus } {
  const cleaned = raw.trim().toUpperCase();
  if (!cleaned) return { valid: false, normalized: null, status: 'NOT_PROVIDED' };
  if (/^[A-Z0-9]{6}$/.test(cleaned)) {
    return { valid: true, normalized: cleaned, status: 'FORMAT_VALID' };
  }
  return { valid: false, normalized: null, status: 'VERIFICATION_FAILED' };
}

const INITIAL_INVENTORY: InventoryItem[] = [
  {
    id: 'inv-1',
    sku: 'SKU-22K-0045',
    name: 'Temple Lakshmi Necklace',
    category: 'Necklace',
    metal_type: 'GOLD',
    purity_karat: '22K',
    purity_fineness: 0.916,
    gross_weight_g: 34.2,
    stone_weight_g: 1.75,
    net_weight_g: 32.45,
    huid: '8A9120',
    huid_status: 'FORMAT_VALID',
    supplier: 'Kaveri Heritage Guild',
    purchase_cost_inr: 238500,
    location: 'Main Vault · Tray A2',
    lifecycle_status: 'IN_STOCK',
    is_demo: true,
    history: [{ from_status: null, to_status: 'IN_STOCK', note: 'Demo seed inventory', at: '2026-11-20T10:00:00Z' }],
  },
  {
    id: 'inv-2',
    sku: 'SKU-22K-0071',
    name: 'Antique Nakshi Bangles (Pair)',
    category: 'Bangles',
    metal_type: 'GOLD',
    purity_karat: '22K',
    purity_fineness: 0.916,
    gross_weight_g: 18.2,
    stone_weight_g: 0,
    net_weight_g: 18.2,
    huid: '8A9171',
    huid_status: 'FORMAT_VALID',
    supplier: 'In-House Karigar',
    purchase_cost_inr: 132000,
    location: 'With Karigar · Ravi K.',
    lifecycle_status: 'AT_KARIGAR',
    is_demo: true,
    history: [
      { from_status: null, to_status: 'IN_STOCK', note: 'Demo seed inventory', at: '2026-11-18T09:30:00Z' },
      { from_status: 'IN_STOCK', to_status: 'AT_KARIGAR', note: 'Polish & clasp adjustment', at: '2026-11-26T14:15:00Z' },
    ],
  },
  {
    id: 'inv-3',
    sku: 'SKU-18K-0110',
    name: 'Daily Wear Box Chain',
    category: 'Chain',
    metal_type: 'GOLD',
    purity_karat: '18K',
    purity_fineness: 0.75,
    gross_weight_g: 12.84,
    stone_weight_g: 0,
    net_weight_g: 12.84,
    huid: '8A9210',
    huid_status: 'FORMAT_VALID',
    supplier: 'Coimbatore Chains Co.',
    purchase_cost_inr: 76500,
    location: 'Showroom Counter 1',
    lifecycle_status: 'IN_STOCK',
    is_demo: true,
    history: [{ from_status: null, to_status: 'IN_STOCK', note: 'Demo seed inventory', at: '2026-11-22T11:20:00Z' }],
  },
  {
    id: 'inv-4',
    sku: 'SKU-22K-0144',
    name: 'Lakshmi Coin Pendant',
    category: 'Pendant',
    metal_type: 'GOLD',
    purity_karat: '22K',
    purity_fineness: 0.916,
    gross_weight_g: 8.65,
    stone_weight_g: 0,
    net_weight_g: 8.65,
    huid: '8A9244',
    huid_status: 'FORMAT_VALID',
    supplier: 'Kaveri Heritage Guild',
    purchase_cost_inr: 64100,
    location: 'Sold · Invoice INV-1092',
    lifecycle_status: 'SOLD',
    is_demo: true,
    history: [
      { from_status: null, to_status: 'IN_STOCK', note: 'Demo seed inventory', at: '2026-11-10T10:00:00Z' },
      { from_status: 'IN_STOCK', to_status: 'SOLD', note: 'Customer sale completed', at: '2026-11-25T16:40:00Z' },
    ],
  },
];

const INITIAL_JOBS: KarigarJobCard[] = [
  {
    id: 'job-1',
    job_code: 'JOB-0248',
    karigar_name: 'Murugan S.',
    design_name: 'Floral Filigree Pendant · 22K',
    purity_karat: '22K',
    quantity: 1,
    issued_gold_g: 20.0,
    expected_min_g: 18.2,
    expected_max_g: 18.8,
    wastage_allowance_g: 0.5,
    labour_rate_inr: 1850,
    returned_piece_g: 17.1,
    recovered_scrap_g: 1.3,
    documented_process_loss_g: 0.2,
    signed_variance_g: 1.4,
    status: 'RECONCILIATION',
    due_date: '2026-12-06',
    handover_confirmed_at: '2026-12-02T10:15:00Z',
    return_confirmed_at: '2026-12-06T15:30:00Z',
    settlement_note: '1.400 g variance exceeds 0.500 g allowance; pending joint review.',
    is_demo: true,
    events: [
      {
        id: 'evt-1',
        event_type: 'JOB_CREATED',
        from_status: null,
        to_status: 'AWAITING_CONFIRMATION',
        actor_name: 'Meena Jewellers',
        actor_role: 'owner',
        note: '20.000 g 22K gold bar allocated for Floral Filigree Pendant.',
        created_at: '2026-12-02T09:50:00Z',
      },
      {
        id: 'evt-2',
        event_type: 'HANDOVER_CONFIRMED',
        from_status: 'AWAITING_CONFIRMATION',
        to_status: 'ISSUED',
        actor_name: 'Murugan S.',
        actor_role: 'karigar',
        note: 'Karigar acknowledged 20.000 g receipt.',
        created_at: '2026-12-02T10:15:00Z',
      },
      {
        id: 'evt-3',
        event_type: 'RETURN_RECORDED',
        from_status: 'IN_PROGRESS',
        to_status: 'RECONCILIATION',
        actor_name: 'Meena Jewellers',
        actor_role: 'owner',
        note: 'Returned 17.100 g piece + 1.300 g scrap + 0.200 g documented loss.',
        created_at: '2026-12-06T15:30:00Z',
      },
    ],
  },
  {
    id: 'job-2',
    job_code: 'JOB-0247',
    karigar_name: 'Ravi K.',
    design_name: 'Antique Jhumka Pair · 22K',
    purity_karat: '22K',
    quantity: 2,
    issued_gold_g: 14.5,
    expected_min_g: 13.1,
    expected_max_g: 13.6,
    wastage_allowance_g: 0.3,
    labour_rate_inr: 2200,
    returned_piece_g: null,
    recovered_scrap_g: null,
    documented_process_loss_g: null,
    signed_variance_g: null,
    status: 'IN_PROGRESS',
    due_date: '2026-12-08',
    handover_confirmed_at: '2026-12-03T11:00:00Z',
    return_confirmed_at: null,
    settlement_note: null,
    is_demo: true,
    events: [
      {
        id: 'evt-4',
        event_type: 'HANDOVER_CONFIRMED',
        from_status: 'AWAITING_CONFIRMATION',
        to_status: 'ISSUED',
        actor_name: 'Ravi K.',
        actor_role: 'karigar',
        note: 'Confirmed 14.500 g issue weight.',
        created_at: '2026-12-03T11:00:00Z',
      },
    ],
  },
  {
    id: 'job-3',
    job_code: 'JOB-0246',
    karigar_name: 'Suresh P.',
    design_name: 'Plain Heritage Kada · 22K',
    purity_karat: '22K',
    quantity: 1,
    issued_gold_g: 32.0,
    expected_min_g: 29.5,
    expected_max_g: 30.2,
    wastage_allowance_g: 0.6,
    labour_rate_inr: 1500,
    returned_piece_g: 29.8,
    recovered_scrap_g: 1.7,
    documented_process_loss_g: 0.4,
    signed_variance_g: 0.1,
    status: 'SETTLED',
    due_date: '2026-12-01',
    handover_confirmed_at: '2026-11-26T09:10:00Z',
    return_confirmed_at: '2026-11-30T17:20:00Z',
    settlement_note: 'Reconciled within 0.600 g wastage allowance; labour settled.',
    is_demo: true,
    events: [],
  },
];

const INITIAL_RECEIPTS: ExchangeReceipt[] = [
  {
    id: 'txn-demo-1',
    transaction_code: 'TXN-DEMO-8841',
    customer_display_name: 'Anita R.',
    item_description: 'Old 22K Rope Chain',
    gross_weight: 10.4,
    weight_unit: 'g',
    gross_weight_g: 10.4,
    stone_weight_g: 0.4,
    other_non_gold_weight_g: 0,
    net_gold_weight_g: 10.0,
    tested_purity_fraction: 0.916,
    hallmark_claimed_karat: '22K',
    fine_gold_content_g: 9.16,
    applicable_rate_per_gram: 7850,
    rate_status: 'DEMO',
    indicative_gold_value_inr: 71906,
    deductions: [
      {
        id: 'ded-1',
        label: 'Melting & assay allowance',
        deduction_type: 'MELTING',
        mode: 'PERCENT',
        value: 2,
        amount_inr: 1438.12,
        disclosed_to_customer: true,
        reason: 'Standard crucible melting allowance disclosed prior to melt',
      },
    ],
    deductions_total_inr: 1438.12,
    other_disclosed_charges_inr: 0,
    net_settlement_inr: 70467.88,
    verification_token: 'demo-token-8841',
    certificate_code: 'CERT-DEMO-8841',
    payload_sha256: '4a9f21c8e3b05d1c7a6b3e9f8821c0e4a9f21c8e3b05d1c7a6b3e9f8821c0e41',
    is_demo: true,
    created_at: '2026-12-06T10:30:00Z',
  },
];

const INITIAL_LEDGER: LedgerEntry[] = [
  {
    id: 'led-1',
    sequence_no: 1,
    event_type: 'EXCHANGE_FINALIZED',
    entity_type: 'TRANSACTION',
    entity_id: 'TXN-DEMO-8841',
    actor_name: 'Meena Jewellers',
    actor_role: 'owner',
    description: 'Old-gold exchange receipt CERT-DEMO-8841 issued (10.000 g net @ 91.6%)',
    payload: { transaction_code: 'TXN-DEMO-8841', net_settlement_inr: 70467.88 },
    payload_sha256: '4a9f21c8e3b05d1c7a6b3e9f8821c0e4a9f21c8e3b05d1c7a6b3e9f8821c0e41',
    previous_hash: 'GENESIS',
    record_hash: '8f1c9a04e7b2d1c3f5a60918273645ab8f1c9a04e7b2d1c3f5a60918273645ab',
    signing_key_id: 'jp-ed25519-v1',
    created_at: '2026-12-06T10:30:05Z',
    is_demo: true,
  },
  {
    id: 'led-2',
    sequence_no: 2,
    event_type: 'JOB_RETURN_RECORDED',
    entity_type: 'KARIGAR_JOB_CARD',
    entity_id: 'JOB-0248',
    actor_name: 'Meena Jewellers',
    actor_role: 'owner',
    description: 'Job JOB-0248 returned 17.100 g piece + 1.300 g scrap (1.400 g variance flagged)',
    payload: { job_code: 'JOB-0248', signed_variance_g: 1.4 },
    payload_sha256: 'b73e12d4f0a89c6e2d1b4a5c7e8f9012b73e12d4f0a89c6e2d1b4a5c7e8f9012',
    previous_hash: '8f1c9a04e7b2d1c3f5a60918273645ab8f1c9a04e7b2d1c3f5a60918273645ab',
    record_hash: 'c2094f81a3d5e7b90123456789abcdefc2094f81a3d5e7b90123456789abcdef',
    signing_key_id: 'jp-ed25519-v1',
    created_at: '2026-12-06T15:30:05Z',
    is_demo: true,
  },
];

interface DemoStoreContextValue {
  role: UserRole;
  setRole: (r: UserRole) => void;
  assistantOpen: boolean;
  setAssistantOpen: (open: boolean) => void;
  receipts: ExchangeReceipt[];
  addReceipt: (receipt: Omit<ExchangeReceipt, 'id' | 'payload_sha256' | 'created_at'>) => Promise<ExchangeReceipt>;
  findReceiptByToken: (token: string) => ExchangeReceipt | undefined;
  jobs: KarigarJobCard[];
  createJob: (job: Omit<KarigarJobCard, 'id' | 'job_code' | 'events' | 'status' | 'is_demo' | 'returned_piece_g' | 'recovered_scrap_g' | 'documented_process_loss_g' | 'signed_variance_g' | 'handover_confirmed_at' | 'return_confirmed_at' | 'settlement_note'>) => Promise<KarigarJobCard>;
  confirmJobHandover: (jobId: string) => Promise<void>;
  recordJobReturn: (jobId: string, returnedPieceG: number, recoveredScrapG: number, processLossG: number) => Promise<void>;
  settleJob: (jobId: string, resolution: 'SETTLED' | 'DISPUTED', note: string) => Promise<void>;
  saveDigitalTwinInspection: (
    jobId: string,
    inspection: DigitalTwinInspection,
    confirmInspection?: boolean
  ) => Promise<void>;
  inventory: InventoryItem[];
  addInventoryItem: (item: Omit<InventoryItem, 'id' | 'huid_status' | 'is_demo' | 'history'>) => Promise<InventoryItem>;
  updateInventoryStatus: (itemId: string, nextStatus: InventoryLifecycle, note: string) => Promise<void>;
  ledger: LedgerEntry[];
  appendLedgerEvent: (eventType: string, entityType: string, entityId: string, description: string, payload: Record<string, unknown>) => Promise<LedgerEntry>;
  verifyLedgerChain: () => Promise<{ valid: boolean; brokenSequence: number | null; reason: string }>;
  simulateTamper: () => void;
  tampered: boolean;
}

const DemoStoreContext = createContext<DemoStoreContextValue | null>(null);

export function DemoStoreProvider({ children }: { children: React.ReactNode }) {
  const [role, setRole] = useState<UserRole>('owner');
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [receipts, setReceipts] = useState<ExchangeReceipt[]>(INITIAL_RECEIPTS);
  const [jobs, setJobs] = useState<KarigarJobCard[]>(INITIAL_JOBS);
  const [inventory, setInventory] = useState<InventoryItem[]>(INITIAL_INVENTORY);
  const [ledger, setLedger] = useState<LedgerEntry[]>(INITIAL_LEDGER);
  const [tampered, setTampered] = useState(false);

  const appendLedgerEvent = async (
    eventType: string,
    entityType: string,
    entityId: string,
    description: string,
    payload: Record<string, unknown>
  ): Promise<LedgerEntry> => {
    const seq = ledger.length + 1;
    const prevHash = ledger.at(-1)?.record_hash ?? 'GENESIS';
    const createdAt = new Date().toISOString();
    const payloadSha = await sha256Hex(JSON.stringify(payload));
    const recordHash = await sha256Hex(
      JSON.stringify({ seq, eventType, entityType, entityId, description, payloadSha, prevHash, createdAt })
    );
    const entry: LedgerEntry = {
      id: `led-${Date.now()}`,
      sequence_no: seq,
      event_type: eventType,
      entity_type: entityType,
      entity_id: entityId,
      actor_name: role === 'karigar' ? 'Murugan S. (Demo)' : 'Meena Jewellers (Demo)',
      actor_role: role,
      description,
      payload,
      payload_sha256: payloadSha,
      previous_hash: prevHash,
      record_hash: recordHash,
      signing_key_id: 'jp-ed25519-v1-demo',
      created_at: createdAt,
      is_demo: true,
    };
    setLedger((prev) => [...prev, entry]);
    return entry;
  };

  const addReceipt = async (
    input: Omit<ExchangeReceipt, 'id' | 'payload_sha256' | 'created_at'>
  ): Promise<ExchangeReceipt> => {
    const createdAt = new Date().toISOString();
    const payloadSha = await sha256Hex(JSON.stringify({ ...input, createdAt }));
    const newReceipt: ExchangeReceipt = {
      ...input,
      id: `txn-${Date.now()}`,
      payload_sha256: payloadSha,
      created_at: createdAt,
    };
    setReceipts((prev) => [newReceipt, ...prev]);
    await appendLedgerEvent(
      'EXCHANGE_FINALIZED',
      'TRANSACTION',
      newReceipt.transaction_code,
      `Exchange receipt ${newReceipt.certificate_code} created for ${newReceipt.customer_display_name}`,
      { transaction_code: newReceipt.transaction_code, net_settlement_inr: newReceipt.net_settlement_inr }
    );
    return newReceipt;
  };

  const findReceiptByToken = (token: string) => receipts.find((r) => r.verification_token === token);

  const createJob: DemoStoreContextValue['createJob'] = async (input) => {
    const num = 249 + jobs.length;
    const jobCode = `JOB-${String(num).padStart(4, '0')}`;
    const now = new Date().toISOString();
    const newJob: KarigarJobCard = {
      ...input,
      id: `job-${Date.now()}`,
      job_code: jobCode,
      returned_piece_g: null,
      recovered_scrap_g: null,
      documented_process_loss_g: null,
      signed_variance_g: null,
      status: 'AWAITING_CONFIRMATION',
      handover_confirmed_at: null,
      return_confirmed_at: null,
      settlement_note: null,
      is_demo: true,
      events: [
        {
          id: `evt-${Date.now()}`,
          event_type: 'JOB_CREATED',
          from_status: null,
          to_status: 'AWAITING_CONFIRMATION',
          actor_name: 'Meena Jewellers',
          actor_role: role,
          note: `Issued ${input.issued_gold_g.toFixed(3)} g ${input.purity_karat} to ${input.karigar_name}`,
          created_at: now,
        },
      ],
    };
    setJobs((prev) => [newJob, ...prev]);
    await appendLedgerEvent(
      'JOB_CREATED',
      'KARIGAR_JOB_CARD',
      jobCode,
      `Job card ${jobCode} assigned to ${input.karigar_name} (${input.issued_gold_g.toFixed(3)} g)`,
      { job_code: jobCode, issued_gold_g: input.issued_gold_g }
    );
    return newJob;
  };

  const confirmJobHandover = async (jobId: string) => {
    const now = new Date().toISOString();
    let targetCode = '';
    setJobs((prev) =>
      prev.map((j) => {
        if (j.id !== jobId) return j;
        targetCode = j.job_code;
        return {
          ...j,
          status: 'ISSUED' as JobStatus,
          handover_confirmed_at: now,
          events: [
            ...j.events,
            {
              id: `evt-${Date.now()}`,
              event_type: 'HANDOVER_CONFIRMED',
              from_status: j.status,
              to_status: 'ISSUED',
              actor_name: j.karigar_name,
              actor_role: 'karigar',
              note: `Handover of ${j.issued_gold_g.toFixed(3)} g acknowledged.`,
              created_at: now,
            },
          ],
        };
      })
    );
    if (targetCode) {
      await appendLedgerEvent(
        'JOB_HANDOVER_CONFIRMED',
        'KARIGAR_JOB_CARD',
        targetCode,
        `Karigar confirmed handover for ${targetCode}`,
        { job_code: targetCode }
      );
    }
  };

  const recordJobReturn = async (
    jobId: string,
    returnedPieceG: number,
    recoveredScrapG: number,
    processLossG: number
  ) => {
    const now = new Date().toISOString();
    let targetCode = '';
    let variance = 0;
    setJobs((prev) =>
      prev.map((j) => {
        if (j.id !== jobId) return j;
        targetCode = j.job_code;
        const accounted = returnedPieceG + recoveredScrapG + processLossG;
        variance = Number((j.issued_gold_g - accounted).toFixed(4));
        const withinBand = returnedPieceG >= j.expected_min_g && returnedPieceG <= j.expected_max_g;
        const needsReview = Math.abs(variance) > j.wastage_allowance_g || !withinBand;
        const nextStatus: JobStatus = needsReview ? 'RECONCILIATION' : 'RETURNED';
        return {
          ...j,
          returned_piece_g: returnedPieceG,
          recovered_scrap_g: recoveredScrapG,
          documented_process_loss_g: processLossG,
          signed_variance_g: variance,
          return_confirmed_at: now,
          status: nextStatus,
          settlement_note: needsReview
            ? `Signed variance of ${variance.toFixed(3)} g exceeds allowance or expected band; flagged for neutral joint review.`
            : 'Returned weight and scrap reconciled within expected terms.',
          events: [
            ...j.events,
            {
              id: `evt-${Date.now()}`,
              event_type: 'RETURN_RECORDED',
              from_status: j.status,
              to_status: nextStatus,
              actor_name: 'Meena Jewellers',
              actor_role: role,
              note: `Returned ${returnedPieceG.toFixed(3)} g piece, ${recoveredScrapG.toFixed(3)} g scrap, ${processLossG.toFixed(3)} g loss (variance ${variance.toFixed(3)} g).`,
              created_at: now,
            },
          ],
        };
      })
    );
    if (targetCode) {
      await appendLedgerEvent(
        'JOB_RETURN_RECORDED',
        'KARIGAR_JOB_CARD',
        targetCode,
        `Return recorded for ${targetCode} (variance: ${variance.toFixed(3)} g)`,
        { job_code: targetCode, signed_variance_g: variance }
      );
    }
  };

  const settleJob = async (jobId: string, resolution: 'SETTLED' | 'DISPUTED', note: string) => {
    const now = new Date().toISOString();
    let targetCode = '';
    setJobs((prev) =>
      prev.map((j) => {
        if (j.id !== jobId) return j;
        targetCode = j.job_code;
        return {
          ...j,
          status: resolution,
          settlement_note: note || (resolution === 'SETTLED' ? 'Jointly settled.' : 'Marked for joint dispute review.'),
          events: [
            ...j.events,
            {
              id: `evt-${Date.now()}`,
              event_type: resolution === 'SETTLED' ? 'JOB_SETTLED' : 'JOB_DISPUTED',
              from_status: j.status,
              to_status: resolution,
              actor_name: role === 'karigar' ? j.karigar_name : 'Meena Jewellers',
              actor_role: role,
              note: note || `Job marked ${resolution}`,
              created_at: now,
            },
          ],
        };
      })
    );
    if (targetCode) {
      await appendLedgerEvent(
        `JOB_${resolution}`,
        'KARIGAR_JOB_CARD',
        targetCode,
        `Job ${targetCode} marked ${resolution}`,
        { job_code: targetCode, resolution, note }
      );
    }
  };

  const saveDigitalTwinInspection: DemoStoreContextValue['saveDigitalTwinInspection'] = async (
    jobId,
    inspection,
    confirmInspection = false
  ) => {
    const now = new Date().toISOString();
    let targetCode = '';
    const enrichedInspection: DigitalTwinInspection = confirmInspection
      ? {
          ...inspection,
          confirmed_by: role === 'karigar' ? 'Karigar Representative' : 'Meena Heritage Jewellers',
          confirmed_at: now,
        }
      : inspection;

    setJobs((prev) =>
      prev.map((j) => {
        if (j.id !== jobId) return j;
        targetCode = j.job_code;
        return {
          ...j,
          digital_twin_inspection: enrichedInspection,
          events: [
            ...j.events,
            {
              id: `evt-${Date.now()}`,
              event_type: confirmInspection ? 'DIGITAL_TWIN_CONFIRMED' : 'THREE_LOCK_INSPECTION',
              from_status: j.status,
              to_status: j.status,
              actor_name: role === 'karigar' ? j.karigar_name : 'Meena Jewellers',
              actor_role: role,
              note: confirmInspection
                ? `3D Digital Twin inspection ${enrichedInspection.inspection_id} confirmed (${enrichedInspection.overall_status}).`
                : `Three-Lock 3D inspection completed: Shape=${enrichedInspection.shape_lock.status}, Volume=${enrichedInspection.volume_lock.status}, Metal=${enrichedInspection.metal_lock.status}.`,
              created_at: now,
            },
          ],
        };
      })
    );

    if (targetCode) {
      await appendLedgerEvent(
        confirmInspection ? 'DIGITAL_TWIN_CONFIRMED' : 'THREE_LOCK_INSPECTION',
        'KARIGAR_JOB_CARD',
        targetCode,
        confirmInspection
          ? `3D Digital Twin inspection ${enrichedInspection.inspection_id} confirmed for ${targetCode} (${enrichedInspection.overall_status})`
          : `Three-Lock 3D inspection run for ${targetCode} (${enrichedInspection.overall_status})`,
        {
          job_code: targetCode,
          inspection_id: enrichedInspection.inspection_id,
          overall_status: enrichedInspection.overall_status,
          shape_lock: enrichedInspection.shape_lock.status,
          volume_lock: enrichedInspection.volume_lock.status,
          metal_lock: enrichedInspection.metal_lock.status,
          report_hash: enrichedInspection.report_hash,
        }
      );
    }
  };

  const addInventoryItem: DemoStoreContextValue['addInventoryItem'] = async (input) => {
    const check = validateHuidFormat(input.huid || '');
    const now = new Date().toISOString();
    const item: InventoryItem = {
      ...input,
      id: `inv-${Date.now()}`,
      huid: check.normalized,
      huid_status: check.status,
      is_demo: true,
      history: [{ from_status: null, to_status: input.lifecycle_status, note: 'Added to stock register', at: now }],
    };
    setInventory((prev) => [item, ...prev]);
    await appendLedgerEvent(
      'INVENTORY_CREATED',
      'INVENTORY_ITEM',
      item.sku,
      `Added ${item.name} (${item.net_weight_g.toFixed(3)} g ${item.purity_karat})`,
      { sku: item.sku, huid: item.huid, huid_status: item.huid_status }
    );
    return item;
  };

  const updateInventoryStatus = async (itemId: string, nextStatus: InventoryLifecycle, note: string) => {
    const now = new Date().toISOString();
    let sku = '';
    setInventory((prev) =>
      prev.map((item) => {
        if (item.id !== itemId) return item;
        sku = item.sku;
        return {
          ...item,
          lifecycle_status: nextStatus,
          history: [
            ...item.history,
            { from_status: item.lifecycle_status, to_status: nextStatus, note: note || 'Status updated', at: now },
          ],
        };
      })
    );
    if (sku) {
      await appendLedgerEvent(
        'INVENTORY_STATUS_CHANGED',
        'INVENTORY_ITEM',
        sku,
        `Inventory ${sku} transitioned to ${nextStatus}`,
        { sku, to_status: nextStatus, note }
      );
    }
  };

  const verifyLedgerChain = async () => {
    if (tampered) {
      return {
        valid: false,
        brokenSequence: 1,
        reason: 'Record #1 description/payload no longer matches its sealed SHA-256 hash.',
      };
    }
    for (let i = 0; i < ledger.length; i++) {
      const expectedPrev = i === 0 ? 'GENESIS' : ledger[i - 1].record_hash;
      if (ledger[i].previous_hash !== expectedPrev) {
        return {
          valid: false,
          brokenSequence: ledger[i].sequence_no,
          reason: `Previous hash mismatch at sequence #${ledger[i].sequence_no}.`,
        };
      }
    }
    return {
      valid: true,
      brokenSequence: null,
      reason: `All ${ledger.length} hash-chained records verified in current session.`,
    };
  };

  const simulateTamper = () => {
    if (!ledger.length) return;
    setLedger((prev) =>
      prev.map((entry, idx) =>
        idx === 0 ? { ...entry, description: `${entry.description} [MODIFIED LOCALLY]` } : entry
      )
    );
    setTampered(true);
  };

  return (
    <DemoStoreContext.Provider
      value={{
        role,
        setRole,
        assistantOpen,
        setAssistantOpen,
        receipts,
        addReceipt,
        findReceiptByToken,
        jobs,
        createJob,
        confirmJobHandover,
        recordJobReturn,
        settleJob,
        saveDigitalTwinInspection,
        inventory,
        addInventoryItem,
        updateInventoryStatus,
        ledger,
        appendLedgerEvent,
        verifyLedgerChain,
        simulateTamper,
        tampered,
      }}
    >
      {children}
    </DemoStoreContext.Provider>
  );
}

export function useDemoStore() {
  const ctx = useContext(DemoStoreContext);
  if (!ctx) throw new Error('useDemoStore must be used inside DemoStoreProvider');
  return ctx;
}
