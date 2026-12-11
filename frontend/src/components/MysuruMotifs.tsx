'use client';

import { useState } from 'react';
import { Crown, Flame, Gem, Landmark, Sparkles } from 'lucide-react';

export function RoyalCrestEmblem({ className = 'h-9 w-9' }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="mysuruGold" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F6E29C" />
          <stop offset="50%" stopColor="#D4AF37" />
          <stop offset="100%" stopColor="#9A7220" />
        </linearGradient>
      </defs>
      {/* Outer Cusped Palace Halo */}
      <circle cx="32" cy="32" r="28" stroke="url(#mysuruGold)" strokeWidth="1.2" strokeOpacity="0.55" />
      <path
        d="M32 6C35 11 40 12 44 10C43 15 46 19 51 20C48 24 49 29 53 32C49 35 48 40 51 44C46 45 43 49 44 54C40 52 35 53 32 58C29 53 24 52 20 54C21 49 18 45 13 44C16 40 15 35 11 32C15 29 16 24 13 20C18 19 21 15 20 10C24 12 29 11 32 6Z"
        stroke="url(#mysuruGold)"
        strokeWidth="1.2"
        fill="rgba(212,175,55,0.06)"
      />
      {/* Symmetrical Lotus & Crown Crest */}
      <path
        d="M32 15L36.5 23L45 21L40 29L46 35L36 37L32 47L28 37L18 35L24 29L19 21L27.5 23L32 15Z"
        stroke="url(#mysuruGold)"
        strokeWidth="1.4"
        fill="rgba(212,175,55,0.18)"
      />
      <circle cx="32" cy="31" r="4.2" fill="#8C233A" stroke="#F6E29C" strokeWidth="1.2" />
      <path d="M22 49H42" stroke="url(#mysuruGold)" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function PalaceArchDivider({ label }: { label?: string }) {
  return (
    <div className="relative flex items-center justify-center py-2" aria-hidden="true">
      <div className="h-px flex-1 bg-gradient-to-r from-transparent via-[#d4af37]/40 to-[#d4af37]/70" />
      <div className="mx-3 flex items-center gap-2">
        <svg width="26" height="14" viewBox="0 0 26 14" fill="none">
          <path
            d="M1 13C4 13 5 9 7 7C9 5 11 2 13 1C15 2 17 5 19 7C21 9 22 13 25 13"
            stroke="#D4AF37"
            strokeWidth="1.2"
          />
          <circle cx="13" cy="8.5" r="2" fill="#D4AF37" />
        </svg>
        {label && <span className="eyebrow text-[#e6c667]">{label}</span>}
      </div>
      <div className="h-px flex-1 bg-gradient-to-l from-transparent via-[#d4af37]/40 to-[#d4af37]/70" />
    </div>
  );
}

const HERITAGE_PILLARS = [
  {
    id: 'amba-vilas',
    title: 'Amba Vilas & Dasara Illumination',
    kannada: 'ಅಂಬಾ ವಿಲಾಸ ಅರಮನೆ · ದಸರಾ ದೀಪಾಲಂಕಾರ',
    icon: Landmark,
    tag: 'Indo-Saracenic Architecture',
    summary:
      'Inspired by the scalloped Mehrab arches, carved rosewood Durbar Hall, and evening golden illumination of Mysuru Palace—framing every ledger and valuation with royal dignity.',
    craftNote: 'Signature Palette: Durbar Crimson, Sandalwood Teak & 24K Temple Gold',
  },
  {
    id: 'ambari-stewardship',
    title: 'Golden Ambari & Wadiyar Stewardship',
    kannada: 'ಚಿನ್ನದ ಅಂಬಾರಿ ಪರಂಪರೆ · ನಿಖರ ತೂಕ',
    icon: Crown,
    tag: 'Custody & Mass Conservation',
    summary:
      'Drawing from the centuries-old Mysuru tradition of safeguarding ceremonial gold—our Karigar Works module accounts for every milligram issued, recovered as scrap, and settled.',
    craftNote: 'Custody Standard: Neutral mass-balance review without presumption',
  },
  {
    id: 'nakshi-kemp',
    title: 'Mysore Nakshi, Kemp & HUID Continuity',
    kannada: 'ನಕ್ಷಿ ಕೆತ್ತನೆ ಮತ್ತು ಕೆಂಪು ರತ್ನ ಕಲೆ',
    icon: Gem,
    tag: 'Artisan Craftsmanship',
    summary:
      'From hand-embossed Temple Lakshmi Harams and antique Kemp cabochons to contemporary 3D CAD-to-As-Made Digital Twins, traditional Karnataka artistry meets cryptographic verification.',
    craftNote: 'Inspection Stack: 3D Shape, Volume & Metal Lock + HUID Format Integrity',
  },
];

export function MysuruHeritageChronicle() {
  const [activeId, setActiveId] = useState<string>(HERITAGE_PILLARS[0].id);
  const active = HERITAGE_PILLARS.find((p) => p.id === activeId) || HERITAGE_PILLARS[0];
  const Icon = active.icon;

  return (
    <section className="atelier-frame overflow-hidden p-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#d4af37]/20 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-[#d4af37]/40 bg-[#2a1a1d] text-[#e6c667]">
            <Flame size={18} />
          </div>
          <div>
            <div className="eyebrow text-[#d4af37]">MYSURU PALACE &amp; KARNATAKA TRADITION</div>
            <h2 className="font-editorial text-2xl font-semibold text-[#f5efe4]">
              Heritage of the Royal Durbar · <span className="font-kannada text-lg text-[#e6c667]">ಮೈಸೂರು ಪರಂಪರೆ</span>
            </h2>
          </div>
        </div>
        <div className="flex items-center gap-2 rounded-full border border-[#d4af37]/30 bg-[#1a1114] px-3 py-1 text-[11px] text-[#e6c667]">
          <Sparkles size={12} />
          <span>ಶುದ್ಧತೆ · ನಂಬಿಕೆ · ಪರಂಪರೆ (Purity · Trust · Tradition)</span>
        </div>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[0.95fr_1.35fr]">
        <div className="space-y-2.5">
          {HERITAGE_PILLARS.map((item) => {
            const ItemIcon = item.icon;
            const selected = item.id === active.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveId(item.id)}
                className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition-all ${
                  selected
                    ? 'border-[#d4af37]/60 bg-gradient-to-r from-[#2c1c20] to-[#1a1113] shadow-[0_10px_25px_-12px_rgba(212,175,55,0.45)]'
                    : 'border-[#d4af37]/15 bg-[#120b0d]/70 hover:border-[#d4af37]/35 hover:bg-[#1c1315]'
                }`}
              >
                <div
                  className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${
                    selected
                      ? 'border-[#e6c667]/60 bg-[#d4af37]/20 text-[#f3dc93]'
                      : 'border-[#d4af37]/20 bg-[#1c1315] text-[#b0a390]'
                  }`}
                >
                  <ItemIcon size={15} />
                </div>
                <div>
                  <div className="text-[13px] font-semibold text-[#f5efe4]">{item.title}</div>
                  <div className="font-kannada mt-0.5 text-[11px] text-[#d4af37]/90">{item.kannada}</div>
                </div>
              </button>
            );
          })}
        </div>

        <div className="relative flex flex-col justify-between rounded-xl border border-[#d4af37]/30 bg-gradient-to-br from-[#231418] via-[#170e11] to-[#10090b] p-6">
          <div className="pointer-events-none absolute right-4 top-4 opacity-15">
            <RoyalCrestEmblem className="h-24 w-24" />
          </div>
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-[#d4af37]/35 bg-[#d4af37]/10 px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[#ecd078]">
              <Icon size={11} />
              {active.tag}
            </div>
            <h3 className="font-editorial mt-3 text-[26px] font-semibold leading-tight text-[#f5efe4]">
              {active.title}
            </h3>
            <div className="font-kannada mt-1 text-[13px] text-[#e6c667]">{active.kannada}</div>
            <p className="mt-3 max-w-xl text-[13px] leading-relaxed text-[#cfc3b2]">{active.summary}</p>
          </div>
          <div className="mt-5 border-t border-[#d4af37]/20 pt-3 font-mono text-[11px] text-[#d4af37]">
            {active.craftNote}
          </div>
        </div>
      </div>
    </section>
  );
}
