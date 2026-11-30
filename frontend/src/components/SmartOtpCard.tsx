import React, { useState } from 'react';

interface SmartOtpCardProps {
  otpCode: string;
  service?: string | null;
  expiryHint?: string | null;
  onCopySuccess?: () => void;
}

const SERVICE_COLORS: Record<string, { bg: string; text: string; border: string }> = {
  Google: { bg: 'bg-red-50 dark:bg-red-950/40', text: 'text-red-700 dark:text-red-300', border: 'border-red-200 dark:border-red-800' },
  Amazon: { bg: 'bg-amber-50 dark:bg-amber-950/40', text: 'text-amber-700 dark:text-amber-300', border: 'border-amber-200 dark:border-amber-800' },
  GitHub: { bg: 'bg-purple-50 dark:bg-purple-950/40', text: 'text-purple-700 dark:text-purple-300', border: 'border-purple-200 dark:border-purple-800' },
  Meta: { bg: 'bg-blue-50 dark:bg-blue-950/40', text: 'text-blue-700 dark:text-blue-300', border: 'border-blue-200 dark:border-blue-800' },
  Microsoft: { bg: 'bg-cyan-50 dark:bg-cyan-950/40', text: 'text-cyan-700 dark:text-cyan-300', border: 'border-cyan-200 dark:border-cyan-800' },
  Apple: { bg: 'bg-gray-100 dark:bg-gray-800', text: 'text-gray-800 dark:text-gray-200', border: 'border-gray-300 dark:border-gray-700' },
  Discord: { bg: 'bg-indigo-50 dark:bg-indigo-950/40', text: 'text-indigo-700 dark:text-indigo-300', border: 'border-indigo-200 dark:border-indigo-800' },
  Netflix: { bg: 'bg-rose-50 dark:bg-rose-950/40', text: 'text-rose-700 dark:text-rose-300', border: 'border-rose-200 dark:border-rose-800' },
  Uber: { bg: 'bg-zinc-100 dark:bg-zinc-800', text: 'text-zinc-800 dark:text-zinc-200', border: 'border-zinc-300 dark:border-zinc-700' },
  Stripe: { bg: 'bg-violet-50 dark:bg-violet-950/40', text: 'text-violet-700 dark:text-violet-300', border: 'border-violet-200 dark:border-violet-800' },
  PayPal: { bg: 'bg-sky-50 dark:bg-sky-950/40', text: 'text-sky-700 dark:text-sky-300', border: 'border-sky-200 dark:border-sky-800' },
};

export const SmartOtpCard: React.FC<SmartOtpCardProps> = ({
  otpCode,
  service,
  expiryHint,
  onCopySuccess,
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(otpCode);
    }
    setCopied(true);
    onCopySuccess?.();
    setTimeout(() => setCopied(false), 2000);
  };

  const brandStyle = (service && SERVICE_COLORS[service]) || {
    bg: 'bg-cyan-50 dark:bg-cyan-950/40',
    text: 'text-cyan-700 dark:text-cyan-300',
    border: 'border-cyan-200 dark:border-cyan-800',
  };

  return (
    <div className={`p-4 rounded-2xl border ${brandStyle.border} ${brandStyle.bg} backdrop-blur-md shadow-md my-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 relative overflow-hidden`}>
      <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-white/50 dark:via-white/20 to-transparent" />
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <span className="text-sm">🔑</span>
          <span className="text-xs font-bold uppercase tracking-wider text-gray-700 dark:text-gray-300">
            Smart OTP Extracted
          </span>
          {service && (
            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${brandStyle.text} border ${brandStyle.border} bg-white/80 dark:bg-gray-900/80 backdrop-blur-sm shadow-2xs`}>
              {service}
            </span>
          )}
        </div>
        <div className="flex items-baseline gap-3">
          <div className="font-mono text-2xl sm:text-3xl font-black tracking-widest text-gray-900 dark:text-white select-all">
            {otpCode}
          </div>
          {expiryHint && (
            <span className="text-[11px] font-medium text-amber-600 dark:text-amber-400">
              ⏱️ Valid for {expiryHint}
            </span>
          )}
        </div>
      </div>

      <button
        onClick={handleCopy}
        className={`px-4 py-2.5 rounded-xl font-bold text-xs transition-all shadow-sm cursor-pointer flex items-center justify-center gap-1.5 shrink-0 ${
          copied
            ? 'bg-emerald-600 text-white shadow-emerald-500/25'
            : 'btn-primary shadow-glow-cyan/30'
        }`}
        aria-label="Copy verification code"
      >
        <span>{copied ? '✓ Copied!' : '📋 Copy Code'}</span>
      </button>
    </div>
  );
};
