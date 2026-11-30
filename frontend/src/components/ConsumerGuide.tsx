import React, { useState } from 'react';

export const ConsumerGuide: React.FC = () => {
  const [openFaq, setOpenFaq] = useState<number | null>(null);

  const faqs = [
    {
      q: 'Is TempMail completely free to use?',
      a: 'Yes, 100%! You can generate disposable email addresses instantly without paying anything or even entering an email address. There are zero subscriptions required for standard temporary email use.',
    },
    {
      q: 'Do I need to sign up or create an account?',
      a: 'No sign up is required. As soon as you open the page, a disposable inbox is generated for you. You only need an account if you want to keep inboxes for longer (7–30 days) or reserve custom usernames.',
    },
    {
      q: 'Can I receive OTP verification codes and password reset links?',
      a: 'Absolutely! Our smart detector automatically scans incoming emails for 4-to-8 digit verification codes and activation links, placing them in a prominent 1-click copy box right at the top of your email.',
    },
    {
      q: 'Can I extend the 10-minute inbox timer?',
      a: 'Yes! Simply click the "+10 Min" button at any time to add 10 more minutes to your inbox lifetime. You can extend it as many times as you need while waiting for your emails.',
    },
    {
      q: 'What happens to my emails after the timer expires?',
      a: 'All emails and messages are automatically and permanently purged by our automated background cleaners. No logs, copies, or traces remain on our servers, ensuring complete privacy.',
    },
    {
      q: 'Are tracking pixels and spyware blocked?',
      a: 'Yes! Senders often embed invisible 1x1 image pixels to track your IP address, physical location, and when you opened their email. TempMail automatically detects and neutralizes all tracking pixels.',
    },
    {
      q: 'Can I use this on my mobile phone?',
      a: 'Yes! You can either visit the website directly on your mobile browser, or click the "📱 QR Code" button on desktop to scan and open your active inbox on your phone instantly.',
    },
  ];

  return (
    <section className="w-full max-w-5xl mx-auto mt-16 px-4 space-y-16">
      {/* 1. HOW IT WORKS IN 3 STEPS */}
      <div>
        <div className="text-center max-w-2xl mx-auto mb-10">
          <span className="text-xs font-bold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 bg-cyan-50 dark:bg-cyan-950/60 px-3.5 py-1.5 rounded-full border border-cyan-300 dark:border-cyan-500/40">
            Simple 3-Step Process
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 dark:text-white mt-3">
            How Temporary Disposable Email Works
          </h2>
          <p className="text-sm sm:text-base text-slate-600 dark:text-slate-400 mt-2">
            Protect your real personal inbox in less than 5 seconds without installing anything.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="card p-6 flex flex-col items-center text-center relative overflow-hidden group hover:border-cyan-500/50 hover:shadow-glow-cyan/20 transition-all">
            <div className="w-12 h-12 rounded-2xl bg-cyan-100 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-500/40 text-cyan-700 dark:text-cyan-300 font-extrabold text-xl flex items-center justify-center mb-4 shadow-xs">
              1
            </div>
            <h3 className="font-bold text-base text-slate-900 dark:text-white mb-2">
              Copy Your Temp Address
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              Click the <strong>Copy</strong> button on your auto-generated address. No password, no registration, and no personal details required.
            </p>
          </div>

          <div className="card p-6 flex flex-col items-center text-center relative overflow-hidden group hover:border-purple-500/50 hover:shadow-glow-purple/20 transition-all">
            <div className="w-12 h-12 rounded-2xl bg-purple-100 dark:bg-purple-950/60 border border-purple-300 dark:border-purple-500/40 text-purple-700 dark:text-purple-300 font-extrabold text-xl flex items-center justify-center mb-4 shadow-xs">
              2
            </div>
            <h3 className="font-bold text-base text-slate-900 dark:text-white mb-2">
              Use on Any Website
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              Paste the disposable address into any signup form, free trial, WiFi login, or download gate instead of your real personal email.
            </p>
          </div>

          <div className="card p-6 flex flex-col items-center text-center relative overflow-hidden group hover:border-emerald-500/50 hover:shadow-glow-emerald/20 transition-all">
            <div className="w-12 h-12 rounded-2xl bg-emerald-100 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-500/40 text-emerald-700 dark:text-emerald-300 font-extrabold text-xl flex items-center justify-center mb-4 shadow-xs">
              3
            </div>
            <h3 className="font-bold text-base text-slate-900 dark:text-white mb-2">
              Get OTPs & Verification
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              Emails appear live in your browser in seconds with audio chime alerts. Copy your 6-digit verification code with just 1 click!
            </p>
          </div>
        </div>
      </div>

      {/* 2. WHY USE TEMPORARY EMAIL (BENEFITS) */}
      <div>
        <div className="text-center max-w-2xl mx-auto mb-10">
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-500/40 px-3.5 py-1.5 rounded-full">
            Consumer Privacy Shield
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 dark:text-white mt-3">
            Why Everyday Users Choose TempMail
          </h2>
          <p className="text-sm sm:text-base text-slate-600 dark:text-slate-400 mt-2">
            The easiest way to browse, sign up, and download content without sacrificing your personal privacy.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">🚫</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              Zero Spam in Your Real Inbox
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Never worry about relentless marketing drip campaigns or promotional newsletters cluttering your primary Gmail or Outlook account.
            </p>
          </div>

          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">🛡️</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              Immunity Against Data Leaks
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              When third-party apps suffer database breaches, your real email address and identity remain completely unexposed and safe.
            </p>
          </div>

          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">🔑</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              Smart OTP Code Detector
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Stop hunting through messy HTML emails. Verification codes and password reset links are automatically detected and pinned for 1-click copy.
            </p>
          </div>

          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">👁️</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              100% Tracking Pixels Blocked
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Marketers embed invisible pixels to monitor your location and IP address. TempMail automatically strips every tracking pixel.
            </p>
          </div>

          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">📱</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              Mobile Phone QR Sync
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Scan the on-screen QR code with your smartphone camera to immediately pair and monitor your disposable email on mobile.
            </p>
          </div>

          <div className="card p-5 space-y-2.5 hover:border-cyan-500/40 transition-all">
            <div className="text-2xl">⏱️</div>
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">
              Auto-Purge & Digital Hygiene
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Your inbox automatically expires and deletes itself. No old emails or data linger on our servers after your session is finished.
            </p>
          </div>
        </div>
      </div>

      {/* 3. FREQUENTLY ASKED QUESTIONS */}
      <div>
        <div className="text-center max-w-2xl mx-auto mb-10">
          <span className="text-xs font-bold uppercase tracking-wider text-purple-700 dark:text-purple-300 bg-purple-50 dark:bg-purple-950/60 border border-purple-300 dark:border-purple-500/40 px-3.5 py-1.5 rounded-full">
            Got Questions?
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 dark:text-white mt-3">
            Frequently Asked Questions
          </h2>
          <p className="text-sm sm:text-base text-slate-600 dark:text-slate-400 mt-2">
            Everything you need to know about using our disposable temporary email service.
          </p>
        </div>

        <div className="max-w-3xl mx-auto space-y-3">
          {faqs.map((faq, idx) => (
            <div
              key={idx}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur-md overflow-hidden"
            >
              <button
                onClick={() => setOpenFaq(openFaq === idx ? null : idx)}
                className="w-full py-4 px-5 text-left font-semibold text-sm text-slate-900 dark:text-white flex items-center justify-between gap-3 hover:bg-slate-50/80 dark:hover:bg-slate-800/50 transition-colors cursor-pointer"
              >
                <span>{faq.q}</span>
                <span className="text-cyan-500 text-lg transition-transform duration-200">
                  {openFaq === idx ? '−' : '+'}
                </span>
              </button>
              {openFaq === idx && (
                <div className="px-5 pb-4 text-xs text-slate-600 dark:text-slate-400 leading-relaxed border-t border-slate-100 dark:border-slate-800/80 pt-3">
                  {faq.a}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
