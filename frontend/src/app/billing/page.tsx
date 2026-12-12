'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CreditCard, Plus, Printer, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import {
  createInvoiceApi,
  fetchCustomers,
  fetchInvoices,
  makeIdempotencyKey,
  recordInvoicePaymentApi,
  recordInvoiceRefundApi,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { InvoiceRecord, PaymentMethod } from '@/lib/types';
import { formatINR } from '@/lib/utils';

export default function BillingPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canCreate = ['owner', 'manager', 'staff'].includes(role);
  const canDiscountOrRefund = ['owner', 'manager'].includes(role);

  const [showCreate, setShowCreate] = useState(false);
  const [customerId, setCustomerId] = useState('');
  const [desc, setDesc] = useState('22K Temple Bangle Pair');
  const [karat, setKarat] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [weightG, setWeightG] = useState('18.500');
  const [ratePerG, setRatePerG] = useState('7200.00');
  const [makingPct, setMakingPct] = useState('12.00');
  const [discountInr, setDiscountInr] = useState('0.00');
  const [exchangeCreditInr, setExchangeCreditInr] = useState('0.00');
  const [supplyScope, setSupplyScope] = useState<'INTRA_STATE' | 'INTER_STATE'>('INTRA_STATE');

  const [selectedInvoice, setSelectedInvoice] = useState<InvoiceRecord | null>(null);
  const [payAmount, setPayAmount] = useState('25000.00');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('UPI_RECORDED');
  const [payNote, setPayNote] = useState('');

  const [refundAmount, setRefundAmount] = useState('5000.00');
  const [refundReason, setRefundReason] = useState('Customer size adjustment credit');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const invoicesQuery = useQuery({
    queryKey: ['billing-invoices', token],
    queryFn: () => fetchInvoices(token!),
    enabled: Boolean(token && ['owner', 'manager', 'staff', 'auditor'].includes(role)),
    retry: 0,
  });

  const customersQuery = useQuery({
    queryKey: ['billing-customers', token],
    queryFn: () => fetchCustomers(token!),
    enabled: Boolean(token && canCreate),
    retry: 0,
  });

  const refreshInvoices = () => {
    void queryClient.invalidateQueries({ queryKey: ['billing-invoices'] });
    void queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createInvoiceApi(token!, {
        customer_id: customerId || customersQuery.data?.items[0]?.id || '',
        supply_scope: supplyScope,
        billing_mode: 'STANDARD_NEW_JEWELLERY',
        items: [
          {
            description: desc.trim(),
            purity_karat: karat,
            gold_weight_g: weightG,
            wastage_g: '0.000',
            applicable_rate_per_gram_inr: ratePerG,
            rate_status: 'MANUAL',
            making_charge_type: 'PERCENTAGE',
            making_charge_value: makingPct || '0',
            other_charges_inr: '0.00',
            stone_value_inr: '0.00',
          },
        ],
        discount_inr: canDiscountOrRefund ? discountInr || '0.00' : '0.00',
        exchange_credit_inr: exchangeCreditInr || '0.00',
      }),
    onSuccess: (inv) => {
      setShowCreate(false);
      setSelectedInvoice(inv);
      setErrorMsg(null);
      refreshInvoices();
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Invoice creation failed'),
  });

  const paymentMutation = useMutation({
    mutationFn: (invId: string) =>
      recordInvoicePaymentApi(
        token!,
        invId,
        {
          payment_method: payMethod,
          amount_inr: payAmount,
          reference_note: payNote.trim() || undefined,
        },
        makeIdempotencyKey('pay')
      ),
    onSuccess: (updated) => {
      setSelectedInvoice(updated);
      setErrorMsg(null);
      refreshInvoices();
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Payment recording failed'),
  });

  const refundMutation = useMutation({
    mutationFn: (invId: string) =>
      recordInvoiceRefundApi(
        token!,
        invId,
        {
          payment_method: payMethod,
          amount_inr: refundAmount,
          reason: refundReason.trim(),
        },
        makeIdempotencyKey('ref')
      ),
    onSuccess: (updated) => {
      setSelectedInvoice(updated);
      setErrorMsg(null);
      refreshInvoices();
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Refund failed'),
  });

  const invoices = invoicesQuery.data?.items || [];
  const customers = customersQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="no-print hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">BILLING, PAYMENTS &amp; REFUNDS</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Authoritative <span className="italic text-[#e7cc78]">POS Billing.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Server-computed GST invoices, idempotent partial payments, and owner/manager-authorized refunds.
          </p>
        </div>
        {canCreate && (
          <Button onClick={() => setShowCreate((v) => !v)}>
            <Plus size={14} /> {showCreate ? 'Close' : 'Issue Invoice'}
          </Button>
        )}
      </section>

      {errorMsg && (
        <div className="no-print rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          {errorMsg}
        </div>
      )}

      {showCreate && canCreate && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!customers.length && !customerId) {
              setErrorMsg('Create a customer on the Customers page first.');
              return;
            }
            createMutation.mutate();
          }}
          className="no-print atelier-surface space-y-4 p-6"
        >
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="eyebrow mb-1 block">CUSTOMER</label>
              <select
                className="atelier-input"
                value={customerId || customers[0]?.id || ''}
                onChange={(e) => setCustomerId(e.target.value)}
                required
              >
                {customers.length === 0 && <option value="">No customers yet</option>}
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.display_name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1 block">ITEM DESCRIPTION</label>
              <input className="atelier-input" value={desc} onChange={(e) => setDesc(e.target.value)} required />
            </div>
            <div>
              <label className="eyebrow mb-1 block">SUPPLY SCOPE</label>
              <select className="atelier-input" value={supplyScope} onChange={(e) => setSupplyScope(e.target.value as typeof supplyScope)}>
                <option value="INTRA_STATE">Intra-State (CGST + SGST)</option>
                <option value="INTER_STATE">Inter-State (IGST)</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-6">
            <div>
              <label className="eyebrow mb-1 block">KARAT</label>
              <select className="atelier-input" value={karat} onChange={(e) => setKarat(e.target.value as typeof karat)}>
                <option value="24K">24K</option>
                <option value="22K">22K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
                <option value="9K">9K</option>
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1 block">WEIGHT (G)</label>
              <input type="number" step="0.001" className="atelier-input" value={weightG} onChange={(e) => setWeightG(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">RATE (₹/G)</label>
              <input type="number" step="0.01" className="atelier-input" value={ratePerG} onChange={(e) => setRatePerG(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">MAKING (%)</label>
              <input type="number" step="0.1" className="atelier-input" value={makingPct} onChange={(e) => setMakingPct(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">EXCHANGE CREDIT</label>
              <input type="number" step="0.01" className="atelier-input" value={exchangeCreditInr} onChange={(e) => setExchangeCreditInr(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">DISCOUNT (OWNER/MGR)</label>
              <input
                type="number"
                step="0.01"
                disabled={!canDiscountOrRefund}
                className="atelier-input"
                value={discountInr}
                onChange={(e) => setDiscountInr(e.target.value)}
              />
            </div>
          </div>

          <div className="flex justify-end">
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Calculating & Issuing...' : 'Issue Invoice'}
            </Button>
          </div>
        </form>
      )}

      <div className="grid gap-8 xl:grid-cols-[1.15fr_0.85fr]">
        {/* Invoice List */}
        <div className="no-print atelier-surface overflow-hidden">
          <div className="hairline-b px-6 py-4 font-editorial text-[20px] font-medium text-[#f5f3ee]">
            Invoices ({invoices.length})
          </div>
          {invoicesQuery.isLoading ? (
            <div className="p-6 text-[12px] text-[#98938a]">Loading invoices...</div>
          ) : invoices.length === 0 ? (
            <div className="p-6 text-[12px] text-[#98938a]">No invoices issued yet.</div>
          ) : (
            <div className="divide-y divide-white/[0.06]">
              {invoices.map((inv) => (
                <button
                  key={inv.id}
                  type="button"
                  onClick={() => setSelectedInvoice(inv)}
                  className={`w-full text-left p-5 transition hover:bg-white/[0.03] ${
                    selectedInvoice?.id === inv.id ? 'bg-[#d4af37]/10' : ''
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="mono text-[12px] font-medium text-[#e7cc78]">{inv.invoice_number}</span>
                    <Pill tone={inv.status === 'PAID' ? 'forest' : inv.status === 'REFUNDED' ? 'oxblood' : 'gold'}>
                      {inv.status}
                    </Pill>
                  </div>
                  <div className="mt-2 flex justify-between text-[12px]">
                    <span className="text-[#98938a]">Net Payable: {formatINR(Number(inv.net_payable_inr), 2)}</span>
                    <span className="tabular-nums text-[#f4a5b4]">
                      Balance: {formatINR(Number(inv.outstanding_balance_inr), 2)}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Selected Invoice Detail + Payments/Refunds */}
        <div className="space-y-5">
          {!selectedInvoice ? (
            <div className="atelier-surface p-8 text-center text-[12px] text-[#98938a]">
              Select an invoice to view its GST breakdown, record partial payments, or issue a refund.
            </div>
          ) : (
            <>
              <div className="archival-sheet p-6 space-y-4">
                <div className="flex items-center justify-between border-b border-[#d8cfc0] pb-3">
                  <div>
                    <div className="mono text-[10px] uppercase text-[#9a7b3e]">{selectedInvoice.invoice_number}</div>
                    <div className="font-editorial text-[24px] font-semibold">Tax Invoice Summary</div>
                    <div className="text-[10px] text-[#6e685f]">{selectedInvoice.gst_policy_version}</div>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => window.print()}
                    className="no-print border-[#18181b]/20 text-[#18181b]"
                  >
                    <Printer size={13} /> Print
                  </Button>
                </div>

                <div className="space-y-1.5 text-[12px]">
                  <div className="flex justify-between">
                    <span className="text-[#6e685f]">Subtotal</span>
                    <b className="tabular-nums">{formatINR(Number(selectedInvoice.subtotal_inr), 2)}</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#6e685f]">Discount</span>
                    <b className="tabular-nums">−{formatINR(Number(selectedInvoice.discount_inr), 2)}</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#6e685f]">
                      GST ({selectedInvoice.supply_scope === 'INTRA_STATE' ? 'CGST + SGST' : 'IGST'})
                    </span>
                    <b className="tabular-nums">{formatINR(Number(selectedInvoice.gst_total_inr), 2)}</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#6e685f]">Exchange Credit</span>
                    <b className="tabular-nums">−{formatINR(Number(selectedInvoice.exchange_credit_inr), 2)}</b>
                  </div>
                  <div className="flex justify-between border-t border-[#d8cfc0] pt-2 text-[14px]">
                    <b>Net Payable</b>
                    <b className="tabular-nums text-[#6b2737]">{formatINR(Number(selectedInvoice.net_payable_inr), 2)}</b>
                  </div>
                  <div className="flex justify-between text-[12px]">
                    <span className="text-[#6e685f]">Paid / Refunded</span>
                    <b className="tabular-nums">
                      {formatINR(Number(selectedInvoice.paid_amount_inr), 2)} /{' '}
                      {formatINR(Number(selectedInvoice.refunded_amount_inr), 2)}
                    </b>
                  </div>
                  <div className="flex justify-between text-[12px]">
                    <span className="text-[#6e685f]">Outstanding Balance</span>
                    <b className="tabular-nums">{formatINR(Number(selectedInvoice.outstanding_balance_inr), 2)}</b>
                  </div>
                </div>
              </div>

              {canCreate && Number(selectedInvoice.outstanding_balance_inr) > 0 && (
                <div className="no-print atelier-surface space-y-3 p-5">
                  <div className="flex items-center gap-2 text-[13px] font-medium text-[#e7cc78]">
                    <CreditCard size={14} /> Record Payment (Idempotent)
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <select className="atelier-input py-1.5 text-[12px]" value={payMethod} onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}>
                      <option value="UPI_RECORDED">UPI</option>
                      <option value="CASH">Cash</option>
                      <option value="CARD_RECORDED">Card</option>
                      <option value="BANK_TRANSFER">Bank Transfer</option>
                      <option value="CHEQUE">Cheque</option>
                    </select>
                    <input
                      type="number"
                      step="0.01"
                      className="atelier-input py-1.5 text-[12px]"
                      value={payAmount}
                      onChange={(e) => setPayAmount(e.target.value)}
                      placeholder="Amount (INR)"
                    />
                  </div>
                  <input
                    className="atelier-input py-1.5 text-[12px]"
                    value={payNote}
                    onChange={(e) => setPayNote(e.target.value)}
                    placeholder="Reference note (optional)"
                  />
                  <Button
                    size="sm"
                    disabled={paymentMutation.isPending}
                    onClick={() => paymentMutation.mutate(selectedInvoice.id)}
                  >
                    {paymentMutation.isPending ? 'Recording...' : 'Record Payment'}
                  </Button>
                </div>
              )}

              {canDiscountOrRefund &&
                Number(selectedInvoice.paid_amount_inr) - Number(selectedInvoice.refunded_amount_inr) > 0 && (
                  <div className="no-print atelier-surface space-y-3 p-5 border-[#d65c74]/25">
                    <div className="flex items-center gap-2 text-[13px] font-medium text-[#f4a5b4]">
                      <RotateCcw size={14} /> Authorize Refund (Owner / Manager)
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <input
                        type="number"
                        step="0.01"
                        className="atelier-input py-1.5 text-[12px]"
                        value={refundAmount}
                        onChange={(e) => setRefundAmount(e.target.value)}
                      />
                      <input
                        className="atelier-input py-1.5 text-[12px]"
                        value={refundReason}
                        onChange={(e) => setRefundReason(e.target.value)}
                        placeholder="Refund reason"
                      />
                    </div>
                    <Button
                      size="sm"
                      variant="oxblood"
                      disabled={refundMutation.isPending}
                      onClick={() => refundMutation.mutate(selectedInvoice.id)}
                    >
                      {refundMutation.isPending ? 'Processing...' : 'Authorize Refund'}
                    </Button>
                  </div>
                )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
