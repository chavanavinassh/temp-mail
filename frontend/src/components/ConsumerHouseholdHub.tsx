import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { userApi } from '../api';
import { hasPlanFeature } from '../utils/planFeatures';

interface ConsumerHouseholdHubProps {
  planName?: string;
  features?: Record<string, boolean>;
  onNavigatePricing?: () => void;
}

export const ConsumerHouseholdHub: React.FC<ConsumerHouseholdHubProps> = ({
  planName = 'free',
  features,
  onNavigatePricing,
}) => {
  const queryClient = useQueryClient();
  const planCtx = { plan_name: planName, features };
  const hasWhereUsed = hasPlanFeature(planCtx, 'where_used_ledger');
  const hasRules = hasPlanFeature(planCtx, 'inbound_rules_lite');
  const hasHouseholdCards = hasPlanFeature(planCtx, 'household_cards');
  const hasSharedFolders = hasPlanFeature(planCtx, 'shared_folders');
  const hasChatBridges = hasPlanFeature(planCtx, 'chat_bridges');
  const hasDigest = hasPlanFeature(planCtx, 'newsletter_digest');
  const hasAttSearch = hasPlanFeature(planCtx, 'attachment_text_index');
  const hasSmsBridge = hasPlanFeature(planCtx, 'sms_otp_bridge');
  const isPersonalOrAbove = hasWhereUsed || hasRules;
  const isPlusOrAbove = hasHouseholdCards || hasSharedFolders || hasChatBridges || hasDigest || hasAttSearch || hasSmsBridge;

  const [ruleName, setRuleName] = useState('');
  const [ruleField, setRuleField] = useState<'from' | 'subject' | 'to'>('from');
  const [ruleValue, setRuleValue] = useState('');
  const [ruleAction, setRuleAction] = useState<'auto_tag' | 'mute_push' | 'auto_drop'>('auto_tag');
  const [ruleTag, setRuleTag] = useState('receipts');

  const [folderName, setFolderName] = useState('');
  const [bridgeProvider, setBridgeProvider] = useState<'telegram' | 'discord' | 'slack'>('discord');
  const [bridgeLabel, setBridgeLabel] = useState('');
  const [bridgeUrl, setBridgeUrl] = useState('');
  const [bridgeRedact, setBridgeRedact] = useState(true);

  const [smsName, setSmsName] = useState('');
  const [createdSmsUrl, setCreatedSmsUrl] = useState<string | null>(null);
  const [attSearch, setAttSearch] = useState('');

  const { data: whereUsed = [] } = useQuery({
    queryKey: ['whereUsed'],
    queryFn: () => userApi.getWhereUsed().then((r) => r.data),
    enabled: hasWhereUsed,
  });

  const { data: rules = [] } = useQuery({
    queryKey: ['inboundRules'],
    queryFn: () => userApi.listRules().then((r) => r.data),
    enabled: hasRules,
  });

  const { data: householdCards } = useQuery({
    queryKey: ['householdCards'],
    queryFn: () => userApi.getHouseholdCards().then((r) => r.data),
    enabled: hasHouseholdCards,
  });

  const { data: folders = [] } = useQuery({
    queryKey: ['familyFolders'],
    queryFn: () => userApi.listFolders().then((r) => r.data),
    enabled: hasSharedFolders,
  });

  const { data: chatBridges = [] } = useQuery({
    queryKey: ['chatBridges'],
    queryFn: () => userApi.listChatBridges().then((r) => r.data),
    enabled: hasChatBridges,
  });

  const { data: digest } = useQuery({
    queryKey: ['newsletterDigest'],
    queryFn: () => userApi.getNewsletterDigest().then((r) => r.data),
    enabled: hasDigest,
  });

  const { data: smsBridges = [] } = useQuery({
    queryKey: ['smsBridges'],
    queryFn: () => userApi.listSmsBridges().then((r) => r.data),
    enabled: hasSmsBridge,
  });

  const { data: attResults = [] } = useQuery({
    queryKey: ['searchAttachments', attSearch],
    queryFn: () => userApi.searchAttachments(attSearch).then((r) => r.data),
    enabled: hasAttSearch && attSearch.trim().length > 1,
  });

  const muteMerchantMutation = useMutation({
    mutationFn: ({ id, isMuted }: { id: string; isMuted: boolean }) =>
      userApi.muteWhereUsed(id, isMuted),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['whereUsed'] }),
  });

  const createRuleMutation = useMutation({
    mutationFn: () =>
      userApi.createRule({
        name: ruleName.trim(),
        match_field: ruleField,
        match_value: ruleValue.trim(),
        action: ruleAction,
        action_tag: ruleAction === 'auto_tag' ? ruleTag.trim() : undefined,
      }),
    onSuccess: () => {
      setRuleName('');
      setRuleValue('');
      queryClient.invalidateQueries({ queryKey: ['inboundRules'] });
    },
  });

  const createFolderMutation = useMutation({
    mutationFn: () => userApi.createFolder({ name: folderName.trim(), is_shared: true }),
    onSuccess: () => {
      setFolderName('');
      queryClient.invalidateQueries({ queryKey: ['familyFolders'] });
    },
  });

  const createBridgeMutation = useMutation({
    mutationFn: () =>
      userApi.createChatBridge({
        provider: bridgeProvider,
        label: bridgeLabel.trim(),
        webhook_url: bridgeUrl.trim(),
        redact_sensitive: bridgeRedact,
      }),
    onSuccess: () => {
      setBridgeLabel('');
      setBridgeUrl('');
      queryClient.invalidateQueries({ queryKey: ['chatBridges'] });
    },
  });

  const createSmsMutation = useMutation({
    mutationFn: () => userApi.createSmsBridge(smsName.trim()).then((r) => r.data),
    onSuccess: (data) => {
      setSmsName('');
      setCreatedSmsUrl(data.ingest_path);
      queryClient.invalidateQueries({ queryKey: ['smsBridges'] });
    },
  });

  if (!isPersonalOrAbove) {
    return (
      <div className="card p-8 text-center space-y-3">
        <div className="text-3xl">🏠</div>
        <h2 className="text-lg font-bold text-slate-900 dark:text-white">
          Consumer Vault, Rules & Household Hub
        </h2>
        <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 max-w-lg mx-auto">
          Upgrade to <strong>Personal</strong> for Site-to-Alias Ledger, Receipt Pinning & Inbound Rules Lite, or{' '}
          <strong>Plus Family</strong> for Shared Household Folders, Receipt/Trial Cards, Calm Newsletter Digest & Chat Bridges.
        </p>
        {onNavigatePricing && (
          <button onClick={onNavigatePricing} className="btn-primary text-xs px-5 py-2.5">
            Compare Plans →
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Personal+: Site-to-Alias Where Used Ledger & Inbound Rules Lite */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              🧭 Site-to-Alias (&ldquo;Where Used&rdquo;) Ledger
            </h3>
            <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950 text-cyan-700 dark:text-cyan-300">
              Personal+
            </span>
          </div>
          {whereUsed.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Inbound senders and merchant domains appear here automatically as mail arrives.
            </p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {whereUsed.map((entry) => (
                <div
                  key={entry.id}
                  className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-900 dark:text-white truncate">
                      {entry.service_name} ({entry.sender_domain})
                    </div>
                    <div className="font-mono text-[11px] text-slate-500 truncate">
                      {entry.alias_address} · {entry.message_count} msg(s)
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => muteMerchantMutation.mutate({ id: entry.id, isMuted: !entry.is_muted })}
                    className={`btn-secondary text-[11px] px-2.5 py-1 shrink-0 ${
                      entry.is_muted ? 'text-amber-600 dark:text-amber-400' : ''
                    }`}
                  >
                    {entry.is_muted ? '🔇 Muted' : '🔕 Mute'}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              ⚡ Personal Inbound Rules Lite
            </h3>
            <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950 text-cyan-700 dark:text-cyan-300">
              Personal+
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <input
              type="text"
              value={ruleName}
              onChange={(e) => setRuleName(e.target.value)}
              placeholder="Rule name (e.g. Receipt tag)"
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={ruleField}
              onChange={(e) => setRuleField(e.target.value as 'from' | 'subject' | 'to')}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="from">From contains</option>
              <option value="subject">Subject contains</option>
              <option value="to">Alias contains</option>
            </select>
            <input
              type="text"
              value={ruleValue}
              onChange={(e) => setRuleValue(e.target.value)}
              placeholder="Match text (e.g. amazon)"
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={ruleAction}
              onChange={(e) => setRuleAction(e.target.value as 'auto_tag' | 'mute_push' | 'auto_drop')}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="auto_tag">Auto Tag</option>
              <option value="mute_push">Mute Push</option>
              <option value="auto_drop">Auto Drop</option>
            </select>
            {ruleAction === 'auto_tag' && (
              <input
                type="text"
                value={ruleTag}
                onChange={(e) => setRuleTag(e.target.value)}
                placeholder="Tag name"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 col-span-2"
              />
            )}
          </div>
          <button
            type="button"
            disabled={!ruleName.trim() || !ruleValue.trim() || createRuleMutation.isPending}
            onClick={() => createRuleMutation.mutate()}
            className="btn-primary text-xs px-3 py-1.5"
          >
            + Add Rule
          </button>
          <div className="space-y-1.5">
            {rules.map((r) => (
              <div key={r.id} className="flex items-center justify-between text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <span>
                  <strong>{r.name}</strong>: {r.match_field} &ldquo;{r.match_value}&rdquo; → {r.action}
                  {r.action_tag ? ` (#${r.action_tag})` : ''}
                </span>
                <button
                  type="button"
                  onClick={() => userApi.deleteRule(r.id).then(() => queryClient.invalidateQueries({ queryKey: ['inboundRules'] }))}
                  className="text-red-500 hover:underline text-[11px]"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Plus Family+: Household Cards, Shared Folders, Calm Digest, Chat Bridges, Attachment Search, SMS Bridge */}
      {isPlusOrAbove ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <section className="card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                🧾 Household Receipt, Package & Trial Cards
              </h3>
              <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300">
                Plus Family+
              </span>
            </div>
            <div className="space-y-2 text-xs">
              {(householdCards?.receipts || []).slice(0, 4).map((r) => (
                <div key={r.message_id} className="p-2.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800">
                  🧾 <strong>{r.merchant}</strong> · {r.currency} {r.amount} {r.order_id ? `· #${r.order_id}` : ''}
                </div>
              ))}
              {(householdCards?.packages || []).slice(0, 4).map((p) => (
                <div key={p.message_id} className="p-2.5 rounded-xl bg-cyan-50/70 dark:bg-cyan-950/30 border border-cyan-200 dark:border-cyan-800">
                  📦 <strong>{p.merchant}</strong> {p.tracking_number ? `· Tracking ${p.tracking_number}` : ''}
                </div>
              ))}
              {(householdCards?.subscription_trials || []).slice(0, 4).map((t) => (
                <div key={t.message_id} className="p-2.5 rounded-xl bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800">
                  ⏰ <strong>{t.service}</strong> · {t.reminder}
                </div>
              ))}
              {!(householdCards?.receipts?.length || householdCards?.packages?.length || householdCards?.subscription_trials?.length) && (
                <p className="text-xs text-slate-500">Order receipts, parcel alerts, and trial countdowns will appear automatically.</p>
              )}
            </div>
          </section>

          <section className="card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              📂 Shared Family Folders & Calm Newsletter Digest
            </h3>
            <div className="flex gap-2">
              <input
                type="text"
                value={folderName}
                onChange={(e) => setFolderName(e.target.value)}
                placeholder="Folder name (Bills, Travel, School)"
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
              />
              <button
                type="button"
                disabled={!folderName.trim() || createFolderMutation.isPending}
                onClick={() => createFolderMutation.mutate()}
                className="btn-primary text-xs px-3 py-1.5"
              >
                + Folder
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {folders.map((f) => (
                <span key={f.id} className="px-2.5 py-1 rounded-full bg-purple-100 dark:bg-purple-950/60 text-purple-800 dark:text-purple-200 text-xs font-semibold">
                  {f.icon} {f.name}
                </span>
              ))}
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-xs space-y-1">
              <div className="font-semibold text-slate-800 dark:text-slate-200">
                📰 Calm Newsletter Digest: {digest?.total_newsletters ?? 0} promo emails · {digest?.total_trackers_blocked ?? 0} spy pixels blocked
              </div>
              <input
                type="text"
                value={attSearch}
                onChange={(e) => setAttSearch(e.target.value)}
                placeholder="Search extracted PDF & attachment text…"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs mt-2"
              />
              {attResults.map((a) => (
                <div key={a.attachment_id} className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50 text-[11px]">
                  📎 <strong>{a.filename}</strong>: {a.snippet}
                </div>
              ))}
            </div>
          </section>

          <section className="card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              💬 One-Way Family Chat Alert Bridges
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <select
                value={bridgeProvider}
                onChange={(e) => setBridgeProvider(e.target.value as 'telegram' | 'discord' | 'slack')}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="discord">Discord</option>
                <option value="slack">Slack</option>
                <option value="telegram">Telegram Webhook</option>
              </select>
              <input
                type="text"
                value={bridgeLabel}
                onChange={(e) => setBridgeLabel(e.target.value)}
                placeholder="Channel label"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <input
                type="url"
                value={bridgeUrl}
                onChange={(e) => setBridgeUrl(e.target.value)}
                placeholder="https://discord.com/api/webhooks/..."
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 col-span-2"
              />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <input type="checkbox" checked={bridgeRedact} onChange={(e) => setBridgeRedact(e.target.checked)} />
              Redact sender &amp; email body in chat channel alerts
            </label>
            <button
              type="button"
              disabled={!bridgeLabel.trim() || !bridgeUrl.trim() || createBridgeMutation.isPending}
              onClick={() => createBridgeMutation.mutate()}
              className="btn-primary text-xs px-3 py-1.5"
            >
              + Add Chat Bridge
            </button>
            {chatBridges.map((b) => (
              <div key={b.id} className="text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50 flex justify-between">
                <span>[{b.provider}] {b.label} {b.redact_sensitive ? '(Redacted)' : ''}</span>
                <button
                  type="button"
                  onClick={() => userApi.deleteChatBridge(b.id).then(() => queryClient.invalidateQueries({ queryKey: ['chatBridges'] }))}
                  className="text-red-500 text-[11px]"
                >
                  Remove
                </button>
              </div>
            ))}
          </section>

          <section className="card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              📱 Bring-Your-Own SMS-Webhook Bridge
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Route your own Android SMS forwarder or Twilio webhook into your Shared Family OTP Vault.
            </p>
            <div className="flex gap-2">
              <input
                type="text"
                value={smsName}
                onChange={(e) => setSmsName(e.target.value)}
                placeholder="Device name (e.g. Home Tablet)"
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
              />
              <button
                type="button"
                disabled={!smsName.trim() || createSmsMutation.isPending}
                onClick={() => createSmsMutation.mutate()}
                className="btn-primary text-xs px-3 py-1.5"
              >
                Generate URL
              </button>
            </div>
            {createdSmsUrl && (
              <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 font-mono text-[11px] break-all">
                POST {createdSmsUrl}
              </div>
            )}
            {smsBridges.map((s) => (
              <div key={s.id} className="text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50 flex justify-between">
                <span>{s.name} ({s.bridge_prefix}…)</span>
                <button
                  type="button"
                  onClick={() => userApi.deleteSmsBridge(s.id).then(() => queryClient.invalidateQueries({ queryKey: ['smsBridges'] }))}
                  className="text-red-500 text-[11px]"
                >
                  Revoke
                </button>
              </div>
            ))}
          </section>
        </div>
      ) : (
        <div className="card p-5 border-purple-300/60 dark:border-purple-700/60 flex items-center justify-between gap-4">
          <div className="text-xs">
            <strong className="text-slate-900 dark:text-white">Unlock Plus Family Household Suite:</strong>{' '}
            Shared Family Folders, PIN-Locked Share Links, Receipt/Trial Cards, Calm Newsletter Digest &amp; Chat/SMS Bridges.
          </div>
          {onNavigatePricing && (
            <button onClick={onNavigatePricing} className="btn-primary text-xs px-3.5 py-1.5 shrink-0">
              Upgrade Plus
            </button>
          )}
        </div>
      )}
    </div>
  );
};
