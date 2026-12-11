'use client';

import { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  Award,
  BarChart3,
  BookOpen,
  Box,
  ClipboardList,
  Gem,
  Hammer,
  KeyRound,
  Landmark,
  Menu,
  ReceiptIndianRupee,
  Repeat2,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react';
import AssistantDrawer from '@/components/AssistantDrawer';
import { Button } from '@/components/ui/button';
import { fetchApiHealth } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { UserRole } from '@/lib/types';

interface NavItem {
  href: string;
  label: string;
  icon: typeof Landmark;
  roles: UserRole[];
  badge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: '/', label: 'Command Centre', icon: Landmark, roles: ['owner', 'manager', 'staff', 'auditor', 'karigar', 'customer'] },
  { href: '/digital-twin', label: '3D Digital Twin', icon: Box, badge: '3D', roles: ['owner', 'manager', 'staff', 'karigar', 'auditor'] },
  { href: '/exchange', label: 'Gold Exchange', icon: Repeat2, roles: ['owner', 'manager', 'staff'] },
  { href: '/jobs', label: 'Karigar Works', icon: Hammer, roles: ['owner', 'manager', 'staff', 'karigar', 'auditor'] },
  { href: '/inventory', label: 'Inventory', icon: Gem, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/customers', label: 'Customers', icon: Users, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/orders', label: 'Orders', icon: ClipboardList, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/billing', label: 'Billing & POS', icon: ReceiptIndianRupee, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/passport', label: 'Gold Passports', icon: Award, roles: ['owner', 'manager', 'staff', 'customer', 'auditor'] },
  { href: '/ledger', label: 'Trust Ledger', icon: ShieldCheck, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/reports', label: 'Reports', icon: BarChart3, roles: ['owner', 'manager', 'auditor'] },
];

const ROLES: { value: UserRole; label: string }[] = [
  { value: 'owner', label: 'Owner' },
  { value: 'manager', label: 'Manager' },
  { value: 'staff', label: 'Counter Staff' },
  { value: 'karigar', label: 'Karigar' },
  { value: 'auditor', label: 'Auditor' },
  { value: 'customer', label: 'Customer' },
];

export default function MysuruShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || '/';
  const { role, principal, apiOnline, loginAsRole, setPin } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [pinModalOpen, setPinModalOpen] = useState(false);
  const [pinInput, setPinInput] = useState('');
  const [pinFeedback, setPinFeedback] = useState<string | null>(null);
  const [pinSaving, setPinSaving] = useState(false);

  const healthQuery = useQuery({
    queryKey: ['api-health'],
    queryFn: fetchApiHealth,
    retry: 0,
    refetchInterval: 45_000,
  });

  const apiConnected = apiOnline || (healthQuery.isSuccess && healthQuery.data?.status === 'ok');

  if (pathname.startsWith('/verify')) {
    return <>{children}</>;
  }

  const visibleNav = NAV_ITEMS.filter((item) => item.roles.includes(role));

  const handlePinSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setPinFeedback(null);
    if (!/^\d{4,8}$/.test(pinInput.trim())) {
      setPinFeedback('PIN must be 4 to 8 numeric digits.');
      return;
    }
    setPinSaving(true);
    try {
      await setPin(pinInput.trim());
      setPinFeedback('Confirmation PIN saved securely (PBKDF2-HMAC-SHA256).');
      setPinInput('');
    } catch (err) {
      setPinFeedback(err instanceof Error ? err.message : 'Failed to save PIN.');
    } finally {
      setPinSaving(false);
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* Minimal Brand Mark */}
        <Link
          href="/"
          onClick={() => setMobileOpen(false)}
          className="flex items-center gap-3 border-b border-white/[0.08] px-5 py-5"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#d4af37]/40 bg-[#d4af37]/10 text-[#e7cc78]">
            <Gem size={17} />
          </div>
          <div>
            <div className="font-editorial text-[20px] font-semibold leading-none tracking-tight text-[#f5f3ee]">
              Jewellers <span className="text-[#e7cc78]">Promise</span>
            </div>
            <div className="mono mt-1 text-[10px] tracking-[0.14em] text-[#8f8a81]">TOLATWIN ATELIER</div>
          </div>
        </Link>

        {/* Role-Aware Navigation */}
        <nav className="space-y-1 px-3 py-4" aria-label="Primary Navigation">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`atelier-nav-link ${active ? 'active' : ''}`}
              >
                <Icon size={15} className={active ? 'text-[#e7cc78]' : 'text-[#7f7a72]'} />
                <span className="flex-1 truncate">{item.label}</span>
                {item.badge && (
                  <span className="rounded bg-[#d4af37]/15 px-1.5 py-0.5 font-mono text-[9px] text-[#e7cc78]">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Compact Footer Controls */}
      <div className="space-y-2.5 border-t border-white/[0.08] p-4">
        {principal && (
          <div className="truncate px-1 text-[11px] text-[#c7c2b9]">
            {principal.full_name}
          </div>
        )}
        <select
          className="atelier-input py-1.5 text-[12px]"
          value={role}
          onChange={(e) => void loginAsRole(e.target.value as UserRole)}
          aria-label="Select active role"
        >
          {ROLES.map((r) => (
            <option key={r.value} value={r.value}>
              Role: {r.label}
            </option>
          ))}
        </select>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => {
              setAssistantOpen(true);
              setMobileOpen(false);
            }}
            className="btn-atelier-outline justify-center px-2 py-1.5 text-[11px]"
          >
            <BookOpen size={12} className="text-[#e7cc78]" />
            Explainer
          </button>
          <button
            type="button"
            onClick={() => {
              setPinFeedback(null);
              setPinModalOpen(true);
              setMobileOpen(false);
            }}
            className="btn-atelier-outline justify-center px-2 py-1.5 text-[11px]"
          >
            <KeyRound size={12} className="text-[#e7cc78]" />
            Set PIN
          </button>
        </div>

        <div className="flex items-center justify-between px-1 text-[10px] text-[#8f8a81]">
          <span className="flex items-center gap-2">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                apiConnected ? 'bg-[#39b57c]' : 'bg-[#d4af37]'
              }`}
            />
            <span className="mono">{apiConnected ? 'API ONLINE' : 'PREVIEW MODE'}</span>
          </span>
          {principal && <span className="mono text-[9px] text-[#7f7a72]">{principal.store_id.slice(0, 8)}</span>}
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#09090b] text-[#f5f3ee]">
      {/* Desktop Sidebar */}
      <aside className="atelier-sidebar no-print fixed inset-y-0 left-0 z-30 w-[248px] border-r border-white/[0.08] bg-[#0c0c0f]/95 backdrop-blur-xl">
        {sidebarContent}
      </aside>

      {/* Mobile Header */}
      <header className="no-print sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.08] bg-[#0c0c0f]/90 px-4 py-3 backdrop-blur-lg lg:hidden">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#d4af37]/40 bg-[#d4af37]/10 text-[#e7cc78]">
            <Gem size={15} />
          </div>
          <span className="font-editorial text-lg font-semibold text-[#f5f3ee]">
            Jewellers <span className="text-[#e7cc78]">Promise</span>
          </span>
        </Link>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setAssistantOpen(true)}
            className="btn-atelier-outline px-2.5 py-1.5 text-[11px]"
            aria-label="Open record explainer"
          >
            <BookOpen size={14} />
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            className="rounded-lg border border-white/[0.12] bg-white/[0.04] p-2 text-[#e7cc78]"
            aria-label="Toggle navigation menu"
          >
            {mobileOpen ? <X size={17} /> : <Menu size={17} />}
          </button>
        </div>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div
          className="no-print fixed inset-0 z-40 bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={() => setMobileOpen(false)}
        >
          <aside
            className="h-full w-[264px] border-r border-white/[0.08] bg-[#0c0c0f]"
            onClick={(e) => e.stopPropagation()}
          >
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Canvas */}
      <main className="atelier-main lg:ml-[248px]">
        <div className="mx-auto max-w-[1320px] px-5 py-7 sm:px-8 lg:px-10 lg:py-9">{children}</div>
      </main>

      {/* PIN Setup Modal */}
      {pinModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          onClick={() => setPinModalOpen(false)}
        >
          <form
            onSubmit={handlePinSave}
            onClick={(e) => e.stopPropagation()}
            className="atelier-surface w-full max-w-md space-y-4 p-6"
          >
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <div>
                <div className="eyebrow text-[#e7cc78]">SECURITY · DUAL-PARTY HANDOVER</div>
                <div className="font-editorial mt-1 text-[22px] font-medium text-[#f5f3ee]">
                  Set Confirmation PIN
                </div>
              </div>
              <button
                type="button"
                onClick={() => setPinModalOpen(false)}
                className="rounded-lg p-1 text-[#98938a] hover:bg-white/[0.06] hover:text-white"
              >
                <X size={16} />
              </button>
            </div>
            <p className="text-[12px] text-[#98938a]">
              Used by <b className="text-[#f5f3ee]">{principal?.full_name || role}</b> to sign Karigar job handovers.
              Stored server-side as a salted PBKDF2-HMAC-SHA256 hash.
            </p>
            <input
              type="password"
              inputMode="numeric"
              minLength={4}
              maxLength={8}
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              placeholder="Enter 4–8 numeric digits"
              className="atelier-input"
              required
            />
            {pinFeedback && (
              <div className="rounded-lg border border-[#d4af37]/30 bg-[#d4af37]/10 p-2.5 text-[11px] text-[#f4e2a8]">
                {pinFeedback}
              </div>
            )}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setPinModalOpen(false)}>
                Close
              </Button>
              <Button type="submit" disabled={pinSaving}>
                {pinSaving ? 'Saving...' : 'Save PIN'}
              </Button>
            </div>
          </form>
        </div>
      )}

      <AssistantDrawer
        apiConnected={apiConnected}
        open={assistantOpen}
        onClose={() => setAssistantOpen(false)}
      />
    </div>
  );
}
