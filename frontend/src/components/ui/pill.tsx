import React from 'react';
import { cn } from '@/lib/utils';

export type PillTone = 'forest' | 'oxblood' | 'gold' | 'taupe' | 'ink' | 'neutral';

const TONE_STYLES: Record<PillTone, string> = {
  forest: 'border-[#3d9c72]/40 bg-[#123325]/60 text-[#7be0b1]',
  oxblood: 'border-[#d65c74]/40 bg-[#441320]/70 text-[#f4a5b4]',
  gold: 'border-[#d4af37]/35 bg-[#d4af37]/10 text-[#e7cc78]',
  taupe: 'border-white/[0.12] bg-white/[0.04] text-[#c7c2b9]',
  ink: 'border-white/[0.18] bg-[#141418] text-[#f5f3ee]',
  neutral: 'border-white/[0.1] bg-white/[0.03] text-[#98938a]',
};

export function Pill({
  children,
  tone = 'neutral',
  className,
}: {
  children: React.ReactNode;
  tone?: PillTone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.08em]',
        TONE_STYLES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}
