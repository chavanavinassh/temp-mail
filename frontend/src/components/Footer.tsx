import React from 'react';
import type { LegalTab } from './LegalModal';

interface FooterProps {
  onOpenLegal: (tab: LegalTab) => void;
}

const CURRENT_YEAR = new Date().getFullYear();

export const Footer: React.FC<FooterProps> = ({ onOpenLegal }) => {
  const year = CURRENT_YEAR;
  return (
    <footer className="border-t border-slate-200/60 dark:border-slate-800/60 bg-white/70 dark:bg-[#070b13]/80 backdrop-blur-xl transition-all py-8 text-xs text-slate-500 dark:text-slate-400">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row items-center justify-between gap-5">
        {/* Left: Brand + status */}
        <div className="flex flex-col sm:flex-row items-center gap-3 text-center sm:text-left">
          <div className="flex items-center gap-2 font-bold text-slate-700 dark:text-slate-200">
            <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-cyan-400 to-purple-600 p-[1.5px]">
              <div className="w-full h-full bg-slate-900 rounded-[6px] flex items-center justify-center text-xs">✉</div>
            </div>
            <span className="text-sm font-extrabold bg-gradient-to-r from-cyan-400 to-purple-400 bg-clip-text text-transparent">TempMail</span>
          </div>
          <span className="hidden sm:inline text-slate-300 dark:text-slate-700">|</span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 font-semibold border border-emerald-500/20">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            Global Network Active
          </span>
          <span className="hidden sm:inline text-slate-300 dark:text-slate-700">|</span>
          <span className="text-slate-600 dark:text-slate-400 font-medium">
            Strictly Receive-Only Architecture • Zero Outbound Relay Capability
          </span>
        </div>

        {/* Right: Legal links */}
        <div className="flex items-center gap-4 flex-wrap justify-center font-medium">
          <button
            onClick={() => onOpenLegal('privacy')}
            className="hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors cursor-pointer"
          >
            Privacy Policy
          </button>
          <span className="text-slate-300 dark:text-slate-700">•</span>
          <button
            onClick={() => onOpenLegal('terms')}
            className="hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors cursor-pointer"
          >
            Terms of Service
          </button>
          <span className="text-slate-300 dark:text-slate-700">•</span>
          <a
            href="/api/docs"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors cursor-pointer inline-flex items-center gap-1"
          >
            <span>API Docs</span>
            <span className="text-[10px]">↗</span>
          </a>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-5 pt-4 border-t border-slate-200/40 dark:border-slate-800/40 flex flex-col sm:flex-row items-center justify-between gap-2 text-[11px] text-slate-400 dark:text-slate-600">
        <span>© {year} TempMail — 100% Free, Private &amp; Secure Disposable Email Infrastructure.</span>
        <span className="font-mono text-cyan-600/60 dark:text-cyan-800">v2.0 · Global MX Active</span>
      </div>
    </footer>
  );
};
