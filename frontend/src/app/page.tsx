'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { AlertTriangle, ArrowRight, Box, CheckCircle2, Hammer, Repeat2, ShieldCheck } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { fetchDashboardSummary, fetchGoldRates, fetchInventory, fetchJobs, fetchLedgerRecords } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { formatGrams, formatINR } from '@/lib/utils';

const MysuruPalaceHero3D = dynamic(() => import('@/components/three/MysuruPalaceHero3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[410px] w-full items-center justify-center rounded-2xl border border-white/[0.08] bg-[#0b0b0e] md:h-[450px]">
      <span className="font-mono text-[11px] uppercase tracking-widest text-[#98938a]">Loading 3D Studio...</span>
    </div>
  ),
});

export default function RoyalCommandCentrePage() {
  const { token, role, apiOnline } = useAuth();
  const canReadStoreDashboard = ['owner', 'manager', 'staff', 'auditor'].includes(role);
  const canReadJobs = ['owner', 'manager', 'staff', 'karigar', 'auditor'].includes(role);

  const summaryQuery = useQuery({
    queryKey: ['dashboard-summary', token, role],
    queryFn: () => fetchDashboardSummary(token!),
    enabled: Boolean(token && canReadStoreDashboard),
    retry: 0,
  });

  const ratesQuery = useQuery({
    queryKey: ['gold-rates', token],
    queryFn: () => fetchGoldRates(token!),
    enabled: Boolean(token),
    retry: 0,
  });

  const jobsQuery = useQuery({
    queryKey: ['dashboard-jobs', token, role],
    queryFn: () => fetchJobs(token!, { limit: 20 }),
    enabled: Boolean(token && canReadJobs),
    retry: 0,
  });

  const invQuery = useQuery({
    queryKey: ['dashboard-inventory', token, role],
    queryFn: () => fetchInventory(token!),
    enabled: Boolean(token && canReadStoreDashboard),
    retry: 0,
  });

  const ledgerQuery = useQuery({
    queryKey: ['dashboard-ledger', token, role],
    queryFn: () => fetchLedgerRecords(token!, 5, 0),
    enabled: Boolean(token && canReadStoreDashboard),
    retry: 0,
  });

  const rates = ratesQuery.data?.items || [];
  const rate24 = rates.find((r) => r.purity_karat === '24K');
  const rate22 = rates.find((r) => r.purity_karat === '22K');
  const rate18 = rates.find((r) => r.purity_karat === '18K');

  const invItems = invQuery.data?.items || [];
  const totalInventoryG = invItems.reduce((s, i) => s + Number(i.net_weight_g || 0), 0);
  const inStockG = invItems
    .filter((i) => i.lifecycle_status === 'IN_STOCK')
    .reduce((s, i) => s + Number(i.net_weight_g || 0), 0);
  const withKarigarG = invItems
    .filter((i) => i.lifecycle_status === 'AT_KARIGAR')
    .reduce((s, i) => s + Number(i.net_weight_g || 0), 0);

  const jobs = jobsQuery.data?.items || [];
  const outstandingJobs = jobs.filter((j) => j.status !== 'SETTLED');
  const reconciliationAlerts = jobs.filter((j) => j.status === 'RECONCILIATION' || j.status === 'DISPUTED');

  const summary = summaryQuery.data;
  const totalExchangeINR = Number(summary?.total_exchange_value_inr || 0);
  const transactionCount = summary?.transaction_count ?? 0;
  const chartSeries = summary?.monthly_trend?.length ? summary.monthly_trend : [];
  const ledgerEntries = ledgerQuery.data?.items || [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: 'easeOut' }}
      className="space-y-9"
    >
      {/* Minimal 3D Hero Stage */}
      <section className="grid items-center gap-8 xl:grid-cols-[0.9fr_1.15fr]">
        <div className="space-y-6">
          <div className="eyebrow text-[#e7cc78]">TOLATWIN · 3D JEWELLERY ATELIER</div>

          <div>
            <h1 className="font-editorial text-[42px] font-medium leading-[1.06] tracking-[-0.02em] text-[#f5f3ee] md:text-[54px]">
              Craftsmanship Verified.{' '}
              <span className="italic text-[#e7cc78]">Trust Perfected.</span>
            </h1>
            <p className="mt-4 max-w-md text-[13px] leading-relaxed text-[#98938a]">
              Interactive 3D digital twins, transparent old-gold valuation, and karigar custody tracking—backed by a
              tamper-evident hash chain.
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <Button asChild>
              <Link href="/digital-twin">
                <Box size={14} /> 3D Digital Twin <ArrowRight size={13} />
              </Link>
            </Button>
            {['owner', 'manager', 'staff'].includes(role) && (
              <Button variant="secondary" asChild>
                <Link href="/exchange">
                  <Repeat2 size={14} /> Exchange Studio
                </Link>
              </Button>
            )}
            {canReadJobs && (
              <Button variant="outline" asChild>
                <Link href="/jobs">
                  <Hammer size={14} /> Karigar Works
                </Link>
              </Button>
            )}
          </div>

          {/* Live / Demo Rate Benchmark */}
          <div className="flex flex-wrap items-center gap-5 border-t border-white/[0.08] pt-5 text-[12px]">
            <div>
              <span className="eyebrow mr-2">24K</span>
              <span className="tabular-nums font-medium text-[#e7cc78]">
                {rate24 ? `${formatINR(Number(rate24.rate_per_gram), 0)}/g` : '—'}
              </span>
            </div>
            <div>
              <span className="eyebrow mr-2">22K</span>
              <span className="tabular-nums font-medium text-[#f5f3ee]">
                {rate22 ? `${formatINR(Number(rate22.rate_per_gram), 0)}/g` : '—'}
              </span>
            </div>
            <div>
              <span className="eyebrow mr-2">18K</span>
              <span className="tabular-nums font-medium text-[#c7c2b9]">
                {rate18 ? `${formatINR(Number(rate18.rate_per_gram), 0)}/g` : '—'}
              </span>
            </div>
            <span className="mono ml-auto text-[10px] text-[#7f7a72]">
              {ratesQuery.isLoading
                ? 'LOADING RATES...'
                : ratesQuery.data?.is_demo
                  ? 'DEMO RATE FEED'
                  : rate24?.status || (apiOnline ? 'LIVE RATES' : 'OFFLINE')}
            </span>
          </div>
        </div>

        <MysuruPalaceHero3D />
      </section>

      {/* Unified Minimal KPI Strip */}
      <section className="atelier-surface grid divide-y divide-white/[0.08] sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <div className="p-6">
          <div className="eyebrow">EXCHANGE SETTLED</div>
          <div className="font-editorial tabular-nums mt-2 text-[34px] font-medium text-[#e7cc78]">
            {canReadStoreDashboard ? formatINR(totalExchangeINR) : 'Restricted'}
          </div>
          <div className="mt-1 text-[11px] text-[#98938a]">
            {canReadStoreDashboard
              ? `${transactionCount} persisted receipt(s)`
              : 'Store financial totals require owner/manager/staff/auditor'}
          </div>
        </div>
        <div className="p-6">
          <div className="eyebrow">INVENTORY CUSTODY</div>
          <div className="font-editorial tabular-nums mt-2 text-[34px] font-medium text-[#f5f3ee]">
            {canReadStoreDashboard ? formatGrams(totalInventoryG, 2) : 'Restricted'}
          </div>
          <div className="mt-1 text-[11px] text-[#98938a]">
            {canReadStoreDashboard
              ? `${formatGrams(inStockG, 1)} vault · ${formatGrams(withKarigarG, 1)} karigar`
              : `${invItems.length} items`}
          </div>
        </div>
        <div className="p-6">
          <div className="eyebrow">ACTIVE KARIGAR WORKS</div>
          <div className="font-editorial tabular-nums mt-2 text-[34px] font-medium text-[#f5f3ee]">
            {summary?.active_job_cards ?? outstandingJobs.length}
          </div>
          <div className="mt-1 text-[11px] text-[#f4a5b4]">
            {summary?.pending_reconciliations ?? reconciliationAlerts.length} pending reconciliation
          </div>
        </div>
      </section>

      {/* Two-Column Operational Overview */}
      <div className="grid gap-8 xl:grid-cols-[1.5fr_1fr]">
        <div className="space-y-8">
          {/* Active Karigar Works */}
          <div className="atelier-surface overflow-hidden">
            <div className="hairline-b flex items-center justify-between px-6 py-4">
              <div className="font-editorial text-[21px] font-medium text-[#f5f3ee]">Outstanding Karigar Works</div>
              <Link href="/jobs" className="text-[11px] text-[#e7cc78] hover:underline">
                View All →
              </Link>
            </div>
            <div className="overflow-x-auto">
              {jobsQuery.isLoading ? (
                <div className="p-6 text-[12px] text-[#98938a]">Loading persisted job cards...</div>
              ) : outstandingJobs.length === 0 ? (
                <div className="p-6 text-[12px] text-[#98938a]">No outstanding karigar job cards found.</div>
              ) : (
                <table className="w-full min-w-[520px] text-left">
                  <thead className="bg-white/[0.02] text-[10px] uppercase tracking-wider text-[#8f8a81]">
                    <tr>
                      <th className="px-6 py-3 font-medium">Job Ref</th>
                      <th className="px-4 py-3 font-medium">Artisan &amp; Design</th>
                      <th className="px-4 py-3 font-medium">Issued</th>
                      <th className="px-6 py-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {outstandingJobs.slice(0, 6).map((j) => (
                      <tr key={j.id} className="border-t border-white/[0.06] text-[12px] transition hover:bg-white/[0.02]">
                        <td className="mono px-6 py-4 font-medium text-[#e7cc78]">
                          <Link href={`/digital-twin?jobId=${j.id}`} className="hover:underline">
                            {j.job_code}
                          </Link>
                        </td>
                        <td className="px-4 py-4">
                          <div className="font-medium text-[#f5f3ee]">{j.design_name}</div>
                          <div className="text-[11px] text-[#8f8a81]">
                            {j.karigar_name} · Due {j.due_date || 'N/A'}
                          </div>
                        </td>
                        <td className="tabular-nums px-4 py-4 text-[#f5f3ee]">
                          {formatGrams(Number(j.issued_gold_g))}
                        </td>
                        <td className="px-6 py-4">
                          <Pill tone={j.status === 'RECONCILIATION' || j.status === 'DISPUTED' ? 'oxblood' : 'gold'}>
                            {j.status.replace('_', ' ')}
                          </Pill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          {/* Activity Trend */}
          <div className="atelier-surface p-6">
            <div className="hairline-b flex items-center justify-between pb-4">
              <div className="font-editorial text-[21px] font-medium text-[#f5f3ee]">Atelier Activity</div>
              <Pill tone="neutral">{summary?.demo_data_present ? 'DEMO + LIVE' : 'LIVE DB'}</Pill>
            </div>
            <div className="mt-5 h-[210px]">
              {chartSeries.length === 0 ? (
                <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                  {canReadStoreDashboard
                    ? 'No monthly trend activity recorded yet.'
                    : 'Trend metrics restricted for current role.'}
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartSeries} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                    <defs>
                      <linearGradient id="atelierGold" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#d4af37" stopOpacity={0.28} />
                        <stop offset="100%" stopColor="#d4af37" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="atelierCrimson" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#94a3b8" stopOpacity={0.2} />
                        <stop offset="100%" stopColor="#94a3b8" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="rgba(255,255,255,0.06)" strokeDasharray="3 4" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        border: '1px solid rgba(255,255,255,0.12)',
                        backgroundColor: '#111114',
                        color: '#f5f3ee',
                        borderRadius: '8px',
                        fontSize: 11,
                      }}
                    />
                    <Area type="monotone" dataKey="exchange" name="Exchange" stroke="#e7cc78" strokeWidth={1.8} fill="url(#atelierGold)" />
                    <Area type="monotone" dataKey="jobs" name="Karigar Works" stroke="#94a3b8" strokeWidth={1.8} fill="url(#atelierCrimson)" />
                  </AreaChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-6">
          {/* Reconciliation Alerts */}
          <div className="atelier-surface border-[#d65c74]/25 p-5">
            <div className="hairline-b flex items-center justify-between pb-3">
              <div className="flex items-center gap-2 text-[#f4a5b4]">
                <AlertTriangle size={14} />
                <span className="font-editorial text-[20px] font-medium">Reconciliation Alerts</span>
              </div>
              <Pill tone="oxblood">{reconciliationAlerts.length}</Pill>
            </div>
            <div className="mt-4 space-y-3">
              {reconciliationAlerts.map((j) => (
                <div key={j.id} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="mono text-[11px] font-medium text-[#e7cc78]">{j.job_code}</span>
                    <span className="tabular-nums text-[11px] text-[#f4a5b4]">
                      {Number(j.signed_variance_g ?? 0).toFixed(3)} g var
                    </span>
                  </div>
                  <div className="mt-1 text-[12px] font-medium text-[#f5f3ee]">
                    {j.design_name} — {j.karigar_name}
                  </div>
                  <div className="mt-2.5 flex gap-4 text-[11px]">
                    <Link href="/jobs" className="text-[#f4a5b4] hover:underline">
                      Review →
                    </Link>
                    <Link href={`/digital-twin?jobId=${j.id}`} className="text-[#e7cc78] hover:underline">
                      3D Inspect →
                    </Link>
                  </div>
                </div>
              ))}
              {reconciliationAlerts.length === 0 && (
                <div className="text-[12px] text-[#98938a]">All returned works are reconciled.</div>
              )}
            </div>
          </div>

          {/* Recent Trust Ledger */}
          <div className="atelier-surface p-5">
            <div className="hairline-b flex items-center justify-between pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck size={14} className="text-[#7be0b1]" />
                <span className="font-editorial text-[20px] font-medium text-[#f5f3ee]">Trust Ledger</span>
              </div>
              <Link href="/ledger" className="text-[11px] text-[#e7cc78] hover:underline">
                Full Ledger →
              </Link>
            </div>
            <div className="mt-4 space-y-3">
              {!canReadStoreDashboard ? (
                <div className="text-[12px] text-[#98938a]">Ledger entries restricted for current role.</div>
              ) : ledgerEntries.length === 0 ? (
                <div className="text-[12px] text-[#98938a]">No ledger entries recorded yet.</div>
              ) : (
                ledgerEntries.slice(0, 4).map((entry) => (
                  <div key={entry.id} className="border-l border-[#d4af37]/50 pl-3">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="mono text-[#e7cc78]">
                        #{String(entry.sequence_no).padStart(3, '0')} · {entry.event_type}
                      </span>
                      <span className="flex items-center gap-1 text-[#7be0b1]">
                        <CheckCircle2 size={10} /> Sealed
                      </span>
                    </div>
                    <div className="mt-1 text-[12px] text-[#d8d4cc]">{entry.description}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
}
