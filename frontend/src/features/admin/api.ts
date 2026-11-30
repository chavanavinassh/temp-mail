import api from '../../api/client';
import type {
  AdminAbuseReportAction,
  AdminAbuseReportItem,
  AdminApiKeyItem,
  AdminAuditLogItem,
  AdminDashboardStats,
  AdminDomainCreate,
  AdminDomainItem,
  AdminDomainUpdate,
  AdminEmailFailureItem,
  AdminInboxPurgeResponse,
  AdminInboxSummary,
  AdminMailServerHealth,
  AdminPlanItem,
  AdminPlanUpdate,
  AdminSecurityEventItem,
  AdminStorageCleanupResponse,
  AdminStorageStats,
  AdminSystemSettingItem,
  AdminUserStatusUpdate,
  AdminUserSummary,
} from './types';

export const adminApi = {
  // Module 1: Dashboard Stats
  getDashboard: () => api.get<AdminDashboardStats>('/admin/dashboard'),

  // Module 2: Domain Management
  getDomains: () => api.get<AdminDomainItem[]>('/admin/domains'),
  createDomain: (data: AdminDomainCreate) => api.post<AdminDomainItem>('/admin/domains', data),
  updateDomain: (id: string, data: AdminDomainUpdate) => api.patch<AdminDomainItem>(`/admin/domains/${id}`, data),
  deleteDomain: (id: string) => api.delete(`/admin/domains/${id}`),

  // Module 3: Mail Server Monitoring
  getMailServerHealth: () => api.get<AdminMailServerHealth>('/admin/mail-server/health'),

  // Module 4: Inbox Management
  getInboxes: (search?: string, limit = 50, offset = 0) =>
    api.get<AdminInboxSummary[]>('/admin/inboxes', {
      params: { search: search || undefined, limit, offset },
    }),
  purgeInbox: (id: string) => api.delete<AdminInboxPurgeResponse>(`/admin/inboxes/${id}`),

  // Module 5: User Management
  getUsers: (search?: string, limit = 50, offset = 0) =>
    api.get<AdminUserSummary[]>('/admin/users', {
      params: { search: search || undefined, limit, offset },
    }),
  updateUserStatus: (id: string, data: AdminUserStatusUpdate) =>
    api.patch<AdminUserSummary>(`/admin/users/${id}/status`, data),
  updateUserPlan: (id: string, planName: string) =>
    api.patch<AdminUserSummary>(`/admin/users/${id}/plan`, { plan_name: planName }),

  // Module 6: Plan & Subscription Management
  getPlans: () => api.get<AdminPlanItem[]>('/admin/plans'),
  getFeaturesCatalog: () =>
    api.get<Array<{ key: string; label: string; description: string; category: string; default_plans: string[]; linked_column?: string }>>('/admin/features-catalog'),
  getLimitsCatalog: () =>
    api.get<Array<{ key: string; label: string; description: string; category: string; min: number; allow_unlimited: boolean; default_by_plan: Record<string, number> }>>('/admin/limits-catalog'),
  updatePlan: (id: string, data: AdminPlanUpdate) =>
    api.patch<AdminPlanItem>(`/admin/plans/${id}`, data),

  // Module 7: API Key Administration
  getApiKeys: () => api.get<AdminApiKeyItem[]>('/admin/api-keys'),
  revokeApiKey: (id: string) => api.delete(`/admin/api-keys/${id}`),

  // Module 8: Abuse Prevention & Security
  getAbuseReports: (statusFilter?: string) =>
    api.get<AdminAbuseReportItem[]>('/admin/abuse-reports', {
      params: { status_filter: statusFilter || undefined },
    }),
  actionAbuseReport: (id: string, data: AdminAbuseReportAction) =>
    api.patch<AdminAbuseReportItem>(`/admin/abuse-reports/${id}`, data),
  getSecurityEvents: (limit = 50) =>
    api.get<AdminSecurityEventItem[]>('/admin/security-events', { params: { limit } }),

  // Module 9: Email & Failure Monitoring
  getEmailFailures: (limit = 50) =>
    api.get<AdminEmailFailureItem[]>('/admin/email-failures', { params: { limit } }),

  // Module 10: Storage Management
  getStorageStats: () => api.get<AdminStorageStats>('/admin/storage'),
  runStorageCleanup: () => api.post<AdminStorageCleanupResponse>('/admin/storage/cleanup'),

  // Module 11: System Settings & Feature Flags
  getSettings: (category?: string) =>
    api.get<AdminSystemSettingItem[]>('/admin/settings', {
      params: { category: category || undefined },
    }),
  updateSetting: (key: string, value: Record<string, unknown>, description?: string) =>
    api.put<AdminSystemSettingItem>(`/admin/settings/${key}`, { value, description }),

  // Module 12: Audit Trail
  getAuditLogs: (action?: string, resourceType?: string, limit = 50, offset = 0) =>
    api.get<AdminAuditLogItem[]>('/admin/audit-logs', {
      params: {
        action: action || undefined,
        resource_type: resourceType || undefined,
        limit,
        offset,
      },
    }),
};
