/**
 * @tempmail/sdk — Zero-dependency JS/TS & Playwright/Cypress CI helper SDK.
 * Supports receive-only inbox creation, waitForEmail long-polling, regex matching, and QA audit.
 */
export class TempMailClient {
  constructor({ apiKey, baseUrl = 'http://localhost:8000/api/v1' } = {}) {
    if (!apiKey) {
      throw new Error('apiKey is required for Pro Developer SDK usage');
    }
    this.apiKey = apiKey;
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  async _request(path, { method = 'GET', body = null, params = null } = {}) {
    let url = `${this.baseUrl}${path}`;
    if (params) {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(params)) {
        if (v !== undefined && v !== null) qs.set(k, String(v));
      }
      const encoded = qs.toString();
      if (encoded) url += `?${encoded}`;
    }

    const res = await fetch(url, {
      method,
      headers: {
        'Content-Type': 'application/json',
        'X-API-Key': this.apiKey,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`TempMail API ${res.status}: ${errText}`);
    }
    if (res.status === 204) return null;
    return res.json();
  }

  createInbox(opts = {}) {
    return this._request('/users/me/inboxes', { method: 'POST', body: opts });
  }

  waitForEmail(inboxId, { timeoutSeconds = 15, subject, sender, otpOnly = false, tagPrefix, unreadOnly = false, fields } = {}) {
    return this._request(`/inboxes/${inboxId}/messages/wait`, {
      params: {
        timeout_seconds: timeoutSeconds,
        subject,
        sender,
        otp_only: otpOnly ? 'true' : undefined,
        tag_prefix: tagPrefix,
        unread_only: unreadOnly ? 'true' : undefined,
        fields,
      },
    });
  }

  injectTestEmail(inboxId, payload) {
    return this._request(`/inboxes/${inboxId}/inject`, { method: 'POST', body: payload });
  }

  matchMessage(messageId, pattern, { target = 'all', ignoreCase = true } = {}) {
    return this._request(`/messages/${messageId}/match`, {
      method: 'POST',
      body: { pattern, target, ignore_case: ignoreCase },
    });
  }

  qaAudit(messageId) {
    return this._request(`/messages/${messageId}/qa-audit`);
  }

  deleteInbox(inboxId) {
    return this._request(`/users/me/inboxes/${inboxId}`, { method: 'DELETE' });
  }
}

export async function expectOtpEmail(client, inboxId, options = {}) {
  const msg = await client.waitForEmail(inboxId, { ...options, otpOnly: true });
  return { otp: msg.otp_code, message: msg };
}
