import React from 'react';
import { cn } from '@/lib/utils';

export type PillTone = 'forest' | 'oxblood' | 'gold' | 'taupe' | 'ink' | 'neutral';

const TONE_STYLES: Record<PillTone, string> = {
  forest: 'border-[#bdd1c5] bg-[#eef5f0] text-[#264d38]',
  oxblood: 'border-[#dfc2c9] bg-[#f8eef0] text-[#6b2737]',
  gold: 'border-[#dfd1b4] bg-[#f8f3e8] text-[#7a5f2b]',
  taupe: 'border-[#d5cbb8] bg-[#efe9dc] text-[#554e44]',
  ink: 'border-[#1c1a17] bg-[#1c1a17] text-[#fbf9f4]',
  neutral: 'border-[#ddd4c2] bg-[#f6f2e9] text-[#6e685f]',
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
        'inline-flex items-center gap-1.5 rounded-[3px] border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.06em]',
        TONE_STYLES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}
