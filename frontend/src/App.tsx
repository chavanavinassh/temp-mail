import { useState, useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import Home from './pages/Home';
import InboxPage from './pages/Inbox';
import Dashboard from './pages/Dashboard';
import { Pricing } from './pages/Pricing';
import Admin from './pages/Admin';
import { Navbar } from './components/Navbar';
import { Footer } from './components/Footer';
import { AuthModal } from './components/AuthModal';
import { LegalModal, type LegalTab } from './components/LegalModal';
import { SharedInboxView } from './components/SharedInboxView';
import { AuthProvider } from './context/AuthContext';
import { useAuth } from './context/useAuth';
import { inboxApi, userApi } from './api';

type View = 'home' | 'inbox' | 'dashboard' | 'pricing' | 'admin' | 'shared';

interface InboxSession {
  id: string;
  address: string;
  token: string;
  expiresAt: string;
}

function parseUtcDate(dateStr: string | Date | undefined | null): Date {
  if (!dateStr) return new Date();
  if (dateStr instanceof Date) return dateStr;
  const str = String(dateStr).trim();
  if (!str.endsWith('Z') && !str.includes('+') && !/T.*\d{2}-\d{2}/.test(str)) {
    return new Date(str + 'Z');
  }
  return new Date(str);
}

function getInitialGuestSession(): InboxSession | null {
  try {
    const saved = localStorage.getItem('tempmail_guest_session');
    if (saved) {
      const parsed = JSON.parse(saved) as InboxSession;
      if (
        parsed?.id &&
        parsed?.token &&
        parsed?.expiresAt &&
        parseUtcDate(parsed.expiresAt).getTime() > Date.now()
      ) {
        sessionStorage.setItem('inbox_access_token', parsed.token);
        return parsed;
      }
      localStorage.removeItem('tempmail_guest_session');
    }
  } catch {
    // ignore
  }
  return null;
}

function MainContent() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [inboxSession, setInboxSession] = useState<InboxSession | null>(getInitialGuestSession);
  const [pendingClaimInbox, setPendingClaimInbox] = useState<InboxSession | null>(null);
  const [sharedToken, setSharedToken] = useState<string | null>(() => {
    if (typeof window !== 'undefined' && window.location.hash.startsWith('#shared=')) {
      return decodeURIComponent(window.location.hash.slice(8));
    }
    return null;
  });
  const [view, setView] = useState<View>(() => {
    if (typeof window !== 'undefined') {
      if (window.location.hash.startsWith('#shared=')) return 'shared';
      const params = new URLSearchParams(window.location.search);
      if (params.get('checkout') === 'cancelled' || window.location.pathname === '/pricing') return 'pricing';
      if (params.get('checkout') === 'success' || window.location.pathname === '/dashboard') {
        return localStorage.getItem('auth_access_token') ? 'dashboard' : 'pricing';
      }
    }
    return inboxSession ? 'inbox' : 'home';
  });
  const [darkMode, setDarkMode] = useState(() => {
    try {
      const saved = localStorage.getItem('tempmail_dark_mode');
      if (saved !== null) return saved === 'true';
    } catch { /* ignore */ }
    return true;
  });
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [legalModalOpen, setLegalModalOpen] = useState(false);
  const [legalTab, setLegalTab] = useState<LegalTab>('privacy');
  const [bannerMessage, setBannerMessage] = useState<{ type: 'success' | 'info' | 'error'; text: string } | null>(() => {
    if (typeof window === 'undefined') return null;
    const params = new URLSearchParams(window.location.search);
    if (params.get('checkout') === 'success') {
      return { type: 'success', text: 'Subscription checkout completed! Your plan entitlements are being synced.' };
    }
    if (params.get('checkout') === 'cancelled') {
      return { type: 'info', text: 'Checkout was cancelled. You can upgrade anytime below.' };
    }
    return null;
  });

  // Sync dark/light mode classes on <html> so body, .glass-header, .bg-grid-pattern & Tailwind dark: work identically
  useEffect(() => {
    if (typeof document === 'undefined') return;
    document.documentElement.classList.toggle('dark', darkMode);
    document.documentElement.classList.toggle('light', !darkMode);
  }, [darkMode]);

  // Set guest-inbox token preference only while viewing guest InboxPage
  useEffect(() => {
    if (typeof sessionStorage === 'undefined') return;
    if (view === 'inbox' && inboxSession?.token) {
      sessionStorage.setItem('inbox_access_token', inboxSession.token);
      sessionStorage.setItem('prefer_guest_inbox_token', '1');
    } else {
      sessionStorage.removeItem('prefer_guest_inbox_token');
    }
  }, [view, inboxSession]);

  // Clean up checkout query string on mount
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const params = new URLSearchParams(window.location.search);
    if (params.has('checkout') || params.has('session_id') || params.has('portal')) {
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      queryClient.invalidateQueries({ queryKey: ['billingPlans'] });
      window.history.replaceState({}, '', '/');
    }
  }, [queryClient]);

  // Handle QR Pairing (#pair=...) and Read-Only Share (#shared=...) hash changes
  useEffect(() => {
    const processHash = async () => {
      const hash = window.location.hash;
      if (hash.startsWith('#shared=')) {
        const tok = decodeURIComponent(hash.slice(8));
        setSharedToken(tok);
        setView('shared');
        return;
      }
      if (hash.startsWith('#pair=')) {
        const pairTok = decodeURIComponent(hash.slice(6));
        try {
          const res = await inboxApi.resolvePairToken(pairTok);
          const session: InboxSession = {
            id: res.data.inbox_id,
            address: res.data.address,
            token: res.data.access_token,
            expiresAt: res.data.expires_at,
          };
          sessionStorage.setItem('inbox_access_token', session.token);
          sessionStorage.setItem('prefer_guest_inbox_token', '1');
          try {
            localStorage.setItem('tempmail_guest_session', JSON.stringify(session));
          } catch {
            // ignore
          }
          setInboxSession(session);
          setView('inbox');
          setBannerMessage({ type: 'success', text: `Paired inbox ${session.address} on this device!` });
        } catch {
          setBannerMessage({ type: 'error', text: 'QR pairing token is invalid or has expired.' });
        } finally {
          window.history.replaceState({}, '', window.location.pathname || '/');
        }
      }
    };
    processHash();
    window.addEventListener('hashchange', processHash);
    return () => window.removeEventListener('hashchange', processHash);
  }, []);

  const handleInboxCreated = (session: InboxSession) => {
    sessionStorage.setItem('inbox_access_token', session.token);
    sessionStorage.setItem('prefer_guest_inbox_token', '1');
    try {
      localStorage.setItem('tempmail_guest_session', JSON.stringify(session));
    } catch {
      // ignore
    }
    setInboxSession(session);
    setView('inbox');
  };

  const handleChangeInbox = (newSession: InboxSession) => {
    sessionStorage.setItem('inbox_access_token', newSession.token);
    sessionStorage.setItem('prefer_guest_inbox_token', '1');
    try {
      localStorage.setItem('tempmail_guest_session', JSON.stringify(newSession));
    } catch {
      // ignore
    }
    setInboxSession(newSession);
  };

  const handleBack = () => {
    sessionStorage.removeItem('prefer_guest_inbox_token');
    setView(user ? 'dashboard' : 'home');
  };

  const handleOpenAuth = (mode: 'login' | 'register') => {
    setAuthMode(mode);
    setAuthModalOpen(true);
  };

  const claimGuestSession = async (sessionToClaim: InboxSession) => {
    try {
      await userApi.claimGuestInbox(sessionToClaim.id, sessionToClaim.token);
      sessionStorage.removeItem('prefer_guest_inbox_token');
      sessionStorage.removeItem('inbox_access_token');
      try {
        localStorage.removeItem('tempmail_guest_session');
      } catch {
        // ignore
      }
      setInboxSession(null);
      setPendingClaimInbox(null);
      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      setBannerMessage({
        type: 'success',
        text: `Saved ${sessionToClaim.address} to your private dashboard!`,
      });
      setView('dashboard');
    } catch (err: any) {
      setPendingClaimInbox(null);
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 403) {
        setBannerMessage({
          type: 'info',
          text: detail || 'Upgrade to Personal ($2.99/mo) to save additional inboxes for 30 days.',
        });
        setView('pricing');
      } else {
        setBannerMessage({
          type: 'error',
          text: detail || 'Could not claim guest inbox. It may have expired.',
        });
        setView('dashboard');
      }
    }
  };

  const handleSaveGuestInbox = async () => {
    if (!inboxSession) return;
    if (user) {
      await claimGuestSession(inboxSession);
      return;
    }
    setPendingClaimInbox(inboxSession);
    setBannerMessage({
      type: 'info',
      text: `Create an account or log in to save ${inboxSession.address} to your private vault.`,
    });
    setAuthMode('register');
    setAuthModalOpen(true);
  };

  const handleAuthSuccess = async () => {
    sessionStorage.removeItem('prefer_guest_inbox_token');
    if (pendingClaimInbox) {
      await claimGuestSession(pendingClaimInbox);
      return;
    }
    setView('dashboard');
  };

  const handleOpenLegal = (tab: LegalTab) => {
    setLegalTab(tab);
    setLegalModalOpen(true);
  };

  return (
    <div className={darkMode ? 'dark' : 'light'}>
      <div className="min-h-screen bg-slate-50/70 dark:bg-[#0b0f19] text-slate-900 dark:text-slate-100 flex flex-col transition-colors relative overflow-x-hidden selection:bg-cyan-500/30 selection:text-cyan-900 dark:selection:text-cyan-200">
        {/* Animated aurora lighting & dot matrix grid */}
        <div aria-hidden="true" className="fixed inset-0 overflow-hidden pointer-events-none -z-10 bg-grid-pattern">
          <div className="aurora aurora-a -top-32 -left-32 w-[26rem] h-[26rem] bg-cyan-400/30 dark:bg-cyan-500/20" />
          <div className="aurora aurora-b top-1/4 -right-32 w-[32rem] h-[32rem] bg-fuchsia-400/25 dark:bg-purple-600/20" />
          <div className="aurora aurora-c -bottom-32 left-1/4 w-[30rem] h-[30rem] bg-emerald-400/20 dark:bg-teal-500/15" />
        </div>

        <Navbar
          onOpenAuth={handleOpenAuth}
          currentView={view}
          hasActiveInbox={!!inboxSession}
          onNavigate={(target) => {
            if (target === 'inbox' && !inboxSession) {
              setView('home');
            } else {
              setView(target);
            }
          }}
          darkMode={darkMode}
          onToggleDarkMode={() => {
            const next = !darkMode;
            setDarkMode(next);
            try { localStorage.setItem('tempmail_dark_mode', String(next)); } catch { /* ignore */ }
          }}
        />

        {bannerMessage && (
          <div className="max-w-5xl w-full mx-auto px-4 mt-4">
            <div
              role="status"
              className={`px-4 py-3 rounded-xl border text-xs sm:text-sm flex items-center justify-between gap-3 ${
                bannerMessage.type === 'success'
                  ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-700 text-emerald-800 dark:text-emerald-200'
                  : bannerMessage.type === 'error'
                  ? 'bg-red-50 dark:bg-red-950/40 border-red-300 dark:border-red-700 text-red-800 dark:text-red-200'
                  : 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-300 dark:border-cyan-700 text-cyan-800 dark:text-cyan-200'
              }`}
            >
              <span>{bannerMessage.text}</span>
              <button
                onClick={() => setBannerMessage(null)}
                className="font-bold text-xs opacity-70 hover:opacity-100 cursor-pointer"
                aria-label="Dismiss notification"
              >
                ✕
              </button>
            </div>
          </div>
        )}

        <div className="flex-1">
          {view === 'home' && (
            <div key="home" className="page-enter">
              <Home
                onInboxCreated={handleInboxCreated}
                onNavigatePricing={() => setView('pricing')}
                onNavigateDeveloper={() => (user ? setView('dashboard') : setView('pricing'))}
                activeInboxAddress={inboxSession?.address || null}
                onResumeInbox={() => {
                  if (inboxSession) setView('inbox');
                }}
              />
            </div>
          )}

          {view === 'inbox' && inboxSession && (
            <InboxPage
              key={inboxSession.id}
              inboxId={inboxSession.id}
              address={inboxSession.address}
              expiresAt={inboxSession.expiresAt}
              onBack={handleBack}
              onChangeInbox={handleChangeInbox}
              onExploreDeveloper={() => (user ? setView('dashboard') : setView('pricing'))}
              onSaveInbox={handleSaveGuestInbox}
              onNavigatePricing={() => setView('pricing')}
            />
          )}

          {view === 'shared' && sharedToken && (
            <SharedInboxView
              shareToken={sharedToken}
              onExit={() => {
                setSharedToken(null);
                window.history.replaceState({}, '', window.location.pathname || '/');
                setView(user ? 'dashboard' : 'home');
              }}
            />
          )}

          {view === 'dashboard' && (
            <div key="dashboard" className="page-enter">
              <Dashboard onNavigatePricing={() => setView('pricing')} />
            </div>
          )}

          {view === 'pricing' && (
            <div key="pricing" className="page-enter">
              <Pricing
                onOpenAuth={handleOpenAuth}
                onNavigateHome={() => setView(user ? 'dashboard' : 'home')}
              />
            </div>
          )}

          {view === 'admin' && (
            <div key="admin" className="page-enter">
              <Admin onNavigateHome={() => setView(user ? 'dashboard' : 'home')} />
            </div>
          )}
        </div>


        <Footer onOpenLegal={handleOpenLegal} />

        <AuthModal
          key={`${authMode}-${authModalOpen ? 'open' : 'closed'}`}
          isOpen={authModalOpen}
          initialMode={authMode}
          onClose={() => setAuthModalOpen(false)}
          onSuccess={handleAuthSuccess}
        />

        <LegalModal
          key={legalTab}
          isOpen={legalModalOpen}
          initialTab={legalTab}
          onClose={() => setLegalModalOpen(false)}
        />
      </div>
    </div>
  );
}


export default function App() {
  return (
    <AuthProvider>
      <MainContent />
    </AuthProvider>
  );
}
