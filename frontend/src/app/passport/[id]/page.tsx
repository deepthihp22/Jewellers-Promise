'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Award, Printer, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { fetchInventory } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { formatGrams } from '@/lib/utils';

const OrnamentShowcase3D = dynamic(() => import('@/components/three/OrnamentShowcase3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[240px] w-full items-center justify-center rounded-xl border border-white/[0.08] bg-[#0b0b0e] font-mono text-[10px] uppercase text-[#98938a]">
      Loading 3D Showcase...
    </div>
  ),
});

export default function DigitalGoldPassportDetailPage() {
  const params = useParams<{ id: string }>();
  const { token } = useAuth();

  const invQuery = useQuery({
    queryKey: ['passport-detail-inv', token],
    queryFn: () => fetchInventory(token!),
    enabled: Boolean(token),
    retry: 0,
  });

  const items = invQuery.data?.items || [];
  const item = items.find((i) => i.id === params?.id) || items[0];

  if (invQuery.isLoading) {
    return <div className="atelier-surface p-8 text-[12px] text-[#98938a]">Loading ornament passport...</div>;
  }

  if (!item) {
    return (
      <div className="atelier-surface p-8 text-center">
        <div className="font-editorial text-[22px] font-medium text-[#f5f3ee]">Passport record not found</div>
        <Button variant="secondary" className="mt-4" asChild>
          <Link href="/passport">Return to Passports</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <Button variant="secondary" size="sm" asChild>
          <Link href="/passport">
            <ArrowLeft size={13} /> All Passports
          </Link>
        </Button>
        <Button size="sm" onClick={() => window.print()}>
          <Printer size={13} /> Print Passport
        </Button>
      </div>

      {/* 3D Ornament Showcase */}
      <div className="no-print mx-auto max-w-[920px]">
        <OrnamentShowcase3D
          category={item.category}
          karat={item.purity_karat}
          heightClass="h-[240px]"
          caption={`${item.name} · ${item.purity_karat} (${formatGrams(Number(item.net_weight_g))})`}
        />
      </div>

      {/* Printable Archival Certificate */}
      <article className="archival-sheet mx-auto max-w-[920px] p-8 md:p-12">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#d8cfc0] pb-6">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#9a7b3e]">
              JEWELLERS PROMISE · DIGITAL GOLD PASSPORT
            </div>
            <h1 className="font-editorial mt-2 text-[34px] font-semibold leading-tight text-[#18181b] md:text-[42px]">
              {item.name}
            </h1>
            <div className="mono mt-2 text-[11px] text-[#6e685f]">
              ITEM SKU: {item.sku} · LOCATION: {item.location}
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-[#9a7b3e] bg-[#f8f3e8] text-[#6b2737]">
              <Award size={20} />
            </div>
            <Pill tone={item.lifecycle_status === 'IN_STOCK' ? 'forest' : 'oxblood'}>
              {item.lifecycle_status.replace('_', ' ')}
            </Pill>
          </div>
        </div>

        <div className="grid gap-6 border-b border-[#ddd4c2] py-6 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7c7468]">METAL &amp; PURITY</div>
            <div className="font-editorial mt-1 text-[24px] font-semibold text-[#18181b]">
              {item.purity_karat} {item.metal_type}
            </div>
            <div className="mono text-[10px] text-[#6e685f]">
              Fineness {Number(item.purity_fineness).toFixed(3)}
            </div>
          </div>
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7c7468]">GROSS / STONE</div>
            <div className="font-editorial tabular-nums mt-1 text-[24px] font-semibold text-[#18181b]">
              {formatGrams(Number(item.gross_weight_g))}
            </div>
            <div className="mono text-[10px] text-[#6e685f]">
              Stone: {formatGrams(Number(item.stone_weight_g))}
            </div>
          </div>
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7c7468]">NET GOLD WEIGHT</div>
            <div className="font-editorial tabular-nums mt-1 text-[24px] font-semibold text-[#6b2737]">
              {formatGrams(Number(item.net_weight_g))}
            </div>
          </div>
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7c7468]">HUID SYNTAX</div>
            <div className="mono mt-2 text-[15px] font-semibold text-[#18181b]">{item.huid || 'Not Provided'}</div>
            <div className="mono text-[10px] text-[#6e685f]">{item.huid_status}</div>
          </div>
        </div>

        <div className="mt-6 flex items-start gap-2.5 rounded-lg border border-[#d8cfc0] bg-[#f8f3e8] p-4 text-[11px] text-[#554e44]">
          <ShieldCheck size={16} className="mt-0.5 shrink-0 text-[#9a7b3e]" />
          <span>
            HUID status reflects local 6-character syntax validation only and does not claim external BIS API
            verification unless explicitly verified by an authorised source.
          </span>
        </div>
      </article>
    </div>
  );
}
