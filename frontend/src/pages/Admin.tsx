import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { adminApi } from '../features/admin/api';
import {
  DEFAULT_FEATURE_CATALOG,
  DEFAULT_LIMIT_CATALOG,
  defaultFeaturesForTier,
  defaultLimitsForTier,
  formatPlanDisplayName,
  resolvePlanFeatureMap,
  resolvePlanLimitMap,
  type FeatureCatalogItem,
  type LimitCatalogItem,
} from '../utils/planFeatures';
import type {
  AdminAbuseReportItem,
  AdminApiKeyItem,
  AdminAuditLogItem,
  AdminDashboardStats,
  AdminDomainItem,
  AdminEmailFailureItem,
  AdminInboxSummary,
  AdminMailServerHealth,
  AdminPlanItem,
  AdminPlanUpdate,
  AdminSecurityEventItem,
  AdminStorageStats,
  AdminSystemSettingItem,
  AdminUserSummary,
} from '../features/admin/types';

type AdminTab =
  | 'dashboard'
  | 'domains'
  | 'mail_server'
  | 'inboxes'
  | 'users'
  | 'plans'
  | 'api_keys'
  | 'abuse'
  | 'failures'
  | 'storage'
  | 'settings'
  | 'audit';

interface AdminProps {
  onNavigateHome: () => void;
}

