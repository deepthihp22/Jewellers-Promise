'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { Award, ChevronRight } from 'lucide-react';
import { Pill } from '@/components/ui/pill';
import { fetchInventory } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { formatGrams } from '@/lib/utils';

const OrnamentShowcase3D = dynamic(() => import('@/components/three/OrnamentShowcase3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[155px] w-full items-center justify-center rounded-xl border border-white/[0.08] bg-[#0b0b0e] font-mono text-[10px] uppercase text-[#98938a]">
      Loading 3D...
    </div>
  ),
});

export default function DigitalGoldPassportIndexPage() {
  const { token } = useAuth();
  const invQuery = useQuery({
    queryKey: ['passport-inventory', token],
    queryFn: () => fetchInventory(token!),
    enabled: Boolean(token),
    retry: 0,
  });

  const items = invQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b pb-5">
        <div className="eyebrow mb-2 text-[#e7cc78]">DIGITAL GOLD PASSPORT · MODULE C</div>
        <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
          Identity for <span className="italic text-[#e7cc78]">Every Ornament.</span>
        </h1>
        <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
          Select an ornament from store inventory to inspect its 3D showcase, Digital Gold Passport, and HUID status.
        </p>
      </section>

      {invQuery.isLoading ? (
        <div className="atelier-surface p-8 text-[12px] text-[#98938a]">Loading inventory passports...</div>
      ) : items.length === 0 ? (
        <div className="atelier-surface p-8 text-[12px] text-[#98938a]">No ornaments registered in inventory yet.</div>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {items.map((item) => (
            <div key={item.id} className="atelier-surface group flex flex-col justify-between gap-4 p-6 transition hover:border-[#d4af37]/40">
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="mono text-[10px] font-medium text-[#e7cc78]">{item.sku}</div>
                    <div className="font-editorial mt-1 text-[24px] font-medium leading-tight text-[#f5f3ee]">
                      {item.name}
                    </div>
                  </div>
                  <Award size={18} className="shrink-0 text-[#e7cc78]" />
                </div>

                <OrnamentShowcase3D
                  category={item.category}
                  karat={item.purity_karat}
                  heightClass="h-[155px]"
                  caption={`${item.purity_karat} · ${item.category}`}
                />

                <div className="grid grid-cols-3 gap-3 border-y border-white/[0.08] py-3 text-[12px]">
                  <div>
                    <div className="eyebrow">PURITY</div>
                    <div className="mt-1 font-medium text-[#f5f3ee]">{item.purity_karat}</div>
                  </div>
                  <div>
                    <div className="eyebrow">NET GOLD</div>
                    <div className="tabular-nums mt-1 font-medium text-[#e7cc78]">
                      {formatGrams(Number(item.net_weight_g))}
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow">HUID</div>
                    <div className="mono mt-1 font-medium text-[#f5f3ee]">{item.huid || 'None'}</div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px]">
                <Pill tone={item.lifecycle_status === 'IN_STOCK' ? 'forest' : 'gold'}>
                  {item.lifecycle_status.replace('_', ' ')}
                </Pill>
                <Link
                  href={`/passport/${item.id}`}
                  className="inline-flex items-center gap-1 font-medium text-[#e7cc78] hover:underline"
                >
                  Inspect Passport <ChevronRight size={13} />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
