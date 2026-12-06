'use client';

import Link from 'next/link';
import { Award, ChevronRight } from 'lucide-react';
import { Pill } from '@/components/ui/pill';
import { useDemoStore } from '@/lib/demo-store';
import { formatGrams } from '@/lib/utils';

export default function DigitalGoldPassportIndexPage() {
  const { inventory } = useDemoStore();

  return (
    <div className="space-y-8">
      <section className="hairline-b pb-5">
        <div className="eyebrow mb-2 text-[#9a7b3e]">DIGITAL GOLD PASSPORT · MODULE C</div>
        <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
          Archival Identity for Every Ornament.
        </h1>
        <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
          Select any tracked ornament below to inspect its engraved Digital Gold Passport, HUID status, custody
          chronology, and QR verification link.
        </p>
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        {inventory.map((item) => (
          <Link
            key={item.id}
            href={`/passport/${item.id}`}
            className="atelier-frame group block p-6 transition-colors hover:border-[#9a7b3e]"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="mono text-[10px] font-medium text-[#9a7b3e]">{item.sku}</div>
                <div className="font-editorial mt-1 text-[23px] font-semibold leading-tight group-hover:text-[#6b2737]">
                  {item.name}
                </div>
              </div>
              <Award size={18} className="shrink-0 text-[#9a7b3e]" />
            </div>

            <div className="mt-4 grid grid-cols-3 gap-3 border-y border-[#e6decb] py-3 text-[12px]">
              <div>
                <div className="eyebrow">PURITY</div>
                <div className="mt-1 font-semibold">{item.purity_karat}</div>
              </div>
              <div>
                <div className="eyebrow">NET GOLD</div>
                <div className="tabular-nums mt-1 font-semibold">{formatGrams(item.net_weight_g)}</div>
              </div>
              <div>
                <div className="eyebrow">HUID</div>
                <div className="mono mt-1 font-semibold">{item.huid || 'None'}</div>
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between text-[11px]">
              <Pill tone={item.lifecycle_status === 'IN_STOCK' ? 'forest' : 'taupe'}>
                {item.lifecycle_status.replace('_', ' ')}
              </Pill>
              <span className="flex items-center gap-1 font-medium text-[#6b2737]">
                Inspect Passport <ChevronRight size={13} />
              </span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
