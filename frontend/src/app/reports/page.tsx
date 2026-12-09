'use client';

import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Pill } from '@/components/ui/pill';
import { useDemoStore } from '@/lib/demo-store';
import { formatGrams, formatINR } from '@/lib/utils';

const DEMO_CHART = [
  { month: 'Jul', exchange: 34, jobs: 22 },
  { month: 'Aug', exchange: 31, jobs: 20 },
  { month: 'Sep', exchange: 45, jobs: 28 },
  { month: 'Oct', exchange: 39, jobs: 32 },
  { month: 'Nov', exchange: 54, jobs: 37 },
  { month: 'Dec', exchange: 61, jobs: 41 },
];

export default function BusinessReportingPage() {
  const { receipts, jobs, inventory, ledger } = useDemoStore();
  const [reportTab, setReportTab] = useState<'exchange' | 'karigar' | 'inventory' | 'audit'>('exchange');

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#9a7b3e]">BUSINESS REPORTING · MODULE G</div>
          <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
            Archival Statements &amp; Performance.
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
            Structured reporting across gold exchanges, karigar reconciliation, inventory custody, and audit history.
          </p>
        </div>
        <Pill tone="gold">SESSION + DEMO RECORDS</Pill>
      </section>

      <div className="grid gap-8 xl:grid-cols-[1.1fr_.9fr]">
        <div className="atelier-surface p-6">
          <div className="hairline-b flex items-center justify-between pb-3">
            <div className="font-editorial text-[20px] font-semibold">Monthly Exchange &amp; Karigar Volume</div>
            <Pill tone="taupe">ILLUSTRATIVE DEMO</Pill>
          </div>
          <div className="mt-5 h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={DEMO_CHART} barGap={8}>
                <CartesianGrid stroke="#e8e0cf" vertical={false} strokeDasharray="3 4" />
                <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#6e685f' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#6e685f' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ border: '1px solid #d5cbb8', backgroundColor: '#fbf9f4', fontSize: 11 }} />
                <Bar dataKey="exchange" name="Exchange" fill="#9a7b3e" />
                <Bar dataKey="jobs" name="Karigar Works" fill="#6b2737" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="atelier-frame p-6 space-y-4">
          <div className="hairline-b pb-3 font-editorial text-[20px] font-semibold">Session Totals</div>
          <div className="space-y-3 text-[13px]">
            <div className="flex justify-between border-b border-[#e6decb] pb-2">
              <span className="text-[#6e685f]">Total Gold Exchanged (Net)</span>
              <b className="tabular-nums">{formatGrams(receipts.reduce((s, r) => s + r.net_gold_weight_g, 0))}</b>
            </div>
            <div className="flex justify-between border-b border-[#e6decb] pb-2">
              <span className="text-[#6e685f]">Total Exchange Settlement</span>
              <b className="tabular-nums">{formatINR(receipts.reduce((s, r) => s + r.net_settlement_inr, 0), 2)}</b>
            </div>
            <div className="flex justify-between border-b border-[#e6decb] pb-2">
              <span className="text-[#6e685f]">Karigar Jobs Settled / Flagged</span>
              <b className="tabular-nums">
                {jobs.filter((j) => j.status === 'SETTLED').length} settled /{' '}
                {jobs.filter((j) => j.status === 'RECONCILIATION' || j.status === 'DISPUTED').length} flagged
              </b>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6e685f]">Sealed Audit Events</span>
              <b className="tabular-nums">{ledger.length} entries</b>
            </div>
          </div>
        </div>
      </div>

      {/* Detailed Report Selector */}
      <div className="atelier-surface">
        <div className="hairline-b flex flex-wrap gap-2 px-6 py-4">
          {[
            { id: 'exchange', label: 'Gold Exchange Report' },
            { id: 'karigar', label: 'Karigar Reconciliation' },
            { id: 'inventory', label: 'Inventory Custody' },
            { id: 'audit', label: 'Audit History' },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setReportTab(tab.id as typeof reportTab)}
              className={`border px-3.5 py-1.5 text-[12px] font-medium ${
                reportTab === tab.id
                  ? 'border-[#1c1a17] bg-[#1c1a17] text-[#fbf9f4]'
                  : 'border-[#d5cbb8] bg-[#f6f2e9] text-[#554e44]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto">
          {reportTab === 'exchange' && (
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
                <tr>
                  <th className="px-6 py-3">Transaction</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Net Gold</th>
                  <th className="px-4 py-3">Deductions</th>
                  <th className="px-6 py-3">Settlement</th>
                </tr>
              </thead>
              <tbody>
                {receipts.map((r) => (
                  <tr key={r.id} className="border-t border-[#e8e0cf]">
                    <td className="mono px-6 py-3">{r.transaction_code}</td>
                    <td className="px-4 py-3">{r.customer_display_name}</td>
                    <td className="tabular-nums px-4 py-3">{formatGrams(r.net_gold_weight_g)}</td>
                    <td className="tabular-nums px-4 py-3 text-[#6b2737]">{formatINR(r.deductions_total_inr, 2)}</td>
                    <td className="tabular-nums px-6 py-3 font-semibold">{formatINR(r.net_settlement_inr, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {reportTab === 'karigar' && (
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
                <tr>
                  <th className="px-6 py-3">Job Ref</th>
                  <th className="px-4 py-3">Karigar</th>
                  <th className="px-4 py-3">Issued</th>
                  <th className="px-4 py-3">Signed Variance</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.id} className="border-t border-[#e8e0cf]">
                    <td className="mono px-6 py-3">{j.job_code}</td>
                    <td className="px-4 py-3">{j.karigar_name}</td>
                    <td className="tabular-nums px-4 py-3">{formatGrams(j.issued_gold_g)}</td>
                    <td className="tabular-nums px-4 py-3">{j.signed_variance_g !== null ? `${j.signed_variance_g.toFixed(3)} g` : '—'}</td>
                    <td className="px-6 py-3">{j.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {reportTab === 'inventory' && (
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
                <tr>
                  <th className="px-6 py-3">SKU</th>
                  <th className="px-4 py-3">Ornament</th>
                  <th className="px-4 py-3">Net Weight</th>
                  <th className="px-4 py-3">HUID</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {inventory.map((i) => (
                  <tr key={i.id} className="border-t border-[#e8e0cf]">
                    <td className="mono px-6 py-3">{i.sku}</td>
                    <td className="px-4 py-3">{i.name}</td>
                    <td className="tabular-nums px-4 py-3">{formatGrams(i.net_weight_g)}</td>
                    <td className="mono px-4 py-3">{i.huid || '—'}</td>
                    <td className="px-6 py-3">{i.lifecycle_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {reportTab === 'audit' && (
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
                <tr>
                  <th className="px-6 py-3">Seq</th>
                  <th className="px-4 py-3">Event Type</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-6 py-3">Description</th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((l) => (
                  <tr key={l.id} className="border-t border-[#e8e0cf]">
                    <td className="mono px-6 py-3">#{l.sequence_no}</td>
                    <td className="mono px-4 py-3">{l.event_type}</td>
                    <td className="mono px-4 py-3">{l.entity_id}</td>
                    <td className="px-6 py-3">{l.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
