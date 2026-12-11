'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Award, CheckCircle2, Plus, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { createInventoryItemApi, fetchInventory, patchInventoryStatusApi } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { validateHuidFormat } from '@/lib/demo-store';
import { InventoryLifecycle } from '@/lib/types';
import { formatGrams } from '@/lib/utils';

export default function AtelierInventoryPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = ['owner', 'manager', 'staff'].includes(role);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [purityFilter, setPurityFilter] = useState<string>('ALL');
  const [showAdd, setShowAdd] = useState(false);

  const [sku, setSku] = useState('');
  const [name, setName] = useState('');
  const [category, setCategory] = useState('Necklace');
  const [karat, setKarat] = useState<'24K' | '22K' | '18K' | '14K' | '9K'>('22K');
  const [grossWeight, setGrossWeight] = useState('15.500');
  const [stoneWeight, setStoneWeight] = useState('0.000');
  const [huid, setHuid] = useState('');
  const [location, setLocation] = useState('Showroom Tray B1');
  const [formError, setFormError] = useState<string | null>(null);

  const huidPreview = validateHuidFormat(huid);

  const invQuery = useQuery({
    queryKey: ['inventory', token, search, statusFilter, purityFilter],
    queryFn: () =>
      fetchInventory(token!, {
        search: search.trim() || undefined,
        status: statusFilter,
        karat: purityFilter,
      }),
    enabled: Boolean(token),
    retry: 0,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createInventoryItemApi(token!, {
        sku: sku.trim().toUpperCase(),
        name: name.trim(),
        category,
        metal_type: 'GOLD',
        purity_karat: karat,
        gross_weight_g: grossWeight,
        stone_weight_g: stoneWeight || '0',
        huid: huid.trim() || null,
        supplier: 'Store Stock Entry',
        location: location.trim() || 'Main Vault',
        lifecycle_status: 'IN_STOCK',
      }),
    onSuccess: () => {
      setSku('');
      setName('');
      setHuid('');
      setShowAdd(false);
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard-inventory'] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : 'Failed to create item'),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, nextStatus }: { id: string; nextStatus: InventoryLifecycle }) =>
      patchInventoryStatusApi(token!, id, {
        lifecycle_status: nextStatus,
        note: `Updated to ${nextStatus}`,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard-inventory'] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : 'Status transition failed'),
  });

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const gross = Number(grossWeight);
    const stone = Number(stoneWeight);
    if (!name.trim() || !sku.trim()) {
      setFormError('SKU and item name are required.');
      return;
    }
    if (gross <= 0 || stone < 0 || stone >= gross) {
      setFormError('Net gold weight must be positive and stone weight must be less than gross weight.');
      return;
    }
    if (huid.trim() && !huidPreview.valid) {
      setFormError('HUID must be exactly 6 uppercase alphanumeric characters (A-Z, 0-9), or leave blank.');
      return;
    }
    createMutation.mutate();
  };

  const items = invQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">INVENTORY &amp; PASSPORTS · MODULE C</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Ornament <span className="italic text-[#e7cc78]">Custody.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Track every SKU across vault, karigar, and showroom states. HUID checks validate 6-character syntax only
            without claiming external BIS verification.
          </p>
        </div>
        {canMutate && (
          <Button onClick={() => setShowAdd((v) => !v)}>
            <Plus size={14} /> {showAdd ? 'Close Form' : 'Register Ornament'}
          </Button>
        )}
      </section>

      {showAdd && canMutate && (
        <form onSubmit={handleAdd} className="atelier-surface space-y-5 p-6">
          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="eyebrow mb-1.5 block">SKU</label>
              <input className="atelier-input" value={sku} onChange={(e) => setSku(e.target.value)} placeholder="SKU-22K-0199" />
            </div>
            <div className="sm:col-span-2">
              <label className="eyebrow mb-1.5 block">ORNAMENT NAME</label>
              <input className="atelier-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Kundan Choker" />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">CATEGORY</label>
              <select className="atelier-input" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option>Necklace</option>
                <option>Bangles</option>
                <option>Chain</option>
                <option>Earrings</option>
                <option>Ring</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-5">
            <div>
              <label className="eyebrow mb-1.5 block">KARAT</label>
              <select className="atelier-input" value={karat} onChange={(e) => setKarat(e.target.value as typeof karat)}>
                <option value="24K">24K</option>
                <option value="22K">22K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
                <option value="9K">9K</option>
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">GROSS (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={grossWeight} onChange={(e) => setGrossWeight(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">STONE (G)</label>
              <input type="number" step="0.001" className="atelier-input tabular-nums" value={stoneWeight} onChange={(e) => setStoneWeight(e.target.value)} />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">HUID (6 CHAR)</label>
              <input className="atelier-input mono uppercase" maxLength={6} value={huid} onChange={(e) => setHuid(e.target.value.toUpperCase())} placeholder="8A9120" />
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">LOCATION</label>
              <input className="atelier-input" value={location} onChange={(e) => setLocation(e.target.value)} />
            </div>
          </div>

          {huid.trim() && (
            <div className="flex items-center gap-2 text-[11px] text-[#d8d4cc]">
              {huidPreview.valid ? (
                <>
                  <CheckCircle2 size={13} className="text-[#7be0b1]" /> HUID syntax valid (local format check only, not BIS API).
                </>
              ) : (
                <>
                  <AlertCircle size={13} className="text-[#f4a5b4]" /> Must be 6 alphanumeric characters.
                </>
              )}
            </div>
          )}

          {formError && (
            <div className="rounded-lg border border-[#d65c74]/40 bg-[#441320]/60 p-3 text-[12px] text-[#f4a5b4]">
              {formError}
            </div>
          )}

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowAdd(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Saving...' : 'Save to Inventory'}
            </Button>
          </div>
        </form>
      )}

      {/* Filters */}
      <div className="atelier-surface flex flex-wrap items-center gap-3 p-4">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#7f7a72]" />
          <input
            className="atelier-input pl-9"
            placeholder="Search SKU, name, HUID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="atelier-input w-auto" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="ALL">All Statuses</option>
          <option value="IN_STOCK">IN STOCK</option>
          <option value="AT_KARIGAR">AT KARIGAR</option>
          <option value="UNDER_REPAIR">UNDER REPAIR</option>
          <option value="SOLD">SOLD</option>
          <option value="MELTED">MELTED</option>
        </select>
        <select className="atelier-input w-auto" value={purityFilter} onChange={(e) => setPurityFilter(e.target.value)}>
          <option value="ALL">All Purities</option>
          <option value="24K">24K</option>
          <option value="22K">22K</option>
          <option value="18K">18K</option>
          <option value="14K">14K</option>
          <option value="9K">9K</option>
        </select>
      </div>

      {/* Inventory Table */}
      <div className="atelier-surface overflow-hidden">
        <div className="overflow-x-auto">
          {invQuery.isLoading ? (
            <div className="p-6 text-[12px] text-[#98938a]">Loading store inventory...</div>
          ) : items.length === 0 ? (
            <div className="p-6 text-[12px] text-[#98938a]">No inventory items match your filters.</div>
          ) : (
            <table className="w-full min-w-[720px] text-left text-[12px]">
              <thead className="bg-white/[0.02] text-[10px] uppercase tracking-wider text-[#8f8a81]">
                <tr>
                  <th className="px-6 py-3">SKU &amp; Item</th>
                  <th className="px-4 py-3">Purity</th>
                  <th className="px-4 py-3">Net Weight</th>
                  <th className="px-4 py-3">HUID</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-6 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-t border-white/[0.06] hover:bg-white/[0.02]">
                    <td className="px-6 py-4">
                      <div className="mono text-[10px] text-[#e7cc78]">{item.sku}</div>
                      <div className="font-medium text-[#f5f3ee]">{item.name}</div>
                      <div className="text-[11px] text-[#8f8a81]">{item.location}</div>
                    </td>
                    <td className="px-4 py-4 font-medium">{item.purity_karat}</td>
                    <td className="tabular-nums px-4 py-4 text-[#e7cc78]">
                      {formatGrams(Number(item.net_weight_g))}
                    </td>
                    <td className="mono px-4 py-4 text-[11px]">
                      <div>{item.huid || '—'}</div>
                      <div className="text-[9px] text-[#8f8a81]">{item.huid_status}</div>
                    </td>
                    <td className="px-4 py-4">
                      <Pill tone={item.lifecycle_status === 'IN_STOCK' ? 'forest' : 'gold'}>
                        {item.lifecycle_status.replace('_', ' ')}
                      </Pill>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={`/passport/${item.id}`}
                          className="inline-flex items-center gap-1 text-[11px] text-[#e7cc78] hover:underline"
                        >
                          <Award size={12} /> Passport
                        </Link>
                        {canMutate && item.lifecycle_status === 'IN_STOCK' && (
                          <button
                            type="button"
                            onClick={() =>
                              statusMutation.mutate({ id: item.id, nextStatus: 'UNDER_REPAIR' })
                            }
                            className="text-[11px] text-[#98938a] hover:text-white underline"
                          >
                            Mark Repair
                          </button>
                        )}
                        {canMutate && item.lifecycle_status === 'UNDER_REPAIR' && (
                          <button
                            type="button"
                            onClick={() =>
                              statusMutation.mutate({ id: item.id, nextStatus: 'IN_STOCK' })
                            }
                            className="text-[11px] text-[#7be0b1] hover:underline"
                          >
                            Return to Stock
                          </button>
                        )}
                      </div>
                    </td>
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
