'use client';

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';

function DiamondBrandMark() {
  return (
    <svg
      width="44"
      height="38"
      viewBox="0 0 44 38"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0 text-[#e7c268]"
    >
      <path
        d="M11 2H33L42 13L22 36L2 13L11 2Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M2 13H42M11 2L16 13L22 36L28 13L33 2M16 13L22 2L28 13"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function PublicLandingPage() {
  return (
    <main className="relative flex min-h-screen w-full items-center overflow-hidden bg-[#09090b] text-[#f5f3ee]">
      {/* Clean jewellery-only background image positioned on the right, blending into obsidian */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 w-full lg:w-[62%]"
        style={{
          backgroundImage: "url('/images/tolatwin-jewellery-bg.jpg')",
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          backgroundRepeat: 'no-repeat',
        }}
      />

      {/* Single smooth dark gradient overlay for left-side readability */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'linear-gradient(90deg, #09090b 0%, #09090b 36%, rgba(9,9,11,0.75) 54%, rgba(9,9,11,0.12) 82%, rgba(9,9,11,0.05) 100%)',
        }}
      />

      <div className="relative z-10 mx-auto w-full max-w-[1360px] px-6 py-12 sm:px-10 lg:px-14">
        <div className="max-w-[540px] space-y-8">
          {/* Single TolaTwin Brand Logo */}
          <div className="flex items-center gap-3.5">
            <DiamondBrandMark />
            <div>
              <div className="font-editorial text-[26px] font-medium tracking-[0.12em] text-[#f5e7c1] sm:text-[30px]">
                TOLATWIN
              </div>
              <div className="font-mono text-[10px] tracking-[0.34em] text-[#d4af37] uppercase">
                JEWELLERS PROMISE
              </div>
            </div>
          </div>

          {/* Single Main Headline & Description */}
          <div className="space-y-4">
            <h1 className="font-editorial uppercase leading-[1.03] tracking-[-0.01em]">
              <span className="block text-[26px] font-normal text-[#f5f3ee] sm:text-[34px]">
                THE FUTURE OF
              </span>
              <span className="mt-1 block text-[38px] font-semibold text-[#ecd089] sm:text-[52px]">
                JEWELLERY
              </span>
              <span className="block text-[38px] font-semibold text-[#ecd089] sm:text-[52px]">
                CRAFTSMANSHIP.
              </span>
            </h1>

            <div className="h-[1px] w-16 bg-[#d4af37]/70" />

            <p className="max-w-[460px] text-[15px] leading-relaxed text-[#e6dfd1] sm:text-[16px]">
              Bringing jewellery design, business intelligence and digital twin technology together in one intelligent
              platform.
            </p>
          </div>

          {/* Single Pair of Primary Actions */}
          <div className="flex flex-wrap items-center gap-3.5 pt-1">
            <Link
              href="/login"
              className="inline-flex items-center justify-center gap-2.5 rounded-lg border border-[#f2d687]/80 bg-gradient-to-r from-[#edd07c] to-[#cfa23b] px-6 py-3.5 text-[12px] font-semibold tracking-[0.08em] text-[#11100d] transition hover:brightness-105"
            >
              SHOPKEEPER LOGIN <ArrowRight size={15} />
            </Link>

            <Link
              href="/login"
              className="inline-flex items-center justify-center gap-2.5 rounded-lg border border-[#d4af37]/60 bg-[#0d0c0a]/80 px-6 py-3.5 text-[12px] font-semibold tracking-[0.08em] text-[#f5e7c1] transition hover:border-[#ebd07c] hover:bg-[#191610]"
            >
              SIGN IN <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </div>
    </main>
  );
}
