'use client';

import { useState } from 'react';
import { AlertCircle, BookOpen, Globe, Send, X } from 'lucide-react';
import { useDemoStore } from '@/lib/demo-store';
import { formatINR } from '@/lib/utils';

interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  groundedRecord?: string;
}

export default function AssistantDrawer({ apiConnected }: { apiConnected: boolean }) {
  const { assistantOpen, setAssistantOpen, receipts, jobs } = useDemoStore();
  const [language, setLanguage] = useState<'en' | 'kn'>('en');
  const [selectedRef, setSelectedRef] = useState<string>(receipts[0]?.transaction_code || 'JOB-0248');
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'init-1',
      sender: 'assistant',
      text: 'Select a recorded exchange receipt or karigar job card to review its itemized figures or reconciliation variance. Authoritative calculations are always performed by the backend Decimal engine.',
    },
  ]);

  if (!assistantOpen) return null;

  const sendPrompt = (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed) return;

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, sender: 'user', text: trimmed };
    const matchedReceipt = receipts.find((r) => r.transaction_code === selectedRef);
    const matchedJob = jobs.find((j) => j.job_code === selectedRef);

    let replyText = '';
    if (!apiConnected) {
      if (language === 'kn') {
        replyText = 'ಸೂಚನೆ (Configuration Required): Lyzr / Gemini ಸೇವೆ ಸಂಪರ್ಕಗೊಂಡಿಲ್ಲ. ದಾಖಲಾದ ಮಾಹಿತಿ: ';
        if (matchedReceipt) {
          replyText += `${matchedReceipt.transaction_code} — ನಿವ್ವಳ ತೂಕ ${matchedReceipt.net_gold_weight_g.toFixed(3)} g, ಕಡಿತಗಳು ${formatINR(matchedReceipt.deductions_total_inr, 2)}, ಅಂತಿಮ ಮೊತ್ತ ${formatINR(matchedReceipt.net_settlement_inr, 2)}.`;
        } else if (matchedJob) {
          replyText += `${matchedJob.job_code} (${matchedJob.karigar_name}) — ನೀಡಿದ ಚಿನ್ನ ${matchedJob.issued_gold_g.toFixed(3)} g, ವ್ಯತ್ಯಾಸ ${(matchedJob.signed_variance_g ?? 0).toFixed(3)} g.`;
        } else {
          replyText += 'ಬ್ಯಾಕೆಂಡ್ AI ಕೀ (LYZR_API_KEY / GEMINI_API_KEY) ಕಾನ್ಫಿಗರ್ ಮಾಡಿದ ನಂತರ ಪೂರ್ಣ ವಿವರಣೆ ಲಭ್ಯವಾಗುತ್ತದೆ.';
        }
      } else {
        replyText = 'Configuration Required: Backend Lyzr / Gemini credentials are not active in this preview. Recorded figures for the selected entry: ';
        if (matchedReceipt) {
          replyText += `${matchedReceipt.transaction_code} records ${matchedReceipt.net_gold_weight_g.toFixed(3)} g net gold at ${(matchedReceipt.tested_purity_fraction * 100).toFixed(1)}% tested purity, ${formatINR(matchedReceipt.deductions_total_inr, 2)} in disclosed deductions, and ${formatINR(matchedReceipt.net_settlement_inr, 2)} net settlement.`;
        } else if (matchedJob) {
          replyText += `${matchedJob.job_code} (${matchedJob.karigar_name}) issued ${matchedJob.issued_gold_g.toFixed(3)} g, currently ${matchedJob.status}, with signed variance ${(matchedJob.signed_variance_g ?? 0).toFixed(3)} g.`;
        } else {
          replyText += 'Configure LYZR_API_KEY or GEMINI_API_KEY on the FastAPI backend to enable live narrative explanations.';
        }
      }
    }

    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: `a-${Date.now() + 1}`, sender: 'assistant', text: replyText, groundedRecord: selectedRef },
    ]);
    setInput('');
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#1c1a17]/35"
      onClick={() => setAssistantOpen(false)}
    >
      <aside
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-[420px] flex-col border-l border-[#d5cbb8] bg-[#fbf9f4]"
      >
        <div className="hairline-b flex items-center justify-between px-5 py-4">
          <div className="flex items-center gap-2.5">
            <BookOpen size={16} className="text-[#9a7b3e]" />
            <div>
              <div className="font-editorial text-[18px] font-semibold leading-none">Business Assistant</div>
              <div className="eyebrow mt-1">RECORD EXPLANATION UTILITY · MODULE F</div>
            </div>
          </div>
          <button
            onClick={() => setAssistantOpen(false)}
            className="p-1.5 text-[#6e685f] hover:text-[#1c1a17]"
            aria-label="Close business assistant"
          >
            <X size={16} />
          </button>
        </div>

        <div className="hairline-b bg-[#f3ede0] px-5 py-3">
          <div className="flex items-start gap-2 text-[11px] leading-relaxed text-[#614e2a]">
            <AlertCircle size={14} className="mt-0.5 shrink-0" />
            <span>
              <b>Configuration Required:</b> Server-side <code>LYZR_API_KEY</code> is not connected. Responses quote
              exact session records only.
            </span>
          </div>
        </div>

        <div className="hairline-b flex items-center justify-between gap-2 px-5 py-3">
          <select
            className="atelier-input py-1.5 text-[12px]"
            value={selectedRef}
            onChange={(e) => setSelectedRef(e.target.value)}
            aria-label="Select record"
          >
            {receipts.map((r) => (
              <option key={r.id} value={r.transaction_code}>
                Receipt: {r.transaction_code}
              </option>
            ))}
            {jobs.map((j) => (
              <option key={j.id} value={j.job_code}>
                Job: {j.job_code} ({j.karigar_name})
              </option>
            ))}
          </select>

          <button
            onClick={() => setLanguage((l) => (l === 'en' ? 'kn' : 'en'))}
            className="btn-atelier-outline shrink-0 py-1.5 text-[11px]"
          >
            <Globe size={12} />
            {language === 'en' ? 'English' : 'ಕನ್ನಡ'}
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-5">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`border p-3.5 text-[12px] leading-relaxed ${
                m.sender === 'user'
                  ? 'ml-8 border-[#1c1a17] bg-[#1c1a17] text-[#fbf9f4]'
                  : 'mr-4 border-[#ddd4c2] bg-[#fdfcf8] text-[#1c1a17]'
              }`}
            >
              {m.groundedRecord && (
                <div className="eyebrow mb-1 text-[#9a7b3e]">REF · {m.groundedRecord}</div>
              )}
              <p>{m.text}</p>
            </div>
          ))}
        </div>

        <div className="hairline-t bg-[#fdfcf8] p-4">
          <div className="mb-2.5 flex flex-wrap gap-1.5">
            {['Explain deductions on this receipt', 'Summarize job-card variance'].map((q) => (
              <button
                key={q}
                onClick={() => sendPrompt(q)}
                className="border border-[#ddd4c2] bg-[#f6f2e9] px-2.5 py-1 text-[10px] text-[#554e44] hover:border-[#9a7b3e]"
              >
                {q}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendPrompt(input);
            }}
            className="flex gap-2"
          >
            <input
              className="atelier-input py-2 text-[12px]"
              placeholder={language === 'en' ? 'Inquire about a recorded entry...' : 'ದಾಖಲೆಯ ಬಗ್ಗೆ ಕೇಳಿ...'}
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" className="btn-atelier px-3.5" aria-label="Send inquiry">
              <Send size={13} />
            </button>
          </form>
        </div>
      </aside>
    </div>
  );
}
