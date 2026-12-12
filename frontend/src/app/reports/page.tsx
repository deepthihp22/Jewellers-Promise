'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, BarChart3, ShieldCheck } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Pill } from '@/components/ui/pill';
import { fetchAnalyticsOverview, fetchAnalyticsReconciliation, fetchDashboardSummary } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { FindingCategory } from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

export default function BusinessReportingPage() {
  const { token, role } = useAuth();
  const canViewAnalytics = ['owner', 'manager', 'auditor'].includes(role);

  const [category, setCategory] = useState<FindingCategory | 'ALL'>('ALL');
  const [severity, setSeverity] = useState<'ALL' | 'LOW' | 'MEDIUM' | 'HIGH'>('ALL');

  const overviewQuery = useQuery({
    queryKey: ['analytics-overview', token],
    queryFn: () => fetchAnalyticsOverview(token!),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const summaryQuery = useQuery({
    queryKey: ['reports-summary', token],
    queryFn: () => fetchDashboardSummary(token!),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const reconQuery = useQuery({
    queryKey: ['analytics-reconciliation', token, category, severity],
    queryFn: () =>
      fetchAnalyticsReconciliation(token!, {
        category: category === 'ALL' ? undefined : category,
        severity: severity === 'ALL' ? undefined : severity,
        limit: 100,
      }),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  if (!canViewAnalytics) {
    return (
      <div className="atelier-surface p-8 text-center text-[13px] text-[#98938a]">
        Analytics &amp; Reconciliation reports require <b>owner</b>, <b>manager</b>, or <b>auditor</b> role.
      </div>
    );
  }

  const ov = overviewQuery.data;
  const chartData = summaryQuery.data?.monthly_trend || [];
  const findings = reconQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">BUSINESS REPORTING · ANALYTICS &amp; RECONCILIATION</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Statements &amp; <span className="italic text-[#e7cc78]">Anomaly Detection.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Deterministic Decimal reconciliation across gold exchanges, inventory custody, karigar jobs, billing
            payments, and ledger consistency.
          </p>
        </div>
        <Pill tone="forest">DETERMINISTIC ENGINE</Pill>
      </section>

      <div className="grid gap-8 xl:grid-cols-[1.1fr_.9fr]">
        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <BarChart3 size={16} className="text-[#e7cc78]" /> Monthly Volume
            </div>
            <Pill tone="neutral">STORE VOLUME</Pill>
          </div>
          <div className="mt-5 h-[230px]">
            {chartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                No monthly trend data recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} barGap={8}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} strokeDasharray="3 4" />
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
                  <Bar dataKey="exchange" name="Exchange" fill="#d4af37" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="jobs" name="Karigar Works" fill="#64748b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="atelier-surface space-y-4 p-6">
          <div className="hairline-b pb-3 font-editorial text-[20px] font-medium text-[#f5f3ee]">
            Authoritative Store Totals
          </div>
          {overviewQuery.isLoading ? (
            <div className="text-[12px] text-[#98938a]">Loading store totals...</div>
          ) : (
            <div className="space-y-3 text-[13px]">
              <div className="flex justify-between border-b border-white/[0.08] pb-2">
                <span className="text-[#98938a]">Old Gold Exchanged (Net)</span>
                <b className="tabular-nums text-[#f5f3ee]">
                  {formatGrams(Number(ov?.total_old_gold_net_g || 0))}
                </b>
              </div>
              <div className="flex justify-between border-b border-white/[0.08] pb-2">
                <span className="text-[#98938a]">Exchange Settlement ({ov?.total_exchange_transactions ?? 0} txns)</span>
                <b className="tabular-nums text-[#e7cc78]">
                  {formatINR(Number(ov?.total_exchange_settlement_inr || 0), 2)}
                </b>
              </div>
              <div className="flex justify-between border-b border-white/[0.08] pb-2">
                <span className="text-[#98938a]">Invoiced Net ({ov?.total_invoices ?? 0} invoices)</span>
                <b className="tabular-nums text-[#f5f3ee]">
                  {formatINR(Number(ov?.total_invoiced_net_inr || 0), 2)}
                </b>
              </div>
              <div className="flex justify-between border-b border-white/[0.08] pb-2">
                <span className="text-[#98938a]">Collected / Outstanding</span>
                <b className="tabular-nums text-[#7be0b1]">
                  {formatINR(Number(ov?.total_collected_inr || 0), 2)} /{' '}
                  <span className="text-[#f4a5b4]">{formatINR(Number(ov?.total_outstanding_inr || 0), 2)}</span>
                </b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#98938a]">Karigar Jobs (Flagged / Total)</span>
                <b className="tabular-nums text-[#f5f3ee]">
                  {ov?.flagged_karigar_jobs ?? 0} / {ov?.total_karigar_jobs ?? 0}
                </b>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Deterministic Reconciliation & Anomaly Findings */}
      <section className="atelier-surface overflow-hidden">
        <div className="hairline-b flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div className="flex items-center gap-2">
            <AlertTriangle size={15} className="text-[#e7cc78]" />
            <span className="font-editorial text-[20px] font-medium text-[#f5f3ee]">
              Reconciliation &amp; Discrepancy Findings ({reconQuery.data?.total ?? 0})
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              className="atelier-input w-auto py-1.5 text-[12px]"
              value={category}
              onChange={(e) => setCategory(e.target.value as FindingCategory | 'ALL')}
            >
              <option value="ALL">All Categories</option>
              <option value="GOLD_DISCREPANCY">Gold Discrepancies</option>
              <option value="INVENTORY_ANOMALY">Inventory Anomalies</option>
              <option value="KARIGAR_RECONCILIATION">Karigar Reconciliation</option>
              <option value="PAYMENT_RECONCILIATION">Payment Reconciliation</option>
              <option value="LEDGER_CONSISTENCY">Ledger Consistency</option>
            </select>
            <select
              className="atelier-input w-auto py-1.5 text-[12px]"
              value={severity}
              onChange={(e) => setSeverity(e.target.value as 'ALL' | 'LOW' | 'MEDIUM' | 'HIGH')}
            >
              <option value="ALL">All Severities</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>
        </div>

        {reconQuery.isLoading ? (
          <div className="p-6 text-[12px] text-[#98938a]">Running deterministic reconciliation checks...</div>
        ) : findings.length === 0 ? (
          <div className="flex items-center gap-2 p-6 text-[12px] text-[#7be0b1]">
            <ShieldCheck size={15} /> No discrepancies or anomalies detected for the selected filters.
          </div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {findings.map((f) => (
              <div key={f.finding_id} className="p-5 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Pill tone={f.severity === 'HIGH' ? 'oxblood' : f.severity === 'MEDIUM' ? 'gold' : 'neutral'}>
                      {f.severity}
                    </Pill>
                    <span className="mono text-[11px] text-[#e7cc78]">{f.category}</span>
                    <span className="mono text-[10px] text-[#8f8a81]">· {f.detection_rule}</span>
                  </div>
                  <span className="mono text-[10px] text-[#8f8a81]">
                    {f.affected_record_type}: {f.affected_record_id.slice(0, 12)}
                  </span>
                </div>
                <div className="text-[13px] text-[#f5f3ee]">{f.explanation}</div>
                <div className="text-[11px] text-[#98938a]">
                  Recommended action: {f.suggested_action}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
