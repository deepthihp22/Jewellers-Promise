'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  Award,
  Bell,
  BookOpen,
  Box,
  Boxes,
  FileBarChart2,
  Hammer,
  Landmark,
  LayoutGrid,
  type LucideIcon,
  Menu,
  QrCode,
  Repeat2,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react';
import { fetchApiHealth } from '@/lib/api';
import { useDemoStore } from '@/lib/demo-store';
import { UserRole } from '@/lib/types';
import AssistantDrawer from './AssistantDrawer';
import { Pill } from './ui/pill';

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  roles: UserRole[];
}

const PRIMARY_NAV: NavItem[] = [
  { href: '/digital-twin', label: '3D Digital Twin', icon: Box, roles: ['owner', 'manager', 'staff', 'karigar', 'auditor'] },
  { href: '/', label: 'Overview', icon: LayoutGrid, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/exchange', label: 'Gold Exchange', icon: Repeat2, roles: ['owner', 'manager', 'staff'] },
  { href: '/jobs', label: 'Karigar Works', icon: Hammer, roles: ['owner', 'manager', 'staff', 'karigar', 'auditor'] },
  { href: '/inventory', label: 'Inventory', icon: Boxes, roles: ['owner', 'manager', 'staff', 'auditor'] },
  { href: '/passport', label: 'Digital Gold Passport', icon: Award, roles: ['owner', 'manager', 'staff', 'customer', 'auditor'] },
  { href: '/ledger', label: 'Trust Ledger', icon: ShieldCheck, roles: ['owner', 'manager', 'auditor'] },
  { href: '/reports', label: 'Reports', icon: FileBarChart2, roles: ['owner', 'manager', 'auditor'] },
  { href: '/verify/demo-token-8841', label: 'Verification', icon: QrCode, roles: ['owner', 'manager', 'staff', 'customer', 'auditor'] },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const { role, setRole, setAssistantOpen, jobs, receipts } = useDemoStore();

  const isPublicVerify = pathname.startsWith('/verify');

  const apiHealth = useQuery({
    queryKey: ['api-health'],
    queryFn: fetchApiHealth,
    retry: 0,
    refetchInterval: 30_000,
  });

  if (isPublicVerify) {
    return <div className="min-h-screen bg-[#f6f2e9] text-[#1c1a17]">{children}</div>;
  }

  const visibleNav = PRIMARY_NAV.filter((item) => item.roles.includes(role));
  const pendingAlerts = jobs.filter((j) => j.status === 'RECONCILIATION' || j.status === 'DISPUTED');

  const activeLabel =
    PRIMARY_NAV.find((n) => (n.href === '/' ? pathname === '/' : pathname.startsWith(n.href)))?.label ||
    'The Royal Atelier';

  return (
    <div className="min-h-screen bg-[#f6f2e9] text-[#1c1a17]">
      {/* Architectural Sidebar */}
      <aside className="atelier-sidebar fixed inset-y-0 left-0 z-30 flex w-[256px] flex-col border-r border-[#ddd4c2] bg-[#fbf9f4] px-4 py-6">
        <Link href="/" className="hairline-b block pb-5 px-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center border border-[#9a7b3e] bg-[#1c1a17] text-[#c4a86e]">
              <Landmark size={16} />
            </div>
            <div>
              <div className="font-editorial text-[20px] font-semibold tracking-[-0.02em] text-[#1c1a17] leading-none">
                TolaTwin
              </div>
              <div className="eyebrow mt-1 text-[#9a7b3e]">3D JEWELLERY DIGITAL TWIN</div>
            </div>
          </div>
        </Link>

        {/* Primary Navigation */}
        <nav className="mt-6 flex-1 space-y-0.5 overflow-y-auto" aria-label="Primary navigation">
          <div className="eyebrow mb-2 px-3">ATELIER REGISTERS</div>
          {visibleNav.map((item) => {
            const isActive = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`atelier-nav-link ${isActive ? 'active' : ''}`}
              >
                <item.icon size={15} className={isActive ? 'text-[#6b2737]' : 'text-[#8c8375]'} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        {/* Secondary Navigation */}
        <div className="hairline-t mt-4 space-y-1 pt-4">
          <div className="eyebrow mb-2 px-3">UTILITIES</div>
          <button
            onClick={() => setAssistantOpen(true)}
            className="atelier-nav-link text-left"
          >
            <BookOpen size={15} className="text-[#8c8375]" />
            <span>Business Assistant</span>
          </button>
          <button
            onClick={() => setNotifOpen(!notifOpen)}
            className="atelier-nav-link justify-between text-left"
          >
            <span className="flex items-center gap-2.5">
              <Bell size={15} className="text-[#8c8375]" />
              <span>Notifications</span>
            </span>
            {pendingAlerts.length > 0 && (
              <span className="mono bg-[#6b2737] px-1.5 py-0.5 text-[9px] text-[#fbf9f4]">
                {pendingAlerts.length}
              </span>
            )}
          </button>
          <button
            onClick={() => setSettingsOpen(!settingsOpen)}
            className="atelier-nav-link text-left"
          >
            <Settings size={15} className="text-[#8c8375]" />
            <span>Settings &amp; Profile</span>
          </button>
        </div>

        <div className="hairline-t mt-4 pt-4 px-2">
          <div className="text-[12px] font-semibold">Meena Heritage Jewellers</div>
          <div className="mono mt-0.5 text-[10px] text-[#7c7468]">
            {role.toUpperCase()} · DEMO WORKSPACE
          </div>
        </div>
      </aside>

      {/* Main Workspace */}
      <main className="atelier-main ml-[256px] min-h-screen">
        <header className="no-print sticky top-0 z-20 flex h-[64px] items-center justify-between border-b border-[#ddd4c2] bg-[#f6f2e9]/95 px-5 backdrop-blur-sm md:px-10">
          <div className="flex items-center gap-3">
            <button
              className="hidden border border-[#d5cbb8] bg-[#fbf9f4] p-2 max-[960px]:block"
              onClick={() => setMobileOpen(!mobileOpen)}
              aria-label="Toggle navigation menu"
            >
              {mobileOpen ? <X size={16} /> : <Menu size={16} />}
            </button>
            <div>
              <div className="eyebrow">MEENA HERITAGE ATELIER · {activeLabel}</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Role Selector */}
            <label className="hidden items-center gap-2 border border-[#d5cbb8] bg-[#fbf9f4] px-2.5 py-1 text-[11px] sm:flex">
              <span className="eyebrow text-[#7c7468]">ROLE</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="bg-transparent font-medium text-[#1c1a17] outline-none"
                aria-label="Switch workspace role"
              >
                <option value="owner">Jeweller (Owner)</option>
                <option value="manager">Manager</option>
                <option value="staff">Staff</option>
                <option value="karigar">Karigar</option>
                <option value="customer">Customer</option>
                <option value="auditor">Auditor</option>
              </select>
            </label>

            {/* Backend Connection Status */}
            <Pill tone={apiHealth.isSuccess ? 'forest' : 'gold'}>
              {apiHealth.isSuccess ? 'API /api/v1 LIVE' : 'DEMO DATA MODE'}
            </Pill>
          </div>
        </header>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="no-print fixed inset-x-0 top-[64px] z-40 border-b border-[#d5cbb8] bg-[#fbf9f4] p-4 shadow-lg min-[961px]:hidden">
            <div className="space-y-1">
              {visibleNav.map((item) => {
                const isActive = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`atelier-nav-link ${isActive ? 'active' : ''}`}
                  >
                    <item.icon size={15} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
              <button
                onClick={() => {
                  setMobileOpen(false);
                  setAssistantOpen(true);
                }}
                className="atelier-nav-link text-left"
              >
                <BookOpen size={15} />
                <span>Business Assistant</span>
              </button>
            </div>
          </div>
        )}

        {/* Notifications Inline Bar */}
        {notifOpen && (
          <div className="no-print hairline-b bg-[#f8f3e8] px-5 py-3 md:px-10">
            <div className="flex items-center justify-between">
              <div className="text-[12px]">
                <b>Atelier Notices:</b> {pendingAlerts.length} karigar job(s) awaiting reconciliation review;{' '}
                {receipts.length} signed exchange receipt(s) recorded in session.
              </div>
              <button onClick={() => setNotifOpen(false)} className="text-[11px] underline">
                Dismiss
              </button>
            </div>
          </div>
        )}

        {/* Settings / Profile Inline Panel */}
        {settingsOpen && (
          <div className="no-print hairline-b bg-[#fbf9f4] px-5 py-4 md:px-10">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="font-editorial text-[17px] font-semibold">Atelier Profile &amp; Role Preview</div>
                <div className="text-[11px] text-[#6e685f]">
                  Active store: Meena Heritage Jewellers (Bengaluru) · Switch roles to inspect role-aware navigation.
                </div>
              </div>
              <div className="flex items-center gap-3">
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value as UserRole)}
                  className="atelier-input w-auto py-1.5 text-[12px]"
                >
                  <option value="owner">Jeweller (Owner)</option>
                  <option value="manager">Manager</option>
                  <option value="staff">Staff</option>
                  <option value="karigar">Karigar</option>
                  <option value="customer">Customer</option>
                  <option value="auditor">Auditor</option>
                </select>
                <button onClick={() => setSettingsOpen(false)} className="btn-atelier-outline py-1.5">
                  Close
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Honest Demo Mode Notice */}
        {!apiHealth.isSuccess && (
          <div className="no-print hairline-b bg-[#efe9dc] px-5 py-2 text-[11px] text-[#554e44] md:px-10">
            <b>Archival Preview Mode:</b> FastAPI backend is not connected at <code>localhost:8000/api/v1</code>.
            Records shown are clearly marked demonstration entries.
          </div>
        )}

        <div className="mx-auto max-w-[1440px] px-5 py-7 md:px-10 md:py-9">{children}</div>

        <footer className="no-print mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 border-t border-[#ddd4c2] px-5 py-5 text-[10px] text-[#7c7468] md:px-10">
          <span>JEWELLERS PROMISE · THE ROYAL ATELIER · HERITAGE PRESERVED, TRUST PERFECTED</span>
          <span className="mono">TECH4BHARAT · FRONTEND PREVIEW</span>
        </footer>
      </main>

      <AssistantDrawer apiConnected={apiHealth.isSuccess} />
    </div>
  );
}
