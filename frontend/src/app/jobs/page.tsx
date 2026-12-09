'use client';

import { useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, Box, CheckCircle2, Fingerprint, Hammer, Plus, Scale } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { useDemoStore } from '@/lib/demo-store';
import { JobStatus } from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

const LIFECYCLE_STEPS: JobStatus[] = [
  'DRAFT',
  'AWAITING_CONFIRMATION',
  'ISSUED',
  'IN_PROGRESS',
  'RETURNED',
  'RECONCILIATION',
  'SETTLED',
];

export default function KarigarWorksPage() {
  const { jobs, role, createJob, confirmJobHandover, recordJobReturn, settleJob } = useDemoStore();
  const [activeTab, setActiveTab] = useState<'custody' | 'reconciliation'>('custody');
  const [showCreate, setShowCreate] = useState(false);

  const [karigarName, setKarigarName] = useState('');
  const [designName, setDesignName] = useState('');
  const [purityKarat, setPurityKarat] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [issuedGold, setIssuedGold] = useState('20.000');
  const [expectedMin, setExpectedMin] = useState('18.200');
  const [expectedMax, setExpectedMax] = useState('18.800');
  const [allowance, setAllowance] = useState('0.500');
  const [labourRate, setLabourRate] = useState('1500');
  const [dueDate, setDueDate] = useState('2026-12-12');

  const [returnJobId, setReturnJobId] = useState<string | null>(null);
  const [retPiece, setRetPiece] = useState('17.100');
  const [retScrap, setRetScrap] = useState('1.300');
  const [retLoss, setRetLoss] = useState('0.200');
  const [settleNote, setSettleNote] = useState<Record<string, string>>({});

  const reconciliationJobs = jobs.filter(
    (j) => j.returned_piece_g !== null || j.status === 'RECONCILIATION' || j.status === 'DISPUTED' || j.status === 'SETTLED'
  );

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const issued = Number(issuedGold);
    if (!karigarName.trim() || !designName.trim() || issued <= 0) return;

    await createJob({
      karigar_name: karigarName.trim(),
      design_name: designName.trim(),
      purity_karat: purityKarat,
      quantity: 1,
      issued_gold_g: issued,
      expected_min_g: Number(expectedMin) || issued * 0.9,
      expected_max_g: Number(expectedMax) || issued * 0.94,
      wastage_allowance_g: Number(allowance) || 0,
      labour_rate_inr: Number(labourRate) || 0,
      due_date: dueDate,
    });
    setKarigarName('');
    setDesignName('');
    setShowCreate(false);
  };

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#9a7b3e]">KARIGAR WORKS · MODULE B · CHAIN OF CUSTODY &amp; RECONCILIATION</div>
          <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
            A Record of Shared Responsibility.
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
            Track every gram issued, returned piece, recovered scrap, and documented process loss without presumption.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="flex border border-[#d5cbb8] bg-[#fbf9f4]">
            <button
              onClick={() => setActiveTab('custody')}
              className={`px-3.5 py-2 text-[12px] font-medium ${
                activeTab === 'custody' ? 'bg-[#1c1a17] text-[#fbf9f4]' : 'text-[#554e44]'
              }`}
            >
              Chain of Custody ({jobs.length})
            </button>
            <button
              onClick={() => setActiveTab('reconciliation')}
              className={`px-3.5 py-2 text-[12px] font-medium ${
                activeTab === 'reconciliation' ? 'bg-[#6b2737] text-[#fbf9f4]' : 'text-[#554e44]'
              }`}
            >
              Reconciliation Room ({reconciliationJobs.length})
            </button>
          </div>
          <Button onClick={() => setShowCreate(!showCreate)}>
            <Plus size={14} /> {showCreate ? 'Close Form' : 'Issue Job Card'}
          </Button>
        </div>
      </section>

      {showCreate && (
        <form onSubmit={handleCreate} className="atelier-frame space-y-4 p-6">
          <div className="font-editorial text-[21px] font-semibold">New Karigar Issuance</div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-[11px] font-medium text-[#554e44]">
              Karigar name
              <input className="atelier-input mt-1" required value={karigarName} onChange={(e) => setKarigarName(e.target.value)} placeholder="e.g. Murugan S." />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Design specification
              <input className="atelier-input mt-1" required value={designName} onChange={(e) => setDesignName(e.target.value)} placeholder="e.g. Antique Jhumka" />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Purity
              <select className="atelier-input mt-1" value={purityKarat} onChange={(e) => setPurityKarat(e.target.value as '24K' | '22K' | '18K' | '14K' | '9K')}>
                <option value="22K">22K</option>
                <option value="24K">24K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
              </select>
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Issued gold (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" min="0.1" required value={issuedGold} onChange={(e) => setIssuedGold(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Expected min (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={expectedMin} onChange={(e) => setExpectedMin(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Expected max (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={expectedMax} onChange={(e) => setExpectedMax(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Wastage allowance (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={allowance} onChange={(e) => setAllowance(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Labour rate (₹) &amp; Due date
              <div className="mt-1 grid grid-cols-2 gap-1.5">
                <input className="atelier-input tabular-nums" type="number" value={labourRate} onChange={(e) => setLabourRate(e.target.value)} />
                <input className="atelier-input" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
              </div>
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create &amp; Request Confirmation</Button>
          </div>
        </form>
      )}

      {activeTab === 'custody' ? (
        <div className="space-y-5">
          {jobs.map((j) => {
            const currentIdx = LIFECYCLE_STEPS.indexOf(j.status === 'DISPUTED' ? 'RECONCILIATION' : j.status);
            return (
              <div key={j.id} className="atelier-surface p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[11px] font-semibold text-[#9a7b3e]">{j.job_code}</span>
                      <Pill tone={j.status === 'RECONCILIATION' || j.status === 'DISPUTED' ? 'oxblood' : j.status === 'SETTLED' ? 'forest' : 'taupe'}>
                        {j.status.replace('_', ' ')}
                      </Pill>
                      <span className="mono text-[10px] text-[#6e685f]">VIEWING AS: {role.toUpperCase()}</span>
                    </div>
                    <h2 className="font-editorial mt-2 text-[24px] font-semibold">{j.design_name}</h2>
                    <div className="mt-1 text-[12px] text-[#6e685f]">
                      Artisan: <b className="text-[#1c1a17]">{j.karigar_name}</b> · Due {j.due_date} · Agreed Labour{' '}
                      {formatINR(j.labour_rate_inr)}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="secondary" size="sm" asChild>
                      <Link href={`/digital-twin?jobId=${j.id}`}>
                        <Box size={13} /> 3D Digital Twin
                        {j.digital_twin_inspection ? ` (${j.digital_twin_inspection.overall_status})` : ''}
                      </Link>
                    </Button>
                    {(j.status === 'DRAFT' || j.status === 'AWAITING_CONFIRMATION') && (
                      <Button variant="secondary" size="sm" onClick={() => void confirmJobHandover(j.id)}>
                        <Fingerprint size={13} /> Confirm Handover
                      </Button>
                    )}
                    {(j.status === 'ISSUED' || j.status === 'IN_PROGRESS') && (
                      <Button variant="secondary" size="sm" onClick={() => setReturnJobId(returnJobId === j.id ? null : j.id)}>
                        <Scale size={13} /> Record Return &amp; Scrap
                      </Button>
                    )}
                    {(j.status === 'RECONCILIATION' || j.status === 'DISPUTED') && (
                      <Button variant="oxblood" size="sm" onClick={() => setActiveTab('reconciliation')}>
                        Inspect in Reconciliation Room
                      </Button>
                    )}
                  </div>
                </div>

                {/* Lifecycle Stepper */}
                <div className="mt-5 grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-7">
                  {LIFECYCLE_STEPS.map((step, idx) => {
                    const done = idx <= currentIdx;
                    return (
                      <div
                        key={step}
                        className={`border px-2.5 py-1.5 text-center font-mono text-[9px] uppercase tracking-wider ${
                          done
                            ? 'border-[#9a7b3e] bg-[#f8f3e8] font-semibold text-[#1c1a17]'
                            : 'border-[#e6decb] bg-[#f6f2e9] text-[#8c8375]'
                        }`}
                      >
                        {step.replace('_', ' ')}
                      </div>
                    );
                  })}
                </div>

                {/* Weights Strip */}
                <div className="mt-5 grid grid-cols-2 gap-4 border-y border-[#e6decb] py-4 md:grid-cols-4">
                  <div>
                    <div className="eyebrow">ISSUED GOLD</div>
                    <div className="tabular-nums mt-1 text-[17px] font-semibold">{formatGrams(j.issued_gold_g)}</div>
                  </div>
                  <div>
                    <div className="eyebrow">EXPECTED BAND</div>
                    <div className="tabular-nums mt-1 text-[17px] font-semibold">
                      {j.expected_min_g.toFixed(1)}–{j.expected_max_g.toFixed(1)} g
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">RETURNED + SCRAP + LOSS</div>
                    <div className="tabular-nums mt-1 text-[17px] font-semibold">
                      {j.returned_piece_g !== null
                        ? formatGrams(j.returned_piece_g + (j.recovered_scrap_g || 0) + (j.documented_process_loss_g || 0))
                        : 'Awaiting Return'}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">SIGNED VARIANCE</div>
                    <div className={`tabular-nums mt-1 text-[17px] font-semibold ${j.signed_variance_g !== null && Math.abs(j.signed_variance_g) > j.wastage_allowance_g ? 'text-[#6b2737]' : 'text-[#2e5a44]'}`}>
                      {j.signed_variance_g !== null ? `${j.signed_variance_g >= 0 ? '+' : ''}${j.signed_variance_g.toFixed(3)} g` : '—'}
                    </div>
                  </div>
                </div>

                {returnJobId === j.id && (
                  <div className="mt-4 border border-[#d5cbb8] bg-[#f6f2e9] p-4">
                    <div className="mb-3 text-[12px] font-semibold">Record Returned Jewellery, Scrap &amp; Process Loss</div>
                    <div className="grid gap-3 sm:grid-cols-4">
                      <label className="text-[11px] text-[#554e44]">
                        Returned piece (g)
                        <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={retPiece} onChange={(e) => setRetPiece(e.target.value)} />
                      </label>
                      <label className="text-[11px] text-[#554e44]">
                        Recovered scrap (g)
                        <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={retScrap} onChange={(e) => setRetScrap(e.target.value)} />
                      </label>
                      <label className="text-[11px] text-[#554e44]">
                        Process loss (g)
                        <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={retLoss} onChange={(e) => setRetLoss(e.target.value)} />
                      </label>
                      <div className="flex items-end">
                        <Button
                          className="w-full"
                          onClick={async () => {
                            await recordJobReturn(j.id, Number(retPiece) || 0, Number(retScrap) || 0, Number(retLoss) || 0);
                            setReturnJobId(null);
                            setActiveTab('reconciliation');
                          }}
                        >
                          Submit &amp; Reconcile
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {j.events.length > 0 && (
                  <div className="mt-4 space-y-1.5">
                    <div className="eyebrow">CHRONOLOGICAL EVENT LOG</div>
                    {j.events.map((ev) => (
                      <div key={ev.id} className="flex flex-wrap justify-between gap-2 text-[11px] text-[#554e44]">
                        <span>
                          <Hammer size={10} className="mr-1.5 inline text-[#9a7b3e]" />
                          <b>{ev.event_type}</b> ({ev.actor_name}): {ev.note}
                        </span>
                        <span className="mono text-[10px] text-[#7c7468]">{new Date(ev.created_at).toLocaleString()}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        /* STANDOUT FEATURE: THE RECONCILIATION ROOM */
        <div className="space-y-6">
          {reconciliationJobs.map((j) => {
            const ret = j.returned_piece_g ?? 0;
            const scrap = j.recovered_scrap_g ?? 0;
            const loss = j.documented_process_loss_g ?? 0;
            const accounted = ret + scrap + loss;
            const variance = j.signed_variance_g ?? (j.issued_gold_g - accounted);
            const exceedsTolerance = Math.abs(variance) > j.wastage_allowance_g;

            return (
              <div key={j.id} className="atelier-frame p-6 md:p-8">
                <div className="hairline-b flex flex-wrap items-start justify-between gap-4 pb-4">
                  <div>
                    <div className="eyebrow text-[#6b2737]">RECONCILIATION ROOM · {j.job_code}</div>
                    <h2 className="font-editorial mt-1 text-[26px] font-semibold">
                      {j.design_name} — {j.karigar_name}
                    </h2>
                  </div>
                  <Pill tone={exceedsTolerance ? 'oxblood' : 'forest'}>
                    {exceedsTolerance ? 'JOINT REVIEW REQUIRED' : 'WITHIN TOLERANCE'}
                  </Pill>
                </div>

                {/* Conservation-of-Mass Visual Comparison */}
                <div className="mt-6 grid gap-6 lg:grid-cols-[1.2fr_.8fr]">
                  <div className="space-y-4">
                    <div className="eyebrow">MASS CONSERVATION COMPARISON</div>
                    {[
                      { label: 'Original Issued Gold', val: j.issued_gold_g, color: 'bg-[#1c1a17]' },
                      { label: 'Returned Finished Jewellery', val: ret, color: 'bg-[#9a7b3e]' },
                      { label: 'Recovered Scrap', val: scrap, color: 'bg-[#c4a86e]' },
                      { label: 'Documented Process Loss', val: loss, color: 'bg-[#8c8375]' },
                      { label: 'Remaining Signed Variance', val: Math.abs(variance), color: exceedsTolerance ? 'bg-[#6b2737]' : 'bg-[#2e5a44]' },
                    ].map((row) => (
                      <div key={row.label}>
                        <div className="mb-1 flex justify-between text-[12px]">
                          <span className="text-[#554e44]">{row.label}</span>
                          <b className="tabular-nums">{formatGrams(row.val)}</b>
                        </div>
                        <div className="h-2 w-full bg-[#ede7da]">
                          <div
                            className={`h-full ${row.color}`}
                            style={{ width: `${Math.min(100, (row.val / j.issued_gold_g) * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="border border-[#d8cfc0] bg-[#f6f2e9] p-5 space-y-4">
                    <div className="eyebrow">TOLERANCE &amp; INVESTIGATION STATUS</div>
                    <div className="grid grid-cols-2 gap-3 text-[12px]">
                      <div>
                        <span className="text-[#6e685f]">Agreed Allowance</span>
                        <div className="tabular-nums font-semibold">{formatGrams(j.wastage_allowance_g)}</div>
                      </div>
                      <div>
                        <span className="text-[#6e685f]">Remaining Variance</span>
                        <div className={`tabular-nums font-semibold ${exceedsTolerance ? 'text-[#6b2737]' : 'text-[#2e5a44]'}`}>
                          {variance >= 0 ? '+' : ''}{variance.toFixed(3)} g
                        </div>
                      </div>
                    </div>

                    <div className="border-t border-[#ddd4c2] pt-3 text-[11px] leading-relaxed text-[#554e44]">
                      <AlertTriangle size={13} className="mr-1.5 inline text-[#6b2737]" />
                      <b>Neutral Audit Note:</b> {j.settlement_note || 'Compare scale calibration, dust/slag recovery, and wastage terms together. A variance never implies wrongdoing automatically.'}
                    </div>

                    {j.status !== 'SETTLED' && (
                      <div className="space-y-2 pt-2">
                        <input
                          className="atelier-input text-[11px]"
                          placeholder="Joint resolution note..."
                          value={settleNote[j.id] || ''}
                          onChange={(e) => setSettleNote((p) => ({ ...p, [j.id]: e.target.value }))}
                        />
                        <div className="flex gap-2">
                          <Button size="sm" className="flex-1" onClick={() => void settleJob(j.id, 'SETTLED', settleNote[j.id] || '')}>
                            <CheckCircle2 size={13} /> Settle Jointly
                          </Button>
                          <Button variant="oxblood" size="sm" className="flex-1" onClick={() => void settleJob(j.id, 'DISPUTED', settleNote[j.id] || '')}>
                            Mark Disputed
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
