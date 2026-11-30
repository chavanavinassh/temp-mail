import React, { useState } from 'react';

export type LegalTab = 'privacy' | 'terms';

interface LegalModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialTab?: LegalTab;
}

export const LegalModal: React.FC<LegalModalProps> = ({
  isOpen,
  onClose,
  initialTab = 'privacy',
}) => {
  const [activeTab, setActiveTab] = useState<LegalTab>(initialTab);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="legal-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-md p-4 animate-fade-in"
    >
      <div className="card bg-white/85 dark:bg-slate-900/85 backdrop-blur-2xl rounded-3xl shadow-2xl border-white/80 dark:border-white/10 w-full max-w-3xl max-h-[85vh] flex flex-col overflow-hidden relative">
        <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-cyan-500/40 to-transparent" />
        {/* Header */}
        <div className="px-6 py-4 border-b border-gray-100 dark:border-gray-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-xl">⚖️</span>
            <div>
              <h2
                id="legal-modal-title"
                className="text-lg font-bold text-gray-900 dark:text-white"
              >
                Terms & Privacy Policy
              </h2>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Global Receive-Only Disposable Email Infrastructure • Privacy by Design
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close legal modal"
            className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 text-2xl leading-none p-1"
          >
            &times;
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="flex border-b border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-950 px-6 gap-2 overflow-x-auto">
          <button
            onClick={() => setActiveTab('privacy')}
            className={`py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'privacy'
                ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
                : 'border-transparent text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
            }`}
          >
            Privacy Policy
          </button>
          <button
            onClick={() => setActiveTab('terms')}
            className={`py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'terms'
                ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
                : 'border-transparent text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
            }`}
          >
            Terms of Service
          </button>
        </div>

        {/* Tab Content */}
        <div className="p-6 overflow-y-auto space-y-4 text-sm text-gray-700 dark:text-gray-300 leading-relaxed">
          {activeTab === 'privacy' && (
            <div className="space-y-4">
              <div className="bg-cyan-50 dark:bg-cyan-950/40 border border-cyan-200 dark:border-cyan-800 rounded-lg p-3 text-xs text-cyan-800 dark:text-cyan-300">
                <strong>Global Privacy Commitment:</strong> Operating strictly on Data Minimization and Purpose Limitation. We strip tracking pixels automatically, log zero sender IPs, and never store raw email bodies in server access logs.
              </div>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">1. Ephemeral Processing</h3>
              <p>
                Inbound emails are stored temporarily in encrypted object storage and are purged permanently upon expiration according to your selected plan (Free: 10m, Basic: 7d, Premium: 30d, Business: 90d).
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">2. Zero Outbound Data</h3>
              <p>
                Because this platform is strictly receive-only, no outgoing mail logs, recipient contact books, or SMTP transmission data are ever generated or stored.
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">3. Tracking Pixel Stripping</h3>
              <p>
                We inspect HTML bodies in real-time to neutralize invisible 1x1 tracking beacons, preventing remote senders from detecting your read status, IP address, or device fingerprint.
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">4. International Standards</h3>
              <p>
                Our receive-only architecture aligns with international data protection requirements including EU GDPR (Regulation 2016/679), California Consumer Privacy Act (CCPA/CPRA), and standard privacy benchmarks.
              </p>
            </div>
          )}

          {activeTab === 'terms' && (
            <div className="space-y-4">
              <h3 className="font-bold text-base text-gray-900 dark:text-white">1. Strict Receive-Only Mandate</h3>
              <p>
                The platform is architected exclusively for receiving inbound communications. Outbound email generation, relaying, and SMTP submissions are strictly blocked at the kernel and network firewall level.
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">2. Prohibited Uses</h3>
              <p>
                You may not use disposable inboxes for fraudulent transactions, cyberattacks, malware propagation, bot orchestration, or receipt of unlawful materials.
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">3. Automated Abuse Suspension</h3>
              <p>
                Any temporary inbox that receives three (3) or more valid abuse or phishing reports within a rolling one-hour window is automatically suspended.
              </p>
              <h3 className="font-bold text-base text-gray-900 dark:text-white">4. Governing Law</h3>
              <p>
                These Terms are governed by international commercial standards for cloud communication services without conflict of laws principles.
              </p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-950 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm font-semibold rounded-lg bg-gray-800 hover:bg-gray-900 dark:bg-gray-700 dark:hover:bg-gray-600 text-white transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
