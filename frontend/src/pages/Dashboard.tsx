import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  userApi,
  inboxApi,
  messageApi,
  billingApi,
  domainApi,
  createInboxWebSocket,
} from '../api';
import type { InboxResponse, MessageSummary, MessageDetail } from '../api';
import { AbuseReportModal } from '../components/AbuseReportModal';
import { DeveloperHub } from '../components/DeveloperHub';
import { QRCodeModal } from '../components/QRCodeModal';
import { SmartOtpCard } from '../components/SmartOtpCard';
import { SmartOtpCenter } from '../components/SmartOtpCenter';
import { EmailIntelligenceDashboard } from '../components/EmailIntelligenceDashboard';
import { ConsumerHouseholdHub } from '../components/ConsumerHouseholdHub';
import { LinkSafetyTrustPill } from '../components/LinkSafetyTrustPill';
import { useAuth } from '../context/useAuth';
import { isSoundEnabled, setSoundEnabled, playNewMailSound } from '../utils/sound';
import {
  cacheOfflineRecentOtps,
  isBrowserNotificationSupported,
  isOtpPushEnabled,
  notifyNewOtpEmail,
  requestOtpPushPermission,
  setOtpPushEnabled,
} from '../utils/notifications';
import { formatPlanDisplayName, getPlanLimit, hasPlanFeature } from '../utils/planFeatures';

function formatRelativeTime(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  if (diff < 60000) return 'just now';
  if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
  return new Date(dateStr).toLocaleDateString();
}

interface DashboardProps {
  onNavigatePricing?: () => void;
}

