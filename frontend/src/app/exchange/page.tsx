'use client';

import { useEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, ExternalLink, FileCheck2, Plus, Printer, QrCode, RefreshCw, SlidersHorizontal, Trash2, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import {
  APP_BASE_URL,
  fetchExchangeTransactions,
  fetchGoldRates,
  makeIdempotencyKey,
  postExchangeQuote,
  postExchangeTransaction,
  postManualGoldRatesBatch,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import {
  DeductionType,
  ExchangeQuoteResponse,
  ExchangeTransactionCreateResponse,
  PurityFormat,
  WeightUnit,
} from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

const OrnamentShowcase3D = dynamic(() => import('@/components/three/OrnamentShowcase3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[170px] w-full items-center justify-center rounded-xl border border-white/[0.08] bg-[#0b0b0e] font-mono text-[10px] uppercase tracking-widest text-[#98938a]">
      Loading 3D Preview...
    </div>
  ),
});

interface DraftDeduction {
  id: string;
  label: string;
  deduction_type: DeductionType;
  mode: 'PERCENT' | 'INR';
  value: string;
  reason: string;
}

export default function GoldExchangeStudioPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();

  const [customerName, setCustomerName] = useState('');
  const [itemDescription, setItemDescription] = useState('');
  const [grossWeight, setGrossWeight] = useState('10.400');
  const [weightUnit, setWeightUnit] = useState<WeightUnit>('g');
  const [stoneWeight, setStoneWeight] = useState('0.400');
  const [otherNonGold, setOtherNonGold] = useState('0.000');
  const [purityValue, setPurityValue] = useState('0.916');
  const [purityFormat, setPurityFormat] = useState<PurityFormat>('FRACTION');
  const [hallmarkClaim, setHallmarkClaim] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [ratePerGram, setRatePerGram] = useState('7850');
  const [rateStatus, setRateStatus] = useState<'LIVE' | 'CACHED' | 'MANUAL' | 'DEMO'>('MANUAL');
  const [otherCharges, setOtherCharges] = useState('0.00');
  const [pairNewJewellery, setPairNewJewellery] = useState(false);
  const [newDesc, setNewDesc] = useState('New 22K Temple Bangle');
  const [newWeight, setNewWeight] = useState('12.000');
  const [newMakingPct, setNewMakingPct] = useState('10.00');
  const [supplyScope, setSupplyScope] = useState<'INTRA_STATE' | 'INTER_STATE'>('INTRA_STATE');
  const [deductions, setDeductions] = useState<DraftDeduction[]>([
    {
      id: 'd-1',
      label: 'Melting & assay allowance',
      deduction_type: 'MELTING',
      mode: 'PERCENT',
      value: '2.00',
      reason: 'Standard crucible melting allowance disclosed prior to melt',
    },
  ]);

  const [showRateModal, setShowRateModal] = useState(false);
  const [manualRate24k, setManualRate24k] = useState('7850.00');
  const [manualRate22k, setManualRate22k] = useState('');
  const [manualRate18k, setManualRate18k] = useState('');
  const [manualEffectiveDate, setManualEffectiveDate] = useState(() =>
    new Date().toISOString().slice(0, 10)
  );
  const [manualRateReason, setManualRateReason] = useState('Daily store gold rate update');

  const [quote, setQuote] = useState<ExchangeQuoteResponse | null>(null);
  const [activeResult, setActiveResult] = useState<ExchangeTransactionCreateResponse | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const idemKeyRef = useRef<string>(makeIdempotencyKey('exch'));

  const ratesQuery = useQuery({
    queryKey: ['gold-rates', token],
    queryFn: () => fetchGoldRates(token!),
    enabled: Boolean(token),
    retry: 0,
  });

  const txListQuery = useQuery({
    queryKey: ['exchange-transactions', token],
    queryFn: () => fetchExchangeTransactions(token!),
    enabled: Boolean(token && ['owner', 'manager', 'staff', 'auditor'].includes(role)),
    retry: 0,
  });

  // Sync rate input when backend rate loads for selected hallmark karat
  useEffect(() => {
    const matched = ratesQuery.data?.items.find((r) => r.purity_karat === hallmarkClaim);
    if (matched) {
      setRatePerGram(matched.rate_per_gram);
      setRateStatus(matched.status);
    }
  }, [ratesQuery.data, hallmarkClaim]);

  const buildQuotePayload = () => ({
    gross_weight: grossWeight || '0',
    weight_unit: weightUnit,
    stone_weight: stoneWeight || '0',
    other_non_gold_weight: otherNonGold || '0',
    tested_purity_value: purityValue || '0',
    tested_purity_format: purityFormat,
    hallmark_claimed_karat: hallmarkClaim,
    applicable_rate_per_gram: ratePerGram || '0',
    rate_status: rateStatus,
    deductions: deductions.map((d) => ({
      label: d.label,
      deduction_type: d.deduction_type,
      ...(d.mode === 'PERCENT'
        ? { percentage_of_gold_value: d.value || '0' }
        : { fixed_amount_inr: d.value || '0' }),
      disclosed_to_customer: true,
      reason: d.reason,
    })),
    other_disclosed_charges_inr: otherCharges || '0',
    ...(pairNewJewellery
      ? {
          paired_new_jewellery: {
            description: newDesc.trim() || 'New Gold Jewellery',
            gold_weight_g: newWeight || '1.000',
            purity_karat: hallmarkClaim,
            applicable_rate_per_gram: ratePerGram || '7850',
            rate_status: rateStatus,
            making_charge_type: 'PERCENTAGE',
            making_charge_value: newMakingPct || '0',
            other_disclosed_charges_inr: '0.00',
            supply_scope: supplyScope,
            billing_mode: 'STANDARD_NEW_JEWELLERY',
          },
        }
      : {}),
  });

  // Debounced server quote (backend Decimal engine is authoritative)
  useEffect(() => {
    if (!token) return;
    idemKeyRef.current = makeIdempotencyKey('exch');
    const timer = setTimeout(() => {
      if (Number(grossWeight) <= 0 || Number(ratePerGram) <= 0 || Number(purityValue) <= 0) return;
      postExchangeQuote(buildQuotePayload(), token)
        .then((res) => {
          setQuote(res);
          setFormError(null);
        })
        .catch((err) => {
          setFormError(err instanceof Error ? err.message : 'Quote calculation failed');
        });
    }, 320);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    token,
    grossWeight,
    weightUnit,
    stoneWeight,
    otherNonGold,
    purityValue,
    purityFormat,
    hallmarkClaim,
    ratePerGram,
    rateStatus,
    otherCharges,
    deductions,
    pairNewJewellery,
    newDesc,
    newWeight,
    newMakingPct,
    supplyScope,
  ]);

  const quoteMutation = useMutation({
    mutationFn: () => postExchangeQuote(buildQuotePayload(), token!),
    onSuccess: (res) => {
      setQuote(res);
      setFormError(null);
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : 'Quote failed'),
  });

  const finalizeMutation = useMutation({
    mutationFn: () =>
      postExchangeTransaction(
        token!,
        {
          ...buildQuotePayload(),
          customer_display_name: customerName.trim(),
          item_description: itemDescription.trim(),
        },
        idemKeyRef.current
      ),
    onSuccess: (res) => {
      setActiveResult(res);
      setFormError(null);
      idemKeyRef.current = makeIdempotencyKey('exch');
      void queryClient.invalidateQueries({ queryKey: ['exchange-transactions'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard-ledger'] });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Failed to finalize exchange transaction.');
    },
  });

  const rateItems = ratesQuery.data?.items || [];
  const rate24k = rateItems.find((r) => r.purity_karat === '24K');
  const rate22k = rateItems.find((r) => r.purity_karat === '22K');
  const rate18k = rateItems.find((r) => r.purity_karat === '18K');
  const latestRateUpdatedAt = rate24k?.effective_at || rate22k?.effective_at || rate18k?.effective_at || null;

  const manualRateMutation = useMutation({
    mutationFn: () =>
      postManualGoldRatesBatch(token!, {
        rate_24k: manualRate24k,
        rate_22k: manualRate22k.trim() || undefined,
        rate_18k: manualRate18k.trim() || undefined,
        effective_date: manualEffectiveDate || undefined,
        override_reason: manualRateReason.trim() || 'Manual store rate configuration',
      }),
    onSuccess: (res) => {
      const matched = res.items.find((r) => r.purity_karat === hallmarkClaim) || res.items[0];
      if (matched) {
        setRatePerGram(matched.rate_per_gram);
        setRateStatus('MANUAL');
      }
      setShowRateModal(false);
      void queryClient.invalidateQueries({ queryKey: ['gold-rates'] });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Manual rate update failed');
    },
  });

  const handleFinalize = () => {
    setFormError(null);
    if (!token) {
      setFormError('Backend authentication is required to finalize exchange transactions.');
      return;
    }
    if (!customerName.trim() || !itemDescription.trim()) {
      setFormError('Customer display name and item description are required.');
      return;
    }
    finalizeMutation.mutate();
  };

  const qrUrl = activeResult?.qr_verification?.verification_token
    ? `${APP_BASE_URL}/verify/${activeResult.qr_verification.verification_token}`
    : '';

  return (
    <div className="space-y-8">
      <section className="no-print hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">EXCHANGE STUDIO · MODULE A</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Transparent <span className="italic text-[#e7cc78]">Old-Gold</span> Valuation.
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Authoritative Decimal calculation performed on FastAPI, signed with Ed25519 certificates, and sealed to the
            tamper-evident hash chain.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {['owner', 'manager'].includes(role) && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                if (rate24k) setManualRate24k(rate24k.rate_per_gram);
                setManualRate22k(rate22k ? rate22k.rate_per_gram : '');
                setManualRate18k(rate18k ? rate18k.rate_per_gram : '');
                setShowRateModal(true);
              }}
            >
              <SlidersHorizontal size={13} /> Manage Store Gold Rates
            </Button>
          )}
          <Pill tone="forest">
            {hallmarkClaim} · {rateStatus === 'MANUAL' ? 'MANUAL RATE' : rateStatus}
          </Pill>
        </div>
      </section>

      {/* Manually Maintained Store Gold Rates (No External Live API) */}
      <section className="no-print atelier-surface flex flex-wrap items-center justify-between gap-4 px-5 py-3.5 text-[12px]">
        <div className="flex flex-wrap items-center gap-6">
          <div>
            <span className="eyebrow block text-[10px] text-[#98938a]">24K (INR/G)</span>
            <span className="tabular-nums text-[15px] font-medium text-[#e7cc78]">
              {rate24k ? formatINR(Number(rate24k.rate_per_gram), 2) : 'Not configured'}
            </span>
          </div>
          <div>
            <span className="eyebrow block text-[10px] text-[#98938a]">22K (INR/G)</span>
            <span className="tabular-nums text-[15px] font-medium text-[#f5f3ee]">
              {rate22k ? formatINR(Number(rate22k.rate_per_gram), 2) : 'Not configured'}
            </span>
          </div>
          <div>
            <span className="eyebrow block text-[10px] text-[#98938a]">18K (INR/G)</span>
            <span className="tabular-nums text-[15px] font-medium text-[#c7c2b9]">
              {rate18k ? formatINR(Number(rate18k.rate_per_gram), 2) : 'Not configured'}
            </span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-[11px] text-[#98938a]">
            Manually maintained business rates (not live market prices)
          </div>
          <div className="mono text-[10px] text-[#e7cc78]">
            {latestRateUpdatedAt
              ? `Last updated: ${new Date(latestRateUpdatedAt).toLocaleString('en-IN')}`
              : 'Configure store gold rates before creating new exchanges'}
          </div>
        </div>
      </section>

      <div className="no-print grid gap-8 xl:grid-cols-[1.15fr_0.85fr]">
        {/* Left: Input Form */}
        <div className="atelier-surface space-y-6 p-6 md:p-7">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="eyebrow mb-1.5 block">CUSTOMER DISPLAY NAME</label>
              <input
                className="atelier-input"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="e.g., Anita R."
              />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">ORNAMENT DESCRIPTION</label>
              <input
                className="atelier-input"
                value={itemDescription}
                onChange={(e) => setItemDescription(e.target.value)}
                placeholder="e.g., Old 22K Chain"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="eyebrow mb-1.5 block">GROSS WEIGHT</label>
              <input
                type="number"
                step="0.001"
                className="atelier-input tabular-nums"
                value={grossWeight}
                onChange={(e) => setGrossWeight(e.target.value)}
              />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">UNIT</label>
              <select
                className="atelier-input"
                value={weightUnit}
                onChange={(e) => setWeightUnit(e.target.value as WeightUnit)}
              >
                <option value="g">Grams (g)</option>
                <option value="mg">Milligrams (mg)</option>
                <option value="tola">Tola (11.6638g)</option>
                <option value="sovereign">Sovereign (8.000g)</option>
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">STONE WEIGHT</label>
              <input
                type="number"
                step="0.001"
                className="atelier-input tabular-nums"
                value={stoneWeight}
                onChange={(e) => setStoneWeight(e.target.value)}
              />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">NON-GOLD</label>
              <input
                type="number"
                step="0.001"
                className="atelier-input tabular-nums"
                value={otherNonGold}
                onChange={(e) => setOtherNonGold(e.target.value)}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="eyebrow mb-1.5 block">TESTED PURITY</label>
              <input
                type="number"
                step="0.001"
                className="atelier-input tabular-nums"
                value={purityValue}
                onChange={(e) => setPurityValue(e.target.value)}
              />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">PURITY FORMAT</label>
              <select
                className="atelier-input"
                value={purityFormat}
                onChange={(e) => setPurityFormat(e.target.value as PurityFormat)}
              >
                <option value="FRACTION">Fraction (0.916)</option>
                <option value="PERCENT">Percent (91.6)</option>
                <option value="MILLE">Per Mille (916)</option>
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">CLAIMED KARAT</label>
              <select
                className="atelier-input"
                value={hallmarkClaim}
                onChange={(e) =>
                  setHallmarkClaim(e.target.value as '24K' | '22K' | '18K' | '14K' | '9K')
                }
              >
                <option value="24K">24K</option>
                <option value="22K">22K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
                <option value="9K">9K</option>
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">RATE (₹ / G)</label>
              <input
                type="number"
                step="0.01"
                className="atelier-input tabular-nums"
                value={ratePerGram}
                onChange={(e) => setRatePerGram(e.target.value)}
              />
            </div>
          </div>

          {/* Itemized Disclosed Deductions */}
          <div className="hairline-t pt-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="eyebrow">ITEMIZED DISCLOSED DEDUCTIONS</div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setDeductions((prev) => [
                    ...prev,
                    {
                      id: `d-${Date.now()}`,
                      label: 'Solder / Tanka adjustment',
                      deduction_type: 'TANKA_SOLDER',
                      mode: 'INR',
                      value: '250.00',
                      reason: 'Disclosed solder joint removal',
                    },
                  ])
                }
              >
                <Plus size={12} /> Add Deduction
              </Button>
            </div>

            <div className="space-y-2.5">
              {deductions.map((d, idx) => (
                <div
                  key={d.id}
                  className="grid items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3 sm:grid-cols-[1.3fr_.9fr_.7fr_auto]"
                >
                  <input
                    className="atelier-input py-1.5 text-[12px]"
                    value={d.label}
                    onChange={(e) =>
                      setDeductions((prev) =>
                        prev.map((x, i) => (i === idx ? { ...x, label: e.target.value } : x))
                      )
                    }
                  />
                  <select
                    className="atelier-input py-1.5 text-[12px]"
                    value={d.mode}
                    onChange={(e) =>
                      setDeductions((prev) =>
                        prev.map((x, i) =>
                          i === idx ? { ...x, mode: e.target.value as 'PERCENT' | 'INR' } : x
                        )
                      )
                    }
                  >
                    <option value="PERCENT">% of Gold</option>
                    <option value="INR">Fixed ₹</option>
                  </select>
                  <input
                    type="number"
                    step="0.01"
                    className="atelier-input py-1.5 text-[12px] tabular-nums"
                    value={d.value}
                    onChange={(e) =>
                      setDeductions((prev) =>
                        prev.map((x, i) => (i === idx ? { ...x, value: e.target.value } : x))
                      )
                    }
                  />
                  <button
                    type="button"
                    onClick={() => setDeductions((prev) => prev.filter((_, i) => i !== idx))}
                    className="p-2 text-[#98938a] hover:text-[#f4a5b4]"
                    aria-label="Remove deduction"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Optional Paired New Jewellery Purchase */}
          <div className="hairline-t pt-5 space-y-3">
            <label className="flex items-center gap-2.5 text-[12px] text-[#f5f3ee] cursor-pointer">
              <input
                type="checkbox"
                checked={pairNewJewellery}
                onChange={(e) => setPairNewJewellery(e.target.checked)}
                className="accent-[#d4af37]"
              />
              <span>Pair with New Jewellery Purchase (calculates GST before deducting exchange credit)</span>
            </label>

            {pairNewJewellery && (
              <div className="grid gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 sm:grid-cols-4">
                <div className="sm:col-span-2">
                  <label className="eyebrow mb-1 block">NEW ITEM DESCRIPTION</label>
                  <input
                    className="atelier-input py-1.5 text-[12px]"
                    value={newDesc}
                    onChange={(e) => setNewDesc(e.target.value)}
                  />
                </div>
                <div>
                  <label className="eyebrow mb-1 block">WEIGHT (G)</label>
                  <input
                    type="number"
                    step="0.001"
                    className="atelier-input py-1.5 text-[12px] tabular-nums"
                    value={newWeight}
                    onChange={(e) => setNewWeight(e.target.value)}
                  />
                </div>
                <div>
                  <label className="eyebrow mb-1 block">MAKING (%)</label>
                  <input
                    type="number"
                    step="0.1"
                    className="atelier-input py-1.5 text-[12px] tabular-nums"
                    value={newMakingPct}
                    onChange={(e) => setNewMakingPct(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="eyebrow mb-1 block">SUPPLY SCOPE</label>
                  <select
                    className="atelier-input py-1.5 text-[12px]"
                    value={supplyScope}
                    onChange={(e) => setSupplyScope(e.target.value as 'INTRA_STATE' | 'INTER_STATE')}
                  >
                    <option value="INTRA_STATE">Intra-State (CGST + SGST)</option>
                    <option value="INTER_STATE">Inter-State (IGST)</option>
                  </select>
                </div>
              </div>
            )}
          </div>

          {formError && (
            <div className="rounded-lg border border-[#d65c74]/40 bg-[#441320]/60 p-3 text-[12px] text-[#f4a5b4]">
              {formError}
            </div>
          )}

          <div className="flex flex-wrap gap-3 pt-1">
            <Button type="button" variant="secondary" onClick={() => quoteMutation.mutate()} disabled={!token || quoteMutation.isPending}>
              <RefreshCw size={13} className={quoteMutation.isPending ? 'animate-spin' : ''} /> Refresh Server Quote
            </Button>
            <Button
              type="button"
              onClick={handleFinalize}
              disabled={!token || finalizeMutation.isPending}
            >
              <FileCheck2 size={14} />{' '}
              {finalizeMutation.isPending ? 'Signing & Sealing...' : 'Finalize & Issue Certificate'}
            </Button>
          </div>
        </div>

        {/* Right: 3D Preview + Authoritative Backend Quote */}
        <div className="space-y-5">
          <OrnamentShowcase3D
            category={itemDescription}
            karat={hallmarkClaim}
            heightClass="h-[180px]"
            caption={`${hallmarkClaim} · ${quote ? formatGrams(Number(quote.net_gold_weight_g)) : 'Awaiting quote'} net`}
          />

          <div className="atelier-frame p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <div>
                <div className="eyebrow text-[#e7cc78]">AUTHORITATIVE BACKEND QUOTE</div>
                <div className="font-editorial text-[22px] font-medium text-[#f5f3ee]">Itemized Valuation</div>
              </div>
              <Pill tone="forest">DECIMAL ENGINE</Pill>
            </div>

            {!quote ? (
              <div className="py-6 text-center text-[12px] text-[#98938a]">
                {token ? 'Computing authoritative quote...' : 'Connect backend to compute Decimal valuation.'}
              </div>
            ) : (
              <>
                <div className="space-y-2.5 text-[12px]">
                  <div className="flex justify-between">
                    <span className="text-[#98938a]">Gross Weight (Normalized)</span>
                    <span className="tabular-nums text-[#f5f3ee]">
                      {formatGrams(Number(quote.original_gross_weight_g))}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#98938a]">Net Gold Weight</span>
                    <span className="tabular-nums text-[#f5f3ee]">
                      {formatGrams(Number(quote.net_gold_weight_g))}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#98938a]">Fine Gold Content</span>
                    <span className="tabular-nums text-[#f5f3ee]">
                      {formatGrams(Number(quote.fine_gold_content_g))}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#98938a]">Indicative Gold Value</span>
                    <span className="tabular-nums font-medium text-[#f5f3ee]">
                      {formatINR(Number(quote.indicative_gold_value_inr), 2)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#98938a]">Total Disclosed Deductions</span>
                    <span className="tabular-nums text-[#f4a5b4]">
                      −{formatINR(Number(quote.deductions_total_inr), 2)}
                    </span>
                  </div>
                </div>

                <div className="border-t border-white/[0.1] pt-4">
                  <div className="eyebrow">NET EXCHANGE CREDIT</div>
                  <div className="font-editorial tabular-nums mt-1 text-[34px] font-medium text-[#e7cc78]">
                    {formatINR(Number(quote.net_exchange_value_inr), 2)}
                  </div>
                </div>

                {quote.paired_billing && (
                  <div className="space-y-1.5 rounded-xl border border-[#d4af37]/30 bg-[#d4af37]/5 p-3.5 text-[11px]">
                    <div className="eyebrow text-[#e7cc78]">PAIRED NEW JEWELLERY BILLING</div>
                    <div className="flex justify-between">
                      <span className="text-[#98938a]">Taxable Value</span>
                      <span className="tabular-nums">{formatINR(Number(quote.paired_billing.taxable_value_inr), 2)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#98938a]">GST ({quote.paired_billing.gst_policy_version})</span>
                      <span className="tabular-nums">{formatINR(Number(quote.paired_billing.total_gst_inr), 2)}</span>
                    </div>
                    <div className="flex justify-between border-t border-white/[0.08] pt-1.5 font-medium text-[#f5f3ee]">
                      <span>Final Payable After Credit</span>
                      <span className="tabular-nums text-[#e7cc78]">
                        {formatINR(Number(quote.paired_billing.final_payable_amount_inr), 2)}
                      </span>
                    </div>
                  </div>
                )}

                {quote.calculation_steps?.length > 0 && (
                  <details className="text-[11px] text-[#98938a]">
                    <summary className="cursor-pointer text-[#e7cc78] hover:underline">
                      View {quote.calculation_steps.length} Calculation Steps
                    </summary>
                    <ul className="mt-2 space-y-1 pl-3 font-mono text-[10px]">
                      {quote.calculation_steps.map((s, i) => (
                        <li key={i}>• {s}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Signed Certificate + QR Output */}
      {activeResult && (
        <section className="archival-sheet p-7 md:p-9">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#d8cfc0] pb-5">
            <div>
              <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#9a7b3e]">
                SIGNED EXCHANGE CERTIFICATE · {activeResult.transaction.transaction_code}
              </div>
              <h2 className="font-editorial mt-1 text-[28px] font-semibold text-[#18181b]">
                {activeResult.transaction.customer_display_name} — {itemDescription}
              </h2>
              <div className="mono mt-1 text-[11px] text-[#6e685f]">
                CERT: {activeResult.certificate?.certificate_code || 'N/A'} · KEY:{' '}
                {activeResult.certificate?.signing_key_id || 'N/A'}
              </div>
            </div>
            <div className="no-print flex items-center gap-2">
              <Button variant="outline" size="sm" onClick={() => window.print()} className="border-[#18181b]/20 text-[#18181b]">
                <Printer size={13} /> Print Receipt
              </Button>
              {activeResult.qr_verification?.verification_token && (
                <Button size="sm" asChild>
                  <Link href={`/verify/${activeResult.qr_verification.verification_token}`}>
                    <ExternalLink size={13} /> Open Verify Page
                  </Link>
                </Button>
              )}
            </div>
          </div>

          <div className="mt-5 grid gap-6 md:grid-cols-[1fr_auto] items-center">
            <div className="grid gap-3 text-[12px] sm:grid-cols-3">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-[#6e685f]">Net Gold</div>
                <div className="font-editorial text-[22px] font-semibold">
                  {formatGrams(Number(activeResult.breakdown.net_gold_weight_g))}
                </div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-[#6e685f]">Exchange Credit</div>
                <div className="font-editorial text-[22px] font-semibold">
                  {formatINR(Number(activeResult.transaction.exchange_credit_inr), 2)}
                </div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-[#6e685f]">Net Settlement</div>
                <div className="font-editorial text-[22px] font-semibold text-[#6b2737]">
                  {formatINR(Number(activeResult.transaction.net_settlement_inr), 2)}
                </div>
              </div>
              <div className="sm:col-span-3 mono text-[10px] text-[#6e685f] break-all">
                SHA-256: {activeResult.certificate?.payload_sha256}
              </div>
            </div>

            {qrUrl && (
              <div className="flex flex-col items-center rounded-xl border border-[#d8cfc0] bg-white p-3">
                <QRCodeSVG value={qrUrl} size={96} level="M" />
                <span className="mono mt-1.5 flex items-center gap-1 text-[9px] text-[#6e685f]">
                  <QrCode size={10} /> SCAN TO VERIFY
                </span>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Persisted Transactions History */}
      <section className="no-print atelier-surface overflow-hidden">
        <div className="hairline-b flex items-center justify-between px-6 py-4">
          <div className="font-editorial text-[21px] font-medium text-[#f5f3ee]">
            Persisted Exchange Register
          </div>
          <span className="mono text-[11px] text-[#98938a]">
            {txListQuery.data?.total ?? 0} RECORD(S)
          </span>
        </div>
        <div className="overflow-x-auto">
          {txListQuery.isLoading ? (
            <div className="p-6 text-[12px] text-[#98938a]">Loading persisted transactions...</div>
          ) : (txListQuery.data?.items || []).length === 0 ? (
            <div className="p-6 text-[12px] text-[#98938a]">
              No transactions recorded.
            </div>
          ) : (
            <table className="w-full min-w-[620px] text-left text-[12px]">
              <thead className="bg-white/[0.02] text-[10px] uppercase tracking-wider text-[#8f8a81]">
                <tr>
                  <th className="px-6 py-3">Code</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Exchange Credit</th>
                  <th className="px-4 py-3">Net Settlement</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {(txListQuery.data?.items || []).map((tx) => (
                  <tr key={tx.id} className="border-t border-white/[0.06] hover:bg-white/[0.02]">
                    <td className="mono px-6 py-3.5 text-[#e7cc78]">{tx.transaction_code}</td>
                    <td className="px-4 py-3.5 text-[#f5f3ee]">{tx.customer_display_name}</td>
                    <td className="mono px-4 py-3.5 text-[11px] text-[#98938a]">{tx.transaction_type}</td>
                    <td className="tabular-nums px-4 py-3.5 text-[#f5f3ee]">
                      {formatINR(Number(tx.exchange_credit_inr), 2)}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 font-medium text-[#e7cc78]">
                      {formatINR(Number(tx.net_settlement_inr), 2)}
                    </td>
                    <td className="px-6 py-3.5">
                      <Pill tone="forest">
                        <CheckCircle2 size={10} /> {tx.status}
                      </Pill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>

      {/* Manual Store Gold Rate Configuration Modal */}
      {showRateModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          onClick={() => setShowRateModal(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="atelier-surface w-full max-w-md space-y-4 p-6"
          >
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <div className="font-editorial text-[22px] font-medium text-[#f5f3ee]">
                Manual Store Gold Rates
              </div>
              <button type="button" onClick={() => setShowRateModal(false)} className="text-[#98938a] hover:text-white">
                <X size={16} />
              </button>
            </div>
            <p className="text-[11px] text-[#98938a]">
              Manually maintained business rates saved in INR/g. Leave 22K or 18K blank to derive automatically from 24K using exact Decimal math.
            </p>
            <div>
              <label className="eyebrow mb-1 block">24K RATE PER GRAM (INR)</label>
              <input
                type="number"
                step="0.01"
                min="1"
                className="atelier-input tabular-nums"
                value={manualRate24k}
                onChange={(e) => setManualRate24k(e.target.value)}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="eyebrow mb-1 block">22K RATE (OPTIONAL)</label>
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  placeholder="Auto (24K × 22/24)"
                  className="atelier-input tabular-nums"
                  value={manualRate22k}
                  onChange={(e) => setManualRate22k(e.target.value)}
                />
              </div>
              <div>
                <label className="eyebrow mb-1 block">18K RATE (OPTIONAL)</label>
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  placeholder="Auto (24K × 18/24)"
                  className="atelier-input tabular-nums"
                  value={manualRate18k}
                  onChange={(e) => setManualRate18k(e.target.value)}
                />
              </div>
            </div>
            <div>
              <label className="eyebrow mb-1 block">EFFECTIVE DATE</label>
              <input
                type="date"
                className="atelier-input"
                value={manualEffectiveDate}
                onChange={(e) => setManualEffectiveDate(e.target.value)}
              />
            </div>
            <div>
              <label className="eyebrow mb-1 block">UPDATE REASON (LOGGED TO LEDGER)</label>
              <input
                className="atelier-input"
                value={manualRateReason}
                onChange={(e) => setManualRateReason(e.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setShowRateModal(false)}>
                Cancel
              </Button>
              <Button
                onClick={() => manualRateMutation.mutate()}
                disabled={manualRateMutation.isPending || !manualRate24k || Number(manualRate24k) <= 0}
              >
                {manualRateMutation.isPending ? 'Saving...' : 'Save Store Rates'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
