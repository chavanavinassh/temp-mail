import { useState, useEffect, useRef } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createInboxWebSocket, inboxApi, messageApi } from '../api';
import type { MessageSummary, MessageDetail } from '../api';
import { AbuseReportModal } from '../components/AbuseReportModal';
import { LinkSafetyTrustPill } from '../components/LinkSafetyTrustPill';
import { QRCodeModal } from '../components/QRCodeModal';
import { SmartOtpCard } from '../components/SmartOtpCard';
import { ConsumerGuide } from '../components/ConsumerGuide';
import { isSoundEnabled, setSoundEnabled, playNewMailSound } from '../utils/sound';
import {
  isBrowserNotificationSupported,
  isOtpPushEnabled,
  notifyNewOtpEmail,
  requestOtpPushPermission,
  setOtpPushEnabled,
} from '../utils/notifications';

export interface InboxPageProps {
  inboxId: string;
  address: string;
  expiresAt: string;
  onBack: () => void;
  onChangeInbox?: (session: { id: string; address: string; token: string; expiresAt: string }) => void;
  onExploreDeveloper?: () => void;
  onSaveInbox?: (session: { id: string; address: string }) => void;
  onNavigatePricing?: () => void;
}

function parseUtcDate(dateStr: string | Date | undefined | null): Date {
  if (!dateStr) return new Date();
  if (dateStr instanceof Date) return dateStr;
  const str = String(dateStr).trim();
  // If the ISO string does not specify timezone (Z or +HH:MM), append Z so browser parses as UTC
  if (!str.endsWith('Z') && !str.includes('+') && !/T.*\d{2}-\d{2}/.test(str)) {
    return new Date(str + 'Z');
  }
  return new Date(str);
}

function formatTimeLeft(expiresAt: string): string {
  const target = parseUtcDate(expiresAt).getTime();
  if (isNaN(target)) return 'Expired';
  const diff = target - Date.now();
  if (diff <= 0) return 'Expired';
  const minutes = Math.floor(diff / 60000);
  const seconds = Math.floor((diff % 60000) / 1000);
  return `${minutes}m ${seconds}s`;
}

function formatRelativeTime(dateStr: string): string {
  const target = parseUtcDate(dateStr).getTime();
  const diff = Date.now() - target;
  if (diff < 60000) return 'just now';
  if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
  return parseUtcDate(dateStr).toLocaleDateString();
}

type ViewMode = 'html' | 'text' | 'headers';

