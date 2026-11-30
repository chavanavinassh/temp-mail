import api from '../../api/client';
import type {
  AuthSuccessResponse,
  CleanDomainOption,
  PrivacyShieldResponse,
  UserPublic,
  UserUsageResponse,
} from './types';
import type { InboxResponse } from '../inboxes/types';
import type { OtpFeedResponse, EmailIntelligenceResponse } from '../messages/types';

export const authApi = {
  register: (email: string, password: string) =>
    api.post<AuthSuccessResponse>('/auth/register', { email, password }),

  login: (email: string, password: string) =>
    api.post<AuthSuccessResponse>('/auth/login', { email, password }),

  refresh: (refresh_token: string) =>
    api.post<AuthSuccessResponse>('/auth/refresh', { refresh_token }),

  logout: (refresh_token?: string) =>
    api.post('/auth/logout', refresh_token ? { refresh_token } : {}),

  getMe: () =>
    api.get<UserPublic>('/auth/me'),
};

export const userApi = {
  getProfile: () =>
    api.get<UserPublic>('/users/me'),

  getInboxes: () =>
    api.get<InboxResponse[]>('/users/me/inboxes'),

  createInbox: (label?: string, domain?: string, custom_alias?: string, use_subdomain?: boolean) =>
    api.post<InboxResponse>('/users/me/inboxes', {
      custom_label: label || undefined,
      domain: domain || undefined,
      custom_alias: custom_alias || undefined,
      use_subdomain: use_subdomain || false,
    }),

  deleteInbox: (inboxId: string) =>
    api.delete(`/users/me/inboxes/${inboxId}`),

  updateInboxControls: (
    inboxId: string,
    data: { is_paused?: boolean; forwarding_enabled?: boolean; custom_label?: string; folder_id?: string | null; is_shared_with_team?: boolean }
  ) => api.patch<InboxResponse>(`/users/me/inboxes/${inboxId}/controls`, data),

  claimGuestInbox: (inboxId: string, inboxAccessToken: string) =>
    api.post<InboxResponse>('/users/me/inboxes/claim', {
      inbox_id: inboxId,
      inbox_access_token: inboxAccessToken,
    }),

  getPrivacyShield: () =>
    api.get<PrivacyShieldResponse>('/users/me/privacy-shield'),

  updatePrivacyShield: (data: {
    alias_subdomain?: string;
    forwarding_enabled?: boolean;
    forwarding_target_email?: string;
  }) => api.patch<PrivacyShieldResponse>('/users/me/privacy-shield', data),

  getCleanDomainPool: () =>
    api.get<CleanDomainOption[]>('/domains/clean-pool'),

  getUsage: () =>
    api.get<UserUsageResponse>('/users/me/usage'),

  updateSettings: (email?: string) =>
    api.patch<UserPublic>('/users/me/settings', email ? { email } : {}),

  getOtpFeed: () =>
    api.get<OtpFeedResponse>('/users/otp-feed'),

  getEmailIntelligence: () =>
    api.get<EmailIntelligenceResponse>('/users/email-intelligence'),

  getWhereUsed: () =>
    api.get<Array<{ id: string; inbox_id: string; alias_address: string; sender_domain: string; service_name: string; message_count: number; is_muted: boolean; last_seen_at?: string }>>('/users/me/where-used'),

  muteWhereUsed: (entryId: string, isMuted: boolean) =>
    api.patch(`/users/me/where-used/${entryId}`, { is_muted: isMuted }),

  listRules: () =>
    api.get<Array<{ id: string; name: string; match_field: string; match_value: string; action: string; action_tag?: string | null; is_active: boolean }>>('/users/me/rules'),

  createRule: (payload: { name: string; match_field: string; match_value: string; action: string; action_tag?: string }) =>
    api.post('/users/me/rules', payload),

  deleteRule: (ruleId: string) =>
    api.delete(`/users/me/rules/${ruleId}`),

  getHouseholdCards: () =>
    api.get<{ receipts: any[]; packages: any[]; subscription_trials: any[] }>('/users/me/household-cards'),

  listFolders: () =>
    api.get<Array<{ id: string; name: string; icon: string; is_shared: boolean; allowed_member_ids: string[] }>>('/users/me/folders'),

  createFolder: (payload: { name: string; icon?: string; is_shared?: boolean }) =>
    api.post('/users/me/folders', payload),

  deleteFolder: (folderId: string) =>
    api.delete(`/users/me/folders/${folderId}`),

  listChatBridges: () =>
    api.get<Array<{ id: string; provider: string; label: string; redact_sensitive: boolean; otp_only: boolean }>>('/users/me/chat-bridges'),

  createChatBridge: (payload: { provider: string; label: string; webhook_url: string; redact_sensitive?: boolean; otp_only?: boolean }) =>
    api.post('/users/me/chat-bridges', payload),

  deleteChatBridge: (bridgeId: string) =>
    api.delete(`/users/me/chat-bridges/${bridgeId}`),

  getNewsletterDigest: () =>
    api.get<{ total_newsletters: number; total_trackers_blocked: number; senders: Array<{ sender_domain: string; count: number; trackers_blocked: number; latest_subjects: string[] }> }>('/users/me/newsletter-digest'),

  searchAttachments: (q: string) =>
    api.get<Array<{ attachment_id: string; message_id: string; inbox_id: string; filename?: string; message_subject?: string; snippet?: string }>>('/users/me/search-attachments', { params: { q } }),

  listSmsBridges: () =>
    api.get<Array<{ id: string; name: string; bridge_prefix: string; is_active: boolean }>>('/users/me/sms-bridges'),

  createSmsBridge: (name: string) =>
    api.post<{ id: string; name: string; ingest_token: string; ingest_path: string }>('/users/me/sms-bridges', { name }),

  deleteSmsBridge: (bridgeId: string) =>
    api.delete(`/users/me/sms-bridges/${bridgeId}`),

  listExtractors: () =>
    api.get<Array<{ id: string; name: string; description?: string; fields_spec: Record<string, any> }>>('/users/me/extractors'),

  createExtractor: (payload: { name: string; description?: string; fields_spec: Record<string, any> }) =>
    api.post('/users/me/extractors', payload),

  listQaPortals: () =>
    api.get<Array<{ id: string; title: string; inbox_ids: string[]; expires_at: string; is_password_protected: boolean }>>('/users/me/qa-portals'),

  createQaPortal: (payload: { title: string; inbox_ids: string[]; expires_in_days?: number; passcode?: string }) =>
    api.post('/users/me/qa-portals', payload),

  listSupportTickets: () =>
    api.get<Array<{ id: string; topic: string; message: string; priority: string; status: string; sla_target_hours: number; created_at: string }>>('/users/me/support-tickets'),

  createSupportTicket: (payload: { topic: string; message: string }) =>
    api.post('/users/me/support-tickets', payload),

  getStagingSink: () =>
    api.get<{ enabled: boolean; smtp_host: string; smtp_port: number; example_usage: string }>('/users/me/staging-sink'),
};

