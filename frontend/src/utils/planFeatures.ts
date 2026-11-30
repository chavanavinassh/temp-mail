import type { PlanTier } from '../features/billing/types';
import type { UserUsageResponse } from '../features/auth/types';

export interface FeatureCatalogItem {
  key: string;
  label: string;
  description: string;
  category: 'core' | 'privacy' | 'collaboration' | 'developer';
  default_plans: string[];
  linked_column?: string;
}

export interface LimitCatalogItem {
  key: string;
  label: string;
  description: string;
  category: 'core' | 'privacy' | 'collaboration' | 'developer';
  min: number;
  allow_unlimited: boolean;
  default_by_plan: Record<string, number>;
}

export const DEFAULT_FEATURE_CATALOG: FeatureCatalogItem[] = [
  { key: 'masked_alias', label: 'Opaque +mask Alias', description: 'Generate handle+m_<token> masked sub-addresses', category: 'core', default_plans: ['free', 'personal', 'plus', 'pro'] },
  { key: 'link_safety_pill', label: 'Link-Safety & Auth Trust Pill', description: 'Passive inbound link & sender trust inspection', category: 'core', default_plans: ['free', 'personal', 'plus', 'pro'] },
  { key: 'qr_pairing', label: 'Mobile QR Pairing', description: 'Generate short-lived QR handoff tokens for mobile', category: 'core', default_plans: ['free', 'personal', 'plus', 'pro'] },
  { key: 'grace_vault_recovery', label: 'Save / 24h Grace Vault Recovery', description: 'Claim active or expired Grace Vault guest inboxes', category: 'core', default_plans: ['personal', 'plus', 'pro'] },

  { key: 'custom_alias', label: 'Custom Handles (handle@domain)', description: 'Choose custom local-part usernames', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'clean_domain_pool', label: 'Clean Consumer Domain Pool', description: 'Access non-blocked rotating consumer domains', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'private_subdomain', label: 'Private Wildcard Subdomain (*@handle)', description: 'Auto-spawn aliases on inbound mail', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'inbox_kill_switch', label: 'Per-Inbox Pause Kill-Switch', description: 'Reject incoming mail immediately on paused inboxes', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'otp_center', label: 'Dedicated Smart OTP Center', description: 'Unified cross-inbox Smart OTP verification feed', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'owner_self_forward', label: 'Tracker-Free Self-Forwarding', description: 'Forward stripped emails strictly to verified owner email', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'where_used_ledger', label: 'Site-to-Alias ("Where Used") Ledger', description: 'Auto-catalog merchant domains per alias with mute', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'pinned_receipts', label: 'Pinned Receipts (TTL Exempt)', description: 'Protect pinned receipts/warranties from expiry purge', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'sandboxed_preview', label: 'Sandboxed PDF & Image Preview', description: 'Safe inline preview with nosniff & script sandbox', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },
  { key: 'inbound_rules_lite', label: 'Inbound Rules Lite', description: 'Auto-tag, mute push, or auto-drop rules on arrival', category: 'privacy', default_plans: ['personal', 'plus', 'pro'] },

  { key: 'custom_domains', label: 'Custom Domains (MX / TXT)', description: 'Verify and receive mail on custom domains', category: 'collaboration', default_plans: ['plus', 'pro'], linked_column: 'custom_domain_access' },
  { key: 'team_collaboration', label: 'Family / Team Seats & Vault', description: 'Invite collaborators and share OTP feeds & inboxes', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'org_rbac', label: 'Team RBAC Roles (Admin / Member / Viewer)', description: 'Assign admin, member, and viewer permissions per seat', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'shared_folders', label: 'Member-Scoped Shared Folders', description: 'Shared vs private household inbox folders', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'share_links', label: 'Read-Only Share Links (+ PIN Lock)', description: 'Shareable read-only URLs with optional passcode', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'share_links_configurable', label: 'Configurable 1–90d Share Expiry', description: 'Set custom 1–90 day expiration on share links', category: 'collaboration', default_plans: ['pro'], linked_column: 'secure_sharing_configurable' },
  { key: 'ai_summarizer', label: 'AI Email Summarizer', description: 'On-demand AI bullet-point message summaries', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'custom_tags', label: 'Custom Message Tags', description: 'Apply and filter custom labels on messages', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'email_intelligence', label: 'Email Intelligence & Phishing Analytics', description: 'Sender telemetry, SPF/DKIM/DMARC & threat stats', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'household_cards', label: 'Household Receipt, Package & Trial Cards', description: 'Structured merchant receipts, parcel & trial cards', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'chat_bridges', label: 'One-Way Chat Alert Bridges', description: 'Telegram, Discord, and Slack inbound notifications', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'newsletter_digest', label: 'Calm Newsletter Digest & Clean Reader', description: 'Tracker-counted digest & high-contrast clean reader', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'attachment_text_index', label: 'Attachment OCR & Text Search', description: 'Index & full-text search inside PDF/text attachments', category: 'collaboration', default_plans: ['plus', 'pro'] },
  { key: 'sms_otp_bridge', label: 'BYO SMS-Webhook OTP Bridge', description: 'Mirror SMS OTP forwarders into Shared OTP Vault', category: 'collaboration', default_plans: ['plus', 'pro'] },

  { key: 'rest_api', label: 'REST API & X-API-Key Automation', description: 'Programmatic REST API & API keys', category: 'developer', default_plans: ['pro'], linked_column: 'api_access' },
  { key: 'webhooks', label: 'HMAC Webhooks & Live Redelivery', description: 'Signed HTTP callbacks with delivery replay', category: 'developer', default_plans: ['pro'], linked_column: 'webhook_access' },
  { key: 'ci_wait_for_email', label: 'CI waitForEmail & Field Projection', description: 'Long-poll waits with tag_prefix & ?fields=', category: 'developer', default_plans: ['pro'] },
  { key: 'synthetic_inject', label: 'Synthetic CI Email Injection', description: 'Inject deterministic synthetic test emails via API', category: 'developer', default_plans: ['pro'] },
  { key: 'regex_matcher', label: 'Server-Side Regex Body Matcher', description: 'HTML-entity-decoded regex assertion endpoint', category: 'developer', default_plans: ['pro'] },
  { key: 'json_extractors', label: 'Structured JSON Schema Extractors', description: 'Named reusable field extraction schemas', category: 'developer', default_plans: ['pro'] },
  { key: 'qa_audit', label: 'Inbound HTML/CSS & A11y QA Audit', description: 'HTML/CSS, ADA/EAA, token & header inspection API', category: 'developer', default_plans: ['pro'] },
  { key: 'qa_portals', label: 'White-Label Multi-Inbox QA Portals', description: 'Branded multi-inbox read-only QA hubs', category: 'developer', default_plans: ['pro'] },
  { key: 'staging_sink', label: 'Isolated Staging SMTP Capture Sink', description: 'Receive-only local/staging SMTP capture endpoint', category: 'developer', default_plans: ['pro'] },
  { key: 'org_firehose_ws', label: 'Org Firehose WebSocket Stream', description: 'Real-time WebSocket stream across org inboxes', category: 'developer', default_plans: ['pro'] },
  { key: 'audit_logs_export', label: 'Customer Audit Logs & JSON Export', description: 'Self-serve action log & compliance JSON export', category: 'developer', default_plans: ['pro'] },
  { key: 'priority_support', label: 'Priority / VIP Support Desk', description: 'Priority family & 1h VIP escalation desk', category: 'developer', default_plans: ['plus', 'pro'], linked_column: 'priority_support' },
];

