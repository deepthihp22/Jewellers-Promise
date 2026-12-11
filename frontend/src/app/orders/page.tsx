'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, ClipboardList, Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { createOrderApi, fetchCustomers, fetchOrders, updateOrderApi } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { OrderStatus } from '@/lib/types';
import { formatGrams, formatINR } from '@/lib/utils';

const NEXT_TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  DRAFT: ['CONFIRMED', 'CANCELLED'],
  CONFIRMED: ['IN_PRODUCTION', 'CANCELLED'],
  IN_PRODUCTION: ['READY', 'CANCELLED'],
  READY: ['COMPLETED', 'CANCELLED'],
  COMPLETED: [],
  CANCELLED: [],
};

export default function OrdersPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = ['owner', 'manager', 'staff'].includes(role);

  const [statusFilter, setStatusFilter] = useState('ALL');
  const [showCreate, setShowCreate] = useState(false);
  const [customerId, setCustomerId] = useState('');
  const [title, setTitle] = useState('Custom 22K Bridal Haram');
  const [karat, setKarat] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [estWeight, setEstWeight] = useState('42.500');
  const [wastage, setWastage] = useState('1.500');
  const [quotedRate, setQuotedRate] = useState('7200.00');
  const [confirmNow, setConfirmNow] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const ordersQuery = useQuery({
    queryKey: ['orders', token, statusFilter],
    queryFn: () => fetchOrders(token!, { status: statusFilter }),
    enabled: Boolean(token && ['owner', 'manager', 'staff', 'auditor'].includes(role)),
    retry: 0,
  });

  const customersQuery = useQuery({
    queryKey: ['orders-customers', token],
    queryFn: () => fetchCustomers(token!),
    enabled: Boolean(token && canMutate),
    retry: 0,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createOrderApi(token!, {
        customer_id: customerId || customersQuery.data?.items[0]?.id || '',
        title: title.trim(),
        metal_type: 'GOLD',
        purity_karat: karat,
        estimated_weight_g: estWeight,
        wastage_allowance_g: wastage || '0',
        quoted_rate_per_gram_inr: quotedRate,
        confirm_immediately: confirmNow,
      }),
    onSuccess: () => {
      setShowCreate(false);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Failed to create order'),
  });

  const transitionMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: OrderStatus }) =>
      updateOrderApi(token!, id, { status, note: `Transitioned to ${status}` }),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Order transition failed'),
  });

  const orders = ordersQuery.data?.items || [];
  const customers = customersQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">CUSTOM ORDERS · LIFECYCLE</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Bespoke <span className="italic text-[#e7cc78]">Orders.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Track customer orders from draft through confirmation, production, ready-for-pickup, and completion.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="atelier-input w-auto py-1.5 text-[12px]"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="ALL">All Statuses</option>
            <option value="DRAFT">DRAFT</option>
            <option value="CONFIRMED">CONFIRMED</option>
            <option value="IN_PRODUCTION">IN PRODUCTION</option>
            <option value="READY">READY</option>
            <option value="COMPLETED">COMPLETED</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>
          {canMutate && (
            <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
              <Plus size={13} /> {showCreate ? 'Close' : 'New Order'}
            </Button>
          )}
        </div>
      </section>

      {errorMsg && (
        <div className="rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          {errorMsg}
        </div>
      )}

      {showCreate && canMutate && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!customers.length && !customerId) {
              setErrorMsg('Create a customer on the Customers page first.');
              return;
            }
            createMutation.mutate();
          }}
          className="atelier-surface space-y-4 p-6"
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
                    {c.display_name} ({c.phone_masked || 'No phone'})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1 block">ORDER TITLE</label>
              <input className="atelier-input" value={title} onChange={(e) => setTitle(e.target.value)} required />
            </div>
            <div>
              <label className="eyebrow mb-1 block">PURITY</label>
              <select className="atelier-input" value={karat} onChange={(e) => setKarat(e.target.value as typeof karat)}>
                <option value="24K">24K</option>
                <option value="22K">22K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
                <option value="9K">9K</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="eyebrow mb-1 block">EST. WEIGHT (G)</label>
              <input type="number" step="0.001" className="atelier-input" value={estWeight} onChange={(e) => setEstWeight(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">WASTAGE ALLOW. (G)</label>
              <input type="number" step="0.001" className="atelier-input" value={wastage} onChange={(e) => setWastage(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1 block">QUOTED RATE (₹/G)</label>
              <input type="number" step="0.01" className="atelier-input" value={quotedRate} onChange={(e) => setQuotedRate(e.target.value)} />
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-[12px] text-[#f5f3ee]">
                <input type="checkbox" checked={confirmNow} onChange={(e) => setConfirmNow(e.target.checked)} className="accent-[#d4af37]" />
                Confirm immediately
              </label>
            </div>
          </div>

          <div className="flex justify-end">
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Creating...' : 'Create Order'}
            </Button>
          </div>
        </form>
      )}

      {ordersQuery.isLoading ? (
        <div className="atelier-surface p-6 text-[12px] text-[#98938a]">Loading orders...</div>
      ) : orders.length === 0 ? (
        <div className="atelier-surface p-6 text-[12px] text-[#98938a]">No orders found.</div>
      ) : (
        <div className="space-y-4">
          {orders.map((ord) => {
            const nextStates = NEXT_TRANSITIONS[ord.status] || [];
            return (
              <div key={ord.id} className="atelier-surface flex flex-wrap items-center justify-between gap-4 p-6">
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5">
                    <ClipboardList size={14} className="text-[#e7cc78]" />
                    <span className="mono text-[12px] font-medium text-[#e7cc78]">{ord.order_code}</span>
                    <Pill tone={ord.status === 'COMPLETED' ? 'forest' : ord.status === 'CANCELLED' ? 'oxblood' : 'gold'}>
                      {ord.status.replace('_', ' ')}
                    </Pill>
                  </div>
                  <div className="font-editorial text-[22px] font-medium text-[#f5f3ee]">{ord.title}</div>
                  <div className="text-[12px] text-[#98938a]">
                    {ord.purity_karat} {ord.metal_type} · Est. {formatGrams(Number(ord.estimated_weight_g))} · Quoted{' '}
                    {formatINR(Number(ord.quoted_rate_per_gram_inr), 2)}/g
                  </div>
                </div>

                {canMutate && nextStates.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {nextStates.map((st) => (
                      <Button
                        key={st}
                        size="sm"
                        variant={st === 'CANCELLED' ? 'oxblood' : 'secondary'}
                        onClick={() => transitionMutation.mutate({ id: ord.id, status: st })}
                        disabled={transitionMutation.isPending}
                      >
                        <ArrowRight size={12} /> {st.replace('_', ' ')}
                      </Button>
                    ))}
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
