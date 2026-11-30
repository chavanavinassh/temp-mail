import api from '../../api/client';
import type {
  InboxPairResponse,
  InboxResponse,
  InboxShareTokenResponse,
  InboxStatus,
  MessageListParams,
} from './types';
import type { MessageSummary } from '../messages/types';
import type { CleanDomainOption } from '../auth/types';

export const inboxApi = {
  listPublicDomains: () =>
    api.get<CleanDomainOption[]>('/inboxes/domains'),

  create: (labelOrOpts?: string | { custom_label?: string; domain?: string }) => {
    const payload =
      typeof labelOrOpts === 'string'
        ? { custom_label: labelOrOpts }
        : labelOrOpts || {};
    return api.post<InboxResponse>('/inboxes', payload);
  },

  get: (id: string) =>
    api.get<InboxResponse>(`/inboxes/${id}`),

  getStatus: (id: string) =>
    api.get<InboxStatus>(`/inboxes/${id}/status`),

  listMessages: (id: string, params?: MessageListParams) =>
    api.get<MessageSummary[]>(`/inboxes/${id}/messages`, { params }),

  waitForMessage: (
    id: string,
    params?: { timeout_seconds?: number; subject?: string; sender?: string; otp_only?: boolean; since?: string; include_body?: boolean }
  ) =>
    api.get(`/inboxes/${id}/messages/wait`, { params }),

  delete: (id: string) =>
    api.delete(`/inboxes/${id}`),

  extendTimer: (id: string) =>
    api.post<InboxResponse>(`/inboxes/${id}/extend`),

  createPairToken: (id: string) =>
    api.post<InboxShareTokenResponse>(`/inboxes/${id}/pair-token`),

  resolvePairToken: (token: string) =>
    api.get<InboxPairResponse>(`/inboxes/pair/${token}`),

  createShareLink: (id: string, data?: { expires_in_days?: number; password?: string }) =>
    api.post<InboxShareTokenResponse>(`/inboxes/${id}/share-link`, data || {}),

  createMaskedAlias: (id: string, hint?: string) =>
    api.post<{ inbox_id: string; base_address: string; masked_address: string; mask_tag: string }>(
      `/inboxes/${id}/masked-alias`,
      hint ? { hint } : {}
    ),

  revokeShareLink: (id: string) =>
    api.delete(`/inboxes/${id}/share-link`),

  getSharedInbox: (token: string, password?: string) =>
    api.get<{ inbox: InboxStatus; messages: MessageSummary[] }>(`/shared-inboxes/${token}`, {
      headers: password ? { 'X-Share-Password': password } : undefined,
    }),

  simulateEmail: (id: string, payload?: { sender?: string; subject?: string; body_text?: string; body_html?: string }) =>
    api.post(`/inboxes/${id}/simulate-email`, payload || {}),

  injectEmail: (id: string, payload: { sender?: string; recipient_address?: string; subject: string; body_text?: string; body_html?: string }) =>
    api.post(`/inboxes/${id}/inject`, payload),
};