export function defaultFeaturesForTier(planName?: string): Record<string, boolean> {
  const norm = (planName || 'free').toLowerCase();
  const out: Record<string, boolean> = {};
  for (const item of DEFAULT_FEATURE_CATALOG) {
    out[item.key] = item.default_plans.includes(norm);
  }
  return out;
}

export function resolvePlanFeatureMap(
  planOrUsage?: Partial<PlanTier> | Partial<UserUsageResponse> | { name?: string; plan_name?: string; features?: Record<string, boolean> } | null
): Record<string, boolean> {
  const planName =
    (planOrUsage && 'plan_name' in planOrUsage && planOrUsage.plan_name) ||
    (planOrUsage && 'name' in planOrUsage && planOrUsage.name) ||
    'free';
  const base = defaultFeaturesForTier(planName);
  const explicit = planOrUsage && 'features' in planOrUsage ? planOrUsage.features : undefined;
  if (explicit && typeof explicit === 'object') {
    for (const [k, v] of Object.entries(explicit)) {
      if (typeof v === 'boolean') base[k] = v;
    }
  }
  return base;
}

export const PLAN_DISPLAY_NAMES: Record<string, string> = {
  free: 'Free Plan',
  personal: 'Personal Plan',
  plus: 'Plus Family Plan',
  pro: 'Pro Developer Plan',
};

export function formatPlanDisplayName(planName?: string | null, overrideDisplayName?: string | null): string {
  if (overrideDisplayName && overrideDisplayName.trim()) {
    const trimmed = overrideDisplayName.trim();
    if (trimmed === 'Plus Plan') return 'Plus Family Plan';
    if (trimmed === 'Pro Plan') return 'Pro Developer Plan';
    return trimmed;
  }
  const norm = (planName || 'free').toLowerCase().trim();
  return PLAN_DISPLAY_NAMES[norm] || `${norm.charAt(0).toUpperCase() + norm.slice(1)} Plan`;
}

