'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertCircle, BookOpen, Send, X } from 'lucide-react';
import { fetchExchangeTransactions, fetchJobs } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useDemoStore } from '@/lib/demo-store';
import { formatINR } from '@/lib/utils';

interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  groundedRecord?: string;
}

export default function AssistantDrawer({
  apiConnected,
  open,
  onClose,
}: {
  apiConnected: boolean;
  open?: boolean;
  onClose?: () => void;
}) {
  const { token, role } = useAuth();
  const { assistantOpen, setAssistantOpen, receipts, jobs } = useDemoStore();
  const isOpen = open !== undefined ? open : assistantOpen;
  const handleClose = onClose || (() => setAssistantOpen(false));

  const txQuery = useQuery({
    queryKey: ['explainer-txs', token],
    queryFn: () => fetchExchangeTransactions(token!),
    enabled: Boolean(token && isOpen && role !== 'karigar' && role !== 'customer'),
    retry: 0,
  });

  const jobsQuery = useQuery({
    queryKey: ['explainer-jobs', token],
    queryFn: () => fetchJobs(token!),
    enabled: Boolean(token && isOpen && role !== 'customer'),
    retry: 0,
  });

  const liveTxs = txQuery.data?.items || [];
  const liveJobs = jobsQuery.data?.items || [];

  const [selectedRef, setSelectedRef] = useState<string>('');
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'init-1',
      sender: 'assistant',
      text: 'Select a recorded exchange transaction or karigar job card to review its itemized figures or reconciliation variance. Authoritative calculations are always performed by the backend Decimal engine (no LLM).',
    },
  ]);

  if (!isOpen) return null;

  const defaultRef =
    selectedRef ||
    liveTxs[0]?.transaction_code ||
    liveJobs[0]?.job_code ||
    receipts[0]?.transaction_code ||
    jobs[0]?.job_code ||
    '';

  const sendPrompt = (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed) return;

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, sender: 'user', text: trimmed };

    const matchedLiveTx = liveTxs.find((t) => t.transaction_code === defaultRef);
    const matchedLiveJob = liveJobs.find((j) => j.job_code === defaultRef);
    const matchedReceipt = receipts.find((r) => r.transaction_code === defaultRef);
    const matchedJob = jobs.find((j) => j.job_code === defaultRef);

    let replyText = '';
    if (matchedLiveTx) {
      replyText = `Recorded Backend Exchange ${matchedLiveTx.transaction_code}: Customer "${matchedLiveTx.customer_display_name}", Type ${matchedLiveTx.transaction_type}, Status ${matchedLiveTx.status}, Exchange Credit ${formatINR(Number(matchedLiveTx.exchange_credit_inr), 2)}, GST ${formatINR(Number(matchedLiveTx.gst_total_inr), 2)}, Net Settlement ${formatINR(Number(matchedLiveTx.net_settlement_inr), 2)}.`;
    } else if (matchedLiveJob) {
      const varTxt =
        matchedLiveJob.signed_variance_g != null
          ? `${Number(matchedLiveJob.signed_variance_g).toFixed(4)} g`
          : 'pending reconciliation';
      replyText = `Recorded Backend Job ${matchedLiveJob.job_code} (${matchedLiveJob.karigar_name}, ${matchedLiveJob.purity_karat}): Issued ${Number(matchedLiveJob.issued_gold_g).toFixed(4)} g, Status ${matchedLiveJob.status}, Signed Variance ${varTxt}.`;
    } else if (!apiConnected && matchedReceipt) {
      replyText = `Preview Record ${matchedReceipt.transaction_code}: ${matchedReceipt.net_gold_weight_g.toFixed(3)} g net gold, ${formatINR(matchedReceipt.deductions_total_inr, 2)} disclosed deductions, ${formatINR(matchedReceipt.net_settlement_inr, 2)} net settlement.`;
    } else if (!apiConnected && matchedJob) {
      replyText = `Preview Job ${matchedJob.job_code} (${matchedJob.karigar_name}): issued ${matchedJob.issued_gold_g.toFixed(3)} g, status ${matchedJob.status}, variance ${(matchedJob.signed_variance_g ?? 0).toFixed(3)} g.`;
    } else {
      replyText = 'Select a persisted record above to inspect its exact backend values.';
    }

    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: `a-${Date.now() + 1}`, sender: 'assistant', text: replyText, groundedRecord: defaultRef },
    ]);
    setInput('');
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/65 backdrop-blur-sm"
      onClick={handleClose}
    >
      <aside
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-[420px] flex-col border-l border-white/[0.1] bg-[#0e0e11] text-[#f5f3ee] shadow-2xl"
      >
        <div className="hairline-b flex items-center justify-between px-5 py-4">
          <div className="flex items-center gap-2.5">
            <BookOpen size={16} className="text-[#e7cc78]" />
            <div>
              <div className="font-editorial text-[19px] font-semibold leading-none">Record Explainer</div>
              <div className="eyebrow mt-1">DETERMINISTIC UTILITY · NO LLM</div>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            className="rounded-lg p-1.5 text-[#98938a] hover:bg-white/[0.06] hover:text-[#f5f3ee]"
            aria-label="Close record explainer"
          >
            <X size={16} />
          </button>
        </div>

        <div className="hairline-b bg-white/[0.02] px-5 py-3">
          <div className="flex items-start gap-2 text-[11px] leading-relaxed text-[#d8cbb8]">
            <AlertCircle size={14} className="mt-0.5 shrink-0 text-[#e7cc78]" />
            <span>
              <b>Deterministic Explainer:</b> Quotes exact recorded backend values only (no LLM).
            </span>
          </div>
        </div>

        <div className="hairline-b px-5 py-3">
          <select
            className="atelier-input py-1.5 text-[12px]"
            value={defaultRef}
            onChange={(e) => setSelectedRef(e.target.value)}
            aria-label="Select record"
          >
            {liveTxs.map((t) => (
              <option key={t.id} value={t.transaction_code}>
                {t.transaction_code} — {t.customer_display_name} (Live)
              </option>
            ))}
            {liveJobs.map((j) => (
              <option key={j.id} value={j.job_code}>
                {j.job_code} — {j.design_name} (Live)
              </option>
            ))}
            {liveTxs.length === 0 &&
              liveJobs.length === 0 &&
              receipts.map((r) => (
                <option key={r.id} value={r.transaction_code}>
                  {r.transaction_code} — {r.customer_display_name}
                </option>
              ))}
          </select>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`rounded-xl border px-3.5 py-2.5 text-[12px] leading-relaxed ${
                m.sender === 'user'
                  ? 'ml-8 border-[#d4af37]/30 bg-[#d4af37]/10 text-[#f5f3ee]'
                  : 'mr-4 border-white/[0.08] bg-white/[0.03] text-[#d8d4cc]'
              }`}
            >
              {m.text}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendPrompt(input || `Explain ${defaultRef}`);
          }}
          className="hairline-t flex items-center gap-2 px-4 py-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask for recorded breakdown..."
            className="atelier-input py-2 text-[12px]"
          />
          <button type="submit" className="btn-atelier px-3 py-2" aria-label="Send">
            <Send size={13} />
          </button>
        </form>
      </aside>
    </div>
  );
}
