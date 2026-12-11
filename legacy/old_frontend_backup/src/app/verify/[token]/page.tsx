'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Landmark, LockKeyhole, ShieldAlert, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { fetchPublicVerification } from '@/lib/api';
import { useDemoStore } from '@/lib/demo-store';
import { formatGrams, formatINR } from '@/lib/utils';

export default function PublicVerificationPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token || '';
  const { findReceiptByToken } = useDemoStore();
  const demoReceipt = findReceiptByToken(token);

  const remoteVerify = useQuery({
    queryKey: ['verify-token', token],
    queryFn: () => fetchPublicVerification(token),
    retry: 0,
    enabled: Boolean(token),
  });

  const isRemoteValid = remoteVerify.isSuccess && remoteVerify.data?.status === 'VALID';
  const isDemoValid = !remoteVerify.isSuccess && Boolean(demoReceipt);

  return (
    <div className="mx-auto flex min-h-screen max-w-[540px] flex-col justify-between px-4 py-8">
      <div className="space-y-6">
        {/* Atelier Header */}
        <div className="flex items-center justify-between border-b border-[#ddd4c2] pb-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center border border-[#9a7b3e] bg-[#1c1a17] text-[#c4a86e]">
              <Landmark size={15} />
            </div>
            <div>
              <div className="font-editorial text-[19px] font-semibold leading-none">Jewellers Promise</div>
              <div className="eyebrow mt-1">PUBLIC RECEIPT VERIFICATION · MODULE E</div>
            </div>
          </Link>
          <Pill tone={isRemoteValid ? 'forest' : isDemoValid ? 'gold' : 'oxblood'}>
            {isRemoteValid ? 'VERIFIED' : isDemoValid ? 'DEMO PREVIEW' : 'INVALID'}
          </Pill>
        </div>

        {(isRemoteValid || isDemoValid) && demoReceipt && (
          <article className="atelier-frame space-y-5 p-6">
            <div className="flex items-start gap-3 border border-[#bdd1c5] bg-[#eef5f0] p-4 text-[#264d38]">
              <ShieldCheck size={20} className="mt-0.5 shrink-0" />
              <div>
                <div className="text-[13px] font-semibold">
                  {isRemoteValid ? 'Cryptographic Signature Verified' : 'Demo Session Receipt Verified'}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed">
                  {isRemoteValid
                    ? 'This receipt matches the signed record stored by the issuer.'
                    : 'FastAPI backend is offline; this matches the receipt issued in your current preview session.'}
                </p>
              </div>
            </div>

            <div className="space-y-2 border-b border-[#e6decb] pb-4 text-[12px]">
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Issuing House</span>
                <b>Meena Heritage Jewellers (Demo)</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Receipt Identity</span>
                <b className="mono">{demoReceipt.transaction_code}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Certificate Ref</span>
                <b className="mono">{demoReceipt.certificate_code}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Verification Timestamp</span>
                <b className="mono text-[11px]">{new Date(demoReceipt.created_at).toLocaleString()}</b>
              </div>
            </div>

            <div className="space-y-2 border-b border-[#e6decb] pb-4 text-[12px]">
              <div className="eyebrow">ORNAMENT &amp; SETTLEMENT SUMMARY (NO PRIVATE PII)</div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Item</span>
                <b>{demoReceipt.item_description}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Gross / Net Gold</span>
                <b className="tabular-nums">
                  {formatGrams(demoReceipt.gross_weight_g)} / {formatGrams(demoReceipt.net_gold_weight_g)}
                </b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Tested Purity</span>
                <b className="tabular-nums">{(demoReceipt.tested_purity_fraction * 100).toFixed(2)}%</b>
              </div>
              <div className="flex justify-between text-[#6b2737]">
                <span>Disclosed Deductions</span>
                <b className="tabular-nums">− {formatINR(demoReceipt.deductions_total_inr, 2)}</b>
              </div>
              <div className="flex justify-between pt-2 text-[14px]">
                <b>Net Settlement</b>
                <b className="font-editorial tabular-nums text-[22px]">{formatINR(demoReceipt.net_settlement_inr, 2)}</b>
              </div>
            </div>

            <div className="bg-[#f6f2e9] p-3.5 text-[10px] text-[#554e44]">
              <div className="flex items-center gap-1.5 font-semibold text-[#1c1a17]">
                <LockKeyhole size={12} /> SHA-256 Payload Digest
              </div>
              <div className="mono mt-1 break-all text-[9px]">{demoReceipt.payload_sha256}</div>
            </div>
          </article>
        )}

        {!isRemoteValid && !isDemoValid && !remoteVerify.isLoading && (
          <div className="atelier-frame space-y-3 p-6 text-center">
            <ShieldAlert size={24} className="mx-auto text-[#6b2737]" />
            <div className="font-editorial text-[22px] font-semibold">Verification Token Not Found</div>
            <p className="text-[12px] text-[#6e685f]">
              Token <code className="mono">{token}</code> is invalid, expired, or from another session while the backend
              is offline.
            </p>
          </div>
        )}

        <div>
          <Button variant="secondary" size="sm" asChild>
            <Link href="/exchange">
              <ArrowLeft size={13} /> Return to Atelier
            </Link>
          </Button>
        </div>
      </div>

      <p className="mt-8 text-center text-[10px] text-[#7c7468]">
        A valid digital signature confirms data integrity and issuer identity; it does not independently prove physical
        gold purity.
      </p>
    </div>
  );
}
