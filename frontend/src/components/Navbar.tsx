import React, { useState } from 'react';
import { useAuth } from '../context/useAuth';
import { Icon } from './Icons';
import { PwaInstallButton } from './PwaInstallButton';
import { formatPlanDisplayName } from '../utils/planFeatures';

interface NavbarProps {
  onOpenAuth: (mode: 'login' | 'register') => void;
  currentView: 'home' | 'inbox' | 'dashboard' | 'pricing' | 'admin' | 'shared';
  onNavigate: (view: 'home' | 'inbox' | 'dashboard' | 'pricing' | 'admin') => void;
  darkMode: boolean;
  onToggleDarkMode: () => void;
  hasActiveInbox?: boolean;
}

export const Navbar: React.FC<NavbarProps> = ({
  onOpenAuth,
  currentView,
  onNavigate,
  darkMode,
  onToggleDarkMode,
  hasActiveInbox = false,
}) => {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);

  const go = (view: 'home' | 'inbox' | 'dashboard' | 'pricing' | 'admin') => {
    setMenuOpen(false);
    onNavigate(view);
  };

  const mobileItem = (active: boolean) =>
    `w-full text-left text-sm font-semibold px-4 py-3 rounded-xl transition-colors cursor-pointer flex items-center gap-2 ${
      active
        ? 'bg-cyan-50 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40'
        : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/60 border border-transparent'
    }`;

  return (
    <header className="glass-header sticky top-0 z-40 transition-all">
      {/* Top Announcement Strip (Reference Style) */}
      <div className="bg-gradient-to-r from-sky-100 via-indigo-50 to-purple-100 dark:from-cyan-950/90 dark:via-slate-900 dark:to-purple-950/90 border-b border-sky-200 dark:border-cyan-500/30 px-4 py-1.5 text-center text-xs text-slate-700 dark:text-slate-300 font-medium">
        <div className="max-w-7xl mx-auto flex items-center justify-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span>
            <strong>Strictly Receive-Only:</strong> Zero outbound relaying · Instant OTP detection & developer APIs · 100% Private
          </span>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
        {/* Brand (Exact Reference Studio Logo Badge) */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => onNavigate('home')}
            className="flex items-center gap-3 font-bold text-xl tracking-tight text-gray-900 dark:text-white cursor-pointer group"
            aria-label="TempMail Home"
          >
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 via-indigo-500 to-fuchsia-500 p-[1.5px] shadow-glow-cyan group-hover:rotate-6 transition-transform">
              <div className="w-full h-full bg-slate-900 rounded-[10px] flex items-center justify-center text-cyan-300">
                <Icon name="mail" className="w-5 h-5" strokeWidth={2} />
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold tracking-tight bg-gradient-to-r from-slate-900 to-slate-700 dark:from-white dark:to-slate-200 bg-clip-text text-transparent">
                TempMail
              </span>
              <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950/80 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40">
                STUDIO
              </span>
            </div>
          </button>
        </div>

        {/* Right Nav */}
        <div className="flex items-center gap-2 sm:gap-3">
          {/* Public Inboxes / Live Inbox */}
          <button
            onClick={() => onNavigate(hasActiveInbox ? 'inbox' : 'home')}
            className={`hidden md:flex text-xs sm:text-sm font-medium px-3.5 py-1.5 rounded-xl transition-all cursor-pointer items-center gap-1.5 ${
              currentView === 'home' || currentView === 'inbox'
                ? 'bg-cyan-50 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40 font-semibold shadow-xs'
                : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/60'
            }`}
          >
            {hasActiveInbox && <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />}
            <span>Inboxes</span>
          </button>

          {/* Pricing link */}
          <button
            onClick={() => onNavigate('pricing')}
            className={`hidden md:inline-flex text-xs sm:text-sm font-medium px-3.5 py-1.5 rounded-xl transition-all cursor-pointer ${
              currentView === 'pricing'
                ? 'bg-cyan-50 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40 font-semibold shadow-xs'
                : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/60'
            }`}
          >
            Pricing
          </button>

          {/* Dashboard / Developer Hub */}
          {user && (
            <button
              onClick={() => onNavigate(currentView === 'dashboard' ? 'home' : 'dashboard')}
              className={`hidden md:inline-flex text-xs sm:text-sm font-medium px-3.5 py-1.5 rounded-xl transition-all cursor-pointer ${
                currentView === 'dashboard'
                  ? 'bg-cyan-50 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40 font-semibold shadow-xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/60'
              }`}
            >
              {currentView === 'dashboard' ? 'Public Inboxes' : 'My Dashboard'}
            </button>
          )}

          {/* Admin panel link */}
          {user?.is_admin && (
            <button
              onClick={() => onNavigate('admin')}
              className={`hidden md:flex text-xs sm:text-sm font-semibold px-3 py-1.5 rounded-xl transition-all cursor-pointer items-center gap-1.5 ${
                currentView === 'admin'
                  ? 'bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-glow-purple/40 border border-purple-400/40'
                  : 'text-purple-600 dark:text-purple-400 bg-purple-50/70 dark:bg-purple-950/40 hover:bg-purple-100/70 dark:hover:bg-purple-900/50 border border-purple-200/50 dark:border-purple-800/40'
              }`}
            >
              <span>⚙️</span>
              <span>Admin</span>
            </button>
          )}

          {/* Theme toggle */}
          <PwaInstallButton />
          <button
            onClick={onToggleDarkMode}
            className="btn-secondary text-xs p-2.5 rounded-xl cursor-pointer"
            aria-label="Toggle theme"
          >
            <Icon name={darkMode ? 'sun' : 'moon'} className="w-4 h-4" />
          </button>

          {/* Mobile menu toggle */}
          <button
            onClick={() => setMenuOpen((o) => !o)}
            className="md:hidden btn-secondary p-2.5 rounded-xl cursor-pointer"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
          >
            <Icon name={menuOpen ? 'x' : 'menu'} className="w-4 h-4" />
          </button>

          {/* User profile / Auth buttons */}
          {user ? (
            <div className="flex items-center gap-2 sm:gap-3">
              <div className="hidden md:flex flex-col text-right px-2.5 py-1 rounded-xl bg-slate-100 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800">
                <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate max-w-[160px]">
                  {user.email}
                </span>
                <span className="text-[10px] uppercase font-bold text-cyan-600 dark:text-cyan-400 tracking-wider whitespace-nowrap">
                  {formatPlanDisplayName(user.plan_type)}
                </span>
              </div>
              <button
                onClick={() => logout()}
                className="btn-secondary text-xs px-3 py-1.5 text-red-600 dark:text-red-400 hover:bg-red-50/80 dark:hover:bg-red-950/40 border-red-200/50 dark:border-red-900/30"
              >
                Sign Out
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={() => onOpenAuth('login')}
                className="btn-secondary text-xs px-3.5 py-1.5"
              >
                Sign In
              </button>
              <button
                onClick={() => onOpenAuth('register')}
                className="btn-primary text-xs px-3.5 py-1.5"
              >
                Create Account
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Mobile drawer (rendered only when open) */}
      {menuOpen && (
        <nav aria-label="Mobile navigation" className="md:hidden drawer-enter border-t border-slate-200/70 dark:border-slate-800/70 px-4 py-3 space-y-1.5">
          <button onClick={() => go(hasActiveInbox ? 'inbox' : 'home')} className={mobileItem(currentView === 'home' || currentView === 'inbox')}>
            <Icon name="mail" className="w-4 h-4" />
            {hasActiveInbox ? 'My Live Inbox' : 'Get an Inbox'}
          </button>
          <button onClick={() => go('pricing')} className={mobileItem(currentView === 'pricing')}>
            <Icon name="sparkles" className="w-4 h-4" />
            Plans &amp; Pricing
          </button>
          {user && (
            <button onClick={() => go(currentView === 'dashboard' ? 'home' : 'dashboard')} className={mobileItem(currentView === 'dashboard')}>
              <Icon name="layers" className="w-4 h-4" />
              {currentView === 'dashboard' ? 'Back to Home' : 'Dashboard'}
            </button>
          )}
          {user?.is_admin && (
            <button onClick={() => go('admin')} className={mobileItem(currentView === 'admin')}>
              <Icon name="shieldCheck" className="w-4 h-4" />
              Admin Console
            </button>
          )}
        </nav>
      )}
    </header>
  );
};
