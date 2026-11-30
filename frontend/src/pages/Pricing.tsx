import React, { useState, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../context/useAuth';
import { billingApi } from '../api';
import { ProPlanRequestModal } from '../components/ProPlanRequestModal';
import {
  DEFAULT_FEATURE_CATALOG,
  getPlanLimit,
  hasPlanFeature,
  type FeatureCatalogItem,
} from '../utils/planFeatures';
import {
  detectUserCurrency,
  PRICING_AMOUNTS,
  PRICING_AMOUNTS_ANNUAL,
  type BillingInterval,
  type PlanTier,
  type SupportedCurrency,
} from '../features/billing/types';

interface PricingProps {
  onOpenAuth: (mode: 'login' | 'register') => void;
  onNavigateHome: () => void;
}

export const Pricing: React.FC<PricingProps> = ({ onOpenAuth, onNavigateHome }) => {
  const { user } = useAuth();
  const [currency, setCurrency] = useState<SupportedCurrency>(() => detectUserCurrency());
  const [billingInterval, setBillingInterval] = useState<BillingInterval>('month');
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showProRequestModal, setShowProRequestModal] = useState(false);

  const { data: dbPlans } = useQuery<PlanTier[]>({
    queryKey: ['billingPlans'],
    queryFn: async () => (await billingApi.getPlans()).data,
    staleTime: 30_000,
  });

  const { data: featuresCatalog = DEFAULT_FEATURE_CATALOG } = useQuery<FeatureCatalogItem[]>({
    queryKey: ['billingFeaturesCatalog'],
    queryFn: async () =>
      billingApi.getFeaturesCatalog
        ? (await billingApi.getFeaturesCatalog()).data as FeatureCatalogItem[]
        : DEFAULT_FEATURE_CATALOG,
    staleTime: 60_000,
  });

  const getPlanRecord = (tierKey: string) => dbPlans?.find((p) => p.name === tierKey);

  const isFeatureLiveOnTier = (tierKey: string, featureKey: string) => {
    const planObj = getPlanRecord(tierKey);
    return planObj ? hasPlanFeature(planObj, featureKey) : hasPlanFeature(tierKey, featureKey);
  };

  const getTierLimit = (tierKey: string, limitKey: string) => {
    const planObj = getPlanRecord(tierKey);
    return planObj ? getPlanLimit(planObj, limitKey) : getPlanLimit(tierKey, limitKey);
  };

  const formatQuotaBytes = (bytes: number) =>
    bytes >= 1073741824
      ? `${(bytes / 1073741824).toFixed(bytes % 1073741824 === 0 ? 0 : 1)} GB`
      : `${Math.round(bytes / (1024 * 1024))} MB`;

  const formatBaseRetention = (seconds: number) => {
    if (seconds >= 86400) {
      const days = Math.round(seconds / 86400);
      return `${days} ${days === 1 ? 'Day' : 'Days'}`;
    }
    const mins = Math.round(seconds / 60);
    return `${mins} ${mins === 1 ? 'Minute' : 'Minutes'}`;
  };

  const formatShortRetention = (seconds: number) => {
    if (seconds >= 86400) return `${Math.round(seconds / 86400)}d`;
    return `${Math.round(seconds / 60)}m`;
  };

  const getPrice = (planKey: 'free' | 'personal' | 'plus' | 'pro') => {
    const planData = dbPlans?.find((p) => p.name === planKey);

    if (billingInterval === 'month') {
      if (planData) {
        if (currency === 'INR' && planData.price_inr_monthly != null) {
          return `₹${planData.price_inr_monthly.toLocaleString('en-IN')}`;
        }
        if (currency === 'USD' && planData.price_usd_monthly != null) {
          return `$${planData.price_usd_monthly.toFixed(2)}`;
        }
        if (currency === 'EUR' && planData.price_usd_monthly != null) {
          const defaultUsd = planKey === 'pro' ? 14.99 : planKey === 'plus' ? 5.99 : planKey === 'personal' ? 2.99 : 0;
          if (Math.abs(planData.price_usd_monthly - defaultUsd) < 0.01) {
            return (PRICING_AMOUNTS[planKey] || PRICING_AMOUNTS.free)[currency];
          }
          return `€${(planData.price_usd_monthly * 0.933).toFixed(2)}`;
        }
        if (currency === 'GBP' && planData.price_usd_monthly != null) {
          const defaultUsd = planKey === 'pro' ? 14.99 : planKey === 'plus' ? 5.99 : planKey === 'personal' ? 2.99 : 0;
          if (Math.abs(planData.price_usd_monthly - defaultUsd) < 0.01) {
            return (PRICING_AMOUNTS[planKey] || PRICING_AMOUNTS.free)[currency];
          }
          return `£${(planData.price_usd_monthly * 0.80).toFixed(2)}`;
        }
      }
      return (PRICING_AMOUNTS[planKey] || PRICING_AMOUNTS.free)[currency];
    } else {
      // Annual
      const staticAnnual = (PRICING_AMOUNTS_ANNUAL[planKey] || PRICING_AMOUNTS_ANNUAL.personal)[currency];
      if (planData) {
        if (currency === 'INR' && planData.price_inr_monthly != null) {
          const defaultInr = planKey === 'pro' ? 999 : planKey === 'plus' ? 399 : planKey === 'personal' ? 149 : 0;
          if (planData.price_inr_monthly === defaultInr) {
            return staticAnnual;
          }
          const annualInr = Math.round(planData.price_inr_monthly * 10);
          return {
            total: `₹${annualInr.toLocaleString('en-IN')}`,
            effectiveMonthly: `₹${Math.round(annualInr / 12).toLocaleString('en-IN')}`,
          };
        }
        if (currency === 'USD' && planData.price_usd_monthly != null) {
          const defaultUsd = planKey === 'pro' ? 14.99 : planKey === 'plus' ? 5.99 : planKey === 'personal' ? 2.99 : 0;
          if (Math.abs(planData.price_usd_monthly - defaultUsd) < 0.01) {
            return staticAnnual;
          }
          const annualUsd = Math.round(planData.price_usd_monthly * 10 * 100) / 100;
          return {
            total: `$${annualUsd.toFixed(2)}`,
            effectiveMonthly: `$${(annualUsd / 12).toFixed(2)}`,
          };
        }
        if (currency === 'EUR' && planData.price_usd_monthly != null) {
          const defaultUsd = planKey === 'pro' ? 14.99 : planKey === 'plus' ? 5.99 : planKey === 'personal' ? 2.99 : 0;
          if (Math.abs(planData.price_usd_monthly - defaultUsd) < 0.01) {
            return staticAnnual;
          }
          const annualEur = Math.round(planData.price_usd_monthly * 0.933 * 10 * 100) / 100;
          return {
            total: `€${annualEur.toFixed(2)}`,
            effectiveMonthly: `€${(annualEur / 12).toFixed(2)}`,
          };
        }
        if (currency === 'GBP' && planData.price_usd_monthly != null) {
          const defaultUsd = planKey === 'pro' ? 14.99 : planKey === 'plus' ? 5.99 : planKey === 'personal' ? 2.99 : 0;
          if (Math.abs(planData.price_usd_monthly - defaultUsd) < 0.01) {
            return staticAnnual;
          }
          const annualGbp = Math.round(planData.price_usd_monthly * 0.80 * 10 * 100) / 100;
          return {
            total: `£${annualGbp.toFixed(2)}`,
            effectiveMonthly: `£${(annualGbp / 12).toFixed(2)}`,
          };
        }
      }
      return staticAnnual;
    }
  };

  useEffect(() => {
    billingApi
      .getGeoCurrency()
      .then((res) => {
        if (res.data?.detected_currency) {
          setCurrency(res.data.detected_currency);
        }
      })
      .catch(() => {
        // Fallback to client-side detection already set
      });
  }, []);

  const handleUpgrade = async (planName: string) => {
    if (planName === 'free') {
      onNavigateHome();
      return;
    }

    if (!user) {
      onOpenAuth('login');
      return;
    }

    try {
      setLoadingPlan(planName);
      setError(null);
      const res = await billingApi.createCheckout(planName, billingInterval);
      if (res.data.checkout_url) {
        window.location.href = res.data.checkout_url;
      }
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error?.message ||
        'Failed to start checkout. Please try again.';
      setError(msg);
      setLoadingPlan(null);
    }
  };

  const [showDetailedMatrix, setShowDetailedMatrix] = useState(true);
  const [matrixCategory, setMatrixCategory] = useState<'all' | 'core' | 'privacy' | 'collaboration' | 'developer'>('all');

  const currentPlan = user?.plan_type || 'free';

  const freeRec = getPlanRecord('free');
  const personalRec = getPlanRecord('personal');
  const plusRec = getPlanRecord('plus');
  const proRec = getPlanRecord('pro');

  const freeInboxes = freeRec?.max_inboxes ?? 1;
  const freeRetBase = formatBaseRetention(freeRec?.retention_seconds ?? 600);
  const freeExtendStep = getTierLimit('free', 'extend_step_minutes');
  const freeExtendMaxMin = getTierLimit('free', 'extend_max_minutes');
  const freeGraceHours = getTierLimit('free', 'grace_vault_hours');
  const freeMsgMb = Math.round((freeRec?.max_message_size_bytes ?? 10_485_760) / 1048576);
  const freeStorage = formatQuotaBytes(freeRec?.max_storage_bytes ?? 52_428_800);

  const personalInboxes = personalRec?.max_inboxes ?? 10;
  const personalRet = formatBaseRetention(personalRec?.retention_seconds ?? 2_592_000);
  const personalExtendDays = Math.max(1, Math.round(getTierLimit('personal', 'extend_step_minutes') / 1440));
  const personalMsgMb = Math.round((personalRec?.max_message_size_bytes ?? 26_214_400) / 1048576);
  const personalStorage = formatQuotaBytes(personalRec?.max_storage_bytes ?? 2_147_483_648);

  const plusInboxes = plusRec?.max_inboxes ?? 25;
  const plusRetShort = formatShortRetention(plusRec?.retention_seconds ?? 7_776_000);
  const plusMsgMb = Math.round((plusRec?.max_message_size_bytes ?? 52_428_800) / 1048576);
  const plusStorage = formatQuotaBytes(plusRec?.max_storage_bytes ?? 10_737_418_240);
  const plusSeats = plusRec?.max_team_seats ?? 5;
  const plusDomains = plusRec?.max_custom_domains ?? 2;
  const plusShareDays = getTierLimit('plus', 'share_link_max_days') || 7;

  const proInboxes = proRec?.max_inboxes ?? 100;
  const proRetShort = formatShortRetention(proRec?.retention_seconds ?? 7_776_000);
  const proMsgMb = Math.round((proRec?.max_message_size_bytes ?? 104_857_600) / 1048576);
  const proStorage = formatQuotaBytes(proRec?.max_storage_bytes ?? 53_687_091_200);
  const proRateLimit = proRec?.api_rate_limit_per_min ?? 300;
  const proWebhooks = getTierLimit('pro', 'max_webhooks');
  const proDomains = proRec?.max_custom_domains ?? -1;
  const proSeats = proRec?.max_team_seats ?? -1;
  const proAuditDays = proRec?.audit_logs_retention_days ?? 90;

  // Cumulative additive tier lists synced with live DB plan quotas:
  // Free ⊂ Personal ⊂ Plus Family ⊂ Pro Developer
  const alignedFeatureTiers: Record<string, { text: string; supported: boolean; highlight?: boolean }[]> = {
    free: [
      { text: `${freeInboxes === -1 ? 'Unlimited' : freeInboxes} Active Disposable ${freeInboxes === 1 ? 'Inbox' : 'Inboxes'} (No Signup, Ad-Free)`, supported: true },
      { text: `${freeRetBase} Retention (+${freeExtendStep}m extend up to ${freeExtendMaxMin >= 60 ? `${Math.round(freeExtendMaxMin / 60)}h` : `${freeExtendMaxMin}m`}${freeGraceHours > 0 ? ` + ${freeGraceHours}h Grace Vault` : ''})`, supported: true },
      { text: `${freeMsgMb} MB Max Message Size · ${freeStorage} Storage`, supported: true },
      { text: '1-Click Smart OTP + Live WebSocket + 2-Min Expiry Nudge', supported: true },
      { text: '🛡️ Opaque Alias Masking (+mask) & Inbound Link-Safety Pill', supported: true },
      { text: '100% Tracking Pixel Stripper & Multi-View .EML Export', supported: true },
      { text: `Mobile QR Pairing (${getTierLimit('free', 'qr_pair_ttl_minutes') || 15}m) & Chrome/Edge/Firefox MV3`, supported: true },
    ],
    personal: [
      { text: `${personalInboxes === -1 ? 'Unlimited' : personalInboxes} Active Private Inboxes + Save / Recover Guest Inbox`, supported: true, highlight: true },
      { text: `${personalRet} Extended Retention (+${personalExtendDays}d) · ${personalStorage} · ${personalMsgMb} MB Mail`, supported: true, highlight: true },
      { text: 'Custom Usernames + Clean Domains & Wildcard *@handle', supported: true, highlight: true },
      { text: '📒 Site-to-Alias Where-Used Ledger + ⏸ Kill-Switch', supported: true, highlight: true },
      { text: '📌 Pin Receipts (TTL Exempt) + Sandboxed PDF/Image Preview', supported: true, highlight: true },
      { text: '⚙️ Personal Inbound Rules Lite + Live Domain Health', supported: true, highlight: true },
      { text: '📱 Installable Mobile PWA + Clipboard OTP Push & Sync (48h SLA)', supported: true },
    ],
    plus: [
      { text: `${plusInboxes === -1 ? 'Unlimited' : plusInboxes} Active Family Inboxes · ${plusRetShort} Retention · ${plusStorage} · ${plusMsgMb} MB`, supported: true, highlight: true },
      { text: `👨‍👩‍👧‍👦 ${plusSeats === -1 ? 'Unlimited Household Seats' : `Up to ${plusSeats} Household Seats`} + Shared Folders & OTP Vault`, supported: true, highlight: true },
      { text: '🧾 Household Receipt, Package & Trial Cards (AI + Rules)', supported: true, highlight: true },
      { text: `🔒 PIN-Locked ${plusShareDays}d Share Links + Private/Shared Isolation`, supported: true, highlight: true },
      { text: '💬 Telegram/Discord/Slack Chat Alerts + SMS-Webhook Bridge', supported: true, highlight: true },
      { text: '📖 Calm Newsletter Digest, Clean Reader & Attachment Search', supported: true, highlight: true },
      { text: `🌐 ${plusDomains === -1 ? 'Unlimited Custom Domains' : `${plusDomains} Custom Domains`} + Phishing Analytics + Priority 24h`, supported: true },
    ],
    pro: [
      { text: `${proInboxes === -1 ? 'Unlimited' : proInboxes} Active Inboxes Fleet · ${proRetShort} · ${proStorage} · ${proMsgMb} MB Mail`, supported: true, highlight: true },
      { text: `🚀 ${proRateLimit} req/min API (15% Surge Grace) + Wildcard CI waitForEmail`, supported: true, highlight: true },
      { text: '🧪 Mock Injector, Content Match, Schema Extract & QA Audit', supported: true, highlight: true },
      { text: `📡 Firehose WebSocket + ${proWebhooks === -1 ? 'Unlimited' : proWebhooks} HMAC Webhooks & Redelivery`, supported: true, highlight: true },
      { text: '📦 Official JS/Python SDKs + CLI + Native MCP Server', supported: true, highlight: true },
      { text: '📥 Isolated Staging SMTP Sink + Shareable QA Portals', supported: true, highlight: true },
      { text: `🏢 ${proDomains === -1 ? 'Unlimited' : proDomains} Domains, ${proSeats === -1 ? 'RBAC' : `${proSeats} Seats`}, ${proAuditDays}d Audit Logs & VIP 1h SLA`, supported: true, highlight: true },
    ],
  };

  const tierInheritanceLabels: Record<'personal' | 'plus' | 'pro', string> = {
    personal: 'Everything in Free Plan, plus:',
    plus: 'Everything in Personal & Free Plans, plus:',
    pro: 'Everything in Plus Family, Personal & Free, plus:',
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-12">
      {/* Header */}
      <div className="text-center max-w-3xl mx-auto mb-10">
        <span className="inline-block text-xs font-semibold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 bg-cyan-50 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-500/40 px-3.5 py-1 rounded-full mb-3">
          Transparent Subscriptions
        </span>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-gray-900 dark:text-white tracking-tight">
          Flexible Plans for Every Inbox Need
        </h1>
        <p className="mt-3 text-base sm:text-lg text-gray-600 dark:text-gray-400">
          Scale your disposable email capacity. Strictly receive-only architecture ensures clean reputation and zero outbound spam risk.
        </p>

        {/* Currency Switcher */}
        <div className="mt-6 flex flex-col items-center gap-2">
          <div className="inline-flex items-center p-1 rounded-2xl bg-white/60 dark:bg-slate-900/60 backdrop-blur-md border border-white/80 dark:border-white/10 shadow-sm">
            <button
              onClick={() => setCurrency('USD')}
              className={`px-3.5 py-1.5 text-xs font-bold rounded-xl transition-all cursor-pointer ${
                currency === 'USD'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              USD ($)
            </button>
            <button
              onClick={() => setCurrency('EUR')}
              className={`px-3.5 py-1.5 text-xs font-bold rounded-xl transition-all cursor-pointer ${
                currency === 'EUR'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              EUR (€)
            </button>
            <button
              onClick={() => setCurrency('GBP')}
              className={`px-3.5 py-1.5 text-xs font-bold rounded-xl transition-all cursor-pointer ${
                currency === 'GBP'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              GBP (£)
            </button>
            <button
              onClick={() => setCurrency('INR')}
              className={`px-3.5 py-1.5 text-xs font-bold rounded-xl transition-all cursor-pointer ${
                currency === 'INR'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              INR (₹)
            </button>
          </div>
          <span className="text-[11px] text-gray-500 dark:text-gray-400">
            📍 Dynamically detected for your region ({currency})
          </span>

          {/* Billing Interval Toggle (Monthly / Annual) */}
          <div className="mt-2.5 inline-flex items-center p-1 rounded-2xl bg-white/60 dark:bg-slate-900/60 backdrop-blur-md border border-white/80 dark:border-white/10 shadow-sm">
            <button
              type="button"
              onClick={() => setBillingInterval('month')}
              className={`px-4 py-1.5 text-xs font-bold rounded-xl transition-all cursor-pointer ${
                billingInterval === 'month'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              Monthly Billing
            </button>
            <button
              type="button"
              onClick={() => setBillingInterval('year')}
              className={`px-4 py-1.5 text-xs font-bold rounded-xl transition-all flex items-center gap-1.5 cursor-pointer ${
                billingInterval === 'year'
                  ? 'bg-white dark:bg-slate-800 text-gray-900 dark:text-white shadow-xs border border-white/60 dark:border-white/10'
                  : 'text-gray-500 hover:text-gray-900 dark:hover:text-white'
              }`}
            >
              <span>Annual Billing</span>
              <span className="text-[10px] font-extrabold bg-emerald-100 dark:bg-emerald-900/60 text-emerald-700 dark:text-emerald-300 px-2 py-0.5 rounded-full uppercase tracking-wider">
                Save ~20%
              </span>
            </button>
          </div>
        </div>

        {/* Cumulative Plan Hierarchy Strip */}
        <div
          aria-label="Cumulative plan progression"
          className="mt-6 max-w-4xl mx-auto px-4 py-2.5 rounded-2xl bg-white/70 dark:bg-slate-900/60 backdrop-blur-md border border-slate-200/80 dark:border-white/10 shadow-xs flex flex-wrap items-center justify-center gap-2 text-[11px] font-semibold text-gray-600 dark:text-gray-300"
        >
          <span className="px-2.5 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-gray-800 dark:text-gray-200">
            Free Essentials
          </span>
          <span className="text-cyan-500 font-bold" aria-hidden="true">→</span>
          <span className="px-2.5 py-0.5 rounded-full bg-cyan-50 dark:bg-cyan-950/50 text-cyan-700 dark:text-cyan-300 border border-cyan-200 dark:border-cyan-800/60">
            Personal (All Free + Privacy)
          </span>
          <span className="text-cyan-500 font-bold" aria-hidden="true">→</span>
          <span className="px-2.5 py-0.5 rounded-full bg-purple-50 dark:bg-purple-950/50 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800/60">
            Plus Family (All Personal + 5 Seats &amp; AI)
          </span>
          <span className="text-cyan-500 font-bold" aria-hidden="true">→</span>
          <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60">
            Pro Developer (All Plus + API &amp; CI)
          </span>
        </div>

        {error && (
          <div className="mt-4 p-3 rounded-lg bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-300 text-xs">
            {error}
          </div>
        )}
      </div>

      {/* Aligned 4-Tier Pricing Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-16 pt-3 items-stretch">
        {/* Free Plan */}
        <div className="card flex flex-col justify-between border-gray-200 dark:border-gray-800 relative bg-white dark:bg-gray-900">
          <div>
            <div className="space-y-1.5 mb-2">
              <div className="flex items-center justify-between min-h-[24px]">
                <span className="bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 text-[10px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider whitespace-nowrap">
                  Free Tier
                </span>
              </div>
              <h3 className="text-lg font-bold text-gray-900 dark:text-white leading-tight min-h-[28px]">Free Plan</h3>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 min-h-[56px] leading-relaxed">
              Instant ephemeral inbox for rapid testing
            </p>
            <div className="my-5 pb-4 border-b border-gray-100 dark:border-gray-800 min-h-[124px] flex flex-col justify-between">
              <div>
                <span className="text-4xl font-extrabold text-gray-900 dark:text-white">
                  {PRICING_AMOUNTS.free[currency]}
                </span>
                <span className="text-xs text-gray-500"> / month</span>
              </div>
              <p className="text-[11px] text-gray-400 mt-2">
                No credit card · Anonymous instant start
              </p>
            </div>

            <div className="mb-3 px-3 py-2 rounded-xl bg-gray-50 dark:bg-gray-800/60 border border-gray-200/80 dark:border-gray-700/60 text-[11px] font-bold text-gray-700 dark:text-gray-300 flex items-center gap-1.5 min-h-[52px]">
              <span aria-hidden="true">🛡️</span>
              <span>Core Shield Base Capabilities:</span>
            </div>

            <ul className="divide-y divide-gray-100 dark:divide-gray-800/60 text-xs text-gray-600 dark:text-gray-300">
              {alignedFeatureTiers.free.map((feat, idx) => (
                <li key={idx} className="flex items-start gap-2 py-2.5 min-h-[60px]">
                  {feat.supported ? (
                    <span className="text-emerald-500 font-bold shrink-0 mt-0.5">✓</span>
                  ) : (
                    <span className="text-gray-300 dark:text-gray-600 font-bold shrink-0 mt-0.5">✕</span>
                  )}
                  <span
                    className={
                      feat.supported
                        ? 'text-gray-700 dark:text-gray-300 leading-snug'
                        : 'text-gray-400 dark:text-gray-500 line-through leading-snug'
                    }
                  >
                    {feat.text}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 pt-2 min-h-[76px] flex flex-col justify-start">
            <button
              disabled={currentPlan === 'free'}
              onClick={() => handleUpgrade('free')}
              className="w-full py-2.5 px-4 rounded-xl text-xs font-bold border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors disabled:opacity-50"
            >
              {currentPlan === 'free' ? 'Current Plan' : 'Use Free'}
            </button>
          </div>
        </div>

        {/* Personal Plan */}
        <div className="card flex flex-col justify-between border-gray-200 dark:border-gray-800 relative bg-white dark:bg-gray-900">
          <div>
            <div className="space-y-1.5 mb-2">
              <div className="flex items-center justify-between min-h-[24px]">
                <span className="bg-cyan-100 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 text-[10px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider border border-cyan-300 dark:border-cyan-500/40 whitespace-nowrap">
                  Solo Consumer
                </span>
              </div>
              <h3 className="text-lg font-bold text-gray-900 dark:text-white leading-tight min-h-[28px]">Personal Plan</h3>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 min-h-[56px] leading-relaxed">
              Daily personal privacy, custom @handles &amp; 30-day retention
            </p>
            <div className="my-5 pb-4 border-b border-gray-100 dark:border-gray-800 min-h-[124px] flex flex-col justify-between">
              <div>
                <span className="text-4xl font-extrabold text-gray-900 dark:text-white">
                  {billingInterval === 'year'
                    ? (typeof getPrice('personal') === 'object' ? (getPrice('personal') as any).total : getPrice('personal'))
                    : getPrice('personal')}
                </span>
                <span className="text-xs text-gray-500"> {billingInterval === 'year' ? '/ year' : '/ month'}</span>
              </div>
              {billingInterval === 'year' && typeof getPrice('personal') === 'object' ? (
                <p className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 mt-2">
                  {(getPrice('personal') as any).effectiveMonthly} / mo · 2 months free
                </p>
              ) : (
                <p className="text-[11px] text-gray-400 mt-2">Cancel anytime · Instant activation</p>
              )}
            </div>

            <div className="mb-3 px-3 py-2 rounded-xl bg-cyan-50/80 dark:bg-cyan-950/40 border border-cyan-200/80 dark:border-cyan-800/50 text-[11px] font-bold text-cyan-800 dark:text-cyan-200 flex items-center gap-1.5 min-h-[52px]">
              <span aria-hidden="true">↳</span>
              <span>{tierInheritanceLabels.personal}</span>
            </div>

            <ul className="divide-y divide-blue-100/60 dark:divide-gray-800/60 text-xs text-gray-600 dark:text-gray-300">
              {alignedFeatureTiers.personal.map((feat, idx) => (
                <li key={idx} className="flex items-start gap-2 py-2.5 min-h-[60px]">
                  {feat.supported ? (
                    <span className="text-emerald-500 font-bold shrink-0 mt-0.5">✓</span>
                  ) : (
                    <span className="text-gray-300 dark:text-gray-600 font-bold shrink-0 mt-0.5">✕</span>
                  )}
                  <span
                    className={
                      feat.supported
                        ? 'text-gray-800 dark:text-gray-200 leading-snug'
                        : 'text-gray-400 dark:text-gray-500 line-through leading-snug'
                    }
                  >
                    {feat.text}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 pt-2 min-h-[76px] flex flex-col justify-start">
            <button
              disabled={currentPlan === 'personal' || loadingPlan === 'personal'}
              onClick={() => handleUpgrade('personal')}
              className="btn-primary w-full py-2.5 text-xs font-bold disabled:opacity-50"
            >
              {loadingPlan === 'personal'
                ? 'Redirecting to Stripe...'
                : currentPlan === 'personal'
                ? 'Current Plan'
                : 'Upgrade to Personal'}
            </button>
          </div>
        </div>

        {/* Plus Family Plan */}
        <div className="card flex flex-col justify-between border-cyan-500/80 dark:border-cyan-500/70 shadow-glow-cyan/25 relative bg-cyan-50/20 dark:bg-cyan-950/20 ring-1 ring-cyan-500/20">
          <span className="absolute -top-3 left-1/2 -translate-x-1/2 bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-[10px] font-bold px-3 py-0.5 rounded-full uppercase tracking-wider shadow-glow-cyan/40 whitespace-nowrap">
            Most Popular
          </span>
          <div>
            <div className="space-y-1.5 mb-2">
              <div className="flex items-center justify-between min-h-[24px]">
                <span className="bg-purple-100 dark:bg-purple-900/40 text-purple-700 dark:text-purple-300 text-[10px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider whitespace-nowrap">
                  Family &amp; Privacy
                </span>
              </div>
              <h3 className="text-lg font-bold text-gray-900 dark:text-white leading-tight min-h-[28px]">Plus Family Plan</h3>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 min-h-[56px] leading-relaxed">
              5 family seats, shared OTP vault, 90-day archive, 2 domains &amp; AI summaries
            </p>
            <div className="my-5 pb-4 border-b border-cyan-100 dark:border-cyan-900/30 min-h-[124px] flex flex-col justify-between">
              <div>
                <span className="text-4xl font-extrabold text-gray-900 dark:text-white">
                  {billingInterval === 'year'
                    ? (typeof getPrice('plus') === 'object' ? (getPrice('plus') as any).total : getPrice('plus'))
                    : getPrice('plus')}
                </span>
                <span className="text-xs text-gray-500"> {billingInterval === 'year' ? '/ year' : '/ month'}</span>
              </div>
              {billingInterval === 'year' && typeof getPrice('plus') === 'object' ? (
                <p className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 mt-2">
                  {(getPrice('plus') as any).effectiveMonthly} / mo · 2 months free
                </p>
              ) : (
                <p className="text-[11px] text-purple-600/80 dark:text-purple-300/80 mt-2">
                  Up to 5 seats included · Shared household vault
                </p>
              )}
            </div>

            <div className="mb-3 px-3 py-2 rounded-xl bg-purple-50/80 dark:bg-purple-950/40 border border-purple-200/80 dark:border-purple-800/50 text-[11px] font-bold text-purple-800 dark:text-purple-200 flex items-center gap-1.5 min-h-[52px]">
              <span aria-hidden="true">↳</span>
              <span>{tierInheritanceLabels.plus}</span>
            </div>

            <ul className="divide-y divide-purple-100/60 dark:divide-gray-800/60 text-xs text-gray-600 dark:text-gray-300">
              {alignedFeatureTiers.plus.map((feat, idx) => (
                <li key={idx} className="flex items-start gap-2 py-2.5 min-h-[60px]">
                  {feat.supported ? (
                    <span className="text-emerald-500 font-bold shrink-0 mt-0.5">✓</span>
                  ) : (
                    <span className="text-gray-300 dark:text-gray-600 font-bold shrink-0 mt-0.5">✕</span>
                  )}
                  <span
                    className={
                      feat.highlight
                        ? 'text-gray-900 dark:text-white font-semibold leading-snug'
                        : feat.supported
                        ? 'text-gray-800 dark:text-gray-200 leading-snug'
                        : 'text-gray-400 dark:text-gray-500 line-through leading-snug'
                    }
                  >
                    {feat.text}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 pt-2 min-h-[76px] flex flex-col justify-start">
            <button
              disabled={currentPlan === 'plus' || loadingPlan === 'plus'}
              onClick={() => handleUpgrade('plus')}
              className="btn-primary w-full py-2.5 text-xs font-bold bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-600 hover:to-blue-700 disabled:opacity-50"
            >
              {loadingPlan === 'plus'
                ? 'Redirecting to Stripe...'
                : currentPlan === 'plus'
                ? 'Current Plan'
                : 'Upgrade to Plus Family'}
            </button>
          </div>
        </div>

        {/* Pro Developer & Business Plan - Self-Serve + On Demand */}
        <div className="card flex flex-col justify-between border-emerald-500 dark:border-emerald-500/80 shadow-md relative bg-gradient-to-b from-emerald-50/20 to-white dark:from-emerald-950/20 dark:to-gray-900 ring-1 ring-emerald-500/30">
          <div>
            <div className="space-y-1.5 mb-2">
              <div className="flex items-center justify-between min-h-[24px]">
                <span className="bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-300 text-[10px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider border border-emerald-200 dark:border-emerald-800 whitespace-nowrap">
                  ✦ Dev &amp; On Demand
                </span>
              </div>
              <h3 className="text-lg font-bold text-gray-900 dark:text-white leading-tight min-h-[28px]">Pro Developer Plan</h3>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 min-h-[56px] leading-relaxed">
              REST API, Playwright CI waitForEmail, webhooks, CLI/MCP &amp; custom enterprise fleets.
            </p>
            <div className="my-5 pb-4 border-b border-emerald-100 dark:border-emerald-900/30 min-h-[124px] flex flex-col justify-between">
              <div>
                <div className="flex items-baseline gap-2">
                  <span className="text-2xl sm:text-3xl font-extrabold text-gray-900 dark:text-white tracking-tight leading-none">
                    Custom / On Demand
                  </span>
                </div>
                <div className="mt-1.5 flex items-center gap-1.5 text-xs text-emerald-700 dark:text-emerald-300 font-semibold">
                  <span>Starting at</span>
                  <span className="text-base font-bold text-gray-900 dark:text-white">
                    {typeof getPrice('pro') === 'string' ? getPrice('pro') : (getPrice('pro') as any).total}
                  </span>
                  <span className="text-xs text-gray-500 font-normal">
                    {billingInterval === 'year' ? '/ year' : '/ month'}
                  </span>
                </div>
              </div>
              <p className="text-[11px] text-gray-500 dark:text-gray-400 mt-2">
                Tailored SLA, dedicated routing, or self-serve instant start
              </p>
            </div>

            <div className="mb-3 px-3 py-2 rounded-xl bg-emerald-50/80 dark:bg-emerald-950/40 border border-emerald-200/80 dark:border-emerald-800/50 text-[11px] font-bold text-emerald-800 dark:text-emerald-200 flex items-center gap-1.5 min-h-[52px]">
              <span aria-hidden="true">↳</span>
              <span>{tierInheritanceLabels.pro}</span>
            </div>

            <ul className="divide-y divide-emerald-100/60 dark:divide-gray-800/60 text-xs text-gray-600 dark:text-gray-300">
              {alignedFeatureTiers.pro.map((feat, idx) => (
                <li key={idx} className="flex items-start gap-2 py-2.5 min-h-[60px]">
                  {feat.supported ? (
                    <span className="text-emerald-500 font-bold shrink-0 mt-0.5">✓</span>
                  ) : (
                    <span className="text-gray-300 dark:text-gray-600 font-bold shrink-0 mt-0.5">✕</span>
                  )}
                  <span
                    className={
                      feat.highlight
                        ? 'text-gray-900 dark:text-white font-semibold leading-snug'
                        : feat.supported
                        ? 'text-gray-800 dark:text-gray-200 leading-snug'
                        : 'text-gray-400 dark:text-gray-500 line-through leading-snug'
                    }
                  >
                    {feat.text}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 pt-2 min-h-[76px] flex flex-col justify-start space-y-2">
            <button
              type="button"
              onClick={() => setShowProRequestModal(true)}
              className="w-full py-2.5 px-4 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm transition-colors flex items-center justify-center gap-1.5"
            >
              <span>✉</span>
              <span>Request Custom Plan</span>
            </button>
            <button
              disabled={currentPlan === 'pro' || loadingPlan === 'pro'}
              onClick={() => handleUpgrade('pro')}
              className="w-full py-1.5 px-3 rounded-lg text-[11px] font-medium text-gray-600 dark:text-gray-400 hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors disabled:opacity-50 text-center"
            >
              {loadingPlan === 'pro'
                ? 'Redirecting to Stripe...'
                : currentPlan === 'pro'
                ? 'Current Plan'
                : 'or instant self-serve checkout →'}
            </button>
          </div>
        </div>
      </div>

      {/* 20-Capability Comparison Feature Matrix Section */}
      <div className="my-16">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-8">
          <div>
            <span className="inline-block text-xs font-semibold uppercase tracking-wider text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-900/40 px-3 py-1 rounded-full mb-2">
              Detailed Capability Breakdown
            </span>
            <h2 className="text-2xl sm:text-3xl font-extrabold text-gray-900 dark:text-white">
              Plan Feature Matrix & Limitation Comparison
            </h2>
            <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
              Compare all 20 platform features, safety boundaries, and infrastructure limits across each tier.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowDetailedMatrix((prev) => !prev)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 transition-all shadow-xs shrink-0"
          >
            <span>{showDetailedMatrix ? '▴ Collapse Detailed Matrix' : '▾ Compare All 20 Features in Detail'}</span>
          </button>
        </div>

        {showDetailedMatrix && (
        <div className="space-y-4">
          {/* Interactive Category Filter Tabs */}
          <div
            role="tablist"
            aria-label="Filter feature comparison by category"
            className="flex items-center gap-1 overflow-x-auto border-b border-gray-200 dark:border-gray-800 pb-0.5"
          >
            {[
              { id: 'all', label: 'All Features (20)' },
              { id: 'core', label: 'Core Inbox' },
              { id: 'privacy', label: 'Privacy & AI' },
              { id: 'collaboration', label: 'Family & Sharing' },
              { id: 'developer', label: 'Developer & CI API' },
            ].map((tab) => {
              const selected = matrixCategory === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setMatrixCategory(tab.id as typeof matrixCategory)}
                  className={`relative px-3.5 py-2 text-xs font-bold whitespace-nowrap cursor-pointer transition-colors ${
                    selected
                      ? 'text-cyan-600 dark:text-cyan-400 border-b-2 border-cyan-500'
                      : 'text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white border-b-2 border-transparent'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div
            role="region"
            aria-label="Plan feature comparison matrix"
            tabIndex={0}
            className="overflow-x-auto rounded-2xl border border-gray-200 dark:border-gray-800 shadow-sm bg-white dark:bg-gray-900"
          >
          <table className="w-full min-w-[740px] table-fixed text-left border-collapse text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-800 bg-gray-50/90 dark:bg-gray-800/80 backdrop-blur-md sticky top-0 z-10">
                <th scope="col" className="py-4 px-4 font-bold text-gray-900 dark:text-white w-[32%]">Capability / Feature</th>
                <th scope="col" className="py-4 px-4 font-bold text-center text-gray-900 dark:text-white w-[17%]">Free / Guest</th>
                <th scope="col" className="py-4 px-4 font-bold text-center text-cyan-600 dark:text-cyan-400 w-[17%]">Personal</th>
                <th scope="col" className="py-4 px-4 font-bold text-center text-purple-600 dark:text-purple-400 w-[17%]">Plus Family</th>
                <th scope="col" className="py-4 px-4 font-bold text-center text-emerald-600 dark:text-emerald-400 w-[17%]">Pro Developer</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-800">
              {(matrixCategory === 'all' || matrixCategory === 'core') && (
              <>
              <tr className="bg-slate-50/80 dark:bg-slate-800/30">
                <td colSpan={5} className="py-2 px-4 text-[11px] font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                  Core Inbox Essentials (Included in Every Tier)
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  1-Click Copy
                  <span className="block text-2xs text-gray-500">Instant clipboard copy with toast feedback</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Audible Notifications
                  <span className="block text-2xs text-gray-500">Web Audio API chime on incoming messages</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Auto-Refresh
                  <span className="block text-2xs text-gray-500">5-second animated countdown and instant sync</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Message Deletion
                  <span className="block text-2xs text-gray-500">Individual email delete with S3 object purge</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Multi-View Modes
                  <span className="block text-2xs text-gray-500">Sanitized HTML, Plain Text, and Raw Headers</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  OTP Extraction
                  <span className="block text-2xs text-gray-500">One-time passcode parser & dedicated feed</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300">Basic Regex</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300">⭐ Smart OTP Center</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-purple-100 dark:bg-purple-900/50 text-purple-700 dark:text-purple-300">⭐ Advanced Feed</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-300">⭐ Advanced Feed</span>
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Tracking Protection
                  <span className="block text-2xs text-gray-500">0x0 and 1x1 surveillance pixel neutralization</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  SPF / DKIM / DMARC
                  <span className="block text-2xs text-gray-500">Cryptographic sender verification & alignment</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300">Basic Status</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300">Basic Status</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-purple-100 dark:bg-purple-900/50 text-purple-700 dark:text-purple-300">⭐ Full Alignment</span>
                </td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-300">⭐ MTA DNS Telemetry</span>
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  RFC 822 EML Export
                  <span className="block text-2xs text-gray-500">Download raw original .eml files for analysis</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Mobile QR Pairing
                  <span className="block text-2xs text-gray-500">15-minute tokenized pairing for phone handoff</span>
                </td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              </>
              )}
              {(matrixCategory === 'all' || matrixCategory === 'privacy') && (
              <>
              <tr className="bg-slate-50/80 dark:bg-slate-800/30">
                <td colSpan={5} className="py-2 px-4 text-[11px] font-bold uppercase tracking-wider text-cyan-700 dark:text-cyan-300">
                  Privacy Shield, Retention &amp; AI Intelligence
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Maximum Retention
                  <span className="block text-2xs text-gray-500">Mail storage duration before automatic purge</span>
                </td>
                <td className="py-3 px-4 text-center font-semibold text-gray-700 dark:text-gray-300">1 Hour (10m base)</td>
                <td className="py-3 px-4 text-center font-semibold text-blue-600 dark:text-blue-400">30 Days</td>
                <td className="py-3 px-4 text-center font-semibold text-purple-600 dark:text-purple-400">90 Days</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">90 Days (Custom SLA)</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  AI Summarization
                  <span className="block text-2xs text-gray-500">Gemini instant takeaways</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
                <td className="py-3 px-4 text-center text-emerald-600 dark:text-emerald-400 font-bold">✓ Yes</td>
              </tr>
              </>
              )}
              {(matrixCategory === 'all' || matrixCategory === 'collaboration') && (
              <>
              <tr className="bg-slate-50/80 dark:bg-slate-800/30">
                <td colSpan={5} className="py-2 px-4 text-[11px] font-bold uppercase tracking-wider text-purple-700 dark:text-purple-300">
                  Family Sharing &amp; Domains
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Secure Sharing
                  <span className="block text-2xs text-gray-500">Read-only link sharing for family and teams</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center font-semibold text-purple-600 dark:text-purple-400">7 Days Fixed</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">⚙️ 1-90 Days Configurable</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Custom Domains
                  <span className="block text-2xs text-gray-500">Clean pool &amp; private @handle on Personal+; BYO domains on Plus/Pro</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-cyan-600 dark:text-cyan-400 font-semibold">@Subdomain + Pool</td>
                <td className="py-3 px-4 text-center font-semibold text-purple-600 dark:text-purple-400">Up to 2 Domains</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">🚀 Unlimited</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Family / Team Management
                  <span className="block text-2xs text-gray-500">Shared OTP household vault &amp; multi-seat access</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">1 Solo Seat</td>
                <td className="py-3 px-4 text-center font-semibold text-purple-600 dark:text-purple-400">👨‍👩‍👧‍👦 Up to 5 Family Seats</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">🏢 Multi-Seat RBAC (Unlimited)</td>
              </tr>
              </>
              )}
              {(matrixCategory === 'all' || matrixCategory === 'developer') && (
              <>
              <tr className="bg-slate-50/80 dark:bg-slate-800/30">
                <td colSpan={5} className="py-2 px-4 text-[11px] font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                  Developer Automation, CI/CD &amp; SLA Support
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  REST API Access
                  <span className="block text-2xs text-gray-500">Programmatic API keys, rate limits &amp; waitForEmail</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ Consumer Tier</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ Consumer Tier</td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-300">🚀 High-Scale + CI wait (300/min)</span>
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Webhooks
                  <span className="block text-2xs text-gray-500">HMAC-SHA256 signed real-time push events</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">🚀 Up to 25 (Custom on quote)</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  API Analytics &amp; CI
                  <span className="block text-2xs text-gray-500">Telemetry, error codes, and Playwright/Cypress waits</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center">
                  <span className="px-2 py-0.5 rounded text-2xs font-semibold bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-300">⭐ Full CI Telemetry</span>
                </td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Customer Audit Logs
                  <span className="block text-2xs text-gray-500">Self-serve action logs and CSV/JSON export</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center text-gray-400">✕ No</td>
                <td className="py-3 px-4 text-center font-semibold text-emerald-600 dark:text-emerald-400">⭐ 90 Days + Export</td>
              </tr>
              <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40 transition-colors">
                <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">
                  Priority Support
                  <span className="block text-2xs text-gray-500">Response SLA &amp; direct technical escalation</span>
                </td>
                <td className="py-3 px-4 text-center text-gray-400">Community</td>
                <td className="py-3 px-4 text-center text-gray-500">Standard</td>
                <td className="py-3 px-4 text-center text-purple-600 dark:text-purple-400 font-semibold">Priority Family (24h)</td>
                <td className="py-3 px-4 text-center font-bold text-emerald-600 dark:text-emerald-400">🏆 VIP SLA &amp; Direct</td>
              </tr>
              </>
              )}
            </tbody>
          </table>
          </div>

          {dbPlans && dbPlans.length > 0 && (
            <div className="mt-6 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-gray-700 dark:text-gray-300">
                  Live Plan Feature Assignments
                </h4>
                <span className="text-[11px] text-gray-400">Synced with Admin Panel configuration</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
                {featuresCatalog
                  .filter((f) => matrixCategory === 'all' || f.category === matrixCategory)
                  .map((feat) => (
                    <div
                      key={feat.key}
                      className="p-2.5 rounded-xl border border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-800/30 flex items-center justify-between gap-2"
                    >
                      <span className="font-medium text-gray-800 dark:text-gray-200 truncate" title={feat.description}>
                        {feat.label}
                      </span>
                      <div className="flex items-center gap-1 shrink-0 font-mono text-[10px]">
                        {(['free', 'personal', 'plus', 'pro'] as const).map((tierKey) => (
                          <span
                            key={tierKey}
                            title={`${tierKey}: ${isFeatureLiveOnTier(tierKey, feat.key) ? 'Enabled' : 'Disabled'}`}
                            className={`px-1.5 py-0.5 rounded uppercase ${
                              isFeatureLiveOnTier(tierKey, feat.key)
                                ? 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-bold'
                                : 'bg-gray-100 dark:bg-gray-800 text-gray-400'
                            }`}
                          >
                            {tierKey[0]}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          )}
        </div>
        )}
      </div>

      {/* FAQ / Receive-Only Assurance */}
      <div className="card max-w-4xl mx-auto p-8 border-gray-200 dark:border-gray-800">
        <h2 className="text-xl font-bold text-gray-900 dark:text-white mb-4 text-center">
          Frequently Asked Questions
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs sm:text-sm text-gray-600 dark:text-gray-400">
          <div>
            <h4 className="font-semibold text-gray-900 dark:text-white mb-1">
              Can I send emails with paid plans?
            </h4>
            <p>
              <strong>No.</strong> The platform is architecturally 100% receive-only across all tiers (no outbound composition or arbitrary external relaying). Personal+ plans optionally allow passive tracker-stripped mirroring strictly to your own verified primary account email.
            </p>
          </div>
          <div>
            <h4 className="font-semibold text-gray-900 dark:text-white mb-1">
              How does billing and cancellation work?
            </h4>
            <p>
              Subscriptions are billed monthly via Stripe. You can cancel, upgrade, or downgrade anytime via the self-serve Stripe Customer Portal in your Dashboard.
            </p>
          </div>
          <div>
            <h4 className="font-semibold text-gray-900 dark:text-white mb-1">
              What happens if my subscription lapses?
            </h4>
            <p>
              Your account gracefully transitions to the Free tier. Any inboxes exceeding your new plan quota are held until expiration without loss of immediate incoming mail.
            </p>
          </div>
          <div>
            <h4 className="font-semibold text-gray-900 dark:text-white mb-1">
              Are payments secure and PCI-DSS compliant?
            </h4>
            <p>
              All payment transactions are processed directly by Stripe on their secure checkout pages. We never touch, process, or store raw card numbers.
            </p>
          </div>
        </div>
      </div>

      <ProPlanRequestModal
        key={user?.email || 'guest'}
        isOpen={showProRequestModal}
        onClose={() => setShowProRequestModal(false)}
        defaultEmail={user?.email || ''}
        defaultName={user?.display_name || (user?.email ? user.email.split('@')[0] : '')}
      />
    </div>
  );
};
