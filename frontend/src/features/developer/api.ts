import api from '../../api/client';
import type {
  ApiKeyCreatedResponse,
  ApiKeyItem,
  DomainCreatedResponse,
  DomainItem,
  DomainVerifyResponse,
  WebhookCreatedResponse,
  WebhookEndpointItem,
  WebhookEventSummary,
  WebhookTestResponse,
  TeamMemberItem,
  CustomerAuditLogResponse,
} from './types';

export const apiKeyApi = {
  list: () => api.get<ApiKeyItem[]>('/api-keys'),
  create: (name: string, expires_at?: string) =>
    api.post<ApiKeyCreatedResponse>('/api-keys', { name, expires_at }),
  revoke: (id: string) => api.delete(`/api-keys/${id}`),
};

export const webhookApi = {
  list: () => api.get<WebhookEndpointItem[]>('/webhooks'),
  create: (url: string, events: string[]) =>
    api.post<WebhookCreatedResponse>('/webhooks', { url, events }),
  delete: (id: string) => api.delete(`/webhooks/${id}`),
  test: (id: string) => api.post<WebhookTestResponse>(`/webhooks/${id}/test`),
  getEvents: (id: string) => api.get<WebhookEventSummary[]>(`/webhooks/${id}/events`),
  listAllEvents: () => api.get<Array<WebhookEventSummary & { url: string }>>('/webhooks/events'),
  redeliverEvent: (eventId: string) => api.post(`/webhooks/events/${eventId}/redeliver`),
};

export const domainApi = {
  list: () => api.get<DomainItem[]>('/domains'),
  create: (domain: string) =>
    api.post<DomainCreatedResponse>('/domains', { domain }),
  verify: (id: string) =>
    api.post<DomainVerifyResponse>(`/domains/${id}/verify`),
  checkHealth: (id: string) =>
    api.post<DomainItem>(`/domains/${id}/health-check`),
  delete: (id: string) => api.delete(`/domains/${id}`),
};

export const teamApi = {
  list: () => api.get<TeamMemberItem[]>('/users/me/team'),
  invite: (email: string, role: string = 'member') =>
    api.post<TeamMemberItem>('/users/me/team/invite', { email, role }),
  acceptInvite: (inviteToken: string) =>
    api.post<TeamMemberItem>('/users/me/team/accept-invite', { invite_token: inviteToken }),
  remove: (memberId: string) => api.delete(`/users/me/team/${memberId}`),
};

export const customerAuditApi = {
  list: (params?: { action?: string; limit?: number; offset?: number }) =>
    api.get<CustomerAuditLogResponse>('/users/me/audit-logs', { params }),
};
