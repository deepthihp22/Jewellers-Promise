'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { CheckCircle2, ExternalLink, FileCheck2, Plus, Printer, QrCode, RefreshCw, Trash2, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { useMutation } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { APP_BASE_URL, postExchangeQuote } from '@/lib/api';
import { useDemoStore } from '@/lib/demo-store';
import { DeductionItem, DeductionType, ExchangeReceipt, PurityFormat, WeightUnit } from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

const UNIT_FACTORS: Record<WeightUnit, number> = {
  g: 1,
  mg: 0.001,
  tola: 11.6638038,
  sovereign: 8.0,
};

interface DraftDeduction {
  id: string;
  label: string;
  deduction_type: DeductionType;
  mode: 'PERCENT' | 'INR';
  value: string;
  reason: string;
}

export default function GoldExchangeStudioPage() {
  const { receipts, addReceipt } = useDemoStore();

  const [customerName, setCustomerName] = useState('Anita R.');
  const [itemDescription, setItemDescription] = useState('Old 22K Gold Rope Chain');
  const [grossWeight, setGrossWeight] = useState('10.400');
  const [weightUnit, setWeightUnit] = useState<WeightUnit>('g');
  const [stoneWeight, setStoneWeight] = useState('0.400');
  const [otherNonGold, setOtherNonGold] = useState('0.000');
  const [purityValue, setPurityValue] = useState('0.916');
  const [purityFormat, setPurityFormat] = useState<PurityFormat>('FRACTION');
  const [hallmarkClaim, setHallmarkClaim] = useState('22K');
  const [ratePerGram, setRatePerGram] = useState('7850');
  const [otherCharges, setOtherCharges] = useState('0');
  const [includeGstNote, setIncludeGstNote] = useState(false);
  const [deductions, setDeductions] = useState<DraftDeduction[]>([
    {
      id: 'd-1',
      label: 'Melting & assay allowance',
      deduction_type: 'MELTING',
      mode: 'PERCENT',
      value: '2.0',
      reason: 'Standard crucible melting allowance disclosed prior to melt',
    },
  ]);

  const [activeReceipt, setActiveReceipt] = useState<ExchangeReceipt | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const preview = useMemo(() => {
    const unitFactor = UNIT_FACTORS[weightUnit];
    const grossG = Math.max(0, Number(grossWeight || 0) * unitFactor);
    const stoneG = Math.max(0, Number(stoneWeight || 0) * unitFactor);
    const nonGoldG = Math.max(0, Number(otherNonGold || 0) * unitFactor);
    const netGoldG = Math.max(0, grossG - stoneG - nonGoldG);

    const rawPurity = Number(purityValue || 0);
    const purityFraction =
      purityFormat === 'FRACTION'
        ? Math.min(1, Math.max(0, rawPurity))
        : purityFormat === 'PERCENT'
        ? Math.min(1, Math.max(0, rawPurity / 100))
        : Math.min(1, Math.max(0, rawPurity / 1000));

    const fineGoldG = netGoldG * purityFraction;
    const rate = Math.max(0, Number(ratePerGram || 0));
    const indicativeValue = fineGoldG * rate;

    const computedDeductions: DeductionItem[] = deductions.map((d) => {
      const val = Math.max(0, Number(d.value || 0));
      const amount = d.mode === 'PERCENT' ? indicativeValue * (val / 100) : val;
      return {
        id: d.id,
        label: d.label || 'Deduction',
        deduction_type: d.deduction_type,
        mode: d.mode,
        value: val,
        amount_inr: Number(amount.toFixed(2)),
        disclosed_to_customer: true,
        reason: d.reason || 'Disclosed adjustment',
      };
    });

    const deductionsTotal = computedDeductions.reduce((s, d) => s + d.amount_inr, 0);
    const charges = Math.max(0, Number(otherCharges || 0));
    const netSettlement = indicativeValue - deductionsTotal - charges;

    return {
      grossG,
      stoneG,
      nonGoldG,
      netGoldG,
      purityFraction,
      fineGoldG,
      indicativeValue,
      computedDeductions,
      deductionsTotal,
      charges,
      netSettlement,
      weightsValid: stoneG + nonGoldG <= grossG && grossG > 0 && purityFraction > 0 && rate > 0,
    };
  }, [grossWeight, weightUnit, stoneWeight, otherNonGold, purityValue, purityFormat, ratePerGram, deductions, otherCharges]);

  const serverQuote = useMutation({
    mutationFn: () =>
      postExchangeQuote({
        gross_weight: grossWeight,
        weight_unit: weightUnit,
        stone_weight: stoneWeight,
        other_non_gold_weight: otherNonGold,
        tested_purity_value: purityValue,
        tested_purity_format: purityFormat,
        hallmark_claimed_karat: hallmarkClaim,
        applicable_rate_per_gram: ratePerGram,
        rate_status: 'DEMO',
        deductions: deductions.map((d) => ({
          label: d.label,
          deduction_type: d.deduction_type,
          ...(d.mode === 'PERCENT' ? { percentage_of_gold_value: d.value } : { amount_inr: d.value }),
          disclosed_to_customer: true,
          reason: d.reason,
        })),
        other_disclosed_charges_inr: otherCharges,
      }),
  });

  const addDeductionRow = () => {
    setDeductions((prev) => [
      ...prev,
      {
        id: `d-${Date.now()}`,
        label: 'Solder / Tanka adjustment',
        deduction_type: 'TANKA_SOLDER',
        mode: 'INR',
        value: '250',
        reason: 'Solder joints identified during physical inspection',
      },
    ]);
  };

  const handleGenerateReceipt = async () => {
    setFormError(null);
    if (!customerName.trim() || !itemDescription.trim()) {
      setFormError('Customer display name and item description are required.');
      return;
    }
    if (!preview.weightsValid || preview.netSettlement < 0) {
      setFormError('Verify weights, purity, rate, and deductions before issuing a receipt.');
      return;
    }

    const codeSuffix = Date.now().toString(36).toUpperCase().slice(-4);
    const token = `demo-token-${codeSuffix.toLowerCase()}`;
    const saved = await addReceipt({
      transaction_code: `TXN-DEMO-${codeSuffix}`,
      customer_display_name: customerName.trim(),
      item_description: itemDescription.trim(),
      gross_weight: Number(grossWeight),
      weight_unit: weightUnit,
      gross_weight_g: Number(preview.grossG.toFixed(4)),
      stone_weight_g: Number(preview.stoneG.toFixed(4)),
      other_non_gold_weight_g: Number(preview.nonGoldG.toFixed(4)),
      net_gold_weight_g: Number(preview.netGoldG.toFixed(4)),
      tested_purity_fraction: Number(preview.purityFraction.toFixed(4)),
      hallmark_claimed_karat: hallmarkClaim,
      fine_gold_content_g: Number(preview.fineGoldG.toFixed(4)),
      applicable_rate_per_gram: Number(ratePerGram),
      rate_status: 'DEMO',
      indicative_gold_value_inr: Number(preview.indicativeValue.toFixed(2)),
      deductions: preview.computedDeductions,
      deductions_total_inr: Number(preview.deductionsTotal.toFixed(2)),
      other_disclosed_charges_inr: Number(preview.charges.toFixed(2)),
      net_settlement_inr: Number(preview.netSettlement.toFixed(2)),
      verification_token: token,
      certificate_code: `CERT-DEMO-${codeSuffix}`,
      is_demo: true,
    });
    setActiveReceipt(saved);
  };

  return (
    <div className="space-y-8">
      <section className="hairline-b pb-5">
        <div className="eyebrow mb-2 text-[#9a7b3e]">GOLD EXCHANGE STUDIO · MODULE B</div>
        <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
          Valuation in Full View.
        </h1>
        <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
          Every weight, purity reading, and melting deduction is itemized for the customer before settlement.
          Authoritative Decimal calculations run on the FastAPI valuation engine.
        </p>
      </section>

      <div className="grid gap-8 xl:grid-cols-[1.15fr_.85fr]">
        {/* Left: Atelier Valuation Inputs */}
        <div className="atelier-surface space-y-6 p-6">
          <div className="hairline-b flex flex-wrap items-center justify-between gap-2 pb-4">
            <div className="font-editorial text-[21px] font-semibold">Assay &amp; Weight Specification</div>
            <Pill tone="gold">RATE SOURCE: DEMO BENCHMARK</Pill>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-[11px] font-medium text-[#554e44]">
              Customer display name
              <input className="atelier-input mt-1.5" value={customerName} onChange={(e) => setCustomerName(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Ornament description
              <input className="atelier-input mt-1.5" value={itemDescription} onChange={(e) => setItemDescription(e.target.value)} />
            </label>

            <div className="grid grid-cols-[1fr_105px] gap-2">
              <label className="text-[11px] font-medium text-[#554e44]">
                Gross weight
                <input className="atelier-input tabular-nums mt-1.5" type="number" min="0" step="0.001" value={grossWeight} onChange={(e) => setGrossWeight(e.target.value)} />
              </label>
              <label className="text-[11px] font-medium text-[#554e44]">
                Unit
                <select className="atelier-input mt-1.5" value={weightUnit} onChange={(e) => setWeightUnit(e.target.value as WeightUnit)}>
                  <option value="g">grams (g)</option>
                  <option value="mg">mg</option>
                  <option value="tola">tola</option>
                  <option value="sovereign">sovereign</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="text-[11px] font-medium text-[#554e44]">
                Stone weight ({weightUnit})
                <input className="atelier-input tabular-nums mt-1.5" type="number" min="0" step="0.001" value={stoneWeight} onChange={(e) => setStoneWeight(e.target.value)} />
              </label>
              <label className="text-[11px] font-medium text-[#554e44]">
                Other non-gold ({weightUnit})
                <input className="atelier-input tabular-nums mt-1.5" type="number" min="0" step="0.001" value={otherNonGold} onChange={(e) => setOtherNonGold(e.target.value)} />
              </label>
            </div>

            <div className="grid grid-cols-[1fr_115px] gap-2">
              <label className="text-[11px] font-medium text-[#554e44]">
                Tested purity
                <input className="atelier-input tabular-nums mt-1.5" type="number" min="0" step="0.001" value={purityValue} onChange={(e) => setPurityValue(e.target.value)} />
              </label>
              <label className="text-[11px] font-medium text-[#554e44]">
                Format
                <select className="atelier-input mt-1.5" value={purityFormat} onChange={(e) => setPurityFormat(e.target.value as PurityFormat)}>
                  <option value="FRACTION">Fraction</option>
                  <option value="PERCENT">Percent</option>
                  <option value="MILLE">Per-mille</option>
                </select>
              </label>
            </div>

            <label className="text-[11px] font-medium text-[#554e44]">
              Hallmark claim (reference only)
              <select className="atelier-input mt-1.5" value={hallmarkClaim} onChange={(e) => setHallmarkClaim(e.target.value)}>
                <option value="24K">24K (999)</option>
                <option value="22K">22K (916)</option>
                <option value="18K">18K (750)</option>
                <option value="14K">14K (585)</option>
                <option value="UNMARKED">Unmarked</option>
              </select>
            </label>

            <label className="text-[11px] font-medium text-[#554e44]">
              24K Gold Rate (₹ / g)
              <input className="atelier-input tabular-nums mt-1.5" type="number" min="1" value={ratePerGram} onChange={(e) => setRatePerGram(e.target.value)} />
            </label>

            <label className="text-[11px] font-medium text-[#554e44]">
              Other disclosed charges (₹)
              <input className="atelier-input tabular-nums mt-1.5" type="number" min="0" value={otherCharges} onChange={(e) => setOtherCharges(e.target.value)} />
            </label>
          </div>

          <div className="hairline-t pt-5">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <div className="text-[12px] font-semibold">Disclosed Melting &amp; Testing Deductions</div>
                <div className="text-[11px] text-[#6e685f]">Printed verbatim on the customer&apos;s archival receipt.</div>
              </div>
              <Button variant="secondary" size="sm" onClick={addDeductionRow}>
                <Plus size={12} /> Add Deduction
              </Button>
            </div>

            <div className="space-y-3">
              {deductions.map((d) => (
                <div key={d.id} className="border border-[#ddd4c2] bg-[#f6f2e9] p-3">
                  <div className="grid gap-2 sm:grid-cols-[1.2fr_110px_90px_85px_auto]">
                    <input
                      className="atelier-input py-1.5 text-[12px]"
                      value={d.label}
                      onChange={(e) =>
                        setDeductions((p) => p.map((x) => (x.id === d.id ? { ...x, label: e.target.value } : x)))
                      }
                    />
                    <select
                      className="atelier-input py-1.5 text-[11px]"
                      value={d.deduction_type}
                      onChange={(e) =>
                        setDeductions((p) =>
                          p.map((x) => (x.id === d.id ? { ...x, deduction_type: e.target.value as DeductionType } : x))
                        )
                      }
                    >
                      <option value="MELTING">Melting</option>
                      <option value="TANKA_SOLDER">Solder</option>
                      <option value="IMPURITY">Impurity</option>
                      <option value="HANDLING">Handling</option>
                      <option value="OTHER">Other</option>
                    </select>
                    <select
                      className="atelier-input py-1.5 text-[11px]"
                      value={d.mode}
                      onChange={(e) =>
                        setDeductions((p) =>
                          p.map((x) => (x.id === d.id ? { ...x, mode: e.target.value as 'PERCENT' | 'INR' } : x))
                        )
                      }
                    >
                      <option value="PERCENT">%</option>
                      <option value="INR">₹ Flat</option>
                    </select>
                    <input
                      className="atelier-input tabular-nums py-1.5 text-[12px]"
                      type="number"
                      min="0"
                      step="0.1"
                      value={d.value}
                      onChange={(e) =>
                        setDeductions((p) => p.map((x) => (x.id === d.id ? { ...x, value: e.target.value } : x)))
                      }
                    />
                    <button
                      onClick={() => setDeductions((p) => p.filter((x) => x.id !== d.id))}
                      className="p-2 text-[#6b2737] hover:bg-[#f2e4e7]"
                      aria-label="Remove deduction"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  <input
                    className="atelier-input mt-2 py-1.5 text-[11px]"
                    value={d.reason}
                    onChange={(e) =>
                      setDeductions((p) => p.map((x) => (x.id === d.id ? { ...x, reason: e.target.value } : x)))
                    }
                    placeholder="Reason disclosed to customer"
                  />
                </div>
              ))}
            </div>
          </div>

          <label className="flex items-center gap-2 text-[11px] text-[#554e44]">
            <input
              type="checkbox"
              checked={includeGstNote}
              onChange={(e) => setIncludeGstNote(e.target.checked)}
            />
            <span>Paired with new jewellery purchase (CBIC Rule: 3% GST applies to full new jewellery value before exchange credit)</span>
          </label>
        </div>

        {/* Right: Customer Statement */}
        <div className="atelier-frame flex flex-col justify-between p-6">
          <div>
            <div className="hairline-b pb-3">
              <div className="eyebrow text-[#9a7b3e]">ITEMIZED CUSTOMER STATEMENT</div>
              <div className="font-editorial mt-1 text-[24px] font-semibold">Valuation Breakdown</div>
            </div>

            <div className="mt-5 border border-[#ddd4c2] bg-[#1c1a17] p-5 text-[#fbf9f4]">
              <div className="eyebrow text-[#c4a86e]">FINAL EXCHANGE VALUATION (PREVIEW)</div>
              <div className="font-editorial tabular-nums mt-2 text-[38px] font-semibold leading-none">
                {formatINR(Math.max(0, preview.netSettlement), 2)}
              </div>
              <div className="mono mt-2 text-[10px] text-[#c9bea8]">
                FINE GOLD: {formatGrams(preview.fineGoldG, 4)} · PURITY: {(preview.purityFraction * 100).toFixed(2)}%
              </div>
            </div>

            <div className="mt-5 space-y-2.5 text-[12px]">
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Gross weight (converted)</span>
                <b className="tabular-nums">{formatGrams(preview.grossG, 4)}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Less stone &amp; non-gold weight</span>
                <b className="tabular-nums">− {formatGrams(preview.stoneG + preview.nonGoldG, 4)}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Net gold weight</span>
                <b className="tabular-nums">{formatGrams(preview.netGoldG, 4)}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Pure 24K gold equivalent</span>
                <b className="tabular-nums">{formatGrams(preview.fineGoldG, 4)}</b>
              </div>
              <div className="hairline-t flex justify-between pt-2.5">
                <span className="text-[#6e685f]">Indicative gold value (@ ₹{ratePerGram}/g)</span>
                <b className="tabular-nums">{formatINR(preview.indicativeValue, 2)}</b>
              </div>
              {preview.computedDeductions.map((d) => (
                <div key={d.id} className="flex justify-between text-[#6b2737]">
                  <span>
                    {d.label} ({d.mode === 'PERCENT' ? `${d.value}%` : 'Flat'})
                  </span>
                  <b className="tabular-nums">− {formatINR(d.amount_inr, 2)}</b>
                </div>
              ))}
              {preview.charges > 0 && (
                <div className="flex justify-between text-[#6b2737]">
                  <span>Other disclosed charges</span>
                  <b className="tabular-nums">− {formatINR(preview.charges, 2)}</b>
                </div>
              )}
            </div>

            {includeGstNote && (
              <div className="mt-4 border border-[#d5cbb8] bg-[#f6f2e9] p-3 text-[11px] text-[#554e44]">
                <b>CBIC GST Disclosure:</b> When applied toward new jewellery, 3% GST (1.5% CGST + 1.5% SGST) is
                calculated on the full new jewellery value before deducting this exchange credit.
              </div>
            )}

            {formError && (
              <div className="mt-4 border border-[#c9a3ad] bg-[#f8eef0] p-3 text-[11px] text-[#6b2737]">
                {formError}
              </div>
            )}
          </div>

          <div className="hairline-t mt-6 space-y-2.5 pt-4">
            <Button
              variant="secondary"
              className="w-full"
              onClick={() => serverQuote.mutate()}
              disabled={!preview.weightsValid || serverQuote.isPending}
            >
              <RefreshCw size={13} className={serverQuote.isPending ? 'animate-spin' : ''} />
              {serverQuote.isPending ? 'Validating via FastAPI...' : 'Validate Decimal Quote (/api/v1)'}
            </Button>

            {serverQuote.isSuccess && (
              <div className="border border-[#bdd1c5] bg-[#eef5f0] p-2.5 text-[11px] text-[#264d38]">
                Backend confirmed net settlement:{' '}
                <b>{formatINR(Number(serverQuote.data.net_exchange_value_inr || 0), 2)}</b>
              </div>
            )}
            {serverQuote.isError && (
              <div className="border border-[#dfd1b4] bg-[#f8f3e8] p-2.5 text-[11px] text-[#7a5f2b]">
                FastAPI backend offline — displaying local preview estimate.
              </div>
            )}

            <Button
              className="w-full"
              onClick={handleGenerateReceipt}
              disabled={!preview.weightsValid || preview.netSettlement < 0}
            >
              <FileCheck2 size={14} /> Issue Printable Digital Receipt &amp; QR
            </Button>
          </div>
        </div>
      </div>

      {/* Recorded Exchange Ledger Table */}
      <div className="atelier-surface">
        <div className="hairline-b flex items-center justify-between px-6 py-4">
          <div className="font-editorial text-[20px] font-semibold">Issued Exchange Receipts</div>
          <Pill tone="taupe">{receipts.length} RECORDED</Pill>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left">
            <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
              <tr>
                <th className="px-6 py-3 font-medium">Transaction Ref</th>
                <th className="px-4 py-3 font-medium">Customer &amp; Ornament</th>
                <th className="px-4 py-3 font-medium">Net Gold / Purity</th>
                <th className="px-4 py-3 font-medium">Deductions</th>
                <th className="px-4 py-3 font-medium">Net Settlement</th>
                <th className="px-6 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {receipts.map((r) => (
                <tr key={r.id} className="border-t border-[#e8e0cf] text-[12px]">
                  <td className="mono px-6 py-3.5 font-medium text-[#9a7b3e]">{r.transaction_code}</td>
                  <td className="px-4 py-3.5">
                    <div className="font-medium">{r.customer_display_name}</div>
                    <div className="text-[11px] text-[#6e685f]">{r.item_description}</div>
                  </td>
                  <td className="tabular-nums px-4 py-3.5">
                    {formatGrams(r.net_gold_weight_g)} · {(r.tested_purity_fraction * 100).toFixed(1)}%
                  </td>
                  <td className="tabular-nums px-4 py-3.5 text-[#6b2737]">− {formatINR(r.deductions_total_inr, 2)}</td>
                  <td className="tabular-nums px-4 py-3.5 font-semibold">{formatINR(r.net_settlement_inr, 2)}</td>
                  <td className="px-6 py-3.5">
                    <div className="flex items-center gap-2">
                      <button onClick={() => setActiveReceipt(r)} className="btn-atelier-outline py-1 px-2.5 text-[11px]">
                        <QrCode size={11} /> Receipt
                      </button>
                      <Link href={`/verify/${r.verification_token}`} className="btn-atelier-outline py-1 px-2.5 text-[11px]">
                        Verify <ExternalLink size={10} />
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Archival Printable Receipt Modal */}
      {activeReceipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1c1a17]/50 p-4" onClick={() => setActiveReceipt(null)}>
          <div className="atelier-frame w-full max-w-[480px] p-7 shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <div>
                <div className="eyebrow text-[#9a7b3e]">JEWELLERS PROMISE · ARCHIVAL RECEIPT</div>
                <div className="font-editorial mt-1 text-[26px] font-semibold leading-none">
                  {activeReceipt.transaction_code}
                </div>
                <div className="mono mt-1.5 text-[10px] text-[#6e685f]">
                  {activeReceipt.certificate_code} · DEMO RECORD
                </div>
              </div>
              <button onClick={() => setActiveReceipt(null)} className="p-1.5 text-[#6e685f] hover:text-[#1c1a17]" aria-label="Close receipt">
                <X size={16} />
              </button>
            </div>

            <div className="my-5 space-y-2 border-y border-[#d8cfc0] py-4 text-[12px]">
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Customer</span>
                <b>{activeReceipt.customer_display_name}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Ornament</span>
                <b>{activeReceipt.item_description}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Gross / Stone / Net</span>
                <b className="tabular-nums">
                  {activeReceipt.gross_weight_g.toFixed(3)} / {activeReceipt.stone_weight_g.toFixed(3)} /{' '}
                  {activeReceipt.net_gold_weight_g.toFixed(3)} g
                </b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Tested Purity / Fine Gold</span>
                <b className="tabular-nums">
                  {(activeReceipt.tested_purity_fraction * 100).toFixed(1)}% ({activeReceipt.fine_gold_content_g.toFixed(3)} g)
                </b>
              </div>
              <div className="flex justify-between text-[#6b2737]">
                <span>Disclosed Deductions</span>
                <b className="tabular-nums">− {formatINR(activeReceipt.deductions_total_inr, 2)}</b>
              </div>
              <div className="hairline-t flex justify-between pt-3 text-[14px]">
                <b>Net Settlement</b>
                <b className="font-editorial tabular-nums text-[22px]">{formatINR(activeReceipt.net_settlement_inr, 2)}</b>
              </div>
            </div>

            <div className="flex items-center justify-between gap-4">
              <div className="space-y-1.5 text-[11px] text-[#6e685f]">
                <div className="font-semibold text-[#1c1a17]">Customer QR Verification</div>
                <p>Resolves to the mobile verification URL without exposing private customer PII.</p>
                <Link href={`/verify/${activeReceipt.verification_token}`} className="inline-flex items-center gap-1 font-semibold text-[#6b2737] hover:underline">
                  Open verification page <ExternalLink size={11} />
                </Link>
              </div>
              <div className="shrink-0 border border-[#d8cfc0] bg-white p-2">
                <QRCodeSVG value={`${APP_BASE_URL}/verify/${activeReceipt.verification_token}`} size={84} level="M" />
              </div>
            </div>

            <div className="mt-4 flex items-center gap-2 border border-[#bdd1c5] bg-[#eef5f0] p-2.5 text-[11px] text-[#264d38]">
              <CheckCircle2 size={14} /> Entry sealed in Trust Ledger hash chain.
            </div>

            <div className="no-print mt-4 flex gap-2.5">
              <Button variant="secondary" className="flex-1" onClick={() => window.print()}>
                <Printer size={13} /> Print Statement
              </Button>
              <Button className="flex-1" asChild>
                <Link href={`/verify/${activeReceipt.verification_token}`}>Open QR View</Link>
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
