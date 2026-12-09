'use client';

import Link from 'next/link';
import { ArrowRight, AlertTriangle, Box, CheckCircle2, Clock, Hammer, QrCode, Repeat2, ShieldCheck } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { useDemoStore } from '@/lib/demo-store';
import { formatGrams, formatINR } from '@/lib/utils';

const DEMO_SERIES = [
  { month: 'Jul', exchange: 34, jobs: 22 },
  { month: 'Aug', exchange: 31, jobs: 20 },
  { month: 'Sep', exchange: 45, jobs: 28 },
  { month: 'Oct', exchange: 39, jobs: 32 },
  { month: 'Nov', exchange: 54, jobs: 37 },
  { month: 'Dec', exchange: 61, jobs: 41 },
];

export default function RoyalCommandCentrePage() {
  const { inventory, jobs, receipts, ledger } = useDemoStore();

  const totalInventoryG = inventory.reduce((s, i) => s + i.net_weight_g, 0);
  const inStockG = inventory
    .filter((i) => i.lifecycle_status === 'IN_STOCK')
    .reduce((s, i) => s + i.net_weight_g, 0);
  const withKarigarG = inventory
    .filter((i) => i.lifecycle_status === 'AT_KARIGAR')
    .reduce((s, i) => s + i.net_weight_g, 0);

  const totalExchangeINR = receipts.reduce((s, r) => s + r.net_settlement_inr, 0);
  const outstandingJobs = jobs.filter((j) => j.status !== 'SETTLED');
  const reconciliationAlerts = jobs.filter((j) => j.status === 'RECONCILIATION' || j.status === 'DISPUTED');

  return (
    <div className="space-y-8">
      {/* Flagship 3D Digital Twin Hero Card */}
      <section className="rounded-xl border border-[#243454] bg-gradient-to-br from-[#080f1e] via-[#0c162b] to-[#13213e] p-6 text-white shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-6">
          <div className="max-w-2xl">
            <div className="mono text-[10px] uppercase tracking-[0.22em] text-[#d4af37]">
              TOLATWIN FLAGSHIP · 3D CAD-TO-AS-MADE VERIFICATION
            </div>
            <h2 className="mt-1.5 font-editorial text-2xl font-semibold tracking-tight text-white md:text-3xl">
              TOLATWIN — <span className="text-[#d4af37]">3D Jewellery Digital Twin</span>
            </h2>
            <p className="mt-1.5 text-[13px] leading-relaxed text-slate-300">
              Compare Original CAD Designs against As-Made ornaments in interactive 3D, inspect signed deviation heatmaps, and run Three-Lock (Shape, Volume, Metal) verification linked directly to karigar job cards.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Link
              href="/digital-twin"
              className="inline-flex items-center gap-2 rounded-lg bg-[#d4af37] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#080e1c] shadow-lg transition hover:bg-[#e5c453]"
            >
              <Box size={15} /> Launch 3D Digital Twin <ArrowRight size={14} />
            </Link>
          </div>
        </div>
      </section>

      {/* Editorial Masthead */}
      <section className="hairline-b pb-6">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-2xl">
            <div className="eyebrow mb-2 text-[#9a7b3e]">
              THE ROYAL COMMAND CENTRE · MODULE G · DASHBOARD &amp; ANALYTICS
            </div>
            <h1 className="font-editorial text-[36px] font-semibold leading-[1.08] tracking-[-0.02em] md:text-[46px]">
              Heritage Preserved. <span className="italic text-[#6b2737]">Trust Perfected.</span>
            </h1>
            <p className="mt-2.5 text-[13px] leading-relaxed text-[#6e685f]">
              Every gram of gold across customer exchanges, karigar custody, and showroom inventory—recorded with
              mathematical transparency.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Button variant="secondary" asChild>
              <Link href="/jobs">
                <Hammer size={14} /> Karigar Works
              </Link>
            </Button>
            <Button asChild>
              <Link href="/exchange">
                <Repeat2 size={14} /> Open Exchange Studio
              </Link>
            </Button>
          </div>
        </div>

        {/* Gold Rate Benchmark Strip */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border border-[#d8cfc0] bg-[#fbf9f4] px-4 py-3">
          <div className="flex flex-wrap items-center gap-6 text-[12px]">
            <div>
              <span className="eyebrow mr-2">24K FINE (999)</span>
              <b className="tabular-nums">₹7,850 / g</b>
            </div>
            <div className="h-4 w-px bg-[#ddd4c2]" />
            <div>
              <span className="eyebrow mr-2">22K STANDARD (916)</span>
              <b className="tabular-nums">₹7,191 / g</b>
            </div>
            <div className="h-4 w-px bg-[#ddd4c2]" />
            <div>
              <span className="eyebrow mr-2">18K (750)</span>
              <b className="tabular-nums">₹5,888 / g</b>
            </div>
          </div>
          <div className="flex items-center gap-2 text-[10px] text-[#6e685f]">
            <Clock size={12} className="text-[#9a7b3e]" />
            <span className="mono">RATE SOURCE: DEMO BENCHMARK · 06 DEC 2026</span>
          </div>
        </div>
      </section>

      {/* Asymmetrical Editorial Layout */}
      <div className="grid gap-8 xl:grid-cols-[1.55fr_1fr]">
        {/* Left Column: Summaries, Trends & Outstanding Karigar Works */}
        <div className="space-y-8">
          {/* Archival Summary Strip (Not a generic SaaS card grid) */}
          <div className="atelier-frame p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-4 hairline-b">
              <div className="font-editorial text-[21px] font-semibold">Gold &amp; Transaction Summary</div>
              <Pill tone="gold">SESSION + DEMO RECORDS</Pill>
            </div>
            <div className="mt-5 grid gap-6 sm:grid-cols-3">
              <div>
                <div className="eyebrow">EXCHANGE SETTLED</div>
                <div className="font-editorial tabular-nums mt-1.5 text-[30px] font-semibold">
                  {formatINR(totalExchangeINR)}
                </div>
                <div className="mt-1 text-[11px] text-[#6e685f]">
                  {receipts.length} itemized receipt(s)
                </div>
              </div>
              <div className="sm:border-l sm:border-[#ddd4c2] sm:pl-6">
                <div className="eyebrow">INVENTORY UNDER CUSTODY</div>
                <div className="font-editorial tabular-nums mt-1.5 text-[30px] font-semibold">
                  {formatGrams(totalInventoryG, 2)}
                </div>
                <div className="mt-1 text-[11px] text-[#6e685f]">
                  {formatGrams(inStockG, 1)} in vault · {formatGrams(withKarigarG, 1)} with karigar
                </div>
              </div>
              <div className="sm:border-l sm:border-[#ddd4c2] sm:pl-6">
                <div className="eyebrow">OUTSTANDING KARIGAR WORKS</div>
                <div className="font-editorial tabular-nums mt-1.5 text-[30px] font-semibold">
                  {outstandingJobs.length} <span className="text-[16px] font-normal text-[#6e685f]">active</span>
                </div>
                <div className="mt-1 text-[11px] text-[#6b2737]">
                  {reconciliationAlerts.length} awaiting reconciliation
                </div>
              </div>
            </div>

            {/* Inventory Distribution Bar */}
            <div className="mt-6 border-t border-[#e6decb] pt-4">
              <div className="mb-2 flex justify-between text-[11px]">
                <span className="eyebrow">INVENTORY CUSTODY DISTRIBUTION</span>
                <span className="mono text-[10px] text-[#6e685f]">
                  {inventory.length} tracked items
                </span>
              </div>
              <div className="flex h-2 w-full overflow-hidden bg-[#ede7da]">
                <div
                  className="bg-[#9a7b3e]"
                  style={{ width: `${totalInventoryG ? (inStockG / totalInventoryG) * 100 : 0}%` }}
                  title="In Stock"
                />
                <div
                  className="bg-[#6b2737]"
                  style={{ width: `${totalInventoryG ? (withKarigarG / totalInventoryG) * 100 : 0}%` }}
                  title="At Karigar"
                />
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-[10px] text-[#6e685f]">
                <span className="flex items-center gap-1.5">
                  <i className="inline-block h-2 w-2 bg-[#9a7b3e]" /> Vault / Showroom ({formatGrams(inStockG, 1)})
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="inline-block h-2 w-2 bg-[#6b2737]" /> At Karigar ({formatGrams(withKarigarG, 1)})
                </span>
              </div>
            </div>
          </div>

          {/* Outstanding Karigar Jobs Table */}
          <div className="atelier-surface">
            <div className="hairline-b flex items-center justify-between px-6 py-4">
              <div>
                <div className="font-editorial text-[20px] font-semibold">Outstanding Karigar Works</div>
                <div className="text-[11px] text-[#6e685f]">Active gold issuances and reconciliation status</div>
              </div>
              <Link href="/jobs" className="text-[11px] font-medium text-[#6b2737] hover:underline">
                Open Custody Register →
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[540px] text-left">
                <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
                  <tr>
                    <th className="px-6 py-3 font-medium">Job Ref</th>
                    <th className="px-4 py-3 font-medium">Artisan &amp; Design</th>
                    <th className="px-4 py-3 font-medium">Issued</th>
                    <th className="px-6 py-3 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {outstandingJobs.map((j) => (
                    <tr key={j.id} className="border-t border-[#e8e0cf] text-[12px]">
                      <td className="mono px-6 py-3.5 font-medium text-[#9a7b3e]">{j.job_code}</td>
                      <td className="px-4 py-3.5">
                        <div className="font-medium">{j.design_name}</div>
                        <div className="text-[11px] text-[#6e685f]">{j.karigar_name} · Due {j.due_date}</div>
                      </td>
                      <td className="tabular-nums px-4 py-3.5 font-medium">{formatGrams(j.issued_gold_g)}</td>
                      <td className="px-6 py-3.5">
                        <Pill tone={j.status === 'RECONCILIATION' || j.status === 'DISPUTED' ? 'oxblood' : 'taupe'}>
                          {j.status.replace('_', ' ')}
                        </Pill>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Business Performance Trend */}
          <div className="atelier-surface p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-4 hairline-b">
              <div>
                <div className="font-editorial text-[20px] font-semibold">Atelier Activity Trend</div>
                <div className="text-[11px] text-[#6e685f]">
                  6-month exchange &amp; job-work index (illustrative demonstration series)
                </div>
              </div>
              <Pill tone="gold">DEMO SERIES</Pill>
            </div>
            <div className="mt-5 h-[220px]">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={DEMO_SERIES} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                  <defs>
                    <linearGradient id="atelierGold" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#9a7b3e" stopOpacity={0.22} />
                      <stop offset="100%" stopColor="#9a7b3e" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="atelierOxblood" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#6b2737" stopOpacity={0.16} />
                      <stop offset="100%" stopColor="#6b2737" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#e8e0cf" strokeDasharray="3 4" vertical={false} />
                  <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#6e685f' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 10, fill: '#6e685f' }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ border: '1px solid #d5cbb8', backgroundColor: '#fbf9f4', fontSize: 11 }} />
                  <Area type="monotone" dataKey="exchange" name="Exchange" stroke="#9a7b3e" strokeWidth={2} fill="url(#atelierGold)" />
                  <Area type="monotone" dataKey="jobs" name="Karigar Works" stroke="#6b2737" strokeWidth={2} fill="url(#atelierOxblood)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Right Column: Reconciliation Alerts, Pending Verifications & Recent Ledger */}
        <div className="space-y-6">
          {/* Reconciliation Alerts */}
          <div className="border border-[#c9a3ad] bg-[#fbf6f7] p-5">
            <div className="flex items-center justify-between pb-3 border-b border-[#e8d5da]">
              <div className="flex items-center gap-2 text-[#6b2737]">
                <AlertTriangle size={15} />
                <span className="font-editorial text-[19px] font-semibold">Reconciliation Alerts</span>
              </div>
              <Pill tone="oxblood">{reconciliationAlerts.length} ACTIVE</Pill>
            </div>
            <div className="mt-4 space-y-3">
              {reconciliationAlerts.map((j) => (
                <div key={j.id} className="border border-[#e8d5da] bg-[#fdfbfc] p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="mono text-[11px] font-semibold text-[#6b2737]">{j.job_code}</span>
                    <span className="tabular-nums text-[11px] font-semibold text-[#6b2737]">
                      Variance: {(j.signed_variance_g ?? 0).toFixed(3)} g
                    </span>
                  </div>
                  <div className="mt-1 text-[12px] font-medium">
                    {j.design_name} — {j.karigar_name}
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[#6e685f]">
                    Flagged neutrally for joint measurement review against {j.wastage_allowance_g.toFixed(3)} g allowance.
                  </p>
                  <Link href="/jobs" className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-[#6b2737] hover:underline">
                    Open Reconciliation Room <ArrowRight size={11} />
                  </Link>
                </div>
              ))}
              {reconciliationAlerts.length === 0 && (
                <div className="text-[12px] text-[#6e685f]">All returned karigar works are reconciled.</div>
              )}
            </div>
          </div>

          {/* Pending Verifications */}
          <div className="atelier-surface p-5">
            <div className="hairline-b flex items-center justify-between pb-3">
              <div className="flex items-center gap-2">
                <QrCode size={15} className="text-[#9a7b3e]" />
                <span className="font-editorial text-[19px] font-semibold">Pending Verifications</span>
              </div>
              <Link href="/inventory" className="text-[11px] text-[#9a7b3e] hover:underline">
                Inventory →
              </Link>
            </div>
            <div className="mt-4 space-y-3 text-[12px]">
              <div className="flex items-start justify-between gap-2 border-b border-[#efe9dc] pb-2.5">
                <div>
                  <div className="font-medium">HUID External BIS Check</div>
                  <div className="text-[11px] text-[#6e685f]">
                    {inventory.filter((i) => i.huid).length} item(s) format-validated; BIS CARE check pending
                  </div>
                </div>
                <Pill tone="gold">FORMAT ONLY</Pill>
              </div>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-medium">QR Customer Receipts</div>
                  <div className="text-[11px] text-[#6e685f]">{receipts.length} verifiable receipt token(s)</div>
                </div>
                <Link href={`/verify/${receipts[0]?.verification_token || 'demo-token-8841'}`} className="text-[11px] font-semibold text-[#9a7b3e] hover:underline">
                  Inspect →
                </Link>
              </div>
            </div>
          </div>

          {/* Recent Business Activity */}
          <div className="atelier-surface p-5">
            <div className="hairline-b flex items-center justify-between pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck size={15} className="text-[#2e5a44]" />
                <span className="font-editorial text-[19px] font-semibold">Recent Trust Ledger</span>
              </div>
              <Link href="/ledger" className="text-[11px] text-[#9a7b3e] hover:underline">
                Full Ledger →
              </Link>
            </div>
            <div className="mt-4 space-y-3">
              {ledger
                .slice(-4)
                .reverse()
                .map((entry) => (
                  <div key={entry.id} className="border-l-2 border-[#9a7b3e] pl-3">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="mono font-medium text-[#9a7b3e]">
                        #{String(entry.sequence_no).padStart(3, '0')} · {entry.event_type}
                      </span>
                      <span className="flex items-center gap-1 text-[#2e5a44]">
                        <CheckCircle2 size={10} /> Sealed
                      </span>
                    </div>
                    <div className="mt-1 text-[12px] text-[#1c1a17]">{entry.description}</div>
                  </div>
                ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