export function hasPlanFeature(
  planOrUsage: Parameters<typeof resolvePlanFeatureMap>[0] | string,
  featureKey: string
): boolean {
  if (typeof planOrUsage === 'string') {
    return Boolean(defaultFeaturesForTier(planOrUsage)[featureKey]);
  }
  return Boolean(resolvePlanFeatureMap(planOrUsage)[featureKey]);
}

export const DEFAULT_LIMIT_CATALOG: LimitCatalogItem[] = [
  { key: 'grace_vault_hours', label: 'Grace Vault Recovery Window (Hours)', description: 'Hours expired Free guest inboxes stay frozen (0 disables freeze)', category: 'core', min: 0, allow_unlimited: false, default_by_plan: { free: 24, personal: 24, plus: 24, pro: 24 } },
  { key: 'qr_pair_ttl_minutes', label: 'Mobile QR Pair Token TTL (Minutes)', description: 'Minutes mobile QR handoff pairing tokens remain valid', category: 'core', min: 1, allow_unlimited: false, default_by_plan: { free: 15, personal: 15, plus: 15, pro: 15 } },
  { key: 'extend_step_minutes', label: 'Inbox Extend Increment (Minutes)', description: 'Minutes added per Extend action (10m Free, 10080=7d, 20160=14d)', category: 'core', min: 1, allow_unlimited: false, default_by_plan: { free: 10, personal: 10080, plus: 20160, pro: 20160 } },
  { key: 'extend_max_minutes', label: 'Max Extended Lifetime Ceiling (Minutes)', description: 'Max ceiling from now when extending (60=1h Free, 43200=30d, 129600=90d)', category: 'core', min: 1, allow_unlimited: false, default_by_plan: { free: 60, personal: 43200, plus: 129600, pro: 129600 } },
  { key: 'share_link_max_days', label: 'Max Share Link Lifetime (Days)', description: 'Maximum read-only share link days (0 disabled)', category: 'collaboration', min: 0, allow_unlimited: false, default_by_plan: { free: 0, personal: 0, plus: 7, pro: 90 } },
  { key: 'max_inbound_rules', label: 'Max Inbound Triage Rules', description: 'Max automated auto_tag/mute/drop rules (-1 unlimited)', category: 'privacy', min: -1, allow_unlimited: true, default_by_plan: { free: 0, personal: 25, plus: 100, pro: -1 } },
  { key: 'max_shared_folders', label: 'Max Shared Folders', description: 'Max member-scoped shared collections (-1 unlimited)', category: 'collaboration', min: -1, allow_unlimited: true, default_by_plan: { free: 0, personal: 0, plus: 25, pro: -1 } },
  { key: 'max_chat_bridges', label: 'Max Chat Alert Bridges', description: 'Max Telegram/Discord/Slack alert webhooks (-1 unlimited)', category: 'collaboration', min: -1, allow_unlimited: true, default_by_plan: { free: 0, personal: 0, plus: 10, pro: -1 } },
  { key: 'max_api_keys', label: 'Max Active API Keys', description: 'Max concurrent X-API-Key credentials (-1 unlimited)', category: 'developer', min: -1, allow_unlimited: true, default_by_plan: { free: 0, personal: 0, plus: 0, pro: 50 } },
  { key: 'max_webhooks', label: 'Max Active Webhooks', description: 'Max concurrent HMAC webhook endpoints (-1 unlimited)', category: 'developer', min: -1, allow_unlimited: true, default_by_plan: { free: 0, personal: 0, plus: 0, pro: 25 } },
];

export function defaultLimitsForTier(planName?: string): Record<string, number> {
  const norm = (planName || 'free').toLowerCase();
  const out: Record<string, number> = {};
  for (const item of DEFAULT_LIMIT_CATALOG) {
    out[item.key] = item.default_by_plan[norm] ?? 0;
  }
  return out;
}

export function resolvePlanLimitMap(
  planOrUsage?: Partial<PlanTier> | Partial<UserUsageResponse> | { name?: string; plan_name?: string; feature_limits?: Record<string, number> } | null
): Record<string, number> {
  const planName =
    (planOrUsage && 'plan_name' in planOrUsage && planOrUsage.plan_name) ||
    (planOrUsage && 'name' in planOrUsage && planOrUsage.name) ||
    'free';
  const base = defaultLimitsForTier(planName);
  const explicit = planOrUsage && 'feature_limits' in planOrUsage ? planOrUsage.feature_limits : undefined;
  if (explicit && typeof explicit === 'object') {
    for (const [k, v] of Object.entries(explicit)) {
      if (typeof v === 'number' && !Number.isNaN(v)) base[k] = v;
    }
  }
  return base;
}

export function getPlanLimit(
  planOrUsage: Parameters<typeof resolvePlanLimitMap>[0] | string,
  limitKey: string
): number {
  if (typeof planOrUsage === 'string') {
    return defaultLimitsForTier(planOrUsage)[limitKey] ?? 0;
  }
  return resolvePlanLimitMap(planOrUsage)[limitKey] ?? 0;
}
