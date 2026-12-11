'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, BookmarkCheck, CheckCircle2, Plus, RefreshCw, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import {
  appendLedgerRecordApi,
  createLedgerCheckpointApi,
  fetchLedgerCheckpoints,
  fetchLedgerRecords,
  verifyLedgerChainApi,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { LedgerVerifyResponse } from '@/lib/types';

export default function TrustLedgerPage() {
  const { token, role } = useAuth();
  const queryClient = useQueryClient();
  const canAppend = ['owner', 'manager'].includes(role);
  const canCheckpoint = ['owner', 'manager', 'auditor'].includes(role);

  const [verifyResult, setVerifyResult] = useState<LedgerVerifyResponse | null>(null);
  const [noteText, setNoteText] = useState('Daily scale & vault audit sealed');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const recordsQuery = useQuery({
    queryKey: ['ledger-records', token],
    queryFn: () => fetchLedgerRecords(token!, 100, 0),
    enabled: Boolean(token),
    retry: 0,
  });

  const checkpointsQuery = useQuery({
    queryKey: ['ledger-checkpoints', token],
    queryFn: () => fetchLedgerCheckpoints(token!),
    enabled: Boolean(token),
    retry: 0,
  });

  const verifyMutation = useMutation({
    mutationFn: () => verifyLedgerChainApi(token!),
    onSuccess: (res) => {
      setVerifyResult(res);
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Verification failed'),
  });

  const appendMutation = useMutation({
    mutationFn: () =>
      appendLedgerRecordApi(token!, {
        event_type: 'MANUAL_AUDIT_NOTE',
        entity_type: 'store',
        entity_id: 'STORE-AUDIT',
        description: noteText.trim() || 'Manual audit note',
        payload: { note: noteText.trim(), actor_role: role },
      }),
    onSuccess: () => {
      setVerifyResult(null);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['ledger-records'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard-ledger'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Append failed'),
  });

  const checkpointMutation = useMutation({
    mutationFn: () => createLedgerCheckpointApi(token!),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ['ledger-checkpoints'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Checkpoint failed'),
  });

  const records = recordsQuery.data?.items || [];
  const checkpoints = checkpointsQuery.data?.items || [];

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">TRUST LEDGER · MODULE D</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            Tamper-Evident <span className="italic text-[#e7cc78]">Hash Chain.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Append-only SHA-256 hash chain + Ed25519 signatures. Hash chaining detects unauthorized modifications; it is
            a tamper-evident audit ledger, not a distributed blockchain.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            onClick={() => verifyMutation.mutate()}
            disabled={!token || !records.length || verifyMutation.isPending}
          >
            <RefreshCw size={13} className={verifyMutation.isPending ? 'animate-spin' : ''} /> Verify Chain
          </Button>
          {canCheckpoint && (
            <Button
              variant="outline"
              onClick={() => checkpointMutation.mutate()}
              disabled={!token || !records.length || checkpointMutation.isPending}
            >
              <BookmarkCheck size={13} /> Sign Checkpoint
            </Button>
          )}
          {canAppend && (
            <Button onClick={() => appendMutation.mutate()} disabled={!token || appendMutation.isPending}>
              <Plus size={14} /> Append Audit Note
            </Button>
          )}
        </div>
      </section>

      {canAppend && (
        <div className="atelier-surface flex flex-wrap items-center gap-3 p-4">
          <span className="eyebrow">AUDIT NOTE</span>
          <input
            className="atelier-input flex-1 py-1.5 text-[12px]"
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            placeholder="Audit note description..."
          />
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          {errorMsg}
        </div>
      )}

      {verifyResult && (
        <div
          className={`space-y-1 rounded-xl border p-4 text-[12px] ${
            verifyResult.valid
              ? 'border-[#3d9c72]/45 bg-[#123325]/60 text-[#7be0b1]'
              : 'border-[#d65c74]/45 bg-[#441320]/70 text-[#f4a5b4]'
          }`}
        >
          <div className="flex items-center gap-2 font-medium">
            {verifyResult.valid ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
            <span>
              {verifyResult.reason} ({verifyResult.total_records} record(s) verified)
            </span>
          </div>
          <div className="text-[11px] opacity-85">{verifyResult.disclaimer}</div>
        </div>
      )}

      {checkpoints.length > 0 && (
        <div className="atelier-surface p-5">
          <div className="eyebrow mb-3 text-[#e7cc78]">SIGNED CHAIN-HEAD CHECKPOINTS ({checkpoints.length})</div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {checkpoints.slice(0, 6).map((cp) => (
              <div key={cp.id} className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3 text-[11px]">
                <div className="mono text-[#e7cc78]">Seq #{cp.sequence_no} · {cp.signing_key_id}</div>
                <div className="mono mt-1 truncate text-[10px] text-[#98938a]">{cp.head_hash}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="atelier-surface overflow-hidden">
        <div className="hairline-b flex items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck size={15} className="text-[#e7cc78]" />
            <span className="font-editorial text-[20px] font-medium text-[#f5f3ee]">Sealed Event Register</span>
          </div>
          <span className="mono text-[11px] text-[#98938a]">{records.length} ENTRIES · SHA-256 + ED25519</span>
        </div>

        {recordsQuery.isLoading ? (
          <div className="p-6 text-[12px] text-[#98938a]">Loading ledger records...</div>
        ) : records.length === 0 ? (
          <div className="p-6 text-[12px] text-[#98938a]">No ledger entries recorded yet.</div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {records.map((r) => (
              <div key={r.id} className="p-6 transition hover:bg-white/[0.02]">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[11px] font-medium text-[#e7cc78]">
                        #{String(r.sequence_no).padStart(3, '0')} · {r.event_type}
                      </span>
                      <Pill tone="neutral">{r.entity_type}</Pill>
                      {r.actor_role && <Pill tone="gold">{r.actor_role}</Pill>}
                    </div>
                    <div className="mt-1.5 text-[13px] font-medium text-[#f5f3ee]">{r.description}</div>
                    <div className="mono mt-2 space-y-0.5 text-[10px] text-[#8f8a81] break-all">
                      <div>RECORD HASH: {r.record_hash}</div>
                      <div>PREV HASH: {r.previous_hash}</div>
                      <div>KEY: {r.signing_key_id}</div>
                    </div>
                  </div>
                  <div className="mono text-[10px] text-[#8f8a81]">
                    {new Date(r.created_at).toLocaleString()}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
