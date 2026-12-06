'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ArrowLeft, Award, CheckCircle2, Printer, ShieldCheck } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { APP_BASE_URL } from '@/lib/api';
import { useDemoStore } from '@/lib/demo-store';
import { formatGrams } from '@/lib/utils';

export default function DigitalGoldPassportDetailPage() {
  const params = useParams<{ id: string }>();
  const { inventory, receipts } = useDemoStore();
  const item = inventory.find((i) => i.id === params?.id) || inventory[0];
  const sampleToken = receipts[0]?.verification_token || 'demo-token-8841';

  if (!item) {
    return (
      <div className="atelier-surface p-8 text-center">
        <div className="font-editorial text-[22px] font-semibold">Passport record not found</div>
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
            <ArrowLeft size={13} /> All Digital Gold Passports
          </Link>
        </Button>
        <Button variant="secondary" size="sm" onClick={() => window.print()}>
          <Printer size={13} /> Print Archival Passport
        </Button>
      </div>

      {/* Archival Certificate Frame */}
      <article className="atelier-frame mx-auto max-w-[920px] p-8 md:p-12">
        <div className="hairline-b flex flex-wrap items-start justify-between gap-4 pb-6">
          <div>
            <div className="eyebrow text-[#9a7b3e]">MEENA HERITAGE ATELIER · DIGITAL GOLD PASSPORT</div>
            <h1 className="font-editorial mt-2 text-[34px] font-semibold leading-tight md:text-[42px]">
              {item.name}
            </h1>
            <div className="mono mt-2 text-[11px] text-[#6e685f]">
              ITEM ID: {item.sku} · CERTIFICATE REF: CERT-PASS-{item.sku.slice(-4)} · DEMO RECORD
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="flex h-12 w-12 items-center justify-center border border-[#9a7b3e] bg-[#f8f3e8] text-[#6b2737]">
              <Award size={22} />
            </div>
            <Pill tone={item.lifecycle_status === 'IN_STOCK' ? 'forest' : 'oxblood'}>
              {item.lifecycle_status.replace('_', ' ')}
            </Pill>
          </div>
        </div>

        {/* Specifications Grid */}
        <div className="grid gap-6 border-b border-[#ddd4c2] py-6 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <div className="eyebrow">METAL &amp; PURITY</div>
            <div className="font-editorial mt-1 text-[24px] font-semibold">
              {item.purity_karat} {item.metal_type}
            </div>
            <div className="mono text-[10px] text-[#6e685f]">Fineness {item.purity_fineness.toFixed(3)}</div>
          </div>
          <div>
            <div className="eyebrow">GROSS / STONE WEIGHT</div>
            <div className="font-editorial tabular-nums mt-1 text-[24px] font-semibold">
              {formatGrams(item.gross_weight_g)}
            </div>
            <div className="mono text-[10px] text-[#6e685f]">Stone: {formatGrams(item.stone_weight_g)}</div>
          </div>
          <div>
            <div className="eyebrow">NET GOLD WEIGHT</div>
            <div className="font-editorial tabular-nums mt-1 text-[24px] font-semibold text-[#9a7b3e]">
              {formatGrams(item.net_weight_g)}
            </div>
            <div className="mono text-[10px] text-[#6e685f]">Category: {item.category}</div>
          </div>
          <div>
            <div className="eyebrow">HUID RECORD</div>
            <div className="mono mt-1 text-[20px] font-semibold">{item.huid || 'NOT PROVIDED'}</div>
            <div className="mt-1 text-[10px] text-[#6e685f]">
              {item.huid ? 'Format valid · Verify externally in BIS CARE' : 'No HUID recorded'}
            </div>
          </div>
        </div>

        {/* Custody & Provenance + QR Seal */}
        <div className="grid gap-8 pt-6 md:grid-cols-[1.4fr_.6fr]">
          <div>
            <div className="eyebrow mb-3 text-[#9a7b3e]">CUSTODY &amp; EVENT CHRONOLOGY</div>
            <div className="space-y-3">
              {item.history.map((h, idx) => (
                <div key={idx} className="border-l-2 border-[#9a7b3e] pl-3.5">
                  <div className="flex items-center gap-2 text-[11px] font-semibold">
                    <CheckCircle2 size={12} className="text-[#2e5a44]" />
                    <span>
                      {h.from_status ? `${h.from_status} → ${h.to_status}` : `Registered as ${h.to_status}`}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[12px] text-[#554e44]">{h.note}</div>
                  <div className="mono mt-0.5 text-[10px] text-[#7c7468]">
                    {new Date(h.at).toLocaleString()} · Location: {item.location}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-col items-center justify-center border border-[#d8cfc0] bg-[#f6f2e9] p-5 text-center">
            <div className="border border-[#d8cfc0] bg-white p-2.5">
              <QRCodeSVG value={`${APP_BASE_URL}/verify/${sampleToken}`} size={104} level="M" />
            </div>
            <div className="mt-3 flex items-center gap-1.5 text-[11px] font-semibold">
              <ShieldCheck size={13} className="text-[#2e5a44]" /> Verifiable QR Seal
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-[#6e685f]">
              HUID format validation does not constitute external BIS hallmark verification.
            </p>
          </div>
        </div>
      </article>
    </div>
  );
}
