'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search, UserCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { createCustomerApi, fetchCustomers } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

export default function CustomersPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = ['owner', 'manager', 'staff'].includes(role);

  const [search, setSearch] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [phone, setPhone] = useState('');
  const [language, setLanguage] = useState<'en' | 'kn' | 'hi' | 'ta'>('en');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const customersQuery = useQuery({
    queryKey: ['customers', token, search],
    queryFn: () => fetchCustomers(token!, search.trim() || undefined),
    enabled: Boolean(token && ['owner', 'manager', 'staff', 'auditor'].includes(role)),
    retry: 0,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createCustomerApi(token!, {
        display_name: displayName.trim(),
        phone: phone.trim() || null,
        preferred_language: language,
      }),
    onSuccess: () => {
      setDisplayName('');
      setPhone('');
      setShowAdd(false);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['customers'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Failed to create customer'),
  });

  const items = customersQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">CUSTOMER REGISTER · PRIVACY-MASKED</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Client <span className="italic text-[#e7cc78]">Directory.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Store-isolated customer profiles with server-side phone masking and preferred language settings.
          </p>
        </div>
        {canMutate && (
          <Button onClick={() => setShowAdd((v) => !v)}>
            <Plus size={14} /> {showAdd ? 'Close' : 'Add Customer'}
          </Button>
        )}
      </section>

      {errorMsg && (
        <div className="rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          {errorMsg}
        </div>
      )}

      {showAdd && canMutate && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!displayName.trim()) return;
            createMutation.mutate();
          }}
          className="atelier-surface grid gap-4 p-6 sm:grid-cols-4"
        >
          <div className="sm:col-span-2">
            <label className="eyebrow mb-1.5 block">DISPLAY NAME</label>
            <input
              className="atelier-input"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g., Anita R."
              required
            />
          </div>
          <div>
            <label className="eyebrow mb-1.5 block">PHONE (MASKED SERVER-SIDE)</label>
            <input
              className="atelier-input"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91 98450 12345"
            />
          </div>
          <div>
            <label className="eyebrow mb-1.5 block">LANGUAGE</label>
            <select
              className="atelier-input"
              value={language}
              onChange={(e) => setLanguage(e.target.value as typeof language)}
            >
              <option value="en">English (en)</option>
              <option value="kn">Kannada (kn)</option>
              <option value="hi">Hindi (hi)</option>
              <option value="ta">Tamil (ta)</option>
            </select>
          </div>
          <div className="sm:col-span-4 flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowAdd(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Saving...' : 'Save Customer'}
            </Button>
          </div>
        </form>
      )}

      <div className="atelier-surface p-4">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#7f7a72]" />
          <input
            className="atelier-input pl-9"
            placeholder="Search customers by name..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div className="atelier-surface overflow-hidden">
        {customersQuery.isLoading ? (
          <div className="p-6 text-[12px] text-[#98938a]">Loading customers...</div>
        ) : items.length === 0 ? (
          <div className="p-6 text-[12px] text-[#98938a]">No customers recorded in this store yet.</div>
        ) : (
          <table className="w-full text-left text-[12px]">
            <thead className="bg-white/[0.02] text-[10px] uppercase tracking-wider text-[#8f8a81]">
              <tr>
                <th className="px-6 py-3">Customer</th>
                <th className="px-4 py-3">Masked Phone</th>
                <th className="px-4 py-3">Language</th>
                <th className="px-6 py-3">Created</th>
              </tr>
            </thead>
            <tbody>
              {items.map((c) => (
                <tr key={c.id} className="border-t border-white/[0.06] hover:bg-white/[0.02]">
                  <td className="px-6 py-4 font-medium text-[#f5f3ee] flex items-center gap-2">
                    <UserCheck size={14} className="text-[#e7cc78]" />
                    {c.display_name}
                  </td>
                  <td className="mono px-4 py-4 text-[#c7c2b9]">{c.phone_masked || 'Not provided'}</td>
                  <td className="px-4 py-4">
                    <Pill tone="neutral">{c.preferred_language.toUpperCase()}</Pill>
                  </td>
                  <td className="mono px-6 py-4 text-[11px] text-[#8f8a81]">
                    {new Date(c.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
