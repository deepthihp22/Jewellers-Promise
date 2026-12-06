'use client';

import { useState } from 'react';
import { AlertTriangle, CheckCircle2, CircleHelp, Plus, RefreshCw, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { useDemoStore } from '@/lib/demo-store';

export default function TrustLedgerPage() {
  const { ledger, appendLedgerEvent, verifyLedgerChain, simulateTamper, tampered } = useDemoStore();
  const [verifyResult, setVerifyResult] = useState<{
    valid: boolean;
    brokenSequence: number | null;
    reason: string;
  } | null>(null);

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#9a7b3e]">TRUST LEDGER · MODULE F</div>
          <h1 className="font-editorial text-[34px] font-semibold tracking-[-0.02em] md:text-[42px]">
            Cryptographic Hash-Chain Ledger.
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#6e685f]">
            Every finalized exchange, karigar handover, and inventory transition is canonically serialized and linked to
            the previous record&apos;s SHA-256 digest.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={async () => setVerifyResult(await verifyLedgerChain())} disabled={!ledger.length}>
            <RefreshCw size={13} /> Verify Chain Integrity
          </Button>
          <Button variant="secondary" onClick={simulateTamper} disabled={!ledger.length || tampered}>
            <AlertTriangle size={13} /> Simulate Tampering
          </Button>
          <Button
            onClick={async () => {
              await appendLedgerEvent('MANUAL_AUDIT_NOTE', 'STORE', 'MEENA-BLR-01', 'Daily scale & vault audit sealed', {
                verified_by: 'Meena Heritage Atelier',
              });
              setVerifyResult(null);
            }}
          >
            <Plus size={14} /> Append Event
          </Button>
        </div>
      </section>

      {verifyResult && (
        <div
          className={`flex items-center gap-2.5 border p-4 text-[12px] ${
            verifyResult.valid
              ? 'border-[#bdd1c5] bg-[#eef5f0] text-[#264d38]'
              : 'border-[#c9a3ad] bg-[#f8eef0] text-[#6b2737]'
          }`}
        >
          {verifyResult.valid ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
          <span>{verifyResult.reason}</span>
        </div>
      )}

      <div className="atelier-surface">
        <div className="hairline-b flex items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck size={16} className="text-[#9a7b3e]" />
            <span className="font-editorial text-[20px] font-semibold">Sealed Event Register</span>
          </div>
          <span className="mono text-[11px] text-[#6e685f]">{ledger.length} ENTRIES · SHA-256 + ED25519</span>
        </div>

        <div className="divide-y divide-[#e8e0cf]">
          {ledger.map((r, i) => {
            const isBroken = tampered && i === 0;
            return (
              <div key={r.id} className="p-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[11px] font-semibold text-[#9a7b3e]">
                        SEQ #{String(r.sequence_no).padStart(3, '0')}
                      </span>
                      <Pill tone={isBroken ? 'oxblood' : 'forest'}>{isBroken ? 'MODIFIED' : 'SEALED'}</Pill>
                      <span className="mono text-[10px] text-[#6e685f]">{r.event_type}</span>
                    </div>
                    <div className="mt-1.5 text-[14px] font-medium">{r.description}</div>
                    <div className="mono mt-1 text-[10px] text-[#6e685f]">
                      REF: {r.entity_type} ({r.entity_id}) · ACTOR: {r.actor_name} · {new Date(r.created_at).toLocaleString()}
                    </div>
                  </div>
                  <span className="mono text-[10px] text-[#7c7468]">KEY: {r.signing_key_id}</span>
                </div>

                <div className="mt-4 grid gap-3 bg-[#f6f2e9] p-3.5 md:grid-cols-2">
                  <div>
                    <div className="eyebrow">PREVIOUS HASH</div>
                    <div className="mono mt-1 break-all text-[10px] text-[#554e44]">{r.previous_hash}</div>
                  </div>
                  <div>
                    <div className="eyebrow">RECORD HASH</div>
                    <div className="mono mt-1 break-all text-[10px] text-[#554e44]">{r.record_hash}</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="flex items-start gap-2.5 border border-[#d8cfc0] bg-[#fbf9f4] p-4 text-[11px] leading-relaxed text-[#554e44]">
        <CircleHelp size={15} className="mt-0.5 shrink-0 text-[#9a7b3e]" />
        <p>
          <b>Accurate Scope:</b> This is a server-side cryptographic hash-chain ledger (not a distributed blockchain).
          Hash chaining and Ed25519 signatures make unauthorized edits detectable during audits.
        </p>
      </div>
    </div>
  );
}
