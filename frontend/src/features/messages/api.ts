import api from '../../api/client';
import type { MessageDetail } from './types';

export const messageApi = {
  get: (id: string) =>
    api.get<MessageDetail>(`/messages/${id}`),

  exportEml: async (id: string, subject?: string) => {
    const res = await api.get(`/messages/${id}/export`, {
      responseType: 'blob',
    });
    const blob = new Blob([res.data], { type: 'message/rfc822' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    const safeSub = (subject || 'message').replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 30);
    link.download = `${safeSub}_${id.slice(0, 8)}.eml`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  },

  toggleStar: (id: string) =>
    api.patch<{ id: string; is_starred: boolean }>(`/messages/${id}/star`),

  togglePin: (id: string) =>
    api.patch<{ id: string; is_pinned: boolean }>(`/messages/${id}/pin`),

  toggleReadStatus: (id: string, isRead: boolean) =>
    api.patch<{ id: string; is_read: boolean }>(`/messages/${id}/read-status`, { is_read: isRead }),

  setTags: (id: string, tags: string[]) =>
    api.patch<{ id: string; tags: string[] }>(`/messages/${id}/tags`, { tags }),

  summarize: (id: string) =>
    api.post<{ summary: string }>(`/messages/${id}/summarize`),

  matchRegex: (id: string, pattern: string, target: 'all' | 'subject' | 'text' | 'html' = 'all') =>
    api.post(`/messages/${id}/match`, { pattern, target }),

  qaAudit: (id: string) =>
    api.get(`/messages/${id}/qa-audit`),

  fetchAttachmentPreviewBlob: (attachmentId: string) =>
    api.get<Blob>(`/attachments/${attachmentId}/preview`, { responseType: 'blob' }),

  extractAttachmentText: (attachmentId: string) =>
    api.post<{ attachment_id: string; filename?: string; extracted_text: string }>(`/attachments/${attachmentId}/text`),

  delete: (id: string) =>
    api.delete(`/messages/${id}`),
};
