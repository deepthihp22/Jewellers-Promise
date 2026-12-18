'use client';

import { useCallback, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, BarChart3, Download, Lock, RefreshCw, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Button } from '@/components/ui/button';
import { CalendarPicker } from '@/components/ui/calendar-picker';
import { Pill } from '@/components/ui/pill';
import {
  fetchAnalyticsOverview,
  fetchAnalyticsReconciliation,
  fetchCadModels,
  fetchDashboardSummary,
  fetchDigitalTwinInspections,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { FindingCategory } from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

export default function BusinessReportingPage() {
  const { token, role } = useAuth();
  const canViewAnalytics = ['owner', 'manager', 'auditor'].includes(role);

  const [category, setCategory] = useState<FindingCategory | 'ALL'>('ALL');
  const [severity, setSeverity] = useState<'ALL' | 'LOW' | 'MEDIUM' | 'HIGH'>('ALL');
  const [sinceDate, setSinceDate] = useState('');
  const [untilDate, setUntilDate] = useState('');

  const overviewQuery = useQuery({
    queryKey: ['analytics-overview', token, sinceDate, untilDate],
    queryFn: () => fetchAnalyticsOverview(token!, sinceDate || undefined, untilDate || undefined),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const summaryQuery = useQuery({
    queryKey: ['reports-summary', token],
    queryFn: () => fetchDashboardSummary(token!),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const inspectionsQuery = useQuery({
    queryKey: ['reports-dt-inspections', token],
    queryFn: () => fetchDigitalTwinInspections(token!),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const modelsQuery = useQuery({
    queryKey: ['reports-dt-models', token],
    queryFn: () => fetchCadModels(token!),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const reconQuery = useQuery({
    queryKey: ['analytics-reconciliation', token, category, severity, sinceDate, untilDate],
    queryFn: () =>
      fetchAnalyticsReconciliation(token!, {
        category: category === 'ALL' ? undefined : category,
        severity: severity === 'ALL' ? undefined : severity,
        since: sinceDate || undefined,
        until: untilDate || undefined,
        limit: 100,
      }),
    enabled: Boolean(token && canViewAnalytics),
    retry: 0,
  });

  const matchesDateRange = useCallback(
    (iso?: string | null) => {
      if (!sinceDate && !untilDate) return true;
      if (!iso) return false;
      const day = iso.slice(0, 10);
      if (sinceDate && day < sinceDate) return false;
      if (untilDate && day > untilDate) return false;
      return true;
    },
    [sinceDate, untilDate]
  );

  const inspections = useMemo(
    () => (inspectionsQuery.data?.items || []).filter((i) => matchesDateRange(i.created_at)),
    [inspectionsQuery.data, matchesDateRange]
  );

  const threeLockData = useMemo(() => {
    if (inspections.length === 0) return [];
    const buckets = [
      { lock: 'Shape Lock', key: 'shape_lock' as const, pass: 0, fail: 0, awaiting: 0 },
      { lock: 'Volume Lock', key: 'volume_lock' as const, pass: 0, fail: 0, awaiting: 0 },
      { lock: 'Metal Lock', key: 'metal_lock' as const, pass: 0, fail: 0, awaiting: 0 },
    ];
    for (const insp of inspections) {
      for (const b of buckets) {
        const st = insp[b.key]?.status;
        if (st === 'PASS') b.pass += 1;
        else if (st === 'FAIL' || st === 'INVALID_MESH') b.fail += 1;
        else b.awaiting += 1;
      }
    }
    return buckets.map(({ lock, pass, fail, awaiting }) => ({ lock, pass, fail, awaiting }));
  }, [inspections]);

  const avgDeviationMm = useMemo(() => {
    const devs = inspections
      .map((i) => i.deviation?.mean_abs_deviation_mm)
      .filter((v): v is number => typeof v === 'number');
    if (devs.length === 0) return null;
    return devs.reduce((a, b) => a + b, 0) / devs.length;
  }, [inspections]);

  const deviationTrendData = useMemo(
    () =>
      inspections
        .filter((i) => i.deviation)
        .slice(0, 12)
        .reverse()
        .map((i, idx) => ({
          label: `#${idx + 1} ${new Date(i.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`,
          max_mm: i.deviation!.max_deviation_mm,
          mean_mm: i.deviation!.mean_abs_deviation_mm,
          within_pct: i.deviation!.within_tolerance_pct,
        })),
    [inspections]
  );

  const meshStatusData = useMemo(() => {
    const models = (modelsQuery.data?.items || []).filter(
      (m) => !m.metadata?.is_example && matchesDateRange(m.created_at)
    );
    if (models.length === 0) return [];
    let exact = 0;
    let repaired = 0;
    let open = 0;
    let processing = 0;
    for (const m of models) {
      if (m.status === 'QUEUED' || m.status === 'PROCESSING') processing += 1;
      else if (m.metadata?.repaired) repaired += 1;
      else if (m.metadata?.is_watertight) exact += 1;
      else open += 1;
    }
    return [
      { status: 'Exact Watertight', count: exact, color: '#228b5e' },
      { status: 'Repaired Mesh', count: repaired, color: '#d4af37' },
      { status: 'Open / Uncertified', count: open, color: '#b83247' },
      { status: 'Processing', count: processing, color: '#64748b' },
    ].filter((x) => x.count > 0);
  }, [modelsQuery.data, matchesDateRange]);

  const ov = overviewQuery.data;
  const financeChartData = useMemo(() => {
    if (!ov) return [];
    const invoiced = Number(ov.total_invoiced_net_inr || 0);
    const collected = Number(ov.total_collected_inr || 0);
    const outstanding = Number(ov.total_outstanding_inr || 0);
    const exchange = Number(ov.total_exchange_settlement_inr || 0);
    if (invoiced === 0 && collected === 0 && outstanding === 0 && exchange === 0) return [];
    return [
      { name: 'Exchange', value: exchange, color: '#d4af37' },
      { name: 'Invoiced', value: invoiced, color: '#94a3b8' },
      { name: 'Collected', value: collected, color: '#228b5e' },
      { name: 'Outstanding', value: outstanding, color: '#b83247' },
    ];
  }, [ov]);

  if (!canViewAnalytics) {
    return (
      <div className="atelier-surface p-8 text-center text-[13px] text-[#98938a]">
        Analytics &amp; Reconciliation reports require <b>owner</b>, <b>manager</b>, or <b>auditor</b> role.
      </div>
    );
  }

  const chartData = summaryQuery.data?.monthly_trend || [];
  const findings = reconQuery.data?.items || [];
  const anyError =
    overviewQuery.error || summaryQuery.error || inspectionsQuery.error || reconQuery.error;

  const handleRetryAll = () => {
    void overviewQuery.refetch();
    void summaryQuery.refetch();
    void inspectionsQuery.refetch();
    void reconQuery.refetch();
  };

  const handleExportCsv = () => {
    if (findings.length === 0) return;
    const rangeLabel = sinceDate
      ? untilDate && untilDate !== sinceDate
        ? `${sinceDate}_to_${untilDate}`
        : sinceDate
      : 'all-dates';
    const header = [
      'selected_date_range',
      'finding_id',
      'severity',
      'category',
      'detection_rule',
      'affected_record_type',
      'affected_record_id',
      'explanation',
    ];
    const escape = (v: string) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = findings.map((f) =>
      [
        rangeLabel,
        f.finding_id,
        f.severity,
        f.category,
        f.detection_rule,
        f.affected_record_type,
        f.affected_record_id,
        f.explanation,
      ]
        .map(escape)
        .join(',')
    );
    const blob = new Blob([[header.join(','), ...rows].join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `tolatwin-reconciliation-${rangeLabel}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const hasDateFilter = Boolean(sinceDate || untilDate);
  const emptyActivityMsg = hasDateFilter
    ? 'No business activity recorded for this date.'
    : 'No records recorded yet.';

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
            payments, Three-Lock inspections, and ledger consistency.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <CalendarPicker
            since={sinceDate}
            until={untilDate}
            onChange={({ since, until }) => {
              setSinceDate(since);
              setUntilDate(until);
            }}
          />
          <Button size="sm" variant="outline" onClick={handleExportCsv} disabled={findings.length === 0}>
            <Download size={12} /> Export CSV
          </Button>
          <Pill tone="forest">DETERMINISTIC ENGINE</Pill>
        </div>
      </section>

      {anyError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          <span>
            {anyError instanceof Error ? anyError.message : 'Unable to load analytics from the backend.'}
          </span>
          <Button size="sm" variant="outline" onClick={handleRetryAll}>
            <RefreshCw size={12} /> Retry
          </Button>
        </div>
      )}

      <div className="grid gap-8 xl:grid-cols-[1.1fr_.9fr]">
        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <BarChart3 size={16} className="text-[#e7cc78]" /> Monthly Volume
            </div>
            <Pill tone="neutral">STORE VOLUME</Pill>
          </div>
          <div className="mt-5 h-[300px]">
            {chartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                No monthly transaction data recorded yet.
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
                  <Legend wrapperStyle={{ fontSize: 11 }} />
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

      {/* Three-Lock Inspection Analytics & Financial Reconciliation Charts */}
      <div className="grid gap-8 xl:grid-cols-2">
        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <Lock size={15} className="text-[#e7cc78]" /> Three-Lock Outcomes ({inspections.length})
            </div>
            {avgDeviationMm !== null && (
              <span className="mono text-[10px] text-[#e7cc78]">
                Avg Dev: {avgDeviationMm.toFixed(4)} mm
              </span>
            )}
          </div>
          <div className="mt-5 h-[300px]">
            {threeLockData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                {emptyActivityMsg}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={threeLockData} barGap={4}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} strokeDasharray="3 4" />
                  <XAxis dataKey="lock" tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      border: '1px solid rgba(255,255,255,0.12)',
                      backgroundColor: '#111114',
                      color: '#f5f3ee',
                      borderRadius: '8px',
                      fontSize: 11,
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="pass" name="PASS" fill="#228b5e" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="fail" name="FAIL / INVALID" fill="#b83247" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="awaiting" name="AWAITING" fill="#64748b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <BarChart3 size={15} className="text-[#e7cc78]" /> Business Reconciliation (INR)
            </div>
            <Pill tone="neutral">ACTUAL LEDGER</Pill>
          </div>
          <div className="mt-5 h-[300px]">
            {financeChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                {emptyActivityMsg}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={financeChartData}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} strokeDasharray="3 4" />
                  <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    formatter={(val: number) => formatINR(val, 2)}
                    contentStyle={{
                      border: '1px solid rgba(255,255,255,0.12)',
                      backgroundColor: '#111114',
                      color: '#f5f3ee',
                      borderRadius: '8px',
                      fontSize: 11,
                    }}
                  />
                  <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                    {financeChartData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* CAD Manufacturing Quality & Mesh Health */}
      <div className="grid gap-8 xl:grid-cols-2">
        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <BarChart3 size={15} className="text-[#e7cc78]" /> CAD Geometric Deviation (mm)
            </div>
            <Pill tone="neutral">REAL MEASUREMENTS</Pill>
          </div>
          <div className="mt-5 h-[300px]">
            {deviationTrendData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                No CAD-to-As-Made comparisons recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={deviationTrendData} barGap={4}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} strokeDasharray="3 4" />
                  <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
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
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="max_mm" name="Max Deviation (mm)" fill="#b83247" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="mean_mm" name="Mean Deviation (mm)" fill="#d4af37" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="flex items-center gap-2 font-editorial text-[20px] font-medium text-[#f5f3ee]">
              <BarChart3 size={15} className="text-[#e7cc78]" /> Customer Mesh Quality
            </div>
            <Pill tone="neutral">REPAIR FREQUENCY</Pill>
          </div>
          <div className="mt-5 h-[300px]">
            {meshStatusData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-[12px] text-[#98938a]">
                No customer CAD uploads recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={meshStatusData}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} strokeDasharray="3 4" />
                  <XAxis dataKey="status" tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#8f8a81' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      border: '1px solid rgba(255,255,255,0.12)',
                      backgroundColor: '#111114',
                      color: '#f5f3ee',
                      borderRadius: '8px',
                      fontSize: 11,
                    }}
                  />
                  <Bar dataKey="count" name="Models" radius={[4, 4, 0, 0]}>
                    {meshStatusData.map((entry) => (
                      <Cell key={entry.status} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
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
