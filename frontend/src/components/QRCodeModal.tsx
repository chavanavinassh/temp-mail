import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

interface QRCodeModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  url: string;
  badgeText?: string;
  expiresInSeconds?: number;
}

export const QRCodeModal: React.FC<QRCodeModalProps> = ({
  isOpen,
  onClose,
  title,
  subtitle,
  url,
  badgeText = 'Instant Sync',
  expiresInSeconds,
}) => {
  const [qrDataUrl, setQrDataUrl] = useState<string>('');
  const [copied, setCopied] = useState<boolean>(false);
  const [targetTime] = useState<number>(() => Date.now() + (expiresInSeconds || 0) * 1000);
  const [currentTime, setCurrentTime] = useState<number>(() => Date.now());

  useEffect(() => {
    if (!isOpen || !expiresInSeconds) return;
    const interval = setInterval(() => {
      setCurrentTime(Date.now());
    }, 1000);
    return () => clearInterval(interval);
  }, [isOpen, expiresInSeconds]);

  const secondsRemaining = expiresInSeconds
    ? Math.max(0, Math.ceil((targetTime - currentTime) / 1000))
    : 0;

  useEffect(() => {
    if (!isOpen || !url) return;

    QRCode.toDataURL(url, {
      width: 256,
      margin: 2,
      color: {
        dark: '#0f172a',
        light: '#ffffff',
      },
    })
      .then((dataUri) => setQrDataUrl(dataUri))
      .catch((err) => console.error('Failed to generate QR code', err));
  }, [isOpen, url]);

  if (!isOpen) return null;

  const copyUrl = async () => {
    await navigator.clipboard.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const formatCountdown = (secs: number) => {
    const mins = Math.floor(secs / 60);
    const s = secs % 60;
    return `${mins}m ${s < 10 ? '0' : ''}${s}s`;
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-md animate-in fade-in duration-150"
    >
      <div className="card relative w-full max-w-sm rounded-3xl bg-white/85 dark:bg-slate-900/85 backdrop-blur-2xl border-white/80 dark:border-white/10 p-6 shadow-2xl text-center overflow-hidden">
        <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-cyan-500/40 to-transparent" />
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 text-lg cursor-pointer"
          aria-label="Close modal"
        >
          ✕
        </button>

        {/* Badge */}
        <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 bg-cyan-50 dark:bg-cyan-950/60 border border-cyan-200 dark:border-cyan-500/40 px-3 py-0.5 rounded-full mb-2">
          {badgeText}
        </span>

        {/* Title & Subtitle */}
        <h3 className="text-lg font-bold text-gray-900 dark:text-white">
          {title}
        </h3>
        {subtitle && (
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-xs mx-auto">
            {subtitle}
          </p>
        )}

        {/* QR Code Container */}
        <div className="my-5 flex items-center justify-center">
          <div className="p-3 bg-white rounded-2xl shadow-md border border-gray-100 dark:border-gray-800">
            {qrDataUrl ? (
              <img
                src={qrDataUrl}
                alt="QR Code"
                className="w-56 h-56 rounded-xl object-contain"
              />
            ) : (
              <div className="w-56 h-56 flex items-center justify-center text-xs text-gray-400">
                Generating QR code...
              </div>
            )}
          </div>
        </div>

        {/* Countdown */}
        {secondsRemaining > 0 && (
          <div className="text-xs text-amber-600 dark:text-amber-400 mb-3 flex items-center justify-center gap-1 font-medium">
            <span>⏱️ Expires in:</span>
            <span className="font-mono font-bold">{formatCountdown(secondsRemaining)}</span>
          </div>
        )}

        {/* Link Field & Copy Button */}
        <div className="space-y-3">
          <div className="p-2.5 rounded-xl bg-gray-50 dark:bg-gray-800/60 border border-gray-200 dark:border-gray-700 text-left font-mono text-[11px] text-gray-700 dark:text-gray-300 truncate">
            {url}
          </div>
          <button
            onClick={copyUrl}
            className="btn-primary w-full py-2.5 px-4 rounded-xl text-xs font-bold cursor-pointer flex items-center justify-center gap-1.5"
          >
            <span>{copied ? '✓ Copied to Clipboard!' : '📋 Copy Link'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
