'use client';

import { useState } from 'react';
import Link from 'next/link';
import { AlertCircle, Award, CheckCircle2, Plus, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { useDemoStore, validateHuidFormat } from '@/lib/demo-store';
import { InventoryLifecycle } from '@/lib/types';
import { formatGrams } from '@/lib/utils';

export default function AtelierInventoryPage() {
  const { inventory, addInventoryItem, updateInventoryStatus } = useDemoStore();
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

  const filtered = inventory.filter((item) => {
    const matchesSearch = `${item.name} ${item.sku} ${item.huid || ''} ${item.category}`
      .toLowerCase()
      .includes(search.toLowerCase());
    const matchesStatus = statusFilter === 'ALL' || item.lifecycle_status === statusFilter;
    const matchesPurity = purityFilter === 'ALL' || item.purity_karat === purityFilter;
    return matchesSearch && matchesStatus && matchesPurity;
  });

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const gross = Number(grossWeight);
    const stone = Number(stoneWeight);
    if (!name.trim() || !sku.trim()) {
      setFormError('SKU and item name are required.');
      return;
    }
    if (gross <= 0 || stone < 0 || stone >= gross) {
      setFormError('Net gold weight must be positive and stone weight cannot exceed gross weight.');
      return;
    }
    if (huid.trim() && !huidPreview.valid) {
      setFormError('HUID must be exactly 6 uppercase alphanumeric characters (A-Z, 0-9), or leave blank.');
      return;
    }

    const finenessMap = { '24K': 0.999, '22K': 0.916, '18K': 0.75, '14K': 0.585, '9K': 0.375 };
    await addInventoryItem({
      sku: sku.trim().toUpperCase(),
      name: name.trim(),
      category,
      metal_type: 'GOLD',
      purity_karat: karat,
      purity_fineness: finenessMap[karat],
      gross_weight_g: gross,
      stone_weight_g: stone,
      net_weight_g: Number((gross - stone).toFixed(4)),
      huid: huid.trim() || null,
      supplier: 'Store Stock Entry',
      purchase_cost_inr: null,
      location: location.trim() || 'Main Vault',
      lifecycle_status: 'IN_STOCK',
    });
    setSku('');
    setName('');
    setHuid('');
    setShowAdd(false);
  };

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#9a7b3e]">ATELIER INVENTORY · MODULE C</div>
          <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
            Custody &amp; Provenance Register.
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
            Precision inventory tracking with HUID format validation, lifecycle transitions, and direct links to each
            ornament&apos;s Digital Gold Passport.
          </p>
        </div>
        <Button onClick={() => setShowAdd(!showAdd)}>
          <Plus size={14} /> {showAdd ? 'Close Form' : 'Register Ornament'}
        </Button>
      </section>

      {showAdd && (
        <form onSubmit={handleAdd} className="atelier-frame space-y-4 p-6">
          <div className="font-editorial text-[21px] font-semibold">Register New Stock Entry</div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-[11px] font-medium text-[#554e44]">
              SKU code
              <input className="atelier-input mt-1" required value={sku} onChange={(e) => setSku(e.target.value)} placeholder="SKU-22K-0201" />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Ornament name
              <input className="atelier-input mt-1" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Kemp Temple Haram" />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Category
              <select className="atelier-input mt-1" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="Necklace">Necklace</option>
                <option value="Bangles">Bangles</option>
                <option value="Chain">Chain</option>
                <option value="Pendant">Pendant</option>
                <option value="Ring">Ring</option>
              </select>
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Purity
              <select className="atelier-input mt-1" value={karat} onChange={(e) => setKarat(e.target.value as '24K' | '22K' | '18K' | '14K' | '9K')}>
                <option value="22K">22K</option>
                <option value="24K">24K</option>
                <option value="18K">18K</option>
                <option value="14K">14K</option>
              </select>
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Gross weight (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={grossWeight} onChange={(e) => setGrossWeight(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Stone weight (g)
              <input className="atelier-input tabular-nums mt-1" type="number" step="0.001" value={stoneWeight} onChange={(e) => setStoneWeight(e.target.value)} />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              6-char HUID (optional)
              <input className="atelier-input mono mt-1 uppercase" maxLength={6} value={huid} onChange={(e) => setHuid(e.target.value.toUpperCase())} placeholder="e.g. 8A9301" />
            </label>
            <label className="text-[11px] font-medium text-[#554e44]">
              Vault / Counter location
              <input className="atelier-input mt-1" value={location} onChange={(e) => setLocation(e.target.value)} />
            </label>
          </div>
          {formError && <div className="border border-[#c9a3ad] bg-[#f8eef0] p-2.5 text-[11px] text-[#6b2737]">{formError}</div>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
            <Button type="submit">Save to Register</Button>
          </div>
        </form>
      )}

      <div className="atelier-surface">
        <div className="hairline-b flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <select className="atelier-input w-auto py-1.5 text-[11px]" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
              <option value="ALL">All Lifecycle States</option>
              <option value="IN_STOCK">In Stock</option>
              <option value="AT_KARIGAR">At Karigar</option>
              <option value="UNDER_REPAIR">Under Repair</option>
              <option value="SOLD">Sold</option>
            </select>
            <select className="atelier-input w-auto py-1.5 text-[11px]" value={purityFilter} onChange={(e) => setPurityFilter(e.target.value)} aria-label="Filter by purity">
              <option value="ALL">All Purities</option>
              <option value="24K">24K</option>
              <option value="22K">22K</option>
              <option value="18K">18K</option>
              <option value="14K">14K</option>
            </select>
          </div>
          <div className="relative">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#8c8375]" />
            <input
              className="atelier-input w-[240px] pl-8 py-1.5 text-[12px]"
              placeholder="Search SKU, ornament, HUID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px] text-left">
            <thead className="bg-[#f2ede1] text-[10px] uppercase tracking-wider text-[#6e685f]">
              <tr>
                <th className="px-6 py-3 font-medium">Ornament &amp; SKU</th>
                <th className="px-4 py-3 font-medium">Purity / Net Gold</th>
                <th className="px-4 py-3 font-medium">Location &amp; Scope</th>
                <th className="px-4 py-3 font-medium">Lifecycle</th>
                <th className="px-4 py-3 font-medium">HUID Status</th>
                <th className="px-6 py-3 font-medium">Passport</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((x) => (
                <tr key={x.id} className="border-t border-[#e8e0cf] text-[12px]">
                  <td className="px-6 py-4">
                    <div className="font-medium">{x.name}</div>
                    <div className="mono mt-0.5 text-[10px] text-[#6e685f]">{x.sku} · {x.category}</div>
                  </td>
                  <td className="tabular-nums px-4 py-4">
                    <b>{x.purity_karat}</b> · {formatGrams(x.net_weight_g)}
                  </td>
                  <td className="px-4 py-4 text-[#554e44]">{x.location}</td>
                  <td className="px-4 py-4">
                    <select
                      className="atelier-input w-auto py-1 text-[11px] font-medium"
                      value={x.lifecycle_status}
                      onChange={(e) =>
                        void updateInventoryStatus(x.id, e.target.value as InventoryLifecycle, 'Updated in Atelier Inventory')
                      }
                      aria-label={`Status for ${x.sku}`}
                    >
                      <option value="IN_STOCK">IN_STOCK</option>
                      <option value="AT_KARIGAR">AT_KARIGAR</option>
                      <option value="UNDER_REPAIR">UNDER_REPAIR</option>
                      <option value="SOLD">SOLD</option>
                      <option value="MELTED">MELTED</option>
                    </select>
                  </td>
                  <td className="px-4 py-4">
                    {x.huid ? (
                      <div>
                        <span className="mono text-[11px] font-semibold">{x.huid}</span>
                        <div className="flex items-center gap-1 text-[10px] text-[#2e5a44]">
                          <CheckCircle2 size={10} /> Format Valid (Verify in BIS CARE)
                        </div>
                      </div>
                    ) : (
                      <Pill tone="neutral">NOT PROVIDED</Pill>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <Link href={`/passport/${x.id}`} className="btn-atelier-outline py-1 px-2.5 text-[11px]">
                      <Award size={11} /> Passport
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!filtered.length && (
            <div className="p-8 text-center text-[12px] text-[#6e685f]">No ornaments match your search or filter.</div>
          )}
        </div>
      </div>

      <div className="flex items-start gap-2 border border-[#d8cfc0] bg-[#fbf9f4] p-4 text-[11px] text-[#554e44]">
        <AlertCircle size={14} className="mt-0.5 shrink-0 text-[#9a7b3e]" />
        <span>
          <b>HUID Verification Boundary:</b> 6-character alphanumeric checks validate format only. External BIS
          authenticity requires an authorized BIS CARE verification source.
        </span>
      </div>
    </div>
  );
}