export default function Admin({ onNavigateHome }: AdminProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<AdminTab>('dashboard');
  const [notification, setNotification] = useState<string | null>(null);

  // Search & Filter states
  const [inboxSearch, setInboxSearch] = useState('');
  const [userSearch, setUserSearch] = useState('');
  const [newDomainInput, setNewDomainInput] = useState('');
  const [isSystemDomain, setIsSystemDomain] = useState(true);
  const [newDomainCleanPool, setNewDomainCleanPool] = useState(false);
  const [newDomainPlans, setNewDomainPlans] = useState<string[]>(['free', 'personal', 'plus', 'pro']);
  const [showDomainModal, setShowDomainModal] = useState(false);
  const [auditActionFilter, setAuditActionFilter] = useState('');
  const [editingPlan, setEditingPlan] = useState<AdminPlanItem | null>(null);
  const [planForm, setPlanForm] = useState<AdminPlanUpdate>({});

  const showToast = (msg: string) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 4000);
  };

  // --- QUERIES ---

  const { data: dashboardStats, isLoading: loadingDashboard } = useQuery<AdminDashboardStats>({
    queryKey: ['adminDashboard'],
    queryFn: async () => (await adminApi.getDashboard()).data,
    enabled: activeTab === 'dashboard',
  });

  const { data: domains, isLoading: loadingDomains } = useQuery<AdminDomainItem[]>({
    queryKey: ['adminDomains'],
    queryFn: async () => (await adminApi.getDomains()).data,
    enabled: activeTab === 'domains',
  });

  const { data: mailHealth, isLoading: loadingMailHealth } = useQuery<AdminMailServerHealth>({
    queryKey: ['adminMailHealth'],
    queryFn: async () => (await adminApi.getMailServerHealth()).data,
    enabled: activeTab === 'mail_server',
  });

  const { data: inboxes, isLoading: loadingInboxes } = useQuery<AdminInboxSummary[]>({
    queryKey: ['adminInboxes', inboxSearch],
    queryFn: async () => (await adminApi.getInboxes(inboxSearch)).data,
    enabled: activeTab === 'inboxes',
  });

  const { data: users, isLoading: loadingUsers } = useQuery<AdminUserSummary[]>({
    queryKey: ['adminUsers', userSearch],
    queryFn: async () => (await adminApi.getUsers(userSearch)).data,
    enabled: activeTab === 'users',
  });

  const { data: plans, isLoading: loadingPlans } = useQuery<AdminPlanItem[]>({
    queryKey: ['adminPlans'],
    queryFn: async () => (await adminApi.getPlans()).data,
    enabled: activeTab === 'plans' || activeTab === 'domains',
  });

  const { data: featuresCatalog = DEFAULT_FEATURE_CATALOG } = useQuery<FeatureCatalogItem[]>({
    queryKey: ['adminFeaturesCatalog'],
    queryFn: async () =>
      adminApi.getFeaturesCatalog
        ? (await adminApi.getFeaturesCatalog()).data as FeatureCatalogItem[]
        : DEFAULT_FEATURE_CATALOG,
    enabled: activeTab === 'plans',
  });

  const { data: limitsCatalog = DEFAULT_LIMIT_CATALOG } = useQuery<LimitCatalogItem[]>({
    queryKey: ['adminLimitsCatalog'],
    queryFn: async () =>
      adminApi.getLimitsCatalog
        ? (await adminApi.getLimitsCatalog()).data as LimitCatalogItem[]
        : DEFAULT_LIMIT_CATALOG,
    enabled: activeTab === 'plans',
  });

  const { data: apiKeys, isLoading: loadingApiKeys } = useQuery<AdminApiKeyItem[]>({
    queryKey: ['adminApiKeys'],
    queryFn: async () => (await adminApi.getApiKeys()).data,
    enabled: activeTab === 'api_keys',
  });

  const { data: abuseReports, isLoading: loadingAbuse } = useQuery<AdminAbuseReportItem[]>({
    queryKey: ['adminAbuseReports'],
    queryFn: async () => (await adminApi.getAbuseReports()).data,
    enabled: activeTab === 'abuse',
  });

  const { data: securityEvents } = useQuery<AdminSecurityEventItem[]>({
    queryKey: ['adminSecurityEvents'],
    queryFn: async () => (await adminApi.getSecurityEvents(25)).data,
    enabled: activeTab === 'abuse',
  });

  const { data: failures, isLoading: loadingFailures } = useQuery<AdminEmailFailureItem[]>({
    queryKey: ['adminEmailFailures'],
    queryFn: async () => (await adminApi.getEmailFailures()).data,
    enabled: activeTab === 'failures',
  });

  const { data: storageStats, isLoading: loadingStorage } = useQuery<AdminStorageStats>({
    queryKey: ['adminStorage'],
    queryFn: async () => (await adminApi.getStorageStats()).data,
    enabled: activeTab === 'storage',
  });

  const { data: settings, isLoading: loadingSettings } = useQuery<AdminSystemSettingItem[]>({
    queryKey: ['adminSettings'],
    queryFn: async () => (await adminApi.getSettings()).data,
    enabled: activeTab === 'settings',
  });

  const { data: auditLogs, isLoading: loadingAudit } = useQuery<AdminAuditLogItem[]>({
    queryKey: ['adminAuditLogs', auditActionFilter],
    queryFn: async () => (await adminApi.getAuditLogs(auditActionFilter)).data,
    enabled: activeTab === 'audit',
  });

  // --- MUTATIONS ---

  const createDomainMutation = useMutation({
    mutationFn: (data: {
      domain: string;
      is_system: boolean;
      is_clean_pool: boolean;
      allowed_plans: string[];
    }) => adminApi.createDomain(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminDomains'] });
      queryClient.invalidateQueries({ queryKey: ['privacyShield'] });
      queryClient.invalidateQueries({ queryKey: ['publicDomains'] });
      setShowDomainModal(false);
      setNewDomainInput('');
      setNewDomainCleanPool(false);
      setNewDomainPlans(['free', 'personal', 'plus', 'pro']);
      showToast('Domain registered and assigned to selected plans.');
    },
    onError: (err: any) => {
      showToast(`Error: ${err?.response?.data?.detail || 'Failed to create domain'}`);
    },
  });

  const updateDomainMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Record<string, unknown> }) =>
      adminApi.updateDomain(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminDomains'] });
      queryClient.invalidateQueries({ queryKey: ['privacyShield'] });
      queryClient.invalidateQueries({ queryKey: ['publicDomains'] });
      showToast('Domain configuration updated.');
    },
    onError: (err: any) => {
      showToast(`Error: ${err?.response?.data?.detail || 'Failed to update domain'}`);
    },
  });

  const deleteDomainMutation = useMutation({
    mutationFn: (id: string) => adminApi.deleteDomain(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminDomains'] });
      queryClient.invalidateQueries({ queryKey: ['privacyShield'] });
      queryClient.invalidateQueries({ queryKey: ['publicDomains'] });
      showToast('Domain deleted.');
    },
  });

  const purgeInboxMutation = useMutation({
    mutationFn: (id: string) => adminApi.purgeInbox(id),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['adminInboxes'] });
      showToast(res.data.message);
    },
  });

  const updateUserStatusMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      adminApi.updateUserStatus(id, { is_active }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminUsers'] });
      showToast('User status updated.');
    },
  });

  const updateUserPlanMutation = useMutation({
    mutationFn: ({ id, plan_name }: { id: string; plan_name: string }) =>
      adminApi.updateUserPlan(id, plan_name),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminUsers'] });
      showToast('User plan reassigned successfully.');
    },
  });

  const updatePlanMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: AdminPlanUpdate }) =>
      adminApi.updatePlan(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminPlans'] });
      queryClient.invalidateQueries({ queryKey: ['billingPlans'] });
      setEditingPlan(null);
      showToast('Plan features & quotas updated successfully.');
    },
    onError: (err: any) => {
      showToast(`Error: ${err?.response?.data?.detail || 'Failed to update plan'}`);
    },
  });

  const revokeApiKeyMutation = useMutation({
    mutationFn: (id: string) => adminApi.revokeApiKey(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminApiKeys'] });
      showToast('API Key revoked.');
    },
  });

  const actionAbuseMutation = useMutation({
    mutationFn: ({ id, status, freeze }: { id: string; status: string; freeze: boolean }) =>
      adminApi.actionAbuseReport(id, { status, freeze_inbox: freeze, action_taken: 'Admin action' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminAbuseReports'] });
      showToast('Abuse report updated.');
    },
  });

  const cleanupStorageMutation = useMutation({
    mutationFn: () => adminApi.runStorageCleanup(),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['adminStorage'] });
      showToast(res.data.message);
    },
  });

  const updateSettingMutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value: Record<string, unknown> }) =>
      adminApi.updateSetting(key, value),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['adminSettings'] });
      showToast('System setting saved.');
    },
  });

  // Nav menu items
  const menuItems: { id: AdminTab; label: string; icon: string }[] = [
    { id: 'dashboard', label: 'Global Dashboard', icon: '📊' },
    { id: 'domains', label: 'Domain Management', icon: '🌐' },
    { id: 'mail_server', label: 'Mail Server & Queue', icon: '⚡' },
    { id: 'inboxes', label: 'Inbox Management', icon: '📥' },
    { id: 'users', label: 'User Directory', icon: '👥' },
    { id: 'plans', label: 'Plan & Quotas', icon: '💳' },
    { id: 'api_keys', label: 'API Keys', icon: '🔑' },
    { id: 'abuse', label: 'Abuse & Security', icon: '🛡️' },
    { id: 'failures', label: 'Email Failures', icon: '⚠️' },
    { id: 'storage', label: 'Storage & S3', icon: '💾' },
    { id: 'settings', label: 'System Settings', icon: '⚙️' },
    { id: 'audit', label: 'Audit Trail', icon: '📜' },
  ];

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      {/* Toast Notification */}
      {notification && (
        <div className="fixed bottom-6 right-6 z-50 bg-slate-900/95 dark:bg-white/95 text-white dark:text-slate-900 px-5 py-3 rounded-2xl shadow-2xl flex items-center gap-3 border border-white/10 dark:border-slate-200/20 backdrop-blur-md toast-enter text-sm font-medium">
          <span>🔔</span>
          <span>{notification}</span>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between pb-6 mb-8 border-b border-gray-200 dark:border-gray-800 gap-4">
        <div>
          <div className="flex items-center gap-3">
            <span className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-white text-xl shadow-glow-cyan/40">
              ⚙️
            </span>
            <div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                Admin & Operations Control Center
              </h1>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Module F • Platform Health, Infrastructure Limits, Security & User Governance
              </p>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse mr-2"></span>
            Superadmin Live Session
          </span>
          <button
            onClick={onNavigateHome}
            className="px-3.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 text-xs font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
          >
            ← Exit Admin
          </button>
        </div>
      </div>

      {/* Main Grid: Left Nav + Content */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-8">
        {/* Navigation Sidebar */}
        <div className="lg:col-span-1 space-y-1 bg-white dark:bg-gray-900 p-3 rounded-2xl border border-gray-200 dark:border-gray-800 h-fit shadow-xs">
          <div className="px-3 py-2 text-[11px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
            Operations Modules
          </div>
          {menuItems.map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-medium transition-all text-left cursor-pointer ${
                activeTab === item.id
                  ? 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-glow-cyan/30'
                  : 'text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800'
              }`}
            >
              <span className="text-base">{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </div>

        {/* Content Workspace */}
        <div className="lg:col-span-3 space-y-6">
          {/* TAB 1: GLOBAL DASHBOARD */}
          {activeTab === 'dashboard' && (
            <div className="space-y-6">
              <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs">
                <h2 className="text-lg font-bold text-gray-900 dark:text-white mb-1">
                  Platform Operations Metrics
                </h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-6">
                  Real-time health overview across storage, processing queues, and user activity.
                </p>

                {loadingDashboard ? (
                  <div className="py-12 text-center text-gray-400 text-sm">Loading dashboard telemetry...</div>
                ) : (
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Total Inboxes
                      </div>
                      <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                        {dashboardStats?.total_inboxes.toLocaleString()}
                      </div>
                      <div className="text-[11px] text-emerald-600 dark:text-emerald-400 mt-1">
                        ● {dashboardStats?.active_inboxes} active now
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Messages Received
                      </div>
                      <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                        {dashboardStats?.total_messages.toLocaleString()}
                      </div>
                      <div className="text-[11px] text-blue-600 dark:text-blue-400 mt-1">
                        +{dashboardStats?.messages_today} today
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Registered Accounts
                      </div>
                      <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                        {dashboardStats?.total_users.toLocaleString()}
                      </div>
                      <div className="text-[11px] text-purple-600 dark:text-purple-400 mt-1">
                        ★ {dashboardStats?.paid_subscribers} paid subscribers
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Storage Consumed
                      </div>
                      <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                        {((dashboardStats?.total_storage_bytes || 0) / (1024 * 1024)).toFixed(2)} MB
                      </div>
                      <div className="text-[11px] text-gray-500 mt-1">S3 Attachments</div>
                    </div>

                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Worker & Queue Health
                      </div>
                      <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1 capitalize">
                        {dashboardStats?.worker_status || 'Operational'}
                      </div>
                      <div className="text-[11px] text-gray-500 mt-1">
                        Depth: {dashboardStats?.queue_depth} jobs
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800">
                      <div className="text-[11px] font-medium text-gray-500 dark:text-gray-400 uppercase">
                        Open Abuse Incidents
                      </div>
                      <div className={`text-2xl font-bold mt-1 ${
                        (dashboardStats?.open_abuse_reports || 0) > 0 ? 'text-amber-500' : 'text-gray-900 dark:text-white'
                      }`}>
                        {dashboardStats?.open_abuse_reports}
                      </div>
                      <div className="text-[11px] text-gray-500 mt-1">
                        {dashboardStats?.open_abuse_reports === 0 ? 'Zero active flags' : 'Requires triage'}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: DOMAIN MANAGEMENT */}
          {activeTab === 'domains' && (() => {
            const planOptions = (plans && plans.length > 0
              ? plans
              : [
                  { name: 'free', display_name: 'Free Plan' },
                  { name: 'personal', display_name: 'Personal Plan' },
                  { name: 'plus', display_name: 'Plus Family Plan' },
                  { name: 'pro', display_name: 'Pro Developer Plan' },
                ]
            ).map((p) => ({ name: p.name, label: p.display_name }));

            const toggleNewPlan = (planKey: string) => {
              setNewDomainPlans((prev) =>
                prev.includes(planKey) ? prev.filter((k) => k !== planKey) : [...prev, planKey]
              );
            };

            const toggleExistingPlan = (domainRow: AdminDomainItem, planKey: string) => {
              const current = domainRow.allowed_plans || [];
              const next = current.includes(planKey)
                ? current.filter((p) => p !== planKey)
                : [...current, planKey];
              updateDomainMutation.mutate({
                id: domainRow.id,
                data: { allowed_plans: next },
              });
            };

            return (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Domain Management &amp; Plan Assignment</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Register disposable mail domains (separate from your main public site domain) and control which subscription plans can create inboxes on each domain.
                  </p>
                </div>
                <button
                  onClick={() => setShowDomainModal(true)}
                  className="px-3.5 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold transition-colors flex items-center gap-1.5 shadow-sm shrink-0"
                >
                  <span>+</span> Add System Domain
                </button>
              </div>

              {/* Add Domain Modal */}
              {showDomainModal && (
                <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/70 border border-blue-200 dark:border-blue-900 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-gray-900 dark:text-white">Register New Mail Domain</h3>
                    <span className="text-[11px] text-gray-500 dark:text-gray-400">
                      Tip: use a mail subdomain (e.g. mail.yourdomain.com) or separate domain so your main site domain stays reserved.
                    </span>
                  </div>
                  <div className="flex flex-col sm:flex-row gap-3">
                    <input
                      type="text"
                      placeholder="e.g. mail.yourdomain.com or dropmail.dev"
                      value={newDomainInput}
                      onChange={(e) => setNewDomainInput(e.target.value)}
                      className="flex-1 px-3 py-2 text-xs rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-blue-500"
                    />
                    <label className="flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={isSystemDomain}
                        onChange={(e) => setIsSystemDomain(e.target.checked)}
                      />
                      System Domain (Shared)
                    </label>
                    <label className="flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={newDomainCleanPool}
                        onChange={(e) => setNewDomainCleanPool(e.target.checked)}
                      />
                      Clean Consumer Pool
                    </label>
                  </div>

                  {isSystemDomain && (
                    <div className="space-y-2 pt-1 border-t border-gray-200 dark:border-gray-700">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold text-gray-700 dark:text-gray-300">
                          Assign to Plans (users on selected plans can create mail on this domain):
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => setNewDomainPlans(['free', 'personal', 'plus', 'pro'])}
                            className="px-2 py-0.5 rounded bg-gray-200 dark:bg-gray-700 text-[10px] font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-300"
                          >
                            All Plans
                          </button>
                          <button
                            type="button"
                            onClick={() => setNewDomainPlans(['personal', 'plus', 'pro'])}
                            className="px-2 py-0.5 rounded bg-gray-200 dark:bg-gray-700 text-[10px] font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-300"
                          >
                            Paid Only (Personal+)
                          </button>
                          <button
                            type="button"
                            onClick={() => setNewDomainPlans(['plus', 'pro'])}
                            className="px-2 py-0.5 rounded bg-gray-200 dark:bg-gray-700 text-[10px] font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-300"
                          >
                            Plus &amp; Pro
                          </button>
                          <button
                            type="button"
                            onClick={() => setNewDomainPlans(['pro'])}
                            className="px-2 py-0.5 rounded bg-gray-200 dark:bg-gray-700 text-[10px] font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-300"
                          >
                            Pro Only
                          </button>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {planOptions.map((po) => {
                          const selected = newDomainPlans.includes(po.name);
                          return (
                            <button
                              key={po.name}
                              type="button"
                              onClick={() => toggleNewPlan(po.name)}
                              className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors ${
                                selected
                                  ? 'bg-blue-600 border-blue-600 text-white'
                                  : 'bg-white dark:bg-gray-900 border-gray-300 dark:border-gray-700 text-gray-600 dark:text-gray-300'
                              }`}
                            >
                              {selected ? '✓ ' : ''}{po.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => setShowDomainModal(false)}
                      className="px-3 py-2 text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() =>
                        createDomainMutation.mutate({
                          domain: newDomainInput,
                          is_system: isSystemDomain,
                          is_clean_pool: newDomainCleanPool,
                          allowed_plans: isSystemDomain ? newDomainPlans : [],
                        })
                      }
                      disabled={!newDomainInput.trim() || createDomainMutation.isPending}
                      className="px-4 py-2 bg-blue-600 text-white rounded-lg text-xs font-medium hover:bg-blue-700 disabled:opacity-50"
                    >
                      {createDomainMutation.isPending ? 'Registering...' : 'Confirm Register'}
                    </button>
                  </div>
                </div>
              )}

              {/* Empty Onboarding Banner */}
              {!loadingDomains && (!domains || domains.length === 0) && (
                <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-200">
                  No disposable mail domains configured yet. Click <strong>+ Add System Domain</strong> to register a dedicated mail domain (separate from your main site domain) and assign it to user plans.
                </div>
              )}

              {/* Domains Table */}
              {loadingDomains ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading domains...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5 pr-3">Domain</th>
                        <th className="py-2.5 pr-3">Type</th>
                        <th className="py-2.5 pr-3">Assigned Plans (Click to Toggle)</th>
                        <th className="py-2.5 pr-3">Status</th>
                        <th className="py-2.5 pr-3">Owner</th>
                        <th className="py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {domains?.map((d) => (
                        <tr key={d.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 pr-3 font-semibold text-gray-900 dark:text-white">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span>{d.domain}</span>
                              {d.is_clean_pool && (
                                <span className="px-1.5 py-0.5 rounded bg-cyan-50 dark:bg-cyan-950/50 text-cyan-600 dark:text-cyan-400 text-[10px] font-medium">
                                  Clean Pool
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="py-3 pr-3">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              d.is_system
                                ? 'bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400'
                                : 'bg-purple-50 dark:bg-purple-950/40 text-purple-600 dark:text-purple-400'
                            }`}>
                              {d.is_system ? 'System' : 'Custom'}
                            </span>
                          </td>
                          <td className="py-3 pr-3">
                            {d.is_system ? (
                              <div className="flex flex-wrap gap-1.5">
                                {planOptions.map((po) => {
                                  const activeForPlan = (d.allowed_plans || []).includes(po.name);
                                  return (
                                    <button
                                      key={po.name}
                                      type="button"
                                      disabled={updateDomainMutation.isPending}
                                      onClick={() => toggleExistingPlan(d, po.name)}
                                      title={`Toggle ${po.label} access for ${d.domain}`}
                                      className={`px-2 py-0.5 rounded-md text-[10px] font-semibold border transition-colors ${
                                        activeForPlan
                                          ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-700 text-emerald-700 dark:text-emerald-300'
                                          : 'bg-gray-50 dark:bg-gray-800/60 border-gray-200 dark:border-gray-700 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300'
                                      }`}
                                    >
                                      {activeForPlan ? '✓ ' : ''}{po.label.replace(' Plan', '')}
                                    </button>
                                  );
                                })}
                              </div>
                            ) : (
                              <span className="text-[11px] text-gray-400 italic">Owner Private Custom Domain</span>
                            )}
                          </td>
                          <td className="py-3 pr-3">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                              d.is_active
                                ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600'
                                : 'bg-gray-100 dark:bg-gray-800 text-gray-400'
                            }`}>
                              {d.is_active ? 'Active' : 'Disabled'}
                            </span>
                          </td>
                          <td className="py-3 pr-3 text-gray-500">
                            {d.user_email || 'Platform Managed'}
                          </td>
                          <td className="py-3 text-right space-x-2 whitespace-nowrap">
                            {d.is_system && (
                              <button
                                onClick={() =>
                                  updateDomainMutation.mutate({
                                    id: d.id,
                                    data: { is_clean_pool: !d.is_clean_pool },
                                  })
                                }
                                className="text-xs text-cyan-600 dark:text-cyan-400 hover:underline"
                              >
                                {d.is_clean_pool ? 'Unmark Pool' : 'Mark Clean Pool'}
                              </button>
                            )}
                            <button
                              onClick={() =>
                                updateDomainMutation.mutate({
                                  id: d.id,
                                  data: { is_active: !d.is_active },
                                })
                              }
                              className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                            >
                              {d.is_active ? 'Disable' : 'Enable'}
                            </button>
                            <button
                              onClick={() => {
                                if (confirm(`Delete domain ${d.domain}?`)) {
                                  deleteDomainMutation.mutate(d.id);
                                }
                              }}
                              className="text-xs text-red-600 dark:text-red-400 hover:underline"
                            >
                              Delete
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
            );
          })()}

          {/* TAB 3: MAIL SERVER & QUEUE */}
          {activeTab === 'mail_server' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">Mail Server & Queue Telemetry</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Real-time mail ingestion pipeline, Celery background worker health, and MX latency.
                </p>
              </div>

              {loadingMailHealth ? (
                <div className="py-8 text-center text-gray-400 text-xs">Checking mail pipeline...</div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Celery Workers</div>
                    <div className="text-2xl font-bold text-emerald-600 mt-1">
                      {mailHealth?.active_workers} Active
                    </div>
                    <div className="text-[11px] text-gray-400 mt-1">Status: {mailHealth?.celery_status}</div>
                  </div>

                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Broker Latency</div>
                    <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                      {mailHealth?.broker_latency_ms} ms
                    </div>
                    <div className="text-[11px] text-gray-400 mt-1">Redis: {mailHealth?.redis_status}</div>
                  </div>

                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Messages Ingested (24h)</div>
                    <div className="text-2xl font-bold text-blue-600 mt-1">
                      {mailHealth?.processed_24h}
                    </div>
                    <div className="text-[11px] text-gray-400 mt-1">Queue Backlog: {mailHealth?.queue_depth}</div>
                  </div>
                </div>
              )}

              <div className="p-4 rounded-xl bg-blue-50/50 dark:bg-blue-950/20 border border-blue-100 dark:border-blue-900/40 text-xs space-y-2">
                <div className="font-semibold text-blue-900 dark:text-blue-300">
                  🛡️ Receive-Only Ingestion Pipeline Integrity
                </div>
                <div className="text-blue-700 dark:text-blue-400 text-[11px] leading-relaxed">
                  Strict inbound TLS enforced. Zero SMTP relay submission configured. Every incoming message passes through ClamAV antivirus scanning, DKIM/SPF verification, and transparent tracking pixel stripping before S3 storage.
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: INBOX MANAGEMENT */}
          {activeTab === 'inboxes' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Inbox Management</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Inspect active inboxes and purge compromised addresses. Privacy note: Raw email bodies are strictly prohibited.
                  </p>
                </div>
                <div className="w-full sm:w-64">
                  <input
                    type="text"
                    placeholder="Search by address..."
                    value={inboxSearch}
                    onChange={(e) => setInboxSearch(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-900 dark:text-white"
                  />
                </div>
              </div>

              {loadingInboxes ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading inboxes...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5">Inbox Address</th>
                        <th className="py-2.5">Tier</th>
                        <th className="py-2.5">Owner</th>
                        <th className="py-2.5">Messages</th>
                        <th className="py-2.5">Expires</th>
                        <th className="py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {inboxes?.map((inbox) => (
                        <tr key={inbox.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 font-semibold text-gray-900 dark:text-white font-mono text-[11px]">
                            {inbox.address}
                          </td>
                          <td className="py-3">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              inbox.is_guest
                                ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-600 dark:text-amber-400'
                                : 'bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400'
                            }`}>
                              {inbox.is_guest ? 'Guest (10m)' : 'Registered User'}
                            </span>
                          </td>
                          <td className="py-3 text-gray-500">
                            {inbox.user_email || 'Anonymous Guest'}
                          </td>
                          <td className="py-3 font-medium text-gray-700 dark:text-gray-300">
                            {inbox.message_count}
                          </td>
                          <td className="py-3 text-gray-400 text-[11px]">
                            {new Date(inbox.expires_at).toLocaleDateString()}
                          </td>
                          <td className="py-3 text-right">
                            <button
                              onClick={() => {
                                if (confirm(`Purge inbox ${inbox.address} and all messages?`)) {
                                  purgeInboxMutation.mutate(inbox.id);
                                }
                              }}
                              className="text-xs text-red-600 dark:text-red-400 hover:underline font-medium"
                            >
                              Purge Inbox
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 5: USER DIRECTORY */}
          {activeTab === 'users' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">User Directory</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Manage registered accounts, plan assignments, and security suspensions.
                  </p>
                </div>
                <div className="w-full sm:w-64">
                  <input
                    type="text"
                    placeholder="Search users by email..."
                    value={userSearch}
                    onChange={(e) => setUserSearch(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-900 dark:text-white"
                  />
                </div>
              </div>

              {loadingUsers ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading users...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5">User</th>
                        <th className="py-2.5">Plan</th>
                        <th className="py-2.5">Inboxes</th>
                        <th className="py-2.5">Status</th>
                        <th className="py-2.5">Role</th>
                        <th className="py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {users?.map((u) => (
                        <tr key={u.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 font-semibold text-gray-900 dark:text-white">
                            {u.email}
                          </td>
                          <td className="py-3">
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400 whitespace-nowrap">
                              {formatPlanDisplayName(u.plan_type)}
                            </span>
                          </td>
                          <td className="py-3 text-gray-600 dark:text-gray-300">
                            {u.inboxes_count}
                          </td>
                          <td className="py-3">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              u.is_active
                                ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600'
                                : 'bg-red-50 dark:bg-red-950/40 text-red-600'
                            }`}>
                              {u.is_active ? 'Active' : 'Suspended'}
                            </span>
                          </td>
                          <td className="py-3">
                            {u.is_admin ? (
                              <span className="text-[10px] font-bold text-purple-600 bg-purple-50 dark:bg-purple-950/50 px-2 py-0.5 rounded-full">
                                ADMIN
                              </span>
                            ) : (
                              <span className="text-gray-400">User</span>
                            )}
                          </td>
                          <td className="py-3 text-right space-x-2">
                            <button
                              onClick={() =>
                                updateUserStatusMutation.mutate({
                                  id: u.id,
                                  is_active: !u.is_active,
                                })
                              }
                              className={`text-xs font-medium hover:underline ${
                                u.is_active ? 'text-amber-600' : 'text-emerald-600'
                              }`}
                            >
                              {u.is_active ? 'Suspend' : 'Activate'}
                            </button>
                            <select
                              aria-label={`Change plan for ${u.email}`}
                              value={u.plan_type}
                              disabled={updateUserPlanMutation.isPending}
                              onChange={(e) => {
                                const nextPlan = e.target.value;
                                if (nextPlan && nextPlan !== u.plan_type) {
                                  updateUserPlanMutation.mutate({
                                    id: u.id,
                                    plan_name: nextPlan,
                                  });
                                }
                              }}
                              className="px-2 py-1 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs text-cyan-700 dark:text-cyan-300 font-medium cursor-pointer"
                            >
                              <option value="free">Free Plan</option>
                              <option value="personal">Personal Plan</option>
                              <option value="plus">Plus Family Plan</option>
                              <option value="pro">Pro Developer Plan</option>
                              {!['free', 'personal', 'plus', 'pro'].includes(u.plan_type) && (
                                <option value={u.plan_type}>{u.plan_type}</option>
                              )}
                            </select>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 6: PLAN & SUBSCRIPTION MANAGEMENT */}
          {activeTab === 'plans' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Plan & Quota Administration</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Live adjustments to subscription limits, safety boundaries, retention durations, and capability toggles across all tiers.
                  </p>
                </div>
              </div>

              {loadingPlans ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading plans...</div>
              ) : (
                <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                  {plans?.map((plan) => (
                    <div
                      key={plan.id}
                      className="p-5 rounded-2xl border border-gray-200 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-800/30 flex flex-col justify-between gap-4 hover:border-blue-300 dark:hover:border-blue-700/60 transition-colors"
                    >
                      <div className="space-y-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="font-bold text-base text-gray-900 dark:text-white">
                              {plan.display_name}
                            </h3>
                            <span
                              className={`text-[10px] px-2 py-0.5 rounded-full font-medium whitespace-nowrap ${
                                plan.is_active
                                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                                  : 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300'
                              }`}
                            >
                              {plan.is_active ? 'Active' : 'Suspended'}
                            </span>
                          </div>
                          <span className="text-[11px] font-mono text-blue-600 dark:text-blue-400 uppercase tracking-wide">
                            tier: {plan.name}
                          </span>
                        </div>
                        <div className="text-right shrink-0">
                          <div className="text-xl font-extrabold text-gray-900 dark:text-white">
                            ${plan.price_usd_monthly ?? (plan.name === 'pro' ? 14.99 : plan.name === 'plus' ? 5.99 : plan.name === 'personal' ? 2.99 : 0)}
                          </div>
                          <div className="text-[10px] text-gray-400 whitespace-nowrap">
                            / mo · ₹{plan.price_inr_monthly || 0}/mo
                          </div>
                        </div>
                      </div>

                      {/* Quotas & Limits Grid (12 symmetric tiles = 3 rows x 4 cols) */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Max Inboxes</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.max_inboxes === -1 ? 'Unlimited' : plan.max_inboxes}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Retention</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.retention_seconds >= 86400
                              ? `${Math.round(plan.retention_seconds / 86400)}d`
                              : `${Math.round(plan.retention_seconds / 60)}m`}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Max Storage</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.max_storage_bytes >= 1073741824
                              ? `${(plan.max_storage_bytes / 1073741824).toFixed(0)} GB`
                              : `${(plan.max_storage_bytes / (1024 * 1024)).toFixed(0)} MB`}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Msg Size Limit</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {(plan.max_message_size_bytes / (1024 * 1024)).toFixed(0)} MB
                          </span>
                        </div>

                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Custom Domains</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.max_custom_domains === -1 ? 'Unlimited' : plan.max_custom_domains}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Team Seats</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.max_team_seats === -1 ? 'Unlimited' : plan.max_team_seats}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">API Rate Limit</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.api_rate_limit_per_min} /min
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Audit Logs</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {plan.audit_logs_retention_days > 0 ? `${plan.audit_logs_retention_days}d` : 'None'}
                          </span>
                        </div>

                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Wildcard Aliases</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {(plan.max_wildcard_aliases ?? 0) === -1 ? 'Unlimited' : (plan.max_wildcard_aliases ?? 0)}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Grace Vault</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {resolvePlanLimitMap(plan).grace_vault_hours}h
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">QR Pair TTL</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {resolvePlanLimitMap(plan).qr_pair_ttl_minutes}m
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800">
                          <span className="text-gray-400 block text-[10px] uppercase font-semibold">Share Max TTL</span>
                          <span className="font-bold text-gray-900 dark:text-white text-sm">
                            {resolvePlanLimitMap(plan).share_link_max_days > 0 ? `${resolvePlanLimitMap(plan).share_link_max_days}d` : 'Off'}
                          </span>
                        </div>
                      </div>

                      {/* Feature Flags & Capabilities */}
                      <div className="flex flex-wrap gap-1.5 pt-1 min-h-[60px] content-start">
                        <span
                          className={`text-[11px] px-2.5 py-1 rounded-lg font-medium flex items-center gap-1 ${
                            plan.api_access
                              ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300'
                              : 'bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500'
                          }`}
                        >
                          {plan.api_access ? '✓' : '✕'} REST API
                        </span>
                        <span
                          className={`text-[11px] px-2.5 py-1 rounded-lg font-medium flex items-center gap-1 ${
                            plan.webhook_access
                              ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300'
                              : 'bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500'
                          }`}
                        >
                          {plan.webhook_access ? '✓' : '✕'} Webhooks
                        </span>
                        <span
                          className={`text-[11px] px-2.5 py-1 rounded-lg font-medium flex items-center gap-1 ${
                            plan.custom_domain_access
                              ? 'bg-purple-50 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300'
                              : 'bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500'
                          }`}
                        >
                          {plan.custom_domain_access ? '✓' : '✕'} Custom Domains
                        </span>
                        <span
                          className={`text-[11px] px-2.5 py-1 rounded-lg font-medium flex items-center gap-1 ${
                            plan.secure_sharing_configurable
                              ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-300'
                              : 'bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500'
                          }`}
                        >
                          {plan.secure_sharing_configurable ? '✓' : '✕'} Configurable Shares
                        </span>
                        <span
                          className={`text-[11px] px-2.5 py-1 rounded-lg font-medium flex items-center gap-1 ${
                            plan.priority_support
                              ? 'bg-amber-50 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300'
                              : 'bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500'
                          }`}
                        >
                          {plan.priority_support ? '★' : '✕'} VIP Priority Desk
                        </span>
                        <span className="text-[11px] px-2.5 py-1 rounded-lg font-medium bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300">
                          OTP: <strong className="capitalize">{plan.otp_extraction_tier}</strong>
                        </span>
                        <span className="text-[11px] px-2.5 py-1 rounded-lg font-medium bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300">
                          Auth Signals: <strong className="capitalize">{plan.auth_signals_tier}</strong>
                        </span>
                        <span className="text-[11px] px-2.5 py-1 rounded-lg font-medium bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300">
                          {Object.values(resolvePlanFeatureMap(plan)).filter(Boolean).length} / {featuresCatalog.length} features
                        </span>
                      </div>
                      </div>

                      <button
                        onClick={() => {
                          setEditingPlan(plan);
                          setPlanForm({
                            display_name: plan.display_name,
                            price_usd_monthly: plan.price_usd_monthly ?? (plan.name === 'pro' ? 14.99 : plan.name === 'plus' ? 5.99 : plan.name === 'personal' ? 2.99 : 0),
                            price_inr_monthly: plan.price_inr_monthly ?? 0,
                            max_inboxes: plan.max_inboxes,
                            retention_seconds: plan.retention_seconds,
                            max_storage_bytes: plan.max_storage_bytes,
                            max_message_size_bytes: plan.max_message_size_bytes,
                            max_custom_domains: plan.max_custom_domains,
                            max_team_seats: plan.max_team_seats,
                            api_rate_limit_per_min: plan.api_rate_limit_per_min,
                            otp_extraction_tier: plan.otp_extraction_tier,
                            auth_signals_tier: plan.auth_signals_tier,
                            audit_logs_retention_days: plan.audit_logs_retention_days,
                            secure_sharing_configurable: plan.secure_sharing_configurable,
                            priority_support: plan.priority_support,
                            api_access: plan.api_access,
                            webhook_access: plan.webhook_access,
                            custom_domain_access: plan.custom_domain_access,
                            max_wildcard_aliases: plan.max_wildcard_aliases ?? (plan.name === 'pro' ? -1 : plan.name === 'plus' ? 500 : plan.name === 'personal' ? 100 : 0),
                            features: resolvePlanFeatureMap(plan),
                            feature_limits: resolvePlanLimitMap(plan),
                            is_active: plan.is_active,
                          });
                        }}
                        className="w-full py-2.5 bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 text-xs font-semibold rounded-xl text-gray-800 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 hover:border-gray-300 dark:hover:border-gray-600 transition-colors shadow-2xs"
                      >
                        Configure Plan Limits & Features
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* EDIT PLAN MODAL */}
              {editingPlan && (
                <div
                  className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs overflow-y-auto"
                  onClick={(e) => {
                    if (e.target === e.currentTarget) setEditingPlan(null);
                  }}
                >
                  <div className="bg-white dark:bg-gray-900 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-2xl w-full max-w-3xl max-h-[90vh] overflow-y-auto p-6 space-y-6 animate-in fade-in zoom-in-95 duration-150">
                    <div className="flex items-center justify-between pb-3 border-b border-gray-200 dark:border-gray-800">
                      <div>
                        <h3 className="text-lg font-bold text-gray-900 dark:text-white">
                          Configure {editingPlan.display_name}
                        </h3>
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          Tier ID: <span className="font-mono text-blue-600 dark:text-blue-400">{editingPlan.name}</span>
                        </p>
                      </div>
                      <button
                        onClick={() => setEditingPlan(null)}
                        className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 text-xl font-bold p-1 rounded-lg"
                      >
                        &times;
                      </button>
                    </div>

                    <div className="space-y-5">
                      {/* Section 1: Identity & Pricing */}
                      <div>
                        <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider mb-3">
                          1. Identity &amp; Pricing
                        </h4>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center">Display Name</label>
                            <input
                              type="text"
                              placeholder="e.g. Personal Plan"
                              value={planForm.display_name ?? ''}
                              onChange={(e) => setPlanForm({ ...planForm, display_name: e.target.value })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center">Monthly Price (USD $)</label>
                            <input
                              type="number"
                              step="0.01"
                              min="0"
                              placeholder="2.99"
                              value={planForm.price_usd_monthly ?? 0}
                              onChange={(e) => setPlanForm({ ...planForm, price_usd_monthly: parseFloat(e.target.value) || 0 })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center">Monthly Price (INR ₹)</label>
                            <input
                              type="number"
                              min="0"
                              placeholder="149"
                              value={planForm.price_inr_monthly ?? 0}
                              onChange={(e) => setPlanForm({ ...planForm, price_inr_monthly: parseInt(e.target.value, 10) || 0 })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                        </div>
                      </div>

                      {/* Section 2: Capacity & Storage Quotas */}
                      <div>
                        <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider mb-3">
                          2. Capacity &amp; Safety Quotas
                        </h4>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Max Concurrent Inboxes</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(-1 unlimited)</span>
                            </label>
                            <input
                              type="number"
                              min="-1"
                              placeholder="10"
                              value={planForm.max_inboxes ?? 1}
                              onChange={(e) => {
                                const v = parseInt(e.target.value, 10);
                                setPlanForm({ ...planForm, max_inboxes: Number.isNaN(v) ? 1 : v });
                              }}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Retention Window (Seconds)</span>
                              <span className="text-[10px] text-gray-400 shrink-0">
                                ({(planForm.retention_seconds ?? 600) >= 86400
                                  ? `${((planForm.retention_seconds ?? 600) / 86400).toFixed(1)} days`
                                  : `${Math.round((planForm.retention_seconds ?? 600) / 60)} min`})
                              </span>
                            </label>
                            <input
                              type="number"
                              min="60"
                              placeholder="2592000"
                              value={planForm.retention_seconds ?? 600}
                              onChange={(e) => {
                                const v = parseInt(e.target.value, 10);
                                setPlanForm({ ...planForm, retention_seconds: Number.isNaN(v) ? 600 : v });
                              }}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Storage Quota (Megabytes)</span>
                              <span className="text-[10px] text-gray-400 shrink-0">
                                ({(planForm.max_storage_bytes ?? 0) >= 1073741824
                                  ? `${(((planForm.max_storage_bytes ?? 0) / (1024 * 1024 * 1024))).toFixed(1)} GB`
                                  : `${Math.round((planForm.max_storage_bytes ?? 0) / (1024 * 1024))} MB`})
                              </span>
                            </label>
                            <input
                              type="number"
                              min="1"
                              placeholder="2048"
                              value={Math.round((planForm.max_storage_bytes ?? 1073741824) / (1024 * 1024))}
                              onChange={(e) => {
                                const v = parseInt(e.target.value, 10);
                                setPlanForm({
                                  ...planForm,
                                  max_storage_bytes: (Number.isNaN(v) ? 50 : v) * 1024 * 1024,
                                });
                              }}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Max Message Size (Megabytes)</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(MB per email)</span>
                            </label>
                            <input
                              type="number"
                              min="1"
                              placeholder="25"
                              value={Math.round((planForm.max_message_size_bytes ?? 10485760) / (1024 * 1024))}
                              onChange={(e) => {
                                const v = parseInt(e.target.value, 10);
                                setPlanForm({
                                  ...planForm,
                                  max_message_size_bytes: (Number.isNaN(v) ? 10 : v) * 1024 * 1024,
                                });
                              }}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                        </div>
                      </div>

                      {/* Section 3: Scalability & Tenancy (6 symmetric items = 3x2 grid) */}
                      <div>
                        <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider mb-3">
                          3. Tenancy, Rate Limits &amp; Logging
                        </h4>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Max Custom Domains</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(-1 unlimited)</span>
                            </label>
                            <input
                              type="number"
                              min="-1"
                              placeholder="2"
                              value={planForm.max_custom_domains ?? 0}
                              onChange={(e) => setPlanForm({ ...planForm, max_custom_domains: parseInt(e.target.value, 10) })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Max Team Seats</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(-1 unlimited)</span>
                            </label>
                            <input
                              type="number"
                              min="-1"
                              placeholder="5"
                              value={planForm.max_team_seats ?? 1}
                              onChange={(e) => setPlanForm({ ...planForm, max_team_seats: parseInt(e.target.value, 10) })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>API Rate Limit (Req / Min)</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(per key/min)</span>
                            </label>
                            <input
                              type="number"
                              min="0"
                              placeholder="300"
                              value={planForm.api_rate_limit_per_min ?? 60}
                              onChange={(e) => setPlanForm({ ...planForm, api_rate_limit_per_min: parseInt(e.target.value, 10) || 0 })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Audit Logs Retention (Days)</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(0 = disabled)</span>
                            </label>
                            <input
                              type="number"
                              min="0"
                              placeholder="90"
                              value={planForm.audit_logs_retention_days ?? 0}
                              onChange={(e) => setPlanForm({ ...planForm, audit_logs_retention_days: parseInt(e.target.value, 10) || 0 })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Max Wildcard Aliases</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(-1 unlimited)</span>
                            </label>
                            <input
                              type="number"
                              min="-1"
                              placeholder="100"
                              value={planForm.max_wildcard_aliases ?? 0}
                              onChange={(e) => {
                                const v = parseInt(e.target.value, 10);
                                setPlanForm({ ...planForm, max_wildcard_aliases: Number.isNaN(v) ? 0 : v });
                              }}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                          <div className="flex flex-col">
                            <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                              <span>Plan Availability</span>
                              <span className="text-[10px] text-gray-400 shrink-0">(Checkout state)</span>
                            </label>
                            <select
                              aria-label="Plan Availability"
                              value={planForm.is_active ? 'active' : 'suspended'}
                              onChange={(e) => setPlanForm({ ...planForm, is_active: e.target.value === 'active' })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            >
                              <option value="active">Active (Available for Checkout)</option>
                              <option value="suspended">Suspended (Hidden / Disabled)</option>
                            </select>
                          </div>
                        </div>
                      </div>

                      {/* Section 3B: Per-Feature Counts, TTLs & Caps */}
                      <div>
                        <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider mb-1">
                          3B. Per-Feature Counts, TTLs &amp; Ceilings
                        </h4>
                        <p className="text-[11px] text-gray-500 dark:text-gray-400 mb-3">
                          Fine-tune Grace Vault hours, QR pairing TTL, extension steps, share days, rules, folders, bridges, API keys &amp; webhooks.
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          {limitsCatalog.map((lim) => (
                            <div key={lim.key} className="flex flex-col">
                              <label className="text-gray-600 dark:text-gray-400 mb-1 font-medium min-h-[20px] flex items-center justify-between gap-2">
                                <span className="truncate" title={lim.label}>{lim.label}</span>
                                {lim.allow_unlimited && (
                                  <span className="text-[10px] text-gray-400 shrink-0">(-1 unlimited)</span>
                                )}
                              </label>
                              <input
                                type="number"
                                min={lim.min}
                                aria-label={lim.label}
                                placeholder={String(lim.default_by_plan[editingPlan.name] ?? 0)}
                                value={planForm.feature_limits?.[lim.key] ?? lim.default_by_plan[editingPlan.name] ?? 0}
                                onChange={(e) => {
                                  const raw = parseInt(e.target.value, 10);
                                  const fallback = lim.default_by_plan[editingPlan.name] ?? 0;
                                  setPlanForm({
                                    ...planForm,
                                    feature_limits: {
                                      ...(planForm.feature_limits || {}),
                                      [lim.key]: Number.isNaN(raw) ? fallback : raw,
                                    },
                                  });
                                }}
                                className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                              />
                              <span className="text-[10px] text-gray-400 block mt-1 leading-snug min-h-[28px]">{lim.description}</span>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Section 4: Intelligence & Security Tiers */}
                      <div>
                        <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider mb-3">
                          4. Intelligence & Security Tiers
                        </h4>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div>
                            <label className="block text-gray-600 dark:text-gray-400 mb-1 font-medium">OTP Extraction Tier</label>
                            <select
                              value={planForm.otp_extraction_tier ?? 'basic'}
                              onChange={(e) => setPlanForm({ ...planForm, otp_extraction_tier: e.target.value })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            >
                              <option value="basic">Basic (Regex extraction)</option>
                              <option value="advanced">Advanced (Deep extraction & headers)</option>
                            </select>
                          </div>
                          <div>
                            <label className="block text-gray-600 dark:text-gray-400 mb-1 font-medium">Auth Signals Tier</label>
                            <select
                              value={planForm.auth_signals_tier ?? 'basic'}
                              onChange={(e) => setPlanForm({ ...planForm, auth_signals_tier: e.target.value })}
                              className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                            >
                              <option value="basic">Basic (Standard SPF/DKIM flags)</option>
                              <option value="advanced">Advanced (Full alignment & telemetry)</option>
                            </select>
                          </div>
                        </div>
                      </div>

                      {/* Section 5: Dynamic Per-Feature & Capability Assignments */}
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <h4 className="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                              5. Individual Feature &amp; Capability Assignment ({Object.values(planForm.features || {}).filter(Boolean).length} / {featuresCatalog.length})
                            </h4>
                            <p className="text-[11px] text-gray-500 dark:text-gray-400">
                              Toggle any capability on or off to assign it directly to <strong>{editingPlan.display_name}</strong>.
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                const resetMap = defaultFeaturesForTier(editingPlan.name);
                                const resetLimits = defaultLimitsForTier(editingPlan.name);
                                setPlanForm({
                                  ...planForm,
                                  features: resetMap,
                                  feature_limits: resetLimits,
                                  api_access: resetMap.rest_api,
                                  webhook_access: resetMap.webhooks,
                                  custom_domain_access: resetMap.custom_domains,
                                  secure_sharing_configurable: resetMap.share_links_configurable,
                                  priority_support: editingPlan.name === 'pro',
                                });
                              }}
                              className="px-2.5 py-1 rounded-lg border border-gray-300 dark:border-gray-700 text-[11px] font-semibold text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 cursor-pointer"
                            >
                              Reset Defaults
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                const allOn: Record<string, boolean> = {};
                                for (const item of featuresCatalog) allOn[item.key] = true;
                                setPlanForm({
                                  ...planForm,
                                  features: allOn,
                                  api_access: true,
                                  webhook_access: true,
                                  custom_domain_access: true,
                                  secure_sharing_configurable: true,
                                  priority_support: true,
                                });
                              }}
                              className="px-2.5 py-1 rounded-lg border border-emerald-300 dark:border-emerald-700 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-emerald-950/30 cursor-pointer"
                            >
                              Enable All
                            </button>
                          </div>
                        </div>

                        {(
                          [
                            { id: 'core', title: 'Core Shield & Guest Features' },
                            { id: 'privacy', title: 'Personal Privacy & Consumer Vault' },
                            { id: 'collaboration', title: 'Plus Family, Household & AI' },
                            { id: 'developer', title: 'Pro Developer, API & QA' },
                          ] as const
                        ).map((group) => {
                          const items = featuresCatalog.filter((f) => f.category === group.id);
                          if (items.length === 0) return null;
                          return (
                            <div key={group.id} className="space-y-2">
                              <div className="flex items-center justify-between text-[11px] font-bold text-gray-600 dark:text-gray-300 border-b border-gray-200 dark:border-gray-800 pb-1">
                                <span>{group.title}</span>
                                <span className="text-[10px] font-normal text-gray-400">
                                  {items.filter((i) => planForm.features?.[i.key]).length}/{items.length} enabled
                                </span>
                              </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                                {items.map((item) => {
                                  const checked = Boolean(planForm.features?.[item.key]);
                                  return (
                                    <label
                                      key={item.key}
                                      className={`flex items-start gap-2 p-2.5 rounded-xl border cursor-pointer transition-colors ${
                                        checked
                                          ? 'border-blue-300 dark:border-blue-700 bg-blue-50/40 dark:bg-blue-950/20'
                                          : 'border-gray-200 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-800/40'
                                      }`}
                                    >
                                      <input
                                        type="checkbox"
                                        checked={checked}
                                        onChange={(e) => {
                                          const nextVal = e.target.checked;
                                          const nextFeatures = {
                                            ...(planForm.features || {}),
                                            [item.key]: nextVal,
                                          };
                                          const nextForm: AdminPlanUpdate = {
                                            ...planForm,
                                            features: nextFeatures,
                                          };
                                          if (item.linked_column) {
                                            (nextForm as Record<string, unknown>)[item.linked_column] = nextVal;
                                          }
                                          setPlanForm(nextForm);
                                        }}
                                        className="mt-0.5 rounded text-blue-600 focus:ring-blue-500 shrink-0"
                                      />
                                      <div className="min-w-0">
                                        <span className="font-semibold text-gray-900 dark:text-white block">{item.label}</span>
                                        <span className="text-[10px] text-gray-400 block leading-snug">{item.description}</span>
                                      </div>
                                    </label>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    <div className="flex items-center justify-end gap-3 pt-4 border-t border-gray-200 dark:border-gray-800">
                      <button
                        type="button"
                        onClick={() => setEditingPlan(null)}
                        className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-300 hover:text-gray-900 dark:hover:text-white"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={updatePlanMutation.isPending}
                        onClick={() => {
                          if (editingPlan) {
                            updatePlanMutation.mutate({
                              id: editingPlan.id,
                              data: planForm,
                            });
                          }
                        }}
                        className="btn-primary px-5 py-2.5 disabled:opacity-50 rounded-xl text-xs font-semibold"
                      >
                        {updatePlanMutation.isPending ? 'Saving Plan...' : 'Save Plan Configuration'}
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 7: API KEY ADMINISTRATION */}
          {activeTab === 'api_keys' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">API Key Administration</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Audit and manage API keys generated across all customer accounts.
                </p>
              </div>

              {loadingApiKeys ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading API keys...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5">Key Name</th>
                        <th className="py-2.5">Prefix</th>
                        <th className="py-2.5">User</th>
                        <th className="py-2.5">Rate Limit</th>
                        <th className="py-2.5">Status</th>
                        <th className="py-2.5 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {apiKeys?.map((key) => (
                        <tr key={key.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 font-semibold text-gray-900 dark:text-white">
                            {key.name}
                          </td>
                          <td className="py-3 font-mono text-gray-500">
                            {key.key_prefix}...
                          </td>
                          <td className="py-3 text-gray-600 dark:text-gray-300">
                            {key.user_email}
                          </td>
                          <td className="py-3 text-gray-600 dark:text-gray-300 font-medium">
                            {key.rate_limit_per_min} req/min
                          </td>
                          <td className="py-3">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              key.is_active ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-600'
                            }`}>
                              {key.is_active ? 'Active' : 'Revoked'}
                            </span>
                          </td>
                          <td className="py-3 text-right">
                            <button
                              onClick={() => {
                                if (confirm(`Revoke API key ${key.name}?`)) {
                                  revokeApiKeyMutation.mutate(key.id);
                                }
                              }}
                              className="text-xs text-red-600 dark:text-red-400 hover:underline font-medium"
                            >
                              Revoke
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 8: ABUSE PREVENTION & SECURITY */}
          {activeTab === 'abuse' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">Abuse Prevention & Security</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Triage incoming abuse/phishing reports, inspect security events, and freeze malicious inboxes.
                </p>
              </div>

              {/* Reports Table */}
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-gray-800 dark:text-gray-200">Abuse Reports</h3>
                {loadingAbuse ? (
                  <div className="py-8 text-center text-gray-400 text-xs">Loading reports...</div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                          <th className="py-2.5">Reported Inbox</th>
                          <th className="py-2.5">Category</th>
                          <th className="py-2.5">Reporter IP</th>
                          <th className="py-2.5">Status</th>
                          <th className="py-2.5 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                        {abuseReports?.map((r) => (
                          <tr key={r.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                            <td className="py-3 font-semibold text-gray-900 dark:text-white font-mono text-[11px]">
                              {r.inbox_address || 'Inbox ID ' + r.reported_inbox_id}
                            </td>
                            <td className="py-3">
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-50 text-amber-700">
                                {r.report_type}
                              </span>
                            </td>
                            <td className="py-3 text-gray-500">{r.reporter_ip || 'Hidden'}</td>
                            <td className="py-3">
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                r.status === 'open' ? 'bg-red-50 text-red-600' : 'bg-gray-100 text-gray-600'
                              }`}>
                                {r.status}
                              </span>
                            </td>
                            <td className="py-3 text-right space-x-2">
                              {r.status === 'open' && (
                                <>
                                  <button
                                    onClick={() =>
                                      actionAbuseMutation.mutate({ id: r.id, status: 'resolved', freeze: true })
                                    }
                                    className="text-xs text-red-600 hover:underline font-semibold"
                                  >
                                    Freeze Inbox
                                  </button>
                                  <button
                                    onClick={() =>
                                      actionAbuseMutation.mutate({ id: r.id, status: 'dismissed', freeze: false })
                                    }
                                    className="text-xs text-gray-500 hover:underline"
                                  >
                                    Dismiss
                                  </button>
                                </>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Security Events Stream */}
              <div className="pt-6 border-t border-gray-200 dark:border-gray-800 space-y-3">
                <h3 className="text-sm font-bold text-gray-800 dark:text-gray-200">
                  Recent Security Events & Anti-Bot Stream
                </h3>
                <div className="space-y-2">
                  {securityEvents?.map((ev) => (
                    <div
                      key={ev.id}
                      className="p-3 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-100 dark:border-gray-800 flex items-center justify-between text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          ev.severity === 'critical' || ev.severity === 'high'
                            ? 'bg-red-100 text-red-700'
                            : 'bg-blue-100 text-blue-700'
                        }`}>
                          {ev.severity}
                        </span>
                        <span className="font-semibold text-gray-900 dark:text-white">{ev.event_type}</span>
                        <span className="text-gray-400">({ev.source_ip || 'No IP'})</span>
                      </div>
                      <div className="text-gray-400 text-[11px]">
                        {new Date(ev.created_at).toLocaleTimeString()}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 9: EMAIL MONITORING & FAILURES */}
          {activeTab === 'failures' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">Email & Failure Monitoring</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Inspect failed email delivery attempts, parsing exceptions, and quarantine decisions.
                </p>
              </div>

              {loadingFailures ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading error logs...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5">Recipient</th>
                        <th className="py-2.5">Sender</th>
                        <th className="py-2.5">Failure Reason</th>
                        <th className="py-2.5">Source IP</th>
                        <th className="py-2.5">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {failures?.map((f) => (
                        <tr key={f.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 font-semibold text-gray-900 dark:text-white font-mono text-[11px]">
                            {f.recipient}
                          </td>
                          <td className="py-3 text-gray-500">{f.sender || 'Unknown'}</td>
                          <td className="py-3">
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-red-50 text-red-600">
                              {f.reason}
                            </span>
                          </td>
                          <td className="py-3 text-gray-400">{f.source_ip || '—'}</td>
                          <td className="py-3 text-gray-400 text-[11px]">
                            {new Date(f.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 10: STORAGE MANAGEMENT */}
          {activeTab === 'storage' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Storage & Attachment Management</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    S3 bucket usage breakdown and automated orphan attachment cleanup.
                  </p>
                </div>
                <button
                  onClick={() => cleanupStorageMutation.mutate()}
                  disabled={cleanupStorageMutation.isPending}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold transition-colors flex items-center gap-2 shadow-sm disabled:opacity-50"
                >
                  <span>🧹</span> Run Storage Garbage Collection
                </button>
              </div>

              {loadingStorage ? (
                <div className="py-8 text-center text-gray-400 text-xs">Analyzing storage...</div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Total Attachments</div>
                    <div className="text-2xl font-bold text-gray-900 dark:text-white mt-1">
                      {storageStats?.total_attachments}
                    </div>
                  </div>

                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Storage Utilized</div>
                    <div className="text-2xl font-bold text-blue-600 mt-1">
                      {storageStats?.formatted_storage}
                    </div>
                  </div>

                  <div className="p-4 rounded-xl bg-gray-50 dark:bg-gray-800/40 border border-gray-200 dark:border-gray-800">
                    <div className="text-xs text-gray-500">Orphaned Files</div>
                    <div className="text-2xl font-bold text-amber-500 mt-1">
                      {storageStats?.orphan_attachments}
                    </div>
                    <div className="text-[11px] text-gray-400 mt-1">Ready for reclaim</div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 11: SYSTEM SETTINGS & FEATURE FLAGS */}
          {activeTab === 'settings' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">System Settings & Feature Flags</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Dynamically adjust infrastructure limits, toggle features, or trigger maintenance mode without restart.
                </p>
              </div>

              {loadingSettings ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading system settings...</div>
              ) : (
                <div className="space-y-4">
                  {settings?.map((s) => (
                    <div
                      key={s.key}
                      className="p-5 rounded-2xl border border-gray-200 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-800/30 space-y-3"
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-bold text-sm text-gray-900 dark:text-white capitalize">
                            {s.key.replace(/_/g, ' ')}
                          </div>
                          <div className="text-xs text-gray-500">{s.description}</div>
                        </div>
                        <span className="text-[10px] font-mono uppercase bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400 px-2 py-0.5 rounded">
                          {s.category}
                        </span>
                      </div>

                      <div className="p-3 rounded-xl bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800 text-xs">
                        {s.key === 'feature_flags' ? (
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {Object.entries(s.value).map(([flagKey, val]) => (
                              <div key={flagKey} className="flex items-center justify-between py-1">
                                <span className="font-medium text-gray-700 dark:text-gray-300 capitalize text-xs">
                                  {flagKey.replace(/_/g, ' ')}
                                </span>
                                <button
                                  onClick={() => {
                                    const updated = { ...s.value, [flagKey]: !val };
                                    updateSettingMutation.mutate({ key: s.key, value: updated });
                                  }}
                                  className={`px-3 py-1 rounded-full text-xs font-bold ${
                                    val ? 'bg-emerald-500 text-white' : 'bg-gray-300 dark:bg-gray-700 text-gray-600 dark:text-gray-400'
                                  }`}
                                >
                                  {val ? 'ON' : 'OFF'}
                                </button>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <pre className="text-[11px] font-mono text-gray-600 dark:text-gray-300 overflow-x-auto">
                            {JSON.stringify(s.value, null, 2)}
                          </pre>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 12: AUDIT TRAIL */}
          {activeTab === 'audit' && (
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl border border-gray-200 dark:border-gray-800 shadow-xs space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Administrative Audit Trail</h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Immutable activity log recording who modified system resources, when, and from what IP.
                  </p>
                </div>
                <div className="w-full sm:w-64">
                  <input
                    type="text"
                    placeholder="Filter by action name..."
                    value={auditActionFilter}
                    onChange={(e) => setAuditActionFilter(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-900 dark:text-white"
                  />
                </div>
              </div>

              {loadingAudit ? (
                <div className="py-8 text-center text-gray-400 text-xs">Loading audit records...</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-gray-200 dark:border-gray-800 text-gray-400 uppercase text-[10px]">
                        <th className="py-2.5">Timestamp</th>
                        <th className="py-2.5">Actor</th>
                        <th className="py-2.5">Action</th>
                        <th className="py-2.5">Resource</th>
                        <th className="py-2.5">IP Address</th>
                        <th className="py-2.5">Metadata</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {auditLogs?.map((log) => (
                        <tr key={log.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="py-3 text-gray-400 text-[11px] whitespace-nowrap">
                            {new Date(log.created_at).toLocaleString()}
                          </td>
                          <td className="py-3 font-semibold text-gray-900 dark:text-white">
                            {log.actor_email || 'Superadmin'}
                          </td>
                          <td className="py-3">
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300">
                              {log.action}
                            </span>
                          </td>
                          <td className="py-3 text-gray-500 capitalize">
                            {log.resource_type || '—'}
                          </td>
                          <td className="py-3 text-gray-400 font-mono text-[11px]">
                            {log.ip_address || '127.0.0.1'}
                          </td>
                          <td className="py-3 text-gray-500 max-w-xs truncate text-[11px] font-mono">
                            {JSON.stringify(log.event_metadata)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