function extractVerificationUrl(detail?: MessageDetail | null): string | null {
  if (!detail) return null;
  const content = detail.body_html || detail.body_text || '';
  const hrefMatch = content.match(/href=["'](https?:\/\/[^"']*(?:verify|confirm|activate|validation|token|auth)[^"']*)["']/i);
  if (hrefMatch) return hrefMatch[1];
  const plainMatch = content.match(/(https?:\/\/[^\s<>'"]*(?:verify|confirm|activate|validation|token|auth)[^\s<>'"]*)/i);
  if (plainMatch) return plainMatch[1];
  if (detail.verification_link_detected) {
    const anyHref = content.match(/href=["'](https?:\/\/[^"']+)["']/i);
    if (anyHref) return anyHref[1];
  }
  return null;
}

export default function InboxPage({
  inboxId,
  address,
  expiresAt: initialExpiresAt,
  onBack,
  onChangeInbox,
  onExploreDeveloper,
  onSaveInbox,
  onNavigatePricing,
}: InboxPageProps) {
  const queryClient = useQueryClient();
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [expiresAt, setExpiresAt] = useState(initialExpiresAt);
  const [timeLeft, setTimeLeft] = useState(() => formatTimeLeft(initialExpiresAt));
  const [isAbuseModalOpen, setIsAbuseModalOpen] = useState(false);
  const [pairModalOpen, setPairModalOpen] = useState(false);
  const [pairUrl, setPairUrl] = useState('');
  const [isPairing, setIsPairing] = useState(false);
  const [isSendingDemo, setIsSendingDemo] = useState(false);
  const [isExtending, setIsExtending] = useState(false);
  const [isChanging, setIsChanging] = useState(false);
  const [isDeletingInbox, setIsDeletingInbox] = useState(false);
  const [deletingMsgId, setDeletingMsgId] = useState<string | null>(null);
  const [soundActive, setSoundActive] = useState(() => isSoundEnabled());
  const [pushActive, setPushActive] = useState(() => isOtpPushEnabled());
  const [autoRefreshCount, setAutoRefreshCount] = useState(5);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [viewMode, setViewMode] = useState<ViewMode>('html');
  const [toast, setToast] = useState<string | null>(null);
  const [toastVisible, setToastVisible] = useState(false);
  const [confirmDeleteInboxOpen, setConfirmDeleteInboxOpen] = useState(false);

  const prevCountRef = useRef<number | null>(null);

  const showToast = (msg: string) => {
    setToast(msg);
    setToastVisible(true);
    setTimeout(() => setToastVisible(false), 2700);
    setTimeout(() => setToast(null), 3100);
  };

  // Expiry Countdown timer
  useEffect(() => {
    const interval = setInterval(() => {
      setTimeLeft(formatTimeLeft(expiresAt));
    }, 1000);
    return () => clearInterval(interval);
  }, [expiresAt]);

  // 5-second visual auto-refresh countdown
  useEffect(() => {
    const timer = setInterval(() => {
      setAutoRefreshCount((prev) => {
        if (prev <= 1) {
          queryClient.invalidateQueries({ queryKey: ['messages', inboxId] });
          return 5;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [inboxId, queryClient]);

  // Messages Query
  const { data: messages = [], isLoading, refetch } = useQuery({
    queryKey: ['messages', inboxId],
    queryFn: () => inboxApi.listMessages(inboxId).then((r) => r.data),
    refetchInterval: 5000,
  });

  // Real-Time WebSocket Inbox Updates (zero-refresh live arrival)
  useEffect(() => {
    const token = typeof window !== 'undefined' ? sessionStorage.getItem('inbox_access_token') : null;
    if (!inboxId || !token) return;
    const cleanup = createInboxWebSocket(inboxId, token, (event) => {
      if (event.event === 'message.received') {
        queryClient.invalidateQueries({ queryKey: ['messages', inboxId] });
      }
    });
    return cleanup;
  }, [inboxId, queryClient]);

  const handleGenerateMaskedAlias = async () => {
    try {
      const res = await inboxApi.createMaskedAlias(inboxId, 'shield');
      if (res.data.masked_address) {
        await navigator.clipboard.writeText(res.data.masked_address);
        showToast(`🎭 Masked alias copied: ${res.data.masked_address}`);
      }
    } catch {
      showToast('⚠️ Could not generate masked alias');
    }
  };

  // Sound chime & Browser Web Notification when new message arrives
  useEffect(() => {
    if (prevCountRef.current !== null && messages.length > prevCountRef.current) {
      const latest = messages[0];
      if (pushActive && latest) {
        notifyNewOtpEmail({
          from: latest.from_address,
          subject: latest.subject,
          otpCode: latest.otp_code,
          otpService: latest.otp_service,
        });
      }
      if (soundActive) {
        playNewMailSound();
        const t = setTimeout(() => setToast('🔔 New email received!'), 0);
        const hide = setTimeout(() => setToast(null), 3000);
        return () => {
          clearTimeout(t);
          clearTimeout(hide);
        };
      }
    }
    prevCountRef.current = messages.length;
  }, [messages, soundActive, pushActive]);

  // Selected Message Query
  const { data: selectedMessage } = useQuery<MessageDetail>({
    queryKey: ['message', selectedMessageId],
    queryFn: () => messageApi.get(selectedMessageId!).then((r) => r.data),
    enabled: !!selectedMessageId,
  });

  const copyAddress = async () => {
    await navigator.clipboard.writeText(address);
    setCopied(true);
    showToast('✓ Address copied to clipboard!');
    setTimeout(() => setCopied(false), 2000);
  };

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    setAutoRefreshCount(5);
    await refetch();
    setTimeout(() => setIsRefreshing(false), 500);
    showToast('✓ Inbox refreshed');
  };

  const handleExtendTimer = async () => {
    try {
      setIsExtending(true);
      const res = await inboxApi.extendTimer(inboxId);
      const newExp = res.data.expires_at;
      setExpiresAt(newExp);
      setTimeLeft(formatTimeLeft(newExp));
      showToast('⏱️ Added +10 minutes to inbox lifetime!');
    } catch (err) {
      console.error('Failed to extend inbox timer', err);
      showToast('⚠️ Could not extend timer.');
    } finally {
      setIsExtending(false);
    }
  };

  const handleChangeAddress = async () => {
    try {
      setIsChanging(true);
      const res = await inboxApi.create();
      if (res.data.access_token) {
        sessionStorage.setItem('inbox_access_token', res.data.access_token);
        if (onChangeInbox) {
          onChangeInbox({
            id: res.data.id,
            address: res.data.address,
            token: res.data.access_token,
            expiresAt: res.data.expires_at,
          });
        }
        showToast('🔀 New disposable address generated!');
      }
    } catch (err) {
      console.error('Failed to change inbox', err);
      showToast('⚠️ Failed to generate new address.');
    } finally {
      setIsChanging(false);
    }
  };

  const handleDeleteInbox = async () => {
    if (!confirmDeleteInboxOpen) {
      setConfirmDeleteInboxOpen(true);
      return;
    }
    setConfirmDeleteInboxOpen(false);
    try {
      setIsDeletingInbox(true);
      await inboxApi.delete(inboxId);
      // Immediately spawn a new one so user never gets stuck
      const res = await inboxApi.create();
      if (res.data.access_token) {
        sessionStorage.setItem('inbox_access_token', res.data.access_token);
        if (onChangeInbox) {
          onChangeInbox({
            id: res.data.id,
            address: res.data.address,
            token: res.data.access_token,
            expiresAt: res.data.expires_at,
          });
        }
      } else {
        onBack();
      }
      showToast('🗑️ Inbox deleted & clean new inbox assigned!');
    } catch (err) {
      console.error('Failed to delete inbox', err);
      showToast('⚠️ Failed to delete inbox.');
    } finally {
      setIsDeletingInbox(false);
    }
  };

  const handleDeleteMessage = async (msgId: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    try {
      setDeletingMsgId(msgId);
      await messageApi.delete(msgId);
      queryClient.invalidateQueries({ queryKey: ['messages', inboxId] });
      if (selectedMessageId === msgId) {
        setSelectedMessageId(null);
      }
      showToast('🗑️ Message deleted permanently');
    } catch (err) {
      console.error('Failed to delete message', err);
      showToast('⚠️ Failed to delete message');
    } finally {
      setDeletingMsgId(null);
    }
  };

  const handleToggleSound = () => {
    const next = !soundActive;
    setSoundActive(next);
    setSoundEnabled(next);
    if (next) {
      playNewMailSound();
      showToast('🔔 Sound alerts enabled');
    } else {
      showToast('🔕 Sound alerts muted');
    }
  };

  const handleTogglePush = async () => {
    if (!isBrowserNotificationSupported()) {
      showToast('⚠️ Browser notifications are not supported in this browser.');
      return;
    }
    if (pushActive) {
      setOtpPushEnabled(false);
      setPushActive(false);
      showToast('🔕 Browser OTP notifications paused');
      return;
    }
    const granted = await requestOtpPushPermission();
    setPushActive(granted);
    if (granted) {
      showToast('🔔 Browser OTP Push alerts active!');
    } else {
      showToast('⚠️ Please allow notifications in browser site settings.');
    }
  };

  const handleSendDemoEmail = async () => {
    try {
      setIsSendingDemo(true);
      await inboxApi.simulateEmail(inboxId);
      queryClient.invalidateQueries({ queryKey: ['messages', inboxId] });
      showToast('📩 Demo verification email received!');
    } catch (err) {
      console.error('Failed to send demo email', err);
      showToast('⚠️ Failed to receive demo email');
    } finally {
      setIsSendingDemo(false);
    }
  };

  const handleOpenPairModal = async () => {
    try {
      setIsPairing(true);
      const res = await inboxApi.createPairToken(inboxId);
      const fullUrl = `${window.location.origin}${res.data.share_url}`;
      setPairUrl(fullUrl);
      setPairModalOpen(true);
    } catch (err) {
      console.error('Failed to create pair token', err);
    } finally {
      setIsPairing(false);
    }
  };

  // Global Keyboard Shortcuts for peak UX (C: Copy, R: Refresh, E: Extend, N: New, D: Demo, Esc: Close, Arrows: Navigate)
  const shortcutHandlersRef = useRef({
    copyAddress,
    handleManualRefresh,
    handleExtendTimer,
    handleChangeAddress,
    handleSendDemoEmail,
  });
  useEffect(() => {
    shortcutHandlersRef.current = {
      copyAddress,
      handleManualRefresh,
      handleExtendTimer,
      handleChangeAddress,
      handleSendDemoEmail,
    };
  });

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }

      if ((e.key === 'c' || e.key === 'C') && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        shortcutHandlersRef.current.copyAddress();
      } else if ((e.key === 'r' || e.key === 'R') && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        shortcutHandlersRef.current.handleManualRefresh();
      } else if ((e.key === 'e' || e.key === 'E') && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        shortcutHandlersRef.current.handleExtendTimer();
      } else if ((e.key === 'n' || e.key === 'N') && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        shortcutHandlersRef.current.handleChangeAddress();
      } else if ((e.key === 'd' || e.key === 'D') && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        shortcutHandlersRef.current.handleSendDemoEmail();
      } else if (e.key === 'Escape') {
        if (selectedMessageId) {
          setSelectedMessageId(null);
        }
      } else if (e.key === 'ArrowDown') {
        if (messages.length > 0) {
          e.preventDefault();
          const currentIndex = messages.findIndex((m) => m.id === selectedMessageId);
          if (currentIndex < messages.length - 1) {
            setSelectedMessageId(messages[currentIndex + 1].id);
          } else {
            setSelectedMessageId(messages[0].id);
          }
        }
      } else if (e.key === 'ArrowUp') {
        if (messages.length > 0) {
          e.preventDefault();
          const currentIndex = messages.findIndex((m) => m.id === selectedMessageId);
          if (currentIndex > 0) {
            setSelectedMessageId(messages[currentIndex - 1].id);
          } else {
            setSelectedMessageId(messages[messages.length - 1].id);
          }
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [selectedMessageId, messages]);

  const isExpired = timeLeft === 'Expired';

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 page-enter">
      {/* Toast Notification — smooth slide-up */}
      {toast && (
        <div
          role="status"
          className={`fixed bottom-6 right-6 z-50 bg-slate-900/95 dark:bg-white/95 text-white dark:text-slate-900 px-5 py-3 rounded-2xl shadow-2xl text-xs sm:text-sm font-semibold flex items-center gap-2.5 backdrop-blur-md border border-white/10 dark:border-slate-200/20 ${toastVisible ? 'toast-enter' : 'toast-exit'}`}
        >
          {toast}
        </div>
      )}

      {/* Inline Delete Inbox Confirm Banner */}
      {confirmDeleteInboxOpen && (
        <div className="mb-5 p-4 rounded-2xl bg-red-50/90 dark:bg-red-950/40 border border-red-300 dark:border-red-700 backdrop-blur-md flex flex-col sm:flex-row items-center justify-between gap-3 shadow-lg">
          <div className="flex items-center gap-3">
            <span className="text-2xl">⚠️</span>
            <div>
              <p className="font-bold text-red-700 dark:text-red-300 text-sm">Delete this inbox permanently?</p>
              <p className="text-xs text-red-600/80 dark:text-red-400/80 mt-0.5">All messages and tokens will be destroyed. A new inbox will be created instantly.</p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => setConfirmDeleteInboxOpen(false)}
              className="btn-secondary text-xs px-4 py-2"
            >
              Cancel
            </button>
            <button
              onClick={handleDeleteInbox}
              disabled={isDeletingInbox}
              className="text-xs px-4 py-2 rounded-xl font-bold bg-red-600 hover:bg-red-700 text-white transition-all disabled:opacity-50 cursor-pointer"
            >
              {isDeletingInbox ? 'Deleting…' : 'Yes, Delete Inbox'}
            </button>
          </div>
        </div>
      )}

      {/* Top Navigation */}
      <div className="flex items-center justify-between mb-6">
        <button onClick={onBack} className="btn-secondary text-sm" aria-label="Go back">
          ← Back
        </button>
        <div className="flex items-center gap-2">
          {/* Browser Web Push Toggle */}
          <button
            onClick={handleTogglePush}
            className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1.5 transition-colors ${
              pushActive
                ? 'text-cyan-700 dark:text-cyan-300 border-cyan-300 dark:border-cyan-700 bg-cyan-50 dark:bg-cyan-950/30'
                : 'text-gray-500'
            }`}
            title="Enable OS/browser push alerts when verification OTPs arrive"
          >
            <span>{pushActive ? '📲 OTP Push ON' : '📲 OTP Push'}</span>
          </button>
          {/* Sound Alert Toggle */}
          <button
            onClick={handleToggleSound}
            className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1.5 transition-colors ${
              soundActive
                ? 'text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700 bg-emerald-50 dark:bg-emerald-950/30'
                : 'text-gray-500'
            }`}
            title="Toggle audio chime alert on new incoming email"
          >
            <span>{soundActive ? '🔔 Sound ON' : '🔕 Sound OFF'}</span>
          </button>
          <span className="text-xs text-gray-400 font-mono hidden sm:inline">
            Auto-refresh: {autoRefreshCount}s
          </span>
        </div>
      </div>

      {/* Main Inbox Control Center */}
      <div className="card mb-6 shadow-glass border-slate-200/80 dark:border-cyan-500/20 relative overflow-hidden backdrop-blur-xl">
        <div className="absolute top-0 inset-x-0 h-0.5 bg-gradient-to-r from-cyan-400 via-sky-400 to-purple-600" />
        <div className="flex flex-col gap-4">
          {/* Address Title & Display */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-xs font-bold text-gray-500 dark:text-gray-400 uppercase tracking-wider flex items-center gap-1.5">
                <span>✉️</span>
                <span>Your Temporary Email Address</span>
              </label>
              <div className="flex items-center gap-2 text-xs">
                {(timeLeft.startsWith('0m') || timeLeft.startsWith('1m')) && !isExpired && (
                  <button
                    onClick={handleExtendTimer}
                    disabled={isExtending}
                    className="inline-flex items-center gap-1 font-bold px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30 hover:bg-amber-500/25 transition-all cursor-pointer animate-pulse"
                    title="Click to quickly extend by 10 minutes"
                  >
                    <span>⚡ +10m Quick Extend</span>
                  </button>
                )}
                <span
                  className={`inline-flex items-center gap-1.5 font-bold px-2.5 py-0.5 rounded-full border backdrop-blur-sm ${
                    isExpired
                      ? 'text-red-600 dark:text-red-400 bg-red-50/80 dark:bg-red-950/40 border-red-200 dark:border-red-900'
                      : timeLeft.startsWith('0m')
                      ? 'text-amber-600 dark:text-amber-400 bg-amber-50/80 dark:bg-amber-950/40 border-amber-200 dark:border-amber-900'
                      : 'text-emerald-600 dark:text-emerald-400 bg-emerald-50/80 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800'
                  }`}
                >
                  <span className="w-2 h-2 rounded-full bg-current animate-pulse" />
                  {isExpired ? 'Inbox Expired' : `Expires in ${timeLeft}`}
                </span>
              </div>
            </div>
            <div
              onClick={copyAddress}
              className="p-3.5 bg-white/70 dark:bg-slate-900/60 backdrop-blur-md rounded-2xl border border-white/80 dark:border-cyan-500/20 flex items-center justify-between gap-3 shadow-xs hover:border-cyan-400/60 transition-all cursor-pointer group"
              title="Click anywhere to copy email address"
            >
              <div className="flex items-center gap-2 min-w-0">
                <span className="inbox-address text-base sm:text-lg font-mono font-bold text-gray-900 dark:text-white select-all truncate">
                  {address}
                </span>
                <span className="text-[11px] text-gray-400 opacity-0 group-hover:opacity-100 transition-opacity hidden sm:inline">
                  (click to copy)
                </span>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  copyAddress();
                }}
                className={`btn-primary text-xs sm:text-sm px-4 py-2.5 rounded-xl shrink-0 font-bold shadow-md ${
                  copied ? 'bg-emerald-600 hover:bg-emerald-700 border-emerald-600 text-white' : ''
                }`}
                aria-label="Copy inbox address"
              >
                {copied ? '✓ Copied!' : '📋 Copy'}
              </button>
            </div>
          </div>

          {/* 5 Classic Action Buttons Bar (Temp-Mail.org + 10MinuteMail Standard) */}
          <div className="flex items-center gap-2 flex-wrap pt-3 border-t border-white/40 dark:border-white/5">
            {/* 1. Refresh Button with Spinner & Countdown */}
            <button
              onClick={handleManualRefresh}
              disabled={isRefreshing}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl cursor-pointer"
              title="Manually check server for new incoming emails"
              aria-label="Refresh inbox"
            >
              <span className={isRefreshing ? 'animate-spin' : ''}>🔄</span>
              <span>Refresh ({autoRefreshCount}s)</span>
            </button>

            {/* 2. +10 Minutes Extend (10MinuteMail Signature) */}
            <button
              onClick={handleExtendTimer}
              disabled={isExtending}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl text-cyan-600 dark:text-cyan-400 hover:bg-cyan-50/80 dark:hover:bg-cyan-950/40 font-semibold cursor-pointer disabled:opacity-50"
              title="Extend temporary inbox lifetime by 10 minutes"
              aria-label="Extend inbox timer by 10 minutes"
            >
              <span>⏱️</span>
              <span>{isExtending ? 'Extending...' : '+10 Min'}</span>
            </button>

            {/* 3. Change Address */}
            <button
              onClick={handleChangeAddress}
              disabled={isChanging}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl cursor-pointer disabled:opacity-50"
              title="Generate a new disposable address immediately"
              aria-label="Change email address"
            >
              <span>🔀</span>
              <span>{isChanging ? 'Changing...' : 'Change'}</span>
            </button>

            {/* 3b. Opaque Alias Masking (handle+mask@domain) */}
            <button
              onClick={handleGenerateMaskedAlias}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl text-indigo-600 dark:text-indigo-300 cursor-pointer"
              title="Generate an unguessable opaque +mask sub-address mapped to this inbox"
              aria-label="Generate opaque masked alias"
            >
              <span>🎭</span>
              <span>+Mask Alias</span>
            </button>

            {/* 4. Delete Inbox */}
            <button
              onClick={() => setConfirmDeleteInboxOpen(true)}
              disabled={isDeletingInbox}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl text-red-600 dark:text-red-400 hover:bg-red-50/80 dark:hover:bg-red-950/40 cursor-pointer disabled:opacity-50"
              title="Permanently destroy this inbox and all messages"
              aria-label="Delete this inbox"
            >
              <span>🗑️</span>
              <span>{isDeletingInbox ? 'Deleting...' : 'Delete'}</span>
            </button>

            {/* 5. QR Code Mobile Sync */}
            <button
              onClick={handleOpenPairModal}
              disabled={isPairing}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl cursor-pointer disabled:opacity-50"
              title="Scan QR code with smartphone to sync and view this inbox on mobile"
              aria-label="Sync inbox to phone via QR code"
            >
              <span>📱</span>
              <span>{isPairing ? 'Generating QR...' : 'QR Code'}</span>
            </button>

            {/* Quick Demo Simulator */}
            <button
              onClick={handleSendDemoEmail}
              disabled={isSendingDemo}
              className="btn-secondary text-xs flex items-center gap-1.5 py-2 px-3.5 rounded-xl text-purple-600 dark:text-purple-400 hover:bg-purple-50/80 dark:hover:bg-purple-950/30 cursor-pointer disabled:opacity-50 ml-auto"
              title="Simulate receiving an incoming 2FA verification code with tracking pixels"
              aria-label="Receive simulated test email"
            >
              <span>📩</span>
              <span>{isSendingDemo ? 'Simulating...' : 'Receive Demo Email'}</span>
            </button>

            {/* Abuse Reporting */}
            <button
              onClick={() => setIsAbuseModalOpen(true)}
              className="btn-secondary text-xs text-gray-500 hover:text-red-600 dark:hover:text-red-400 py-2 px-3 rounded-xl"
              title="Report abuse or phishing"
              aria-label="Report this inbox for abuse"
            >
              🛡️
            </button>
          </div>

          {/* Keyboard Shortcuts Hint Bar */}
          <div className="hidden sm:flex items-center justify-between text-[11px] text-gray-400 dark:text-gray-500 pt-1 border-t border-white/20 dark:border-white/5">
            <div className="flex items-center gap-3">
              <span className="font-semibold text-gray-500 dark:text-gray-400">⚡ Shortcuts:</span>
              <span><kbd className="px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 font-mono text-[10px] font-bold">C</kbd> Copy</span>
              <span><kbd className="px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 font-mono text-[10px] font-bold">R</kbd> Refresh</span>
              <span><kbd className="px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 font-mono text-[10px] font-bold">E</kbd> +10 Min</span>
              <span><kbd className="px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 font-mono text-[10px] font-bold">N</kbd> New Address</span>
              <span><kbd className="px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 font-mono text-[10px] font-bold">D</kbd> Test Email</span>
            </div>
            <span className="flex items-center gap-1.5 font-medium text-emerald-600 dark:text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
              Live Inbox Active
            </span>
          </div>
        </div>

        {/* Public Inbox Privacy Notice + Contextual Save-Before-Expiry Funnel */}
        <div className="mt-3.5 pt-3 border-t border-white/40 dark:border-white/5 flex flex-col gap-2.5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] text-gray-500 dark:text-gray-400">
            <p className="flex items-center gap-1.5">
              <span>🔒</span>
              <span>
                <strong>Strictly Receive-Only:</strong> Messages auto-delete upon expiration. Save to a private account (Personal / Plus / Pro) for up to 90-day retention.
              </span>
            </p>
            {onNavigatePricing && (
              <details className="shrink-0 group">
                <summary className="cursor-pointer font-semibold text-cyan-700 dark:text-cyan-400 hover:underline list-none">
                  Site blocked this domain?
                </summary>
                <div className="mt-1.5 p-2.5 rounded-xl bg-cyan-50/90 dark:bg-cyan-950/50 border border-cyan-200 dark:border-cyan-800/60 text-[11px] text-slate-700 dark:text-slate-300 max-w-sm">
                  Use <strong>Clean Consumer Pool</strong> or your own private subdomain (<code className="font-mono">@handle.shieldinbox.io</code>) on Personal ($2.99/₹149).{' '}
                  <button
                    type="button"
                    onClick={onNavigatePricing}
                    className="font-bold text-cyan-600 dark:text-cyan-400 underline cursor-pointer"
                  >
                    See clean domains →
                  </button>
                </div>
              </details>
            )}
          </div>

          {!isExpired && (onSaveInbox || onNavigatePricing) && (
            <div
              className={`p-3 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition-all ${
                timeLeft.startsWith('0m') || timeLeft.startsWith('1m') || timeLeft.startsWith('2m') || messages.length > 0
                  ? 'bg-gradient-to-r from-amber-500/10 via-cyan-500/10 to-purple-500/10 border-amber-400/50 dark:border-amber-500/40'
                  : 'bg-slate-50/70 dark:bg-slate-900/50 border-slate-200/80 dark:border-white/10'
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="text-lg shrink-0">💾</span>
                <div className="text-xs min-w-0">
                  <p className="font-bold text-gray-900 dark:text-white truncate">
                    Keep this address &amp; {messages.length > 0 ? `${messages.length} email(s)` : 'OTPs'} before timer expires
                  </p>
                  <p className="text-[11px] text-gray-600 dark:text-gray-400">
                    Save <span className="font-mono">{address}</span> into your private vault (up to 30–90 days + clean forwarding).
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {onSaveInbox && (
                  <button
                    type="button"
                    onClick={() => onSaveInbox({ id: inboxId, address })}
                    className="btn-primary text-xs px-3.5 py-2 rounded-xl font-bold cursor-pointer"
                  >
                    🔒 Save Inbox
                  </button>
                )}
                {onNavigatePricing && (
                  <button
                    type="button"
                    onClick={onNavigatePricing}
                    className="btn-secondary text-xs px-3 py-2 rounded-xl font-semibold cursor-pointer"
                  >
                    Keep 30 Days ($2.99)
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Messages Section */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Left: Message list */}
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-300 uppercase tracking-wide flex items-center gap-2">
              <span>Messages</span>
              {messages.length > 0 && (
                <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-cyan-500 text-white text-[10px] font-black">
                  {messages.length}
                </span>
              )}
            </h2>
            {isLoading && (
              <span className="text-xs text-cyan-500 flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-cyan-400 animate-ping" />
                Checking…
              </span>
            )}
          </div>

          {/* Loading skeleton */}
          {isLoading && messages.length === 0 && (
            <div className="space-y-2.5 mb-3">
              {[1, 2, 3].map((i) => (
                <div key={i} className="card py-4 px-4 space-y-2">
                  <div className="skeleton h-3.5 w-2/5 rounded" />
                  <div className="skeleton h-3 w-3/4 rounded" />
                  <div className="skeleton h-3 w-1/4 rounded" />
                </div>
              ))}
            </div>
          )}

          {/* Quick OTP Extraction Banner (Instant 1-Click Copy without opening email) */}
          {messages.some((m) => m.otp_detected && m.otp_code) && (
            <div className="mb-3 space-y-2">
              {messages.filter((m) => m.otp_detected && m.otp_code).slice(0, 1).map((otpMsg) => (
                <div
                  key={`quick-otp-${otpMsg.id}`}
                  onClick={() => setSelectedMessageId(otpMsg.id)}
                  className="p-3.5 rounded-2xl bg-gradient-to-r from-cyan-500/15 via-blue-500/15 to-purple-500/15 border border-cyan-500/30 backdrop-blur-md shadow-md flex items-center justify-between gap-3 cursor-pointer group hover:border-cyan-500/50 hover:shadow-glow-cyan/20 transition-all"
                  role="button"
                  tabIndex={0}
                  aria-label="View email with detected OTP"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-10 h-10 rounded-xl bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 flex items-center justify-center text-xl shrink-0">
                      🔑
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-[11px] font-bold text-cyan-700 dark:text-cyan-300">
                        <span>{otpMsg.otp_service || 'Instant OTP Code Detected'}</span>
                        {otpMsg.otp_expiry_hint && <span className="text-amber-600 dark:text-amber-400 font-normal">· {otpMsg.otp_expiry_hint}</span>}
                      </div>
                      <div className="font-mono font-black text-xl text-gray-900 dark:text-white tracking-widest select-all">
                        {otpMsg.otp_code}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async (e) => {
                      e.stopPropagation();
                      if (otpMsg.otp_code) {
                        await navigator.clipboard.writeText(otpMsg.otp_code);
                        showToast(`✓ Copied ${otpMsg.otp_code}!`);
                      }
                    }}
                    className="btn-primary text-xs px-3.5 py-2 rounded-xl font-bold shadow-sm shrink-0 flex items-center gap-1"
                  >
                    <span>📋</span>
                    <span>Copy Code</span>
                  </button>
                </div>
              ))}
            </div>
          )}

          {!isLoading && messages.length === 0 && (
            <div className="card text-center py-12 border-dashed border-2 border-slate-200 dark:border-slate-700/60">
              {isExpired ? (
                <>
                  <div className="text-3xl mb-3">⌛</div>
                  <p className="text-slate-700 dark:text-slate-300 font-bold text-sm mb-1">Inbox Expired</p>
                  <p className="text-slate-500 dark:text-slate-400 text-xs max-w-xs mx-auto mb-4">
                    This inbox's lifetime ended. All messages were auto-purged for your privacy.
                  </p>
                  <button
                    onClick={handleChangeAddress}
                    disabled={isChanging}
                    className="btn-primary text-xs px-5 py-2.5 font-bold shadow-glow-cyan/40"
                  >
                    {isChanging ? 'Creating…' : '🔀 Get a New Free Inbox'}
                  </button>
                </>
              ) : (
                <>
                  <div className="w-16 h-16 mx-auto mb-3 rounded-full bg-cyan-500/10 dark:bg-cyan-500/15 flex items-center justify-center text-3xl relative">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-15" />
                    <span>📭</span>
                  </div>
                  <p className="text-slate-700 dark:text-slate-300 font-semibold text-sm mb-1">
                    Waiting for emails…
                  </p>
                  <p className="text-slate-500 dark:text-slate-400 text-xs max-w-xs mx-auto mb-4">
                    Your inbox <span className="font-mono font-semibold text-cyan-600 dark:text-cyan-400">{address}</span> is live. Auto-refreshing in {autoRefreshCount}s.
                  </p>
                  <button
                    onClick={handleSendDemoEmail}
                    disabled={isSendingDemo}
                    className="btn-secondary text-xs text-cyan-600 dark:text-cyan-400 px-4 py-2"
                  >
                    {isSendingDemo ? 'Sending…' : '📩 Receive a Test Email'}
                  </button>
                </>
              )}
            </div>
          )}

          <div className="space-y-2">
            {messages.map((msg: MessageSummary) => (
              <div
                key={msg.id}
                onClick={() => setSelectedMessageId(msg.id)}
                className={`w-full text-left card py-3.5 px-4 cursor-pointer transition-all hover:border-cyan-400/80 hover:shadow-md hover:-translate-y-0.5 relative group backdrop-blur-md
                  ${selectedMessageId === msg.id ? 'border-cyan-500 ring-2 ring-cyan-500/25 bg-white/90 dark:bg-slate-900/90 shadow-sm' : ''}
                  ${!msg.is_read ? 'border-l-4 border-l-cyan-500 bg-cyan-50/30 dark:bg-cyan-950/20' : ''}`}
                role="button"
                tabIndex={0}
                aria-selected={selectedMessageId === msg.id}
              >
                <div className="flex items-start justify-between gap-2 mb-1">
                  <span className="font-medium text-sm text-gray-900 dark:text-white truncate">
                    {msg.from_name || msg.from_address || 'Unknown sender'}
                  </span>
                  <div className="flex items-center gap-1 shrink-0">
                    <span className="text-xs text-gray-400">
                      {formatRelativeTime(msg.received_at)}
                    </span>
                    {/* Quick Delete Message button */}
                    <button
                      onClick={(e) => handleDeleteMessage(msg.id, e)}
                      disabled={deletingMsgId === msg.id}
                      className="opacity-0 group-hover:opacity-100 p-1 hover:text-red-600 dark:hover:text-red-400 text-xs transition-opacity"
                      title="Delete email"
                      aria-label="Delete message"
                    >
                      🗑️
                    </button>
                  </div>
                </div>
                <p className="text-sm text-gray-600 dark:text-gray-400 truncate mb-2">
                  {msg.subject || '(no subject)'}
                </p>
                {/* Badges */}
                <div className="flex flex-wrap gap-1.5">
                  {msg.otp_detected && (
                    <span className="text-xs bg-cyan-100 dark:bg-cyan-900/40 text-cyan-700 dark:text-cyan-300 px-2 py-0.5 rounded-full font-medium">
                      🔑 OTP
                    </span>
                  )}
                  {msg.verification_link_detected && (
                    <span className="text-xs bg-purple-100 dark:bg-purple-900/40 text-purple-700 dark:text-purple-300 px-2 py-0.5 rounded-full font-medium">
                      🔗 Verify Link
                    </span>
                  )}
                  {msg.has_attachments && (
                    <span className="text-xs bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 px-2 py-0.5 rounded-full">
                      📎 Attachment
                    </span>
                  )}
                  {msg.is_spam && (
                    <span className="text-xs bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300 px-2 py-0.5 rounded-full">
                      🚫 Spam
                    </span>
                  )}
                  {(msg.tracking_pixels_stripped ?? 0) > 0 && (
                    <span className="text-xs bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300 px-2 py-0.5 rounded-full font-medium flex items-center gap-1">
                      🛡️ {msg.tracking_pixels_stripped} Pixel{(msg.tracking_pixels_stripped ?? 0) > 1 ? 's' : ''} Blocked
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right: Message Detail Viewer */}
        <div>
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 uppercase tracking-wide mb-3">
            Message Detail
          </h2>

          {!selectedMessageId && (
            <div className="card text-center py-16 border-dashed border-2 border-slate-200 dark:border-slate-700/60">
              <div className="text-4xl mb-3 opacity-30">✉️</div>
              <p className="text-slate-600 dark:text-slate-400 font-medium text-sm">Select an email to read it</p>
              <p className="text-slate-400 dark:text-slate-500 text-xs mt-1.5 max-w-[200px] mx-auto">OTPs and verification links are extracted automatically.</p>
            </div>
          )}

          {selectedMessage && (
            <div className="card space-y-4">
              {/* Privacy Shield Banner */}
              {(selectedMessage.tracking_pixels_stripped ?? 0) > 0 && (
                <div
                  role="status"
                  className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200 text-xs flex items-center justify-between"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-base">🛡️</span>
                    <span>
                      <strong>Privacy Shield Active:</strong> {selectedMessage.tracking_pixels_stripped} hidden tracking pixel
                      {(selectedMessage.tracking_pixels_stripped ?? 0) > 1 ? 's were' : ' was'} neutralized to prevent read receipts and IP logging.
                    </span>
                  </div>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-200 dark:bg-emerald-900 text-emerald-900 dark:text-emerald-100 font-bold text-[10px] shrink-0">
                    100% Private
                  </span>
                </div>
              )}

              {/* Phishing Warning Banner & Link-Safety Auth Trust Pill */}
              <LinkSafetyTrustPill
                linkSafety={selectedMessage.structured_cards?.link_safety}
                spfStatus={selectedMessage.spf_status}
                dkimStatus={selectedMessage.dkim_status}
                dmarcStatus={selectedMessage.dmarc_status}
                isSuspicious={selectedMessage.is_suspicious_phishing}
              />
              {selectedMessage.is_suspicious_phishing && (
                <div
                  role="alert"
                  className="p-3 rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-300 dark:border-red-800 text-red-800 dark:text-red-200 text-xs flex items-center gap-2"
                >
                  <span className="text-base">⚠️</span>
                  <span>
                    <strong>Phishing Alert:</strong> Potential sender spoofing or deceptive links detected. Do not share credentials.
                  </span>
                </div>
              )}

              {/* Spam Warning Banner */}
              {selectedMessage.is_spam && (
                <div
                  role="alert"
                  className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-200 text-xs flex items-center gap-2"
                >
                  <span className="text-base">⚠️</span>
                  <span>
                    <strong>Spam Warning:</strong> This message exceeded the spam threshold and may be suspicious.
                  </span>
                </div>
              )}

              {/* Smart OTP Highlight Card */}
              {selectedMessage.otp_code && (
                <SmartOtpCard
                  otpCode={selectedMessage.otp_code}
                  service={selectedMessage.otp_service}
                  expiryHint={selectedMessage.otp_expiry_hint}
                />
              )}

              {/* Direct Verification Link Extracted Banner */}
              {extractVerificationUrl(selectedMessage) && (
                <div className="p-3.5 rounded-2xl bg-gradient-to-r from-purple-500/15 via-indigo-500/15 to-blue-500/15 border border-purple-500/30 backdrop-blur-md flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-sm">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="text-xl">🔗</span>
                    <div className="min-w-0">
                      <span className="text-xs font-bold text-purple-700 dark:text-purple-300 block">Direct Verification Link Detected</span>
                      <span className="text-[11px] text-gray-500 dark:text-gray-400 truncate block font-mono max-w-md">{extractVerificationUrl(selectedMessage)}</span>
                    </div>
                  </div>
                  <a
                    href={extractVerificationUrl(selectedMessage)!}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-primary text-xs px-4 py-2 rounded-xl font-bold shrink-0 bg-purple-600 hover:bg-purple-700 shadow-md flex items-center justify-center gap-1.5"
                  >
                    <span>Open Verification Link</span>
                    <span>→</span>
                  </a>
                </div>
              )}

              {/* Header Info & Action Controls */}
              <div className="pb-3 border-b border-gray-100 dark:border-gray-800 flex items-start justify-between gap-4">
                <div>
                  <h3 className="font-bold text-gray-900 dark:text-white text-base mb-1">
                    {selectedMessage.subject || '(no subject)'}
                  </h3>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
                    <span>
                      From: {selectedMessage.from_name
                        ? `${selectedMessage.from_name} <${selectedMessage.from_address}>`
                        : selectedMessage.from_address || 'Unknown'}
                    </span>
                    {/* SPF & DKIM Badges */}
                    {selectedMessage.spf_status === 'pass' && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-bold">
                        ✓ SPF Pass
                      </span>
                    )}
                    {selectedMessage.spf_status === 'fail' && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-bold">
                        ✗ SPF Fail
                      </span>
                    )}
                    {selectedMessage.dkim_status === 'pass' && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-bold">
                        ✓ DKIM Pass
                      </span>
                    )}
                    {selectedMessage.dkim_status === 'fail' && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-bold">
                        ✗ DKIM Fail
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-gray-400 mt-1">
                    {new Date(selectedMessage.received_at).toLocaleString()}
                  </p>
                </div>

                {/* Email Actions: Export .EML & Delete Message */}
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => messageApi.exportEml(selectedMessage.id, selectedMessage.subject)}
                    className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 shrink-0 cursor-pointer"
                    title="Download raw email in RFC 822 (.eml) format"
                  >
                    <span>📥</span>
                    <span className="hidden sm:inline">Export .EML</span>
                  </button>
                  <button
                    onClick={() => handleDeleteMessage(selectedMessage.id)}
                    disabled={deletingMsgId === selectedMessage.id}
                    className="btn-secondary text-xs text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 px-2.5 py-1.5 flex items-center gap-1 shrink-0 cursor-pointer"
                    title="Delete this message permanently"
                    aria-label="Delete this message"
                  >
                    <span>🗑️</span>
                    <span className="hidden sm:inline">Delete</span>
                  </button>
                </div>
              </div>

              {/* Multi-View Mode Tabs (HTML / Text / Raw Headers) */}
              <div className="flex items-center gap-2 border-b border-slate-100 dark:border-slate-800 pb-2 text-xs">
                <button
                  onClick={() => setViewMode('html')}
                  className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                    viewMode === 'html'
                      ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                      : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  🌐 HTML View
                </button>
                <button
                  onClick={() => setViewMode('text')}
                  className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                    viewMode === 'text'
                      ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                      : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  📄 Plain Text
                </button>
                <button
                  onClick={() => setViewMode('headers')}
                  className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                    viewMode === 'headers'
                      ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                      : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  📋 Raw Headers
                </button>
              </div>

              {/* View Content */}
              <div className="text-sm">
                {viewMode === 'html' && (
                  selectedMessage.body_html ? (
                    <div
                      className="bg-white text-slate-900 rounded-xl p-4 border border-slate-200 dark:border-slate-700 prose prose-sm max-w-none overflow-x-auto"
                      dangerouslySetInnerHTML={{ __html: selectedMessage.body_html }}
                    />
                  ) : selectedMessage.body_text ? (
                    <pre className="whitespace-pre-wrap text-slate-700 dark:text-slate-300 font-sans text-xs">
                      {selectedMessage.body_text}
                    </pre>
                  ) : (
                    <p className="text-slate-400 italic text-xs">No body content</p>
                  )
                )}

                {viewMode === 'text' && (
                  <pre className="whitespace-pre-wrap text-gray-700 dark:text-gray-300 font-mono text-xs bg-gray-50 dark:bg-gray-800/50 p-3 rounded-lg border border-gray-100 dark:border-gray-700">
                    {selectedMessage.body_text || '(No plain text body available)'}
                  </pre>
                )}

                {viewMode === 'headers' && (
                  <div className="bg-gray-50 dark:bg-gray-800/60 rounded-lg p-3 border border-gray-100 dark:border-gray-700 text-xs font-mono space-y-1.5 text-gray-700 dark:text-gray-300">
                    <div><strong>Message-ID:</strong> &lt;{selectedMessage.id}@{address.split('@')[1] || 'tempmail.dev'}&gt;</div>
                    <div><strong>Date:</strong> {selectedMessage.received_at}</div>
                    <div><strong>From:</strong> {selectedMessage.from_name ? `${selectedMessage.from_name} <${selectedMessage.from_address}>` : selectedMessage.from_address}</div>
                    <div><strong>To:</strong> {selectedMessage.to_address || address}</div>
                    <div><strong>Subject:</strong> {selectedMessage.subject || '(no subject)'}</div>
                    <div><strong>SPF:</strong> {selectedMessage.spf_status || 'none'}</div>
                    <div><strong>DKIM:</strong> {selectedMessage.dkim_status || 'none'}</div>
                    <div><strong>Tracking Pixels Striped:</strong> {selectedMessage.tracking_pixels_stripped ?? 0}</div>
                  </div>
                )}
              </div>

              {/* Attachments */}
              {selectedMessage.attachments && selectedMessage.attachments.length > 0 && (
                <div className="mt-4 pt-4 border-t border-gray-100 dark:border-gray-800">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2">
                    Attachments ({selectedMessage.attachments.length})
                  </h4>
                  <div className="space-y-2">
                    {selectedMessage.attachments.map((att) => (
                      <div
                        key={att.id}
                        className="flex items-center justify-between p-2.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 text-xs"
                      >
                        <div className="flex items-center gap-2 truncate">
                          <span>📎</span>
                          <span className="truncate">{att.original_filename || 'attachment'}</span>
                          <span className="text-gray-400">({Math.round(att.size_bytes / 1024)} KB)</span>
                        </div>
                        {att.is_quarantined ? (
                          <span className="px-2.5 py-1 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-semibold flex items-center gap-1 shrink-0">
                            🛡️ Quarantined: Malware
                          </span>
                        ) : (
                          <span className="text-emerald-600 dark:text-emerald-400 font-medium shrink-0">
                            ✓ Clean
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Explore Developer Platform CTA (User Requirement) */}
      <div className="mt-12 p-6 rounded-2xl bg-gradient-to-r from-cyan-50 via-white to-purple-50 dark:from-cyan-950/40 dark:via-slate-900 dark:to-purple-950/40 border border-cyan-300/70 dark:border-cyan-500/30 backdrop-blur-md flex flex-col sm:flex-row items-center justify-between gap-5 shadow-glass">
        <div className="flex items-center gap-4 text-left">
          <div className="w-12 h-12 rounded-xl bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 flex items-center justify-center text-2xl shrink-0 shadow-glow-cyan/30">
            ⚡
          </div>
          <div>
            <h3 className="font-bold text-base text-slate-900 dark:text-white">
              Automating Email Testing with Developer APIs?
            </h3>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 mt-0.5">
              Generate inboxes programmatically, receive webhook events on delivery, and query emails via Python, Node.js, and .NET SDKs.
            </p>
          </div>
        </div>
        <button
          onClick={() => (onExploreDeveloper ? onExploreDeveloper() : onBack())}
          className="btn-primary text-xs sm:text-sm px-5 py-2.5 rounded-xl font-bold shrink-0 shadow-glow-cyan/50 flex items-center gap-2"
        >
          <span>Explore Developer Platform</span>
          <span>→</span>
        </button>
      </div>

      {/* Comprehensive Consumer Guide & FAQ */}
      <ConsumerGuide />

      <AbuseReportModal
        isOpen={isAbuseModalOpen}
        onClose={() => setIsAbuseModalOpen(false)}
        inboxId={inboxId}
      />

      <QRCodeModal
        isOpen={pairModalOpen}
        onClose={() => setPairModalOpen(false)}
        title="📱 Instant Mobile QR Transfer"
        subtitle="Scan this QR code with your phone camera to instantly view and sync this temporary inbox without logging in."
        url={pairUrl}
        expiresInSeconds={900}
        badgeText="15-Minute Pairing"
      />
    </div>
  );
}
