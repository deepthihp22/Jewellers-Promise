'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Ban, Gem, ShieldAlert, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { fetchPublicVerification, revokeVerificationSessionApi } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { formatGrams, formatINR } from '@/lib/utils';

export default function PublicVerificationPage() {
  const params = useParams<{ token: string }>();
  const qrToken = params?.token || '';
  const { token: authToken, role } = useAuth();
  const queryClient = useQueryClient();
  const canRevoke = Boolean(authToken && ['owner', 'manager', 'staff'].includes(role));

  const remoteVerify = useQuery({
    queryKey: ['verify-token', qrToken],
    queryFn: () => fetchPublicVerification(qrToken),
    retry: 0,
    enabled: Boolean(qrToken),
  });

  const revokeMutation = useMutation({
    mutationFn: (sessionId: string) => revokeVerificationSessionApi(authToken!, sessionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['verify-token', qrToken] });
    },
  });

  const data = remoteVerify.data;
  const status = data?.status;
  const isValid = status === 'VALID';

  return (
    <div className="mx-auto flex min-h-screen max-w-[580px] flex-col justify-between px-4 py-8">
      <div className="space-y-6">
        <div className="flex items-center justify-between border-b border-white/[0.08] pb-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#d4af37]/40 bg-[#d4af37]/10 text-[#e7cc78]">
              <Gem size={15} />
            </div>
            <div>
              <div className="font-editorial text-[19px] font-semibold leading-none text-[#f5f3ee]">
                Jewellers <span className="text-[#e7cc78]">Promise</span>
              </div>
              <div className="eyebrow mt-1">RECEIPT VERIFICATION · MODULE E</div>
            </div>
          </Link>
          <Pill tone={isValid ? 'forest' : status ? 'oxblood' : 'gold'}>
            {remoteVerify.isLoading ? 'CHECKING...' : status || 'ERROR'}
          </Pill>
        </div>

        {remoteVerify.isLoading && (
          <div className="atelier-surface p-6 text-center text-[12px] text-[#98938a]">
            Verifying cryptographic certificate &amp; session token...
          </div>
        )}

        {remoteVerify.isError && (
          <div className="atelier-surface border-[#d65c74]/40 p-6 text-[12px] text-[#f4a5b4]">
            Could not reach verification API. Ensure the FastAPI backend is running.
          </div>
        )}

        {data && isValid && (
          <article className="archival-sheet space-y-5 p-6">
            <div className="flex items-start gap-3 rounded-lg border border-[#bdd1c5] bg-[#eef5f0] p-4 text-[#264d38]">
              <ShieldCheck size={20} className="mt-0.5 shrink-0" />
              <div>
                <div className="text-[13px] font-semibold">Cryptographic Signature Verified</div>
                <p className="mt-1 text-[11px] leading-relaxed">
                  {data.cryptographic_proof?.security_meaning ||
                    'This receipt matches the Ed25519-signed record stored by the issuer.'}
                </p>
              </div>
            </div>

            <div className="space-y-2 border-b border-[#e6decb] pb-4 text-[12px]">
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Issuing House</span>
                <b>{data.store_name || 'Verified Store'}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Receipt Identity</span>
                <b className="mono">{data.transaction_code}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6e685f]">Certificate Ref</span>
                <b className="mono">{data.certificate_code}</b>
              </div>
              {data.issued_at && (
                <div className="flex justify-between">
                  <span className="text-[#6e685f]">Issued At</span>
                  <b className="mono text-[11px]">{new Date(data.issued_at).toLocaleString()}</b>
                </div>
              )}
            </div>

            {data.summary && (
              <div className="grid grid-cols-2 gap-3 border-b border-[#e6decb] pb-4 text-[12px]">
                {data.summary.net_gold_weight_g && (
                  <div>
                    <div className="text-[10px] uppercase text-[#6e685f]">Net Gold</div>
                    <b>{formatGrams(Number(data.summary.net_gold_weight_g))}</b>
                  </div>
                )}
                {data.summary.tested_purity_fraction && (
                  <div>
                    <div className="text-[10px] uppercase text-[#6e685f]">Purity Fraction</div>
                    <b>{Number(data.summary.tested_purity_fraction).toFixed(4)}</b>
                  </div>
                )}
                {data.summary.deductions_total_inr && (
                  <div>
                    <div className="text-[10px] uppercase text-[#6e685f]">Disclosed Deductions</div>
                    <b>{formatINR(Number(data.summary.deductions_total_inr), 2)}</b>
                  </div>
                )}
                {data.summary.net_settlement_inr && (
                  <div>
                    <div className="text-[10px] uppercase text-[#6e685f]">Net Settlement</div>
                    <b className="text-[#6b2737]">{formatINR(Number(data.summary.net_settlement_inr), 2)}</b>
                  </div>
                )}
              </div>
            )}

            <div className="mono text-[10px] text-[#6e685f] space-y-1">
              <div>HASH MATCHES: {String(data.cryptographic_proof?.hash_matches)}</div>
              <div>SIGNATURE VALID: {String(data.cryptographic_proof?.signature_valid)}</div>
              <div>SIGNING KEY: {data.cryptographic_proof?.signing_key_id || '—'}</div>
            </div>

            {canRevoke && data.session_id && (
              <div className="pt-2">
                <Button
                  variant="oxblood"
                  size="sm"
                  disabled={revokeMutation.isPending}
                  onClick={() => revokeMutation.mutate(data.session_id!)}
                >
                  <Ban size={13} /> Revoke QR Session
                </Button>
              </div>
            )}
          </article>
        )}

        {data && !isValid && (
          <div className="atelier-surface border-[#d65c74]/40 space-y-3 p-6">
            <div className="flex items-center gap-2 text-[#f4a5b4]">
              <ShieldAlert size={18} />
              <span className="font-editorial text-[22px] font-medium">Verification Status: {data.status}</span>
            </div>
            <p className="text-[12px] text-[#d8d4cc]">{data.reason || 'This QR token is not valid.'}</p>
            {data.certificate_code && (
              <div className="mono text-[11px] text-[#98938a]">
                Certificate: {data.certificate_code} · Tx: {data.transaction_code}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="pt-6 text-center">
        <Button variant="outline" size="sm" asChild>
          <Link href="/">
            <ArrowLeft size={13} /> Return to Atelier
          </Link>
        </Button>
      </div>
    </div>
  );
}
