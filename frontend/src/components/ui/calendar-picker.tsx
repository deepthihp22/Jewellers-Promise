'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight, X } from 'lucide-react';

interface CalendarPickerProps {
  since: string;
  until: string;
  onChange: (range: { since: string; until: string }) => void;
}

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const DAY_LABELS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];

function toIsoDate(year: number, month: number, day: number): string {
  return `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function formatReadable(iso: string): string {
  if (!iso) return '';
  const parts = iso.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return iso;
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function CalendarPicker({ since, until, onChange }: CalendarPickerProps) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<'single' | 'range'>(() =>
    since && until && since !== until ? 'range' : 'single'
  );
  const initialDate = since ? new Date(`${since}T00:00:00`) : new Date();
  const [viewYear, setViewYear] = useState(initialDate.getFullYear());
  const [viewMonth, setViewMonth] = useState(initialDate.getMonth());
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const cells = useMemo(() => {
    const firstDay = new Date(viewYear, viewMonth, 1).getDay();
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
    const items: (number | null)[] = [];
    for (let i = 0; i < firstDay; i++) items.push(null);
    for (let d = 1; d <= daysInMonth; d++) items.push(d);
    return items;
  }, [viewYear, viewMonth]);

  const todayIso = useMemo(() => {
    const t = new Date();
    return toIsoDate(t.getFullYear(), t.getMonth(), t.getDate());
  }, []);

  const goPrevMonth = () => {
    if (viewMonth === 0) {
      setViewMonth(11);
      setViewYear((y) => y - 1);
    } else {
      setViewMonth((m) => m - 1);
    }
  };

  const goNextMonth = () => {
    if (viewMonth === 11) {
      setViewMonth(0);
      setViewYear((y) => y + 1);
    } else {
      setViewMonth((m) => m + 1);
    }
  };

  const handleDayClick = (day: number) => {
    const clicked = toIsoDate(viewYear, viewMonth, day);
    if (mode === 'single') {
      onChange({ since: clicked, until: clicked });
      setOpen(false);
      return;
    }
    if (!since || (since && until && since !== until)) {
      onChange({ since: clicked, until: '' });
    } else if (clicked < since) {
      onChange({ since: clicked, until: since });
      setOpen(false);
    } else {
      onChange({ since, until: clicked });
      setOpen(false);
    }
  };

  const displayLabel = !since
    ? 'Select Date'
    : until && until !== since
      ? `${formatReadable(since)} – ${formatReadable(until)}`
      : formatReadable(since);

  return (
    <div ref={containerRef} className="relative">
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="inline-flex items-center gap-2 rounded-lg border border-white/[0.14] bg-[#141418] px-3 py-1.5 text-[12px] text-[#f5f3ee] transition hover:border-[#d4af37]/60"
          aria-expanded={open}
          aria-label="Open report date calendar"
        >
          <CalendarIcon size={13} className="text-[#e7cc78]" />
          <span className={since ? 'text-[#f5f3ee]' : 'text-[#98938a]'}>{displayLabel}</span>
        </button>
        {(since || until) && (
          <button
            type="button"
            onClick={() => onChange({ since: '', until: '' })}
            className="rounded-lg border border-white/[0.1] p-1.5 text-[#98938a] transition hover:border-[#d65c74]/50 hover:text-[#f4a5b4]"
            aria-label="Clear selected date"
            title="Clear date filter"
          >
            <X size={13} />
          </button>
        )}
      </div>

      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[300px] rounded-xl border border-[#d4af37]/30 bg-[#101014] p-4 shadow-2xl">
          <div className="mb-3 flex items-center gap-1 rounded-lg bg-white/[0.04] p-1 text-[11px]">
            <button
              type="button"
              onClick={() => {
                setMode('single');
                if (since) onChange({ since, until: since });
              }}
              className={`flex-1 rounded-md py-1 font-medium transition ${
                mode === 'single' ? 'bg-[#d4af37]/20 text-[#f4e2a8]' : 'text-[#98938a] hover:text-white'
              }`}
            >
              Single Day
            </button>
            <button
              type="button"
              onClick={() => setMode('range')}
              className={`flex-1 rounded-md py-1 font-medium transition ${
                mode === 'range' ? 'bg-[#d4af37]/20 text-[#f4e2a8]' : 'text-[#98938a] hover:text-white'
              }`}
            >
              Date Range
            </button>
          </div>

          <div className="mb-3 flex items-center justify-between">
            <button
              type="button"
              onClick={goPrevMonth}
              className="rounded-md border border-white/10 p-1 text-[#c7c2b9] hover:border-[#d4af37]/50 hover:text-white"
              aria-label="Previous month"
            >
              <ChevronLeft size={14} />
            </button>
            <div className="text-[13px] font-medium text-[#f5f3ee]">
              {MONTH_NAMES[viewMonth]} {viewYear}
            </div>
            <button
              type="button"
              onClick={goNextMonth}
              className="rounded-md border border-white/10 p-1 text-[#c7c2b9] hover:border-[#d4af37]/50 hover:text-white"
              aria-label="Next month"
            >
              <ChevronRight size={14} />
            </button>
          </div>

          <div className="mb-1 grid grid-cols-7 text-center text-[10px] font-medium uppercase tracking-wider text-[#8f8a81]">
            {DAY_LABELS.map((d) => (
              <div key={d} className="py-1">
                {d}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-7 gap-1">
            {cells.map((day, idx) => {
              if (day === null) return <div key={`empty-${idx}`} />;
              const iso = toIsoDate(viewYear, viewMonth, day);
              const isSelected = iso === since || (until && iso === until);
              const inRange = Boolean(since && until && iso > since && iso < until);
              const isToday = iso === todayIso;
              return (
                <button
                  key={iso}
                  type="button"
                  onClick={() => handleDayClick(day)}
                  className={`h-8 rounded-md text-[12px] transition ${
                    isSelected
                      ? 'bg-[#d4af37] font-semibold text-black'
                      : inRange
                        ? 'bg-[#d4af37]/20 text-[#f4e2a8]'
                        : isToday
                          ? 'border border-[#d4af37]/50 text-[#e7cc78] hover:bg-white/[0.06]'
                          : 'text-[#d8d4cc] hover:bg-white/[0.06]'
                  }`}
                >
                  {day}
                </button>
              );
            })}
          </div>

          <div className="mt-3 flex items-center justify-between border-t border-white/[0.08] pt-2.5 text-[11px]">
            <button
              type="button"
              onClick={() => {
                const t = new Date();
                const iso = toIsoDate(t.getFullYear(), t.getMonth(), t.getDate());
                setViewYear(t.getFullYear());
                setViewMonth(t.getMonth());
                onChange({ since: iso, until: iso });
                setOpen(false);
              }}
              className="text-[#e7cc78] hover:underline"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => {
                onChange({ since: '', until: '' });
                setOpen(false);
              }}
              className="text-[#98938a] hover:text-white"
            >
              Clear Selection
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