export default function Dashboard({ onNavigatePricing }: DashboardProps = {}) {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();

  const [dashboardView, setDashboardView] = useState<'inboxes' | 'otp_center' | 'intelligence' | 'vault' | 'developer'>('inboxes');
  const [cleanReaderMode, setCleanReaderMode] = useState(false);
  const [previewAttachment, setPreviewAttachment] = useState<{ url: string; mime: string; filename: string } | null>(null);
  const [activeInboxId, setActiveInboxId] = useState<string | null>(null);
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [quickFilter, setQuickFilter] = useState<'all' | 'starred' | 'unread' | 'otp'>('all');
  const [copied, setCopied] = useState(false);
  const [wsStatus, setWsStatus] = useState<'connected' | 'reconnecting' | 'disconnected'>('disconnected');
  const [newLabel, setNewLabel] = useState('');
  const [newAlias, setNewAlias] = useState('');
  const [selectedCustomDomain, setSelectedCustomDomain] = useState('');
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [isAbuseModalOpen, setIsAbuseModalOpen] = useState(false);
  const [reportingInboxId, setReportingInboxId] = useState<string | null>(null);
  const [isOpeningPortal, setIsOpeningPortal] = useState(false);

  // QR Modal State
  const [qrModalOpen, setQrModalOpen] = useState(false);
  const [qrModalTitle, setQrModalTitle] = useState('');
  const [qrModalSubtitle, setQrModalSubtitle] = useState('');
  const [qrModalUrl, setQrModalUrl] = useState('');
  const [qrModalExpires, setQrModalExpires] = useState<number | undefined>(undefined);
  const [qrModalBadge, setQrModalBadge] = useState('');
  const [isGeneratingQr, setIsGeneratingQr] = useState(false);

  // Inbox Share Modal State
  const [isShareModalOpen, setIsShareModalOpen] = useState(false);
  const [shareExpiresInDays, setShareExpiresInDays] = useState(7);
  const [sharePassword, setSharePassword] = useState('');
  const [shareError, setShareError] = useState<string | null>(null);
  const [isGeneratingShare, setIsGeneratingShare] = useState(false);

  // Tagging & Summarizer State
  const [tagInput, setTagInput] = useState('');
  const [isSendingDemo, setIsSendingDemo] = useState(false);
  const [showPlusTool, setShowPlusTool] = useState(false);
  const [plusTagInput, setPlusTagInput] = useState('');

  // View mode & Parity Controls for All Plans (Personal, Plus Family, Pro)
  const [viewMode, setViewMode] = useState<'html' | 'text' | 'headers'>('html');
  const [soundActive, setSoundActive] = useState(() => isSoundEnabled());
  const [pushActive, setPushActive] = useState(() => isOtpPushEnabled());
  const [subdomainDraft, setSubdomainDraft] = useState('');
  const [privacyShieldMsg, setPrivacyShieldMsg] = useState<string | null>(null);
  const [autoRefreshCount, setAutoRefreshCount] = useState(5);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isExtending, setIsExtending] = useState(false);
  const [createInboxError, setCreateInboxError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [toastVisible, setToastVisible] = useState(false);

  const showToast = (msg: string) => {
    setToast(msg);
    setToastVisible(true);
    setTimeout(() => setToastVisible(false), 2700);
    setTimeout(() => setToast(null), 3100);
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
      showToast('⚠️ Browser notifications are unsupported here.');
      return;
    }
    if (pushActive) {
      setOtpPushEnabled(false);
      setPushActive(false);
      showToast('🔕 OTP Push notifications paused');
      return;
    }
    const granted = await requestOtpPushPermission();
    setPushActive(granted);
    showToast(granted ? '📲 Browser OTP Push active!' : '⚠️ Permission blocked in browser settings.');
  };

  const handleSendDemoEmail = async () => {
    if (!activeInbox) return;
    try {
      setIsSendingDemo(true);
      await inboxApi.simulateEmail(activeInbox.id);
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
    } catch (err) {
      console.error('Failed to send demo email', err);
    } finally {
      setIsSendingDemo(false);
    }
  };

  const handleManageBilling = async () => {
    try {
      setIsOpeningPortal(true);
      const res = await billingApi.createPortal();
      if (res.data.portal_url) {
        window.location.href = res.data.portal_url;
      }
    } catch {
      onNavigatePricing?.();
    } finally {
      setIsOpeningPortal(false);
    }
  };

  // 1. Fetch user inboxes
  const { data: inboxes = [], isLoading: isLoadingInboxes } = useQuery({
    queryKey: ['userInboxes'],
    queryFn: () => userApi.getInboxes().then((r) => r.data),
  });

  // 2. Fetch usage stats
  const { data: usage } = useQuery({
    queryKey: ['userUsage'],
    queryFn: () => userApi.getUsage().then((r) => r.data),
  });

  // 3. Fetch custom domains & Privacy Shield options for inbox creation
  const { data: userDomains = [] } = useQuery({
    queryKey: ['customDomains'],
    queryFn: () => domainApi.list().then((r) => r.data),
    enabled: !!accessToken,
  });
  const verifiedDomains = userDomains.filter((d) => d.is_verified);

  const { data: privacyShield } = useQuery({
    queryKey: ['privacyShield'],
    queryFn: () => userApi.getPrivacyShield().then((r) => r.data),
    enabled: !!accessToken,
  });

  // Derive active inbox (defaults to first inbox)
  const currentActiveInboxId = activeInboxId || (inboxes.length > 0 ? inboxes[0].id : null);
  const activeInbox = inboxes.find((ib) => ib.id === currentActiveInboxId);

  // 3. Fetch messages for active inbox with search/filter
  const { data: messages = [], isLoading: isLoadingMessages } = useQuery({
    queryKey: ['inboxMessages', currentActiveInboxId, search, quickFilter],
    queryFn: () =>
      inboxApi
        .listMessages(currentActiveInboxId!, {
          search: search || undefined,
          otp_only: quickFilter === 'otp' ? true : undefined,
          starred_only: quickFilter === 'starred' ? true : undefined,
        })
        .then((r) => {
          let list = r.data;
          if (quickFilter === 'unread') {
            list = list.filter((m) => !m.is_read);
          }
          return list;
        }),
    enabled: !!currentActiveInboxId,
  });

  // 4. Fetch selected message details
  const { data: selectedMessage } = useQuery<MessageDetail>({
    queryKey: ['messageDetail', selectedMessageId],
    queryFn: () => messageApi.get(selectedMessageId!).then((r) => r.data),
    enabled: !!selectedMessageId,
  });

  // 5. Live WebSocket connection for active inbox
  useEffect(() => {
    if (!currentActiveInboxId || !accessToken) return;

    const cleanup = createInboxWebSocket(
      currentActiveInboxId,
      accessToken,
      (event) => {
        if (event.event === 'message.received') {
          // Invalidate messages query to refresh list instantly
          queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
          queryClient.invalidateQueries({ queryKey: ['userUsage'] });
          const payload = (event.data || {}) as Record<string, any>;
          if (payload.otp_code) {
            cacheOfflineRecentOtps([
              {
                otp_code: String(payload.otp_code),
                otp_service: payload.otp_service ?? null,
                received_at: payload.received_at ?? new Date().toISOString(),
              },
            ]);
          }
          if (pushActive) {
            notifyNewOtpEmail({
              from: payload.from_address,
              subject: payload.subject,
              otpCode: payload.otp_code,
            });
          }
          if (soundActive) {
            playNewMailSound();
            showToast('🔔 New email received!');
          }
        }
      },
      (status) => setWsStatus(status)
    );

    return cleanup;
  }, [currentActiveInboxId, accessToken, queryClient, soundActive, pushActive]);

  // 5-second auto-refresh & 1-second clock countdown
  useEffect(() => {
    const timer = setInterval(() => {
      setNowMs(Date.now());
      setAutoRefreshCount((prev) => {
        if (prev <= 1) {
          if (currentActiveInboxId) {
            queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
          }
          return 5;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [currentActiveInboxId, queryClient]);

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    setAutoRefreshCount(5);
    await queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
    setTimeout(() => setIsRefreshing(false), 500);
    showToast('✓ Inbox refreshed');
  };

  const handleExtendInbox = async () => {
    if (!activeInbox) return;
    try {
      setIsExtending(true);
      await inboxApi.extendTimer(activeInbox.id);
      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
      showToast('⏱️ Inbox expiry extended successfully!');
    } catch (err) {
      console.error('Failed to extend inbox', err);
      showToast('⚠️ Could not extend inbox expiry.');
    } finally {
      setIsExtending(false);
    }
  };

  const deleteMessageMutation = useMutation({
    mutationFn: (msgId: string) => messageApi.delete(msgId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      setSelectedMessageId(null);
      showToast('🗑️ Message deleted permanently');
    },
    onError: () => {
      showToast('⚠️ Failed to delete message');
    },
  });

  // Mutations
  const createInboxMutation = useMutation({
    mutationFn: (vars: { label?: string; domain?: string; custom_alias?: string }) =>
      userApi.createInbox(vars.label, vars.domain, vars.custom_alias),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      setActiveInboxId(res.data.id);
      setShowCreateDialog(false);
      setCreateInboxError(null);
      setNewLabel('');
      setNewAlias('');
      setSelectedCustomDomain('');
      showToast(`✓ Created private inbox ${res.data.address}`);
    },
    onError: (err: any) => {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error?.message ||
        'Failed to create inbox. Check your alias or plan quota.';
      setCreateInboxError(msg);
    },
  });

  const deleteInboxMutation = useMutation({
    mutationFn: (id: string) => userApi.deleteInbox(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      setActiveInboxId(null);
      setSelectedMessageId(null);
    },
  });

  const updateControlsMutation = useMutation({
    mutationFn: (vars: { id: string; is_paused?: boolean; forwarding_enabled?: boolean }) =>
      userApi.updateInboxControls(vars.id, {
        is_paused: vars.is_paused,
        forwarding_enabled: vars.forwarding_enabled,
      }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
      queryClient.invalidateQueries({ queryKey: ['privacyShield'] });
      showToast(
        res.data.is_paused
          ? `⏸ Paused delivery for ${res.data.address}`
          : res.data.forwarding_enabled
          ? `↪ Clean owner forwarding active for ${res.data.address}`
          : `▶ Active delivery resumed for ${res.data.address}`
      );
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || '⚠️ Could not update inbox control.');
    },
  });

  const updatePrivacyShieldMutation = useMutation({
    mutationFn: (data: { alias_subdomain?: string; forwarding_enabled?: boolean }) =>
      userApi.updatePrivacyShield(data),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['privacyShield'] });
      setPrivacyShieldMsg(
        res.data.subdomain_host
          ? `✓ Private subdomain *@${res.data.subdomain_host} active`
          : '✓ Privacy Shield preferences saved'
      );
      setSubdomainDraft('');
    },
    onError: (err: any) => {
      setPrivacyShieldMsg(err?.response?.data?.detail || 'Failed to update Privacy Shield.');
    },
  });

  const toggleStarMutation = useMutation({
    mutationFn: (msgId: string) => messageApi.toggleStar(msgId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
    },
  });

  const toggleReadMutation = useMutation({
    mutationFn: (vars: { id: string; isRead: boolean }) =>
      messageApi.toggleReadStatus(vars.id, vars.isRead),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
    },
  });

  const summarizeMutation = useMutation({
    mutationFn: (msgId: string) => messageApi.summarize(msgId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
    },
  });

  const setTagsMutation = useMutation({
    mutationFn: (vars: { id: string; tags: string[] }) =>
      messageApi.setTags(vars.id, vars.tags),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
    },
  });

  const togglePinMutation = useMutation({
    mutationFn: (vars: { id: string }) =>
      messageApi.togglePin(vars.id),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['inboxMessages', currentActiveInboxId] });
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
      showToast(res.data.is_pinned ? '📌 Receipt/email pinned (exempt from TTL purge)' : 'Unpinned message');
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || 'Pinning requires Personal plan or higher.');
    },
  });

  const extractAttachmentMutation = useMutation({
    mutationFn: (attId: string) => messageApi.extractAttachmentText(attId),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['messageDetail', selectedMessageId] });
      showToast(`📄 Indexed ${res.data.extracted_text.length} chars for full-text search`);
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || 'Attachment OCR/text extraction requires Plus Family Plan or higher.');
    },
  });

  const handleOpenPreview = async (attId: string, filename: string, contentType: string | null) => {
    try {
      const res = await messageApi.fetchAttachmentPreviewBlob(attId);
      const resolvedType = (res.headers?.['content-type'] as string) || contentType || 'application/octet-stream';
      const url = URL.createObjectURL(res.data);
      setPreviewAttachment({
        url,
        mime: resolvedType,
        filename,
      });
    } catch (err: any) {
      showToast(err?.response?.data?.detail || 'Safe attachment preview requires Personal plan or higher.');
    }
  };

  const hasMaskedAlias = hasPlanFeature(usage, 'masked_alias');
  const hasQrPairing = hasPlanFeature(usage, 'qr_pairing');
  const qrPairTtlMinutes = Math.max(1, getPlanLimit(usage, 'qr_pair_ttl_minutes') || 15);
  const shareLinkMaxDays = Math.max(1, getPlanLimit(usage, 'share_link_max_days') || (hasPlanFeature(usage, 'share_links_configurable') ? 90 : 7));

  const handleGenerateMaskedAlias = async () => {
    if (!activeInbox) return;
    if (!hasMaskedAlias) {
      showToast('🎭 Opaque alias masking is not enabled on your current plan.');
      onNavigatePricing?.();
      return;
    }
    try {
      const res = await inboxApi.createMaskedAlias(activeInbox.id, 'shield');
      if (res.data.masked_address) {
        await navigator.clipboard.writeText(res.data.masked_address);
        showToast(`🎭 Masked alias copied: ${res.data.masked_address}`);
      }
    } catch {
      showToast('⚠️ Could not generate masked alias.');
    }
  };

  const handleOpenPairModal = async () => {
    if (!activeInbox) return;
    if (!hasQrPairing) {
      showToast('📱 Mobile QR pairing is not enabled on your current plan.');
      onNavigatePricing?.();
      return;
    }
    try {
      setIsGeneratingQr(true);
      const res = await inboxApi.createPairToken(activeInbox.id);
      setQrModalTitle('📱 Instant Mobile QR Transfer');
      setQrModalSubtitle('Scan with your smartphone to immediately view and sync this private inbox on mobile without logging in.');
      setQrModalUrl(`${window.location.origin}${res.data.share_url}`);
      setQrModalExpires(qrPairTtlMinutes * 60);
      setQrModalBadge(`${qrPairTtlMinutes}-Minute Pairing`);
      setQrModalOpen(true);
    } catch (err) {
      console.error('Failed to create pair token', err);
    } finally {
      setIsGeneratingQr(false);
    }
  };

  const hasCustomAlias = hasPlanFeature(usage, 'custom_alias');
  const hasPinReceipts = hasPlanFeature(usage, 'pinned_receipts');
  const hasShareLinks = hasPlanFeature(usage, 'share_links');
  const hasConfigurableShares = hasPlanFeature(usage, 'share_links_configurable');
  const hasAiSummarizer = hasPlanFeature(usage, 'ai_summarizer');
  const hasCustomTags = hasPlanFeature(usage, 'custom_tags');
  const hasCleanReader = hasPlanFeature(usage, 'newsletter_digest');
  const isProPlan = usage?.plan_name === 'pro' || hasConfigurableShares;

  const handleOpenShareModal = () => {
    if (!activeInbox) return;
    if (!hasShareLinks) {
      showToast('🔗 Inbox sharing is not enabled on your current plan.');
      return;
    }
    setShareExpiresInDays(hasConfigurableShares ? Math.min(30, shareLinkMaxDays) : shareLinkMaxDays);
    setSharePassword('');
    setShareError(null);
    setIsShareModalOpen(true);
  };

  const handleGenerateShareLink = async () => {
    if (!activeInbox) return;
    try {
      setIsGeneratingShare(true);
      setShareError(null);
      const res = await inboxApi.createShareLink(activeInbox.id, {
        expires_in_days: shareExpiresInDays,
        password: sharePassword.trim() || undefined,
      });
      setIsShareModalOpen(false);
      setQrModalTitle('🔗 Share Read-Only Inbox');
      setQrModalSubtitle(`Share this link or QR code. Read-only guest access will remain active for ${shareExpiresInDays} days.`);
      setQrModalUrl(`${window.location.origin}${res.data.share_url}`);
      setQrModalExpires(shareExpiresInDays * 86400);
      setQrModalBadge(`${shareExpiresInDays}-Day Read-Only View`);
      setQrModalOpen(true);
    } catch (err: any) {
      setShareError(err.response?.data?.detail || 'Failed to generate share link.');
    } finally {
      setIsGeneratingShare(false);
    }
  };

  const copyAddress = async () => {
    if (!activeInbox) return;
    await navigator.clipboard.writeText(activeInbox.address);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const copyTaggedAddress = async (tag: string) => {
    if (!activeInbox) return;
    const cleanTag = tag.trim().replace(/^#|\+/, '');
    if (!cleanTag) {
      await copyAddress();
      return;
    }
    const [local, dom] = activeInbox.address.split('@');
    const tagged = `${local}+${cleanTag}@${dom}`;
    await navigator.clipboard.writeText(tagged);
    showToast(`✓ Copied tagged address: ${tagged} (Incoming emails will be auto-tagged #${cleanTag})`);
  };

  const isQuotaReached = Boolean(usage && usage.max_inboxes >= 0 && usage.inbox_count >= usage.max_inboxes);

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      {/* Top Banner / Usage info */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6 pb-6 border-b border-gray-200 dark:border-gray-800">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Private Inboxes Dashboard
          </h1>
          <p className="text-sm text-gray-600 dark:text-gray-400 mt-1">
            Manage your persistent, reusable disposable inboxes with instant push updates.
          </p>
        </div>

        {usage && (
          <div className="flex flex-wrap items-center gap-3 text-xs bg-white/70 dark:bg-slate-900/70 backdrop-blur-md px-4 py-2.5 rounded-2xl border border-white/80 dark:border-white/10 shadow-xs">
            <div className="whitespace-nowrap">
              <span className="text-gray-500 dark:text-gray-400">Inboxes: </span>
              <strong className="text-gray-900 dark:text-white">
                {usage.inbox_count} / {usage.max_inboxes === -1 ? 'Unlimited' : usage.max_inboxes}
              </strong>
            </div>
            <span className="text-gray-300 dark:text-gray-600">|</span>
            <div className="whitespace-nowrap">
              <span className="text-gray-500 dark:text-gray-400">Messages: </span>
              <strong className="text-gray-900 dark:text-white">{usage.message_count}</strong>
            </div>
            <span className="text-gray-300 dark:text-gray-600">|</span>
            <span className="px-2.5 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-800/60 text-blue-700 dark:text-blue-300 font-bold whitespace-nowrap">
              {formatPlanDisplayName(usage.plan_name)}
            </span>
            <span className="text-gray-300 dark:text-gray-600">|</span>
            {usage.plan_name === 'free' ? (
              <button
                onClick={onNavigatePricing}
                className="text-xs font-bold text-amber-600 dark:text-amber-400 hover:underline cursor-pointer"
              >
                ⚡ Upgrade Plan
              </button>
            ) : (
              <button
                onClick={handleManageBilling}
                disabled={isOpeningPortal}
                className="text-xs font-bold text-blue-600 dark:text-blue-400 hover:underline cursor-pointer disabled:opacity-50"
              >
                {isOpeningPortal ? 'Opening Portal...' : '⚙️ Manage Billing'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* View Switcher Tabs: Inboxes vs OTP Center vs Email Intelligence vs Business Platform */}
      <div className="flex flex-wrap items-center gap-2 mb-6">
        <button
          onClick={() => setDashboardView('inboxes')}
          className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            dashboardView === 'inboxes'
              ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30 border border-cyan-400/30'
              : 'bg-white/60 dark:bg-slate-900/50 backdrop-blur-sm border border-slate-200 dark:border-white/10 text-gray-700 dark:text-gray-300 hover:bg-white/90 dark:hover:bg-slate-800'
          }`}
        >
          📬 Private Inboxes
        </button>
        <button
          onClick={() => setDashboardView('otp_center')}
          className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            dashboardView === 'otp_center'
              ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30 border border-cyan-400/30'
              : 'bg-white/60 dark:bg-slate-900/50 backdrop-blur-sm border border-slate-200 dark:border-white/10 text-gray-700 dark:text-gray-300 hover:bg-white/90 dark:hover:bg-slate-800'
          }`}
        >
          🔑 Smart OTP Center
        </button>
        <button
          onClick={() => setDashboardView('intelligence')}
          className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            dashboardView === 'intelligence'
              ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30 border border-cyan-400/30'
              : 'bg-white/60 dark:bg-slate-900/50 backdrop-blur-sm border border-slate-200 dark:border-white/10 text-gray-700 dark:text-gray-300 hover:bg-white/90 dark:hover:bg-slate-800'
          }`}
        >
          📊 Email Intelligence
        </button>
        <button
          onClick={() => setDashboardView('vault')}
          className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            dashboardView === 'vault'
              ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30 border border-cyan-400/30'
              : 'bg-white/60 dark:bg-slate-900/50 backdrop-blur-sm border border-slate-200 dark:border-white/10 text-gray-700 dark:text-gray-300 hover:bg-white/90 dark:hover:bg-slate-800'
          }`}
        >
          🏠 Consumer Vault & Rules
        </button>
        <button
          onClick={() => setDashboardView('developer')}
          className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            dashboardView === 'developer'
              ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30 border border-cyan-400/30'
              : 'bg-white/60 dark:bg-slate-900/50 backdrop-blur-sm border border-slate-200 dark:border-white/10 text-gray-700 dark:text-gray-300 hover:bg-white/90 dark:hover:bg-slate-800'
          }`}
        >
          🛠️ Developer API & CI
        </button>
      </div>

      {dashboardView === 'otp_center' ? (
        <SmartOtpCenter planName={usage?.plan_name} features={usage?.features} onNavigatePricing={onNavigatePricing} />
      ) : dashboardView === 'intelligence' ? (
        <EmailIntelligenceDashboard planName={usage?.plan_name} features={usage?.features} onNavigatePricing={onNavigatePricing} />
      ) : dashboardView === 'vault' ? (
        <ConsumerHouseholdHub planName={usage?.plan_name} features={usage?.features} onNavigatePricing={onNavigatePricing} />
      ) : dashboardView === 'developer' ? (
        <DeveloperHub onNavigatePricing={onNavigatePricing} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column: Inboxes List */}
          <div className="lg:col-span-4 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                Your Inboxes ({inboxes.length})
              </h2>
              <button
                onClick={() => setShowCreateDialog(true)}
                disabled={Boolean(isQuotaReached)}
                className="btn-primary text-xs px-2.5 py-1"
                title={isQuotaReached ? 'Inbox limit reached' : 'Create new inbox'}
              >
                + New Inbox
              </button>
            </div>

            {/* New Inbox Modal */}
            {showCreateDialog && (
              <div className="card p-4 border-cyan-500/60 bg-cyan-50/20 dark:bg-cyan-950/20">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-2">
                  Create Private Inbox
                </h3>
                {createInboxError && (
                  <div role="alert" className="mb-2.5 p-2.5 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-xs text-red-700 dark:text-red-300">
                    {createInboxError}
                  </div>
                )}
                <input
                  type="text"
                  value={newLabel}
                  onChange={(e) => setNewLabel(e.target.value)}
                  placeholder="Label (e.g. Shopping, Testing)"
                  className="w-full px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs text-gray-900 dark:text-white mb-2"
                />

                {/* Custom Alias Input */}
                <div className="mb-2">
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-[11px] font-semibold text-gray-600 dark:text-gray-400">
                      Custom Handle / Alias (Optional)
                    </label>
                    {usage && !hasCustomAlias && (
                      <span className="text-[10px] text-cyan-600 dark:text-cyan-400 font-semibold bg-cyan-50 dark:bg-cyan-950/50 px-1.5 py-0.5 rounded">
                        Personal+ Tier
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={newAlias}
                    onChange={(e) => setNewAlias(e.target.value)}
                    placeholder="e.g. shopping, family-otp, qa-test"
                    disabled={Boolean(usage && !hasCustomAlias)}
                    className="w-full px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs text-gray-900 dark:text-white disabled:opacity-50"
                  />
                  {newAlias.trim() && (
                    <p className="text-[10px] text-gray-500 mt-1">
                      Preview: <span className="font-mono text-cyan-600 dark:text-cyan-400">{newAlias.trim().toLowerCase()}@{selectedCustomDomain || privacyShield?.available_domains?.[0]?.domain || 'mail.example.com'}</span>
                    </p>
                  )}
                </div>

                {(verifiedDomains.length > 0 || (privacyShield?.available_domains?.length ?? 0) > 0) && (
                  <div className="mb-3">
                    <label className="block text-[11px] font-semibold text-gray-600 dark:text-gray-400 mb-1">
                      Domain / Plan Pool / Subdomain
                    </label>
                    <select
                      value={selectedCustomDomain || privacyShield?.available_domains?.[0]?.domain || ''}
                      onChange={(e) => setSelectedCustomDomain(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs text-gray-900 dark:text-white"
                    >
                      {(privacyShield?.available_domains || []).length > 0 ? (
                        privacyShield!.available_domains.map((opt) => (
                          <option key={opt.domain} value={opt.domain}>
                            {opt.label}
                          </option>
                        ))
                      ) : (
                        <>
                          <option value="">Default Domain</option>
                          {verifiedDomains.map((d) => (
                            <option key={d.id} value={d.domain}>
                              @{d.domain} (Custom)
                            </option>
                          ))}
                        </>
                      )}
                    </select>
                  </div>
                )}
                <div className="flex justify-end gap-2">
                  <button
                    onClick={() => setShowCreateDialog(false)}
                    className="btn-secondary text-xs px-2.5 py-1"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={() =>
                      createInboxMutation.mutate({
                        label: newLabel.trim() || undefined,
                        domain: selectedCustomDomain || undefined,
                        custom_alias: newAlias.trim() || undefined,
                      })
                    }
                    disabled={createInboxMutation.isPending}
                    className="btn-primary text-xs px-3 py-1"
                  >
                    {createInboxMutation.isPending ? 'Creating…' : 'Create'}
                  </button>
                </div>
              </div>
            )}

          {isLoadingInboxes && (
            <div className="card text-center py-6 text-sm text-gray-400">Loading inboxes…</div>
          )}

          {!isLoadingInboxes && inboxes.length === 0 && (
            <div className="card text-center py-8">
              <div className="text-3xl mb-2">📬</div>
              <p className="text-sm text-gray-500 dark:text-gray-400 mb-3">No inboxes created yet.</p>
              <button
                onClick={() => setShowCreateDialog(true)}
                className="btn-primary text-xs px-3 py-1.5"
              >
                Create your first inbox
              </button>
            </div>
          )}

          <div className="space-y-2">
            {inboxes.map((ib: InboxResponse) => (
              <button
                key={ib.id}
                onClick={() => {
                  setActiveInboxId(ib.id);
                  setSelectedMessageId(null);
                }}
                className={`w-full text-left card p-3.5 transition-all cursor-pointer ${
                  currentActiveInboxId === ib.id
                    ? 'border-cyan-500 ring-1 ring-cyan-500 dark:border-cyan-400'
                    : 'hover:border-slate-300 dark:hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-medium text-xs text-gray-900 dark:text-white truncate flex items-center gap-1.5">
                    <span>{ib.custom_label || 'Default Inbox'}</span>
                    {ib.is_paused && (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-950/50 text-amber-700 dark:text-amber-300">
                        ⏸ Paused
                      </span>
                    )}
                    {ib.forwarding_enabled && !ib.is_paused && (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-cyan-100 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300">
                        ↪ Fwd
                      </span>
                    )}
                  </span>
                  <span className="text-[10px] text-gray-400 shrink-0">
                    {formatRelativeTime(ib.created_at)}
                  </span>
                </div>
                <div className="font-mono text-xs text-gray-600 dark:text-gray-300 truncate">
                  {ib.address}
                </div>
              </button>
            ))}
          </div>

          {/* Privacy Shield: Subdomain Catch-All & Tracker-Free Forwarding Card */}
          <div className="card p-4 border-slate-200/80 dark:border-white/10 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-gray-700 dark:text-gray-200 flex items-center gap-1.5">
                <span>🛡️ Privacy Shield</span>
              </h3>
              {!privacyShield?.subdomain_unlocked && (
                <button
                  onClick={onNavigatePricing}
                  className="text-[10px] font-bold text-cyan-600 dark:text-cyan-400 hover:underline cursor-pointer"
                >
                  Unlock Personal ($2.99)
                </button>
              )}
            </div>

            {privacyShield?.subdomain_host ? (
              <div className="p-2.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/60 text-[11px]">
                <span className="text-gray-600 dark:text-gray-400 block">Wildcard Private Subdomain:</span>
                <span className="font-mono font-bold text-emerald-700 dark:text-emerald-300">
                  *@{privacyShield.subdomain_host}
                </span>
              </div>
            ) : (
              <div className="space-y-1.5">
                <label className="text-[11px] font-medium text-gray-600 dark:text-gray-400 block">
                  Claim Wildcard Subdomain (auto-spawns aliases on arrival)
                </label>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    value={subdomainDraft}
                    onChange={(e) => setSubdomainDraft(e.target.value)}
                    placeholder="yourhandle"
                    disabled={!privacyShield?.subdomain_unlocked}
                    className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs text-gray-900 dark:text-white disabled:opacity-50"
                  />
                  <button
                    type="button"
                    disabled={!privacyShield?.subdomain_unlocked || !subdomainDraft.trim() || updatePrivacyShieldMutation.isPending}
                    onClick={() => updatePrivacyShieldMutation.mutate({ alias_subdomain: subdomainDraft.trim() })}
                    className="btn-primary text-xs px-2.5 py-1.5 shrink-0 disabled:opacity-50"
                  >
                    Claim
                  </button>
                </div>
              </div>
            )}

            <div className="pt-2 border-t border-gray-100 dark:border-gray-800 flex items-center justify-between gap-2 text-xs">
              <div className="min-w-0">
                <span className="font-semibold text-gray-800 dark:text-gray-200 block text-[11px]">
                  Tracker-Free Self-Forward
                </span>
                <span className="text-[10px] text-gray-500 dark:text-gray-400 truncate block">
                  To {privacyShield?.forwarding_target_email || 'your verified email'}
                </span>
              </div>
              <button
                type="button"
                disabled={!privacyShield?.forwarding_unlocked || updatePrivacyShieldMutation.isPending}
                onClick={() =>
                  updatePrivacyShieldMutation.mutate({
                    forwarding_enabled: !privacyShield?.forwarding_enabled,
                  })
                }
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all cursor-pointer disabled:opacity-50 ${
                  privacyShield?.forwarding_enabled
                    ? 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                    : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300'
                }`}
              >
                {privacyShield?.forwarding_enabled ? '✓ ON' : 'OFF'}
              </button>
            </div>
            {privacyShieldMsg && (
              <p className="text-[11px] text-cyan-600 dark:text-cyan-400">{privacyShieldMsg}</p>
            )}
          </div>
        </div>

        {/* Right Column: Messages Stream & Reader */}
        <div className="lg:col-span-8 space-y-4">
          {activeInbox ? (
            <>
              {/* Active Inbox Header Card */}
              <div className="card p-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <h2 className="font-bold text-sm text-gray-900 dark:text-white truncate">
                        {activeInbox.custom_label || 'Private Inbox'}
                      </h2>
                      {/* Live status badge */}
                      <span
                        className={`text-[10px] font-semibold px-2 py-0.5 rounded-full inline-flex items-center gap-1 ${
                          wsStatus === 'connected'
                            ? 'bg-green-100 text-green-700 dark:bg-green-950/40 dark:text-green-300'
                            : wsStatus === 'reconnecting'
                            ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300'
                            : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400'
                        }`}
                      >
                        <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse"></span>
                        {wsStatus === 'connected'
                          ? 'Live Stream'
                          : wsStatus === 'reconnecting'
                          ? 'Reconnecting'
                          : 'Polling'}
                      </span>
                      {(() => {
                        const rawExp = activeInbox.expires_at;
                        const normalized = /(Z|[+-]\d{2}:\d{2})$/i.test(rawExp) ? rawExp : `${rawExp}Z`;
                        const diffSec = Math.max(0, Math.floor((new Date(normalized).getTime() - nowMs) / 1000));
                        const soon = diffSec > 0 && diffSec <= 120;
                        const label =
                          diffSec <= 0
                            ? 'Expired'
                            : diffSec >= 86400
                            ? `${Math.ceil(diffSec / 86400)}d left`
                            : diffSec >= 3600
                            ? `${Math.floor(diffSec / 3600)}h ${Math.floor((diffSec % 3600) / 60)}m`
                            : `${Math.floor(diffSec / 60)}m ${diffSec % 60}s`;
                        return (
                          <>
                            <span
                              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                                soon
                                  ? 'bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300 animate-pulse'
                                  : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                              }`}
                            >
                              ⏳ {label}
                            </span>
                            {soon && (
                              <button
                                onClick={handleExtendInbox}
                                disabled={isExtending}
                                className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-200 border border-amber-300 dark:border-amber-700 cursor-pointer"
                              >
                                ⚡ Extend Now
                              </button>
                            )}
                          </>
                        );
                      })()}
                    </div>
                    <div className="font-mono text-xs text-gray-600 dark:text-gray-300 mt-1 select-all break-all">
                      {activeInbox.address}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button onClick={copyAddress} className="btn-primary text-xs px-3 py-1.5" aria-label="Copy inbox address">
                      {copied ? '✓ Copied' : '📋 Copy'}
                    </button>
                    <button
                      onClick={() => setShowPlusTool(!showPlusTool)}
                      className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer transition-colors ${
                        showPlusTool ? 'bg-purple-50 dark:bg-purple-950/40 text-purple-600 dark:text-purple-300 border-purple-300 dark:border-purple-700' : ''
                      }`}
                      title="Create zero-setup plus-addressed alias (e.g. inbox+github@domain.com)"
                      aria-label="Plus addressing tool"
                    >
                      <span>🏷️</span>
                      <span>+Tag Sub-Address</span>
                    </button>
                    <button
                      onClick={handleGenerateMaskedAlias}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 text-indigo-600 dark:text-indigo-300 cursor-pointer"
                      title="Generate an unguessable opaque +mask sub-address mapped to this inbox"
                      aria-label="Generate opaque masked alias"
                    >
                      <span>🎭</span>
                      <span>+Mask Alias</span>
                    </button>
                    <button
                      onClick={handleManualRefresh}
                      disabled={isRefreshing}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer"
                      title="Manually fetch latest messages from server"
                      aria-label="Refresh inbox"
                    >
                      <span className={isRefreshing ? 'animate-spin' : ''}>🔄</span>
                      <span>Refresh ({autoRefreshCount}s)</span>
                    </button>
                    <button
                      onClick={handleExtendInbox}
                      disabled={isExtending}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 text-blue-600 dark:text-blue-400 font-semibold cursor-pointer disabled:opacity-50"
                      title="Extend inbox retention window according to your subscription plan"
                      aria-label="Extend inbox expiry"
                    >
                      <span>⏱️</span>
                      <span>{isExtending ? 'Extending...' : 'Extend Expiry'}</span>
                    </button>
                    <button
                      onClick={handleTogglePush}
                      className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer transition-colors ${
                        pushActive ? 'text-cyan-700 dark:text-cyan-300 font-semibold' : 'text-gray-500'
                      }`}
                      title="Enable browser push notifications for incoming OTPs"
                      aria-label="Toggle OTP browser push alerts"
                    >
                      <span>{pushActive ? '📲 Push ON' : '📲 Push OFF'}</span>
                    </button>
                    <button
                      onClick={() =>
                        updateControlsMutation.mutate({
                          id: activeInbox.id,
                          is_paused: !activeInbox.is_paused,
                        })
                      }
                      disabled={updateControlsMutation.isPending}
                      className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer transition-colors ${
                        activeInbox.is_paused
                          ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-700 font-semibold'
                          : ''
                      }`}
                      title="Kill-switch: reject incoming spam without deleting this alias"
                      aria-label="Pause or resume inbox delivery"
                    >
                      <span>{activeInbox.is_paused ? '▶ Resume' : '⏸ Pause'}</span>
                    </button>
                    <button
                      onClick={() =>
                        updateControlsMutation.mutate({
                          id: activeInbox.id,
                          forwarding_enabled: !activeInbox.forwarding_enabled,
                        })
                      }
                      disabled={updateControlsMutation.isPending}
                      className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer transition-colors ${
                        activeInbox.forwarding_enabled
                          ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700 font-semibold'
                          : ''
                      }`}
                      title="Forward tracker-stripped copies to your account email (Personal+)"
                      aria-label="Toggle clean owner forwarding"
                    >
                      <span>{activeInbox.forwarding_enabled ? '↪ Forward ON' : '↪ Forward'}</span>
                    </button>
                    <button
                      onClick={handleToggleSound}
                      className={`btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer transition-colors ${
                        soundActive ? 'text-emerald-700 dark:text-emerald-300 font-semibold' : 'text-gray-500'
                      }`}
                      title="Toggle sound chime notification for incoming emails"
                      aria-label="Toggle sound alerts"
                    >
                      <span>{soundActive ? '🔔 Sound ON' : '🔕 Sound OFF'}</span>
                    </button>
                    <button
                      onClick={handleSendDemoEmail}
                      disabled={isSendingDemo}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 font-semibold text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-950/30 cursor-pointer disabled:opacity-50"
                      title="Simulate realistic incoming email with OTP and tracking pixel"
                    >
                      <span>📩</span>
                      <span>{isSendingDemo ? 'Receiving...' : 'Receive Demo Email'}</span>
                    </button>
                    <button
                      onClick={handleOpenPairModal}
                      disabled={isGeneratingQr}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title={`Pair this inbox with mobile via ${qrPairTtlMinutes}-minute QR code`}
                    >
                      <span>📱</span>
                      <span>Mobile Sync</span>
                    </button>
                    <button
                      onClick={handleOpenShareModal}
                      disabled={isGeneratingQr}
                      className="btn-secondary text-xs px-2.5 py-1.5 flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title={`Share ${shareLinkMaxDays}-day read-only guest access`}
                    >
                      <span>🔗</span>
                      <span>Share Inbox</span>
                    </button>
                    <button
                      onClick={() => {
                        setReportingInboxId(activeInbox.id);
                        setIsAbuseModalOpen(true);
                      }}
                      className="btn-secondary text-xs px-2.5 py-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30"
                      title="Report this inbox for abuse"
                    >
                      🛡️ Report
                    </button>
                    <button
                      onClick={() => {
                        if (confirm('Delete this inbox and its messages?')) {
                          deleteInboxMutation.mutate(activeInbox.id);
                        }
                      }}
                      className="btn-secondary text-xs px-2.5 py-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30"
                    >
                      Delete
                    </button>
                  </div>
                </div>

                {/* Sub-Addressing / Plus-Addressing Popover Drawer */}
                {showPlusTool && (
                  <div className="mt-3 p-3.5 rounded-xl bg-purple-50/70 dark:bg-purple-950/30 border border-purple-200 dark:border-purple-800/80 shadow-xs">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-xs text-purple-900 dark:text-purple-200">
                            🏷️ Sub-Addressing (Plus-Addressing)
                          </span>
                          <span className="text-[10px] bg-purple-200 dark:bg-purple-900/60 text-purple-800 dark:text-purple-300 font-bold px-1.5 py-0.5 rounded-full uppercase tracking-wider">
                            Instant Alias
                          </span>
                        </div>
                        <p className="text-[11px] text-gray-600 dark:text-gray-400 mt-0.5">
                          Append any tag with <code className="font-mono text-purple-700 dark:text-purple-300 font-semibold">+tag</code>. Inbound mail is auto-routed here and pre-tagged.
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <div className="relative">
                          <span className="absolute left-2.5 top-1.5 text-gray-400 font-mono text-xs">+</span>
                          <input
                            type="text"
                            value={plusTagInput}
                            onChange={(e) => setPlusTagInput(e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, ''))}
                            placeholder="tag (e.g. github)"
                            className="pl-6 pr-2 py-1 text-xs font-mono rounded-lg border border-purple-300 dark:border-purple-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white w-32 focus:outline-hidden focus:ring-1 focus:ring-purple-500"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => copyTaggedAddress(plusTagInput || 'qa')}
                          className="px-3 py-1 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-semibold cursor-pointer shadow-xs transition-colors shrink-0"
                        >
                          Copy Tagged
                        </button>
                      </div>
                    </div>

                    {/* Quick Presets */}
                    <div className="mt-2.5 pt-2 border-t border-purple-100 dark:border-purple-900/40 flex flex-wrap items-center gap-1.5 text-2xs">
                      <span className="text-gray-500 dark:text-gray-400 font-medium">Quick Presets:</span>
                      {['qa', 'github', 'staging', 'auth', 'test', 'client'].map((preset) => (
                        <button
                          key={preset}
                          type="button"
                          onClick={() => copyTaggedAddress(preset)}
                          className="px-2 py-0.5 rounded bg-white dark:bg-gray-800 border border-purple-200 dark:border-purple-800 text-purple-700 dark:text-purple-300 font-mono hover:bg-purple-100 dark:hover:bg-purple-900/50 cursor-pointer transition-colors"
                        >
                          +{preset}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Search & Filter Toolbar */}
                <div className="mt-4 pt-3 border-t border-gray-100 dark:border-gray-800 space-y-3">
                  <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                    <div className="relative flex-1">
                      <input
                        type="text"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Search by subject or sender…"
                        className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                      />
                      <span className="absolute left-2.5 top-2 text-gray-400 text-xs">🔍</span>
                    </div>

                    {/* Quick Filter Pills */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      {(['all', 'starred', 'unread', 'otp'] as const).map((mode) => (
                        <button
                          key={mode}
                          onClick={() => setQuickFilter(mode)}
                          className={`px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer transition-colors ${
                            quickFilter === mode
                              ? 'bg-cyan-600 text-white shadow-xs'
                              : 'bg-gray-100 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300'
                          }`}
                        >
                          {mode === 'all'
                            ? 'All'
                            : mode === 'starred'
                            ? '⭐ Starred'
                            : mode === 'unread'
                            ? '✉️ Unread'
                            : '🔑 OTPs'}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Message List and Detail Split */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Messages List */}
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                    Messages ({messages.length})
                  </h3>

                  {isLoadingMessages && (
                    <div className="card text-center py-8 text-xs text-gray-400">Loading messages…</div>
                  )}

                  {!isLoadingMessages && messages.length === 0 && (
                    <div className="card text-center py-10">
                      <div className="text-3xl mb-2">📭</div>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        {search || quickFilter !== 'all' ? 'No matching messages found.' : 'Waiting for incoming mail…'}
                      </p>
                    </div>
                  )}

                  {messages.map((msg: MessageSummary) => (
                    <button
                      key={msg.id}
                      onClick={() => setSelectedMessageId(msg.id)}
                      className={`w-full text-left card p-3 transition-all cursor-pointer hover:border-cyan-500 ${
                        selectedMessageId === msg.id ? 'border-cyan-500 ring-1 ring-cyan-500' : ''
                      } ${!msg.is_read ? 'border-l-4 border-l-cyan-500' : ''}`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <div className="flex items-center gap-1.5 truncate">
                          {/* Star toggle */}
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleStarMutation.mutate(msg.id);
                            }}
                            className="text-xs p-0.5 hover:scale-125 transition-transform cursor-pointer"
                            title={msg.is_starred ? 'Unstar message' : 'Star message'}
                          >
                            {msg.is_starred ? '⭐' : '☆'}
                          </span>
                          {/* Read/unread toggle */}
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleReadMutation.mutate({ id: msg.id, isRead: !msg.is_read });
                            }}
                            className="text-[10px] p-0.5 text-gray-400 hover:text-blue-500 cursor-pointer"
                            title={msg.is_read ? 'Mark as unread' : 'Mark as read'}
                          >
                            {msg.is_read ? '✉️' : '🔵'}
                          </span>
                          <span className="text-xs font-semibold text-gray-900 dark:text-white truncate">
                            {msg.from_name || msg.from_address || 'Unknown'}
                          </span>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-[10px] text-gray-400">
                            {formatRelativeTime(msg.received_at)}
                          </span>
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              if (typeof window !== 'undefined' && window.confirm && !window.confirm('Delete this message permanently?')) {
                                return;
                              }
                              deleteMessageMutation.mutate(msg.id);
                            }}
                            className="p-0.5 text-gray-400 hover:text-red-600 dark:hover:text-red-400 text-xs transition-opacity cursor-pointer"
                            title="Delete email"
                            aria-label="Delete message"
                          >
                            🗑️
                          </span>
                        </div>
                      </div>
                      <p className="text-xs text-gray-600 dark:text-gray-300 truncate mb-2">
                        {msg.subject || '(no subject)'}
                      </p>
                      <div className="flex flex-wrap gap-1">
                        {msg.otp_code ? (
                          <span className="text-[10px] bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 px-1.5 py-0.2 rounded font-bold font-mono">
                            🔑 {msg.otp_code}
                          </span>
                        ) : msg.otp_detected ? (
                          <span className="text-[10px] bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 px-1.5 py-0.2 rounded font-medium">
                            🔑 OTP
                          </span>
                        ) : null}
                        {msg.category && (
                          <span className="text-[10px] px-1.5 py-0.2 rounded bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 font-semibold uppercase">
                            {msg.category}
                          </span>
                        )}
                        {msg.tags && msg.tags.map((t) => (
                          <span
                            key={t}
                            className="text-[10px] px-1.5 py-0.2 rounded bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 font-mono"
                          >
                            #{t}
                          </span>
                        ))}
                        {msg.verification_link_detected && (
                          <span className="text-[10px] bg-purple-100 dark:bg-purple-900/40 text-purple-700 dark:text-purple-300 px-1.5 py-0.2 rounded font-medium">
                            🔗 Verify
                          </span>
                        )}
                        {msg.has_attachments && (
                          <span className="text-[10px] bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 px-1.5 py-0.2 rounded">
                            📎
                          </span>
                        )}
                        {msg.is_spam && (
                          <span className="text-[10px] bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300 px-1.5 py-0.2 rounded font-medium">
                            🚫 Spam
                          </span>
                        )}
                        {msg.is_quarantined && (
                          <span className="text-[10px] bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300 px-1.5 py-0.2 rounded font-medium">
                            🛡️ Quarantined
                          </span>
                        )}
                        {(msg.tracking_pixels_stripped ?? 0) > 0 && (
                          <span className="text-[10px] bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300 px-1.5 py-0.2 rounded font-medium flex items-center gap-0.5">
                            🛡️ {msg.tracking_pixels_stripped} Pixel{(msg.tracking_pixels_stripped ?? 0) > 1 ? 's' : ''}
                          </span>
                        )}
                      </div>
                    </button>
                  ))}
                </div>

                {/* Message Viewer */}
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-2">
                    Message Content
                  </h3>

                  {!selectedMessageId && (
                    <div className="card text-center py-12 text-xs text-gray-400">
                      Select a message to view its contents
                    </div>
                  )}

                  {selectedMessage && (
                    <div className="card p-4 space-y-4">
                      {/* Privacy Shield Alert */}
                      {(selectedMessage.tracking_pixels_stripped ?? 0) > 0 && (
                        <div
                          role="status"
                          className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200 text-xs flex items-center justify-between"
                        >
                          <div className="flex items-center gap-2">
                            <span>🛡️</span>
                            <span><strong>Privacy Shield:</strong> {selectedMessage.tracking_pixels_stripped} hidden spy pixel{(selectedMessage.tracking_pixels_stripped ?? 0) > 1 ? 's were' : ' was'} blocked to protect your read receipts and IP.</span>
                          </div>
                          <span className="text-[10px] px-2 py-0.5 bg-emerald-200 dark:bg-emerald-900 rounded font-bold text-emerald-900 dark:text-emerald-100 shrink-0">
                            Blocked
                          </span>
                        </div>
                      )}

                      {/* Phishing Warning Banner */}
                      {selectedMessage.is_suspicious_phishing && (
                        <div
                          role="alert"
                          className="p-2.5 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-300 dark:border-red-800 text-red-800 dark:text-red-200 text-xs flex items-center gap-2"
                        >
                          <span>⚠️</span>
                          <span><strong>Phishing Warning:</strong> Potential sender spoofing or deceptive links detected in this message. Do not share sensitive information or click unverified links.</span>
                        </div>
                      )}

                      {/* Spam Warning */}
                      {selectedMessage.is_spam && (
                        <div
                          role="alert"
                          className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-200 text-xs flex items-center gap-2"
                        >
                          <span>⚠️</span>
                          <span><strong>Spam Warning:</strong> This message was flagged as spam.</span>
                        </div>
                      )}

                      {/* Smart OTP Extractor Card */}
                      {selectedMessage.otp_code && (
                        <SmartOtpCard
                          otpCode={selectedMessage.otp_code}
                          service={selectedMessage.otp_service}
                          expiryHint={selectedMessage.otp_expiry_hint}
                        />
                      )}

                      {/* AI Executive Summary Block */}
                      {selectedMessage.summary && (
                        <div className="p-3.5 rounded-xl bg-purple-50 dark:bg-purple-950/30 border border-purple-200 dark:border-purple-800 space-y-1.5">
                          <div className="flex items-center gap-1.5 text-xs font-bold text-purple-800 dark:text-purple-300">
                            <span>🤖</span>
                            <span>AI Executive Summary</span>
                          </div>
                          <div className="text-xs text-purple-950 dark:text-purple-100 whitespace-pre-line leading-relaxed">
                            {selectedMessage.summary}
                          </div>
                        </div>
                      )}

                      <div className="border-b border-gray-100 dark:border-gray-800 pb-3 flex items-start justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2 mb-1">
                            <span
                              onClick={() => toggleStarMutation.mutate(selectedMessage.id)}
                              className="text-base cursor-pointer hover:scale-125 transition-transform"
                              title={selectedMessage.is_starred ? 'Unstar' : 'Star'}
                            >
                              {selectedMessage.is_starred ? '⭐' : '☆'}
                            </span>
                            <h4 className="font-bold text-sm text-gray-900 dark:text-white">
                              {selectedMessage.subject || '(no subject)'}
                            </h4>
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
                            <span>
                              From: {selectedMessage.from_name ? `${selectedMessage.from_name} <${selectedMessage.from_address}>` : selectedMessage.from_address}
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
                            {selectedMessage.dmarc_status === 'pass' && (
                              <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-bold">
                                ✓ DMARC Pass
                              </span>
                            )}
                            {selectedMessage.dmarc_status === 'fail' && (
                              <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-bold">
                                ✗ DMARC Fail
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-gray-400 mt-1">
                            {new Date(selectedMessage.received_at).toLocaleString()}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                          <button
                            onClick={() => {
                              if (!hasPinReceipts) {
                                showToast('📌 Receipt pinning is not enabled on your current plan.');
                                onNavigatePricing?.();
                                return;
                              }
                              togglePinMutation.mutate({
                                id: selectedMessage.id,
                              });
                            }}
                            disabled={togglePinMutation.isPending}
                            className={`text-[11px] px-2.5 py-1 rounded-lg border font-medium flex items-center gap-1 cursor-pointer transition-colors ${
                              selectedMessage.is_pinned
                                ? 'bg-amber-100 dark:bg-amber-950/60 border-amber-300 dark:border-amber-700 text-amber-800 dark:text-amber-300'
                                : 'btn-secondary'
                            }`}
                            title="Pin receipt or warranty to exempt from TTL expiry"
                          >
                            <span>📌</span>
                            <span>{selectedMessage.is_pinned ? 'Pinned Receipt' : 'Pin'}</span>
                          </button>
                          {!selectedMessage.summary && (
                            <button
                              onClick={() => {
                                if (!hasAiSummarizer) {
                                  showToast('🤖 AI Email Summaries require AI Summarizer enabled on your plan.');
                                  onNavigatePricing?.();
                                  return;
                                }
                                summarizeMutation.mutate(selectedMessage.id);
                              }}
                              disabled={summarizeMutation.isPending}
                              className="btn-secondary text-[11px] px-2.5 py-1 flex items-center gap-1 cursor-pointer disabled:opacity-50"
                              title="Generate bullet-point AI summary (Plus / Pro)"
                            >
                              <span>🤖</span>
                              <span>{summarizeMutation.isPending ? 'Summarizing...' : 'AI Summarize'}</span>
                            </button>
                          )}
                          <button
                            onClick={() => messageApi.exportEml(selectedMessage.id, selectedMessage.subject)}
                            className="btn-secondary text-[11px] px-2.5 py-1 flex items-center gap-1 shrink-0 cursor-pointer"
                            title="Download raw email (.eml format)"
                          >
                            <span>📥</span>
                            <span>Export .EML</span>
                          </button>
                          <button
                            onClick={() => {
                              if (typeof window !== 'undefined' && window.confirm && !window.confirm('Delete this message permanently?')) {
                                return;
                              }
                              deleteMessageMutation.mutate(selectedMessage.id);
                            }}
                            className="btn-secondary text-[11px] px-2.5 py-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 flex items-center gap-1 shrink-0 cursor-pointer"
                            title="Permanently delete this email"
                            aria-label="Delete this message"
                          >
                            <span>🗑️</span>
                            <span>Delete</span>
                          </button>
                        </div>
                      </div>

                      {/* Link-Safety & Auth Trust Pill + Household Cards */}
                      <LinkSafetyTrustPill
                        linkSafety={selectedMessage.structured_cards?.link_safety}
                        spfStatus={selectedMessage.spf_status}
                        dkimStatus={selectedMessage.dkim_status}
                        dmarcStatus={selectedMessage.dmarc_status}
                        isSuspicious={selectedMessage.is_suspicious_phishing}
                      />

                      {selectedMessage.structured_cards &&
                        (selectedMessage.structured_cards.receipt ||
                          selectedMessage.structured_cards.package ||
                          selectedMessage.structured_cards.subscription_trial) && (
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                            {selectedMessage.structured_cards.receipt && (
                              <div className="p-2.5 rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/60">
                                <div className="font-bold text-emerald-700 dark:text-emerald-300">🧾 Receipt Detected</div>
                                <div className="text-[11px] text-gray-700 dark:text-gray-300">
                                  {selectedMessage.structured_cards.receipt.merchant} ·{' '}
                                  <span className="font-semibold">
                                    {selectedMessage.structured_cards.receipt.currency}{' '}
                                    {selectedMessage.structured_cards.receipt.amount}
                                  </span>
                                </div>
                              </div>
                            )}
                            {selectedMessage.structured_cards.package && (
                              <div className="p-2.5 rounded-lg bg-blue-50/70 dark:bg-blue-950/30 border border-blue-200 dark:border-blue-800/60">
                                <div className="font-bold text-blue-700 dark:text-blue-300">📦 Package Tracking</div>
                                <div className="text-[11px] font-mono text-gray-700 dark:text-gray-300 truncate">
                                  {selectedMessage.structured_cards.package.merchant}
                                  {selectedMessage.structured_cards.package.tracking_number
                                    ? ` · ${selectedMessage.structured_cards.package.tracking_number}`
                                    : ''}
                                </div>
                              </div>
                            )}
                            {selectedMessage.structured_cards.subscription_trial && (
                              <div className="p-2.5 rounded-lg bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/60">
                                <div className="font-bold text-amber-700 dark:text-amber-300">⏳ Trial Reminder</div>
                                <div className="text-[11px] text-gray-700 dark:text-gray-300">
                                  {selectedMessage.structured_cards.subscription_trial.service} ·{' '}
                                  {selectedMessage.structured_cards.subscription_trial.trial_window}
                                </div>
                              </div>
                            )}
                          </div>
                        )}

                      {/* Custom Tags Section (Plus / Pro) */}
                      <div className="flex flex-wrap items-center gap-1.5 py-1 text-xs">
                        <span className="text-gray-400 text-[11px]">Tags:</span>
                        {selectedMessage.tags && selectedMessage.tags.map((t) => (
                          <span
                            key={t}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-purple-50 dark:bg-purple-950/60 border border-purple-200 dark:border-purple-800 text-purple-700 dark:text-purple-300 font-mono text-[11px]"
                          >
                            #{t}
                            <button
                              onClick={() => {
                                const updated = (selectedMessage.tags || []).filter((x) => x !== t);
                                setTagsMutation.mutate({ id: selectedMessage.id, tags: updated });
                              }}
                              className="hover:text-red-500 cursor-pointer"
                              title="Remove tag"
                            >
                              ×
                            </button>
                          </span>
                        ))}
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            if (!tagInput.trim()) return;
                            if (!hasCustomTags) {
                              showToast('🏷️ Custom message tagging is not enabled on your plan.');
                              onNavigatePricing?.();
                              return;
                            }
                            const clean = tagInput.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
                            if (clean && !(selectedMessage.tags || []).includes(clean)) {
                              setTagsMutation.mutate({
                                id: selectedMessage.id,
                                tags: [...(selectedMessage.tags || []), clean],
                              });
                            }
                            setTagInput('');
                          }}
                          className="inline-flex items-center gap-1"
                        >
                          <input
                            type="text"
                            value={tagInput}
                            onChange={(e) => setTagInput(e.target.value)}
                            placeholder="+ Add tag..."
                            className="px-2 py-0.5 text-[11px] rounded border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 w-24"
                          />
                        </form>
                      </div>

                      {/* Multi-View Mode Tabs for Paid Plans */}
                      <div className="flex items-center gap-2 border-b border-gray-100 dark:border-gray-800 pb-1.5 text-xs">
                        <button
                          onClick={() => setViewMode('html')}
                          className={`px-2 py-0.5 rounded font-medium transition-colors cursor-pointer ${
                            viewMode === 'html'
                              ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
                          }`}
                        >
                          🌐 HTML View
                        </button>
                        <button
                          onClick={() => setViewMode('text')}
                          className={`px-2 py-0.5 rounded font-medium transition-colors cursor-pointer ${
                            viewMode === 'text'
                              ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
                          }`}
                        >
                          📄 Plain Text
                        </button>
                        <button
                          onClick={() => setViewMode('headers')}
                          className={`px-2 py-0.5 rounded font-medium transition-colors cursor-pointer ${
                            viewMode === 'headers'
                              ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
                          }`}
                        >
                          📋 Raw Headers
                        </button>
                        <button
                          onClick={() => {
                            if (!hasCleanReader) {
                              showToast('📖 Clean-Reader accessibility mode is not enabled on your plan.');
                              return;
                            }
                            setCleanReaderMode((v) => !v);
                          }}
                          className={`ml-auto px-2 py-0.5 rounded font-medium transition-colors cursor-pointer ${
                            cleanReaderMode
                              ? 'bg-slate-900 text-amber-300 dark:bg-amber-300 dark:text-slate-900'
                              : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
                          }`}
                          title="High-contrast distraction-free reader (Plus+)"
                        >
                          ♿ Clean Reader
                        </button>
                      </div>

                      {/* Body Content */}
                      <div className="text-xs leading-relaxed">
                        {cleanReaderMode ? (
                          <div className="bg-slate-950 text-amber-100 rounded-xl p-5 border-2 border-amber-300/70 text-sm leading-7 tracking-wide space-y-2">
                            <div className="text-[11px] uppercase tracking-wider text-amber-300 font-bold">
                              High-Contrast Clean Reader Mode
                            </div>
                            <h4 className="text-base font-bold text-white">
                              {selectedMessage.subject || '(no subject)'}
                            </h4>
                            <pre className="whitespace-pre-wrap font-sans text-sm leading-7 text-amber-50">
                              {selectedMessage.body_text || '(No plain text body available)'}
                            </pre>
                          </div>
                        ) : viewMode === 'html' && (
                          selectedMessage.body_html ? (
                            <div
                              className="bg-white text-slate-900 rounded-xl p-4 border border-slate-200 dark:border-slate-700 prose prose-xs max-w-none overflow-x-auto"
                              dangerouslySetInnerHTML={{ __html: selectedMessage.body_html }}
                            />
                          ) : selectedMessage.body_text ? (
                            <pre className="whitespace-pre-wrap font-sans text-gray-800 dark:text-gray-200">
                              {selectedMessage.body_text}
                            </pre>
                          ) : (
                            <p className="text-gray-400 italic">No body text</p>
                          )
                        )}

                        {viewMode === 'text' && (
                          <pre className="whitespace-pre-wrap font-mono text-[11px] bg-gray-50 dark:bg-gray-800/50 p-2.5 rounded border border-gray-100 dark:border-gray-700 text-gray-800 dark:text-gray-200">
                            {selectedMessage.body_text || '(No plain text body available)'}
                          </pre>
                        )}

                        {viewMode === 'headers' && (
                          <div className="bg-gray-50 dark:bg-gray-800/60 rounded p-2.5 border border-gray-100 dark:border-gray-700 text-[11px] font-mono space-y-1 text-gray-700 dark:text-gray-300 max-h-72 overflow-y-auto">
                            <div><strong>Message-ID:</strong> &lt;{selectedMessage.id}@{activeInbox?.address.split('@')[1] || 'tempmail.dev'}&gt;</div>
                            <div><strong>Date:</strong> {selectedMessage.received_at}</div>
                            <div><strong>From:</strong> {selectedMessage.from_name ? `${selectedMessage.from_name} <${selectedMessage.from_address}>` : selectedMessage.from_address}</div>
                            <div><strong>To:</strong> {activeInbox?.address}</div>
                            <div><strong>Subject:</strong> {selectedMessage.subject || '(no subject)'}</div>
                            <div><strong>SPF:</strong> {selectedMessage.spf_status || 'none'}</div>
                            <div><strong>DKIM:</strong> {selectedMessage.dkim_status || 'none'}</div>
                            <div><strong>DMARC:</strong> {selectedMessage.dmarc_status || 'none'}</div>
                            <div><strong>Tracking Pixels Blocked:</strong> {selectedMessage.tracking_pixels_stripped ?? 0}</div>
                            {selectedMessage.raw_headers && Object.keys(selectedMessage.raw_headers).length > 0 && (
                              <div className="pt-2 mt-2 border-t border-gray-200 dark:border-gray-700 space-y-1">
                                {Object.entries(selectedMessage.raw_headers).map(([hdrKey, hdrVal]) => (
                                  <div key={hdrKey} className="break-all">
                                    <strong>{hdrKey}:</strong> {hdrVal}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Attachments */}
                      {selectedMessage.attachments && selectedMessage.attachments.length > 0 && (
                        <div className="pt-3 border-t border-gray-100 dark:border-gray-800">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-gray-500 mb-2">
                            Attachments ({selectedMessage.attachments.length})
                          </div>
                          <div className="space-y-1.5">
                            {selectedMessage.attachments.map((att) => (
                              <div
                                key={att.id}
                                className="flex flex-wrap items-center justify-between gap-2 p-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/40 text-xs"
                              >
                                <div className="min-w-0 flex-1">
                                  <div className="truncate font-medium text-gray-800 dark:text-gray-200">
                                    {att.original_filename || 'attachment'}
                                  </div>
                                  {att.extracted_text && (
                                    <div className="text-[10px] text-gray-500 truncate">
                                      Text preview: {att.extracted_text.slice(0, 90)}
                                    </div>
                                  )}
                                </div>
                                <div className="flex items-center gap-1.5 shrink-0">
                                  {!att.is_quarantined && (
                                    <>
                                      <button
                                        type="button"
                                        onClick={() =>
                                          handleOpenPreview(
                                            att.id,
                                            att.original_filename || 'attachment',
                                            att.content_type || null
                                          )
                                        }
                                        className="px-2 py-0.5 rounded bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 text-[10px] font-semibold hover:bg-cyan-100 cursor-pointer"
                                      >
                                        👁️ Safe Preview
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => extractAttachmentMutation.mutate(att.id)}
                                        disabled={extractAttachmentMutation.isPending}
                                        className="px-2 py-0.5 rounded bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 text-[10px] font-semibold hover:bg-purple-100 cursor-pointer disabled:opacity-50"
                                      >
                                        🔍 Index Text
                                      </button>
                                    </>
                                  )}
                                  {att.is_quarantined ? (
                                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-semibold">
                                      🛡️ Quarantined
                                    </span>
                                  ) : (
                                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium">
                                      ✓ Clean
                                    </span>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </>
          ) : (
            <div className="card text-center py-16 text-sm text-gray-400">
              Select or create an inbox to view messages.
            </div>
          )}
        </div>
      </div>
      )}

      <AbuseReportModal
        isOpen={isAbuseModalOpen}
        onClose={() => setIsAbuseModalOpen(false)}
        inboxId={reportingInboxId || ''}
      />

      {/* MODAL: SHARE CONFIGURATION */}
      {isShareModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-gray-900 dark:text-white">🔗 Share Read-Only Inbox</h3>
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 font-semibold">
                {isProPlan ? 'Pro Tier' : 'Plus Tier'}
              </span>
            </div>
            <p className="text-xs text-gray-500">
              Generate a secure, receive-only access link with QR code for external clients, teammates, or automated QA verification.
            </p>

            {shareError && (
              <div className="p-3 bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 rounded-xl text-xs text-red-700 dark:text-red-300">
                {shareError}
              </div>
            )}

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                  Access Expiration Window
                </label>
                {isProPlan ? (
                  <select
                    value={shareExpiresInDays}
                    onChange={(e) => setShareExpiresInDays(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                  >
                    <option value={1}>1 Day (Ephemeral Client Handover)</option>
                    <option value={7}>7 Days (Standard Sprint Review)</option>
                    <option value={14}>14 Days (Extended Release Testing)</option>
                    <option value={30}>30 Days (Monthly QA Cycle - Default)</option>
                    <option value={60}>60 Days (Enterprise Audit Window)</option>
                    <option value={90}>90 Days (Maximum Retainer)</option>
                  </select>
                ) : (
                  <div className="p-3 bg-gray-50 dark:bg-gray-800/60 border border-gray-200 dark:border-gray-700 rounded-xl text-xs space-y-1">
                    <div className="font-semibold text-gray-800 dark:text-gray-200 flex items-center justify-between">
                      <span>⏱️ Fixed 7 Days Validity</span>
                      <span className="text-[10px] bg-blue-100 dark:bg-blue-900/60 text-blue-700 dark:text-blue-300 px-2 py-0.5 rounded-full font-bold">Plus Quota</span>
                    </div>
                    <p className="text-gray-500 text-[11px]">
                      Plus tier share links automatically expire in 7 days.{' '}
                      <button
                        type="button"
                        onClick={() => {
                          setIsShareModalOpen(false);
                          onNavigatePricing?.();
                        }}
                        className="text-blue-600 dark:text-blue-400 font-semibold underline hover:text-blue-700 cursor-pointer"
                      >
                        Upgrade to Pro for configurable 1 to 90 days →
                      </button>
                    </p>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                  Optional Access Passcode
                </label>
                <input
                  type="password"
                  placeholder="Leave blank for open token access"
                  value={sharePassword}
                  onChange={(e) => setSharePassword(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                />
                <p className="text-[11px] text-gray-500 mt-1">
                  If set, guests must enter this passcode before reading inbound messages.
                </p>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsShareModalOpen(false)}
                  className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleGenerateShareLink}
                  disabled={isGeneratingShare}
                  className="btn-primary px-4 py-2 text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                >
                  {isGeneratingShare ? 'Generating...' : 'Generate Share Link & QR'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <QRCodeModal
        isOpen={qrModalOpen}
        onClose={() => setQrModalOpen(false)}
        title={qrModalTitle}
        subtitle={qrModalSubtitle}
        url={qrModalUrl}
        expiresInSeconds={qrModalExpires}
        badgeText={qrModalBadge}
      />

      {/* Sandboxed Attachment Safe Preview Modal (Personal+) */}
      {previewAttachment && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-3xl w-full p-4 border border-gray-200 dark:border-gray-800 shadow-2xl space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <h3 className="text-sm font-bold text-gray-900 dark:text-white truncate">
                  🛡️ Sandboxed Safe Preview: {previewAttachment.filename}
                </h3>
                <p className="text-[11px] text-gray-500">
                  Rendered inside an isolated sandbox with script execution disabled ({previewAttachment.mime}).
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewAttachment.url);
                  setPreviewAttachment(null);
                }}
                className="btn-secondary text-xs px-3 py-1 cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="rounded-xl overflow-hidden border border-gray-200 dark:border-gray-700 bg-gray-100 dark:bg-gray-950 flex items-center justify-center min-h-[380px] max-h-[70vh]">
              {previewAttachment.mime.startsWith('image/') ? (
                <img
                  src={previewAttachment.url}
                  alt={previewAttachment.filename}
                  className="max-h-[65vh] object-contain"
                />
              ) : (
                <iframe
                  title={previewAttachment.filename}
                  src={previewAttachment.url}
                  sandbox=""
                  className="w-full h-[65vh] bg-white"
                />
              )}
            </div>
          </div>
        </div>
      )}

      {/* Action Feedback Toast */}
      {toast && (
        <div
          role="status"
          className={`fixed bottom-6 right-6 z-50 bg-slate-900/95 text-white dark:bg-white/95 dark:text-slate-900 px-5 py-3 rounded-2xl shadow-2xl text-xs sm:text-sm font-semibold flex items-center gap-2.5 backdrop-blur-md border border-white/10 dark:border-slate-200/20 ${toastVisible ? 'toast-enter' : 'toast-exit'}`}
        >
          {toast}
        </div>
      )}
    </div>
  );
}
