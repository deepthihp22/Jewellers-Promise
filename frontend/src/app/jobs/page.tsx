'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Box, CheckCircle2, Fingerprint, Hammer, Plus, Scale } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import {
  createJobCardApi,
  fetchJobs,
  reconcileJobApi,
  recordIntermediateHandoverApi,
  recordJobReturnApi,
  settleOrDisputeJobApi,
  submitJobConfirmationApi,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { formatGrams, formatINR } from '@/lib/utils';

export default function KarigarWorksPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canCreate = ['owner', 'manager', 'staff'].includes(role);
  const canConfirm = ['owner', 'manager', 'staff', 'karigar'].includes(role);
  const canSettle = ['owner', 'manager', 'karigar'].includes(role);

  const [activeTab, setActiveTab] = useState<'custody' | 'reconciliation'>('custody');
  const [showCreate, setShowCreate] = useState(false);

  const [karigarName, setKarigarName] = useState('Murugan S.');
  const [designName, setDesignName] = useState('Temple Lakshmi Pendant');
  const [purityKarat, setPurityKarat] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [issuedGold, setIssuedGold] = useState('20.000');
  const [expectedMin, setExpectedMin] = useState('18.200');
  const [expectedMax, setExpectedMax] = useState('18.800');
  const [allowance, setAllowance] = useState('0.500');
  const [labourRate, setLabourRate] = useState('1500');
  const [dueDate, setDueDate] = useState('2026-12-20');

  const [pinJobId, setPinJobId] = useState<string | null>(null);
  const [pinValue, setPinValue] = useState('');

  const [returnJobId, setReturnJobId] = useState<string | null>(null);
  const [retPiece, setRetPiece] = useState('18.100');
  const [retScrap, setRetScrap] = useState('1.500');
  const [retLoss, setRetLoss] = useState('0.200');

  const [settleNote, setSettleNote] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<string | null>(null);

  const jobsQuery = useQuery({
    queryKey: ['jobs', token, role],
    queryFn: () => fetchJobs(token!, { limit: 100 }),
    enabled: Boolean(token),
    retry: 0,
  });

  const invalidateJobs = () => {
    void queryClient.invalidateQueries({ queryKey: ['jobs'] });
    void queryClient.invalidateQueries({ queryKey: ['dashboard-jobs'] });
    void queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createJobCardApi(token!, {
        karigar_name: karigarName.trim(),
        design_name: designName.trim(),
        purity_karat: purityKarat,
        quantity: 1,
        issued_gold_g: issuedGold,
        expected_min_g: expectedMin,
        expected_max_g: expectedMax,
        wastage_allowance_g: allowance,
        labour_rate_inr: labourRate,
        due_date: dueDate,
        request_confirmation: true,
      }),
    onSuccess: () => {
      setShowCreate(false);
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'Failed to create job'),
  });

  const confirmMutation = useMutation({
    mutationFn: ({ jobId, pin }: { jobId: string; pin: string }) =>
      submitJobConfirmationApi(token!, jobId, {
        pin,
        handover_type: 'ISSUE_HANDOVER',
        handover_ref: 'ISSUE',
      }),
    onSuccess: () => {
      setPinJobId(null);
      setPinValue('');
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'PIN confirmation failed'),
  });

  const progressMutation = useMutation({
    mutationFn: (jobId: string) =>
      recordIntermediateHandoverApi(token!, jobId, {
        stage_name: 'Bench Crafting & Setting',
        note: 'Moved to active bench production',
      }),
    onSuccess: () => {
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'Stage update failed'),
  });

  const returnMutation = useMutation({
    mutationFn: (jobId: string) =>
      recordJobReturnApi(token!, jobId, {
        returned_piece_g: retPiece,
        recovered_scrap_g: retScrap,
        documented_process_loss_g: retLoss,
        measurement_source: 'MEASURED',
      }),
    onSuccess: () => {
      setReturnJobId(null);
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'Return recording failed'),
  });

  const reconcileMutation = useMutation({
    mutationFn: (jobId: string) => reconcileJobApi(token!, jobId),
    onSuccess: () => {
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'Reconciliation failed'),
  });

  const settleMutation = useMutation({
    mutationFn: ({ jobId, resolution, note }: { jobId: string; resolution: 'SETTLED' | 'DISPUTED'; note?: string }) =>
      settleOrDisputeJobApi(token!, jobId, resolution, note),
    onSuccess: () => {
      setActionError(null);
      invalidateJobs();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : 'Settlement failed'),
  });

  const jobs = jobsQuery.data?.items || [];
  const reconciliationJobs = jobs.filter(
    (j) =>
      j.returned_piece_g != null ||
      j.status === 'RETURNED' ||
      j.status === 'RECONCILIATION' ||
      j.status === 'DISPUTED' ||
      j.status === 'SETTLED'
  );

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">KARIGAR WORKS · MODULE B</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Custody &amp; <span className="italic text-[#e7cc78]">Reconciliation.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Dual-party PBKDF2 PIN confirmation, mass-conservation return logging, and fine-gold reconciliation without
            presumption.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant={activeTab === 'custody' ? 'default' : 'secondary'}
            size="sm"
            onClick={() => setActiveTab('custody')}
          >
            <Hammer size={13} /> Custody ({jobs.length})
          </Button>
          <Button
            variant={activeTab === 'reconciliation' ? 'default' : 'secondary'}
            size="sm"
            onClick={() => setActiveTab('reconciliation')}
          >
            <Scale size={13} /> Reconciliation ({reconciliationJobs.length})
          </Button>
          {canCreate && (
            <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
              <Plus size={13} /> {showCreate ? 'Close' : 'Issue Job'}
            </Button>
          )}
        </div>
      </section>

      {actionError && (
        <div className="rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          {actionError}
        </div>
      )}

      {showCreate && canCreate && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="atelier-surface space-y-4 p-6"
        >
          <div className="font-editorial text-[21px] font-medium text-[#f5f3ee]">Issue New Karigar Job Card</div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="eyebrow mb-1 block">KARIGAR NAME</label>
              <input className="atelier-input" value={karigarName} onChange={(e) => setKarigarName(e.target.value)} required />
            </div>
            <div>
              <label className="eyebrow mb-1 block">DESIGN NAME</label>
              <input className="atelier-input" value={designName} onChange={(e) => setDesignName(e.target.value)} required />
            </div>
            <div>
              <label className="eyebrow mb-1 block">PURITY</label>
              <select className="atelier-input" value={purityKarat} onChange={(e) => setPurityKarat(e.target.value as typeof purityKarat)}>
                <option value="24K">24K</option>
                <option value="22K">22K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
                <option value="9K">9K</option>
              </select>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-5">
            <div>
              <label className="eyebrow mb-1 block">ISSUED GOLD (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={issuedGold} onChange={(e) => setIssuedGold(e.target.value)} required />
            </div>
            <div>
              <label className="eyebrow mb-1 block">EXPECTED MIN (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={expectedMin} onChange={(e) => setExpectedMin(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">EXPECTED MAX (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={expectedMax} onChange={(e) => setExpectedMax(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">WASTAGE ALLOW (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={allowance} onChange={(e) => setAllowance(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">LABOUR (INR)</label>
              <input type="number" step="0.01" className="atelier-input tabular-nums" value={labourRate} onChange={(e) => setLabourRate(e.target.value)} />
            </div>
          </div>
          <div className="flex items-center justify-between pt-2">
            <input type="date" className="atelier-input w-auto" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Creating...' : 'Create Job Card'}
            </Button>
          </div>
        </form>
      )}

      {jobsQuery.isLoading ? (
        <div className="atelier-surface p-8 text-[12px] text-[#98938a]">Loading persisted karigar jobs...</div>
      ) : (activeTab === 'custody' ? jobs : reconciliationJobs).length === 0 ? (
        <div className="atelier-surface p-8 text-[12px] text-[#98938a]">No karigar job cards found for this view.</div>
      ) : (
        <div className="space-y-4">
          {(activeTab === 'custody' ? jobs : reconciliationJobs).map((j) => {
            const confirmations = j.confirmations || [];
            const jewellerConfirmed = confirmations.some((c) => c.party_role === 'jeweller');
            const karigarConfirmed = confirmations.some((c) => c.party_role === 'karigar');

            return (
              <div key={j.id} className="atelier-surface p-6 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="mono text-[12px] font-medium text-[#e7cc78]">{j.job_code}</span>
                      <Pill tone={j.status === 'SETTLED' ? 'forest' : j.status === 'DISPUTED' || j.status === 'RECONCILIATION' ? 'oxblood' : 'gold'}>
                        {j.status.replace('_', ' ')}
                      </Pill>
                    </div>
                    <div className="font-editorial mt-1 text-[23px] font-medium text-[#f5f3ee]">
                      {j.design_name}
                    </div>
                    <div className="text-[12px] text-[#98938a]">
                      Artisan: {j.karigar_name} · {j.purity_karat} · Labour {formatINR(Number(j.labour_rate_inr))}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="outline" size="sm" asChild>
                      <Link href={`/digital-twin?jobId=${j.id}`}>
                        <Box size={13} /> 3D Twin
                      </Link>
                    </Button>
                    {canConfirm && j.status === 'AWAITING_CONFIRMATION' && (
                      <Button size="sm" onClick={() => setPinJobId(pinJobId === j.id ? null : j.id)}>
                        <Fingerprint size={13} /> Confirm Handover (PIN)
                      </Button>
                    )}
                    {canConfirm && j.status === 'ISSUED' && (
                      <Button size="sm" variant="secondary" onClick={() => progressMutation.mutate(j.id)}>
                        Start Crafting
                      </Button>
                    )}
                    {canConfirm && (j.status === 'ISSUED' || j.status === 'IN_PROGRESS') && (
                      <Button size="sm" onClick={() => setReturnJobId(returnJobId === j.id ? null : j.id)}>
                        Record Return
                      </Button>
                    )}
                    {canConfirm && j.status === 'RETURNED' && (
                      <Button size="sm" onClick={() => reconcileMutation.mutate(j.id)}>
                        <Scale size={13} /> Run Reconciliation
                      </Button>
                    )}
                  </div>
                </div>

                {/* Mass & Confirmation Summary */}
                <div className="grid gap-3 border-y border-white/[0.08] py-3 text-[12px] sm:grid-cols-5">
                  <div>
                    <div className="eyebrow">ISSUED</div>
                    <div className="tabular-nums mt-1 font-medium text-[#f5f3ee]">
                      {formatGrams(Number(j.issued_gold_g))}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">WASTAGE ALLOW.</div>
                    <div className="tabular-nums mt-1 text-[#c7c2b9]">
                      {formatGrams(Number(j.wastage_allowance_g))}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">RETURNED PIECE</div>
                    <div className="tabular-nums mt-1 text-[#e7cc78]">
                      {j.returned_piece_g != null ? formatGrams(Number(j.returned_piece_g)) : 'Pending'}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">VARIANCE</div>
                    <div className="tabular-nums mt-1 text-[#f4a5b4]">
                      {j.signed_variance_g != null ? `${Number(j.signed_variance_g).toFixed(4)} g` : '—'}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">DUAL-PARTY PIN</div>
                    <div className="mono mt-1 text-[11px] text-[#98938a]">
                      Jeweller: {jewellerConfirmed ? '✓' : 'Pending'} · Karigar: {karigarConfirmed ? '✓' : 'Pending'}
                    </div>
                  </div>
                </div>

                {/* Inline PIN Confirmation Form */}
                {pinJobId === j.id && (
                  <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#d4af37]/30 bg-[#d4af37]/5 p-4">
                    <input
                      type="password"
                      inputMode="numeric"
                      placeholder="Enter your 4–8 digit PIN (set via sidebar 'Set PIN')"
                      className="atelier-input max-w-xs py-1.5 text-[12px]"
                      value={pinValue}
                      onChange={(e) => setPinValue(e.target.value)}
                    />
                    <Button
                      size="sm"
                      disabled={confirmMutation.isPending || !pinValue.trim()}
                      onClick={() => confirmMutation.mutate({ jobId: j.id, pin: pinValue.trim() })}
                    >
                      Submit {role.toUpperCase()} PIN
                    </Button>
                  </div>
                )}

                {/* Inline Return Form */}
                {returnJobId === j.id && (
                  <div className="grid gap-3 rounded-xl border border-white/[0.1] bg-white/[0.02] p-4 sm:grid-cols-4">
                    <div>
                      <label className="eyebrow mb-1 block">RETURNED PIECE (G)</label>
                      <input type="number" step="0.001" className="atelier-input py-1.5 text-[12px]" value={retPiece} onChange={(e) => setRetPiece(e.target.value)} />
                    </div>
                    <div>
                      <label className="eyebrow mb-1 block">RECOVERED SCRAP (G)</label>
                      <input type="number" step="0.001" className="atelier-input py-1.5 text-[12px]" value={retScrap} onChange={(e) => setRetScrap(e.target.value)} />
                    </div>
                    <div>
                      <label className="eyebrow mb-1 block">PROCESS LOSS (G)</label>
                      <input type="number" step="0.001" className="atelier-input py-1.5 text-[12px]" value={retLoss} onChange={(e) => setRetLoss(e.target.value)} />
                    </div>
                    <div className="flex items-end">
                      <Button size="sm" onClick={() => returnMutation.mutate(j.id)} disabled={returnMutation.isPending}>
                        Save Return
                      </Button>
                    </div>
                  </div>
                )}

                {/* Settlement / Dispute Controls */}
                {canSettle && j.status === 'RECONCILIATION' && (
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <input
                      className="atelier-input max-w-sm py-1.5 text-[12px]"
                      placeholder="Settlement or investigation note..."
                      value={settleNote[j.id] || ''}
                      onChange={(e) => setSettleNote((prev) => ({ ...prev, [j.id]: e.target.value }))}
                    />
                    <Button
                      size="sm"
                      onClick={() =>
                        settleMutation.mutate({
                          jobId: j.id,
                          resolution: 'SETTLED',
                          note: settleNote[j.id] || 'Settled after reconciliation',
                        })
                      }
                    >
                      <CheckCircle2 size={13} /> Settle Job
                    </Button>
                    <Button
                      size="sm"
                      variant="oxblood"
                      onClick={() =>
                        settleMutation.mutate({
                          jobId: j.id,
                          resolution: 'DISPUTED',
                          note: settleNote[j.id] || 'Flagged for variance review',
                        })
                      }
                    >
                      <AlertTriangle size={13} /> Flag Investigation
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
