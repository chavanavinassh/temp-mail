/**
 * TempMail Shield MV3 Service Worker
 * Strictly persists all state in chrome.storage.local (no global runtime variables)
 * and registers all event listeners synchronously at top level.
 */

const DEFAULT_API_BASE = 'http://localhost:5173/api/v1';
const ALARM_POLL_NAME = 'tempmail-poll-otp';
const MENU_FILL_EMAIL = 'tempmail-fill-address';
const MENU_PASTE_OTP = 'tempmail-paste-otp';

async function getConfigAndState() {
  return chrome.storage.local.get({
    apiBaseUrl: DEFAULT_API_BASE,
    authToken: null,
    userProfile: null,
    userInboxes: [],
    activePrivateInboxId: null,
    guestInbox: null,
    messages: [],
    latestOtp: null,
    lastNotifiedMsgId: null,
    lastExpiryWarnedInboxId: null,
    accountSyncLocked: false,
    maskedAlias: null,
    privacyShield: null,
  });
}

async function apiRequest(path, { method = 'GET', body = null, token = null, apiBaseUrl = DEFAULT_API_BASE } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== null) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const cleanBase = (apiBaseUrl || DEFAULT_API_BASE).replace(/\/$/, '');
  const response = await fetch(`${cleanBase}${path}`, {
    method,
    headers,
    body: body !== null ? JSON.stringify(body) : undefined,
  });
  const text = await response.text();
  let parsed = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }
  if (!response.ok) {
    const detail = (parsed && parsed.detail) || `HTTP ${response.status}`;
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }
  return parsed;
}

async function ensureActiveInbox() {
  const state = await getConfigAndState();
  if (state.authToken && state.userInboxes && state.userInboxes.length > 0) {
    const selected =
      state.userInboxes.find((ib) => ib.id === state.activePrivateInboxId) ||
      state.userInboxes[0];
    return {
      mode: 'account',
      id: selected.id,
      address: selected.address,
      token: state.authToken,
      expiresAt: selected.expires_at,
    };
  }

  if (state.guestInbox?.id && state.guestInbox?.token) {
    const expMs = new Date(state.guestInbox.expiresAt).getTime();
    if (!Number.isNaN(expMs) && expMs > Date.now() + 5000) {
      return {
        mode: 'guest',
        id: state.guestInbox.id,
        address: state.guestInbox.address,
        token: state.guestInbox.token,
        expiresAt: state.guestInbox.expiresAt,
      };
    }
  }

  const created = await apiRequest('/inboxes', {
    method: 'POST',
    body: {},
    apiBaseUrl: state.apiBaseUrl,
  });

  const newGuest = {
    id: created.id,
    address: created.address,
    token: created.access_token,
    expiresAt: created.expires_at,
  };
  await chrome.storage.local.set({
    guestInbox: newGuest,
    messages: [],
    latestOtp: null,
  });
  return { mode: 'guest', ...newGuest };
}

async function createFreshGuestInbox() {
  const state = await getConfigAndState();
  const created = await apiRequest('/inboxes', {
    method: 'POST',
    body: {},
    apiBaseUrl: state.apiBaseUrl,
  });
  const newGuest = {
    id: created.id,
    address: created.address,
    token: created.access_token,
    expiresAt: created.expires_at,
  };
  await chrome.storage.local.set({
    guestInbox: newGuest,
    messages: [],
    latestOtp: null,
    lastNotifiedMsgId: null,
  });
  return { mode: 'guest', ...newGuest };
}

async function syncMessages({ notifyNew = false } = {}) {
  const state = await getConfigAndState();
  let active = null;

  if (state.authToken && state.userInboxes?.length > 0) {
    const selected =
      state.userInboxes.find((ib) => ib.id === state.activePrivateInboxId) ||
      state.userInboxes[0];
    active = { id: selected.id, token: state.authToken, address: selected.address, mode: 'account' };
  } else if (state.guestInbox?.id && state.guestInbox?.token) {
    active = { ...state.guestInbox, mode: 'guest' };
  }

  if (!active) {
    await chrome.action.setBadgeText({ text: '' });
    return { messages: [], latestOtp: null };
  }

  try {
    const msgs = await apiRequest(`/inboxes/${active.id}/messages`, {
      token: active.token,
      apiBaseUrl: state.apiBaseUrl,
    });
    const list = Array.isArray(msgs) ? msgs : [];
    const otpMsg = list.find((m) => m.otp_detected && m.otp_code) || null;
    const latestOtp = otpMsg
      ? {
          code: otpMsg.otp_code,
          service: otpMsg.otp_service || otpMsg.from_address || 'Verification',
          messageId: otpMsg.id,
        }
      : null;

    await chrome.storage.local.set({
      messages: list.slice(0, 15),
      latestOtp,
    });

    await chrome.action.setBadgeText({ text: list.length > 0 ? String(list.length) : '' });
    await chrome.action.setBadgeBackgroundColor({ color: '#06b6d4' });

    if (notifyNew && active.mode === 'guest' && active.expiresAt) {
      const remainingMs = new Date(active.expiresAt).getTime() - Date.now();
      if (!Number.isNaN(remainingMs) && remainingMs > 0 && remainingMs <= 120000 && state.lastExpiryWarnedInboxId !== active.id) {
        await chrome.storage.local.set({ lastExpiryWarnedInboxId: active.id });
        await chrome.notifications.create(`tempmail-expiry-${active.id}`, {
          type: 'basic',
          iconUrl: chrome.runtime.getURL('icons/icon-128.png'),
          title: 'TempMail Inbox Expiring Soon',
          message: 'Less than 2 minutes left — open popup to extend (+10m) or upgrade to Save.',
          priority: 2,
        });
      }
    }

    if (notifyNew && list.length > 0 && list[0].id !== state.lastNotifiedMsgId) {
      const top = list[0];
      await chrome.storage.local.set({ lastNotifiedMsgId: top.id });
      const title = top.otp_code
        ? `OTP Code: ${top.otp_code}${top.otp_service ? ` (${top.otp_service})` : ''}`
        : 'New Temporary Email';
      await chrome.notifications.create(`tempmail-msg-${top.id}`, {
        type: 'basic',
        iconUrl: chrome.runtime.getURL('icons/icon-128.png'),
        title,
        message: top.subject || `From ${top.from_address || 'sender'}`,
        priority: 2,
      });
    }

    return { messages: list, latestOtp };
  } catch (err) {
    if (err?.status === 404 || err?.status === 410) {
      await chrome.storage.local.set({ guestInbox: null, messages: [], latestOtp: null });
      await chrome.action.setBadgeText({ text: '' });
    }
    return { messages: state.messages || [], latestOtp: state.latestOtp || null };
  }
}

async function syncAccountSession() {
  const state = await getConfigAndState();
  if (!state.authToken) return null;
  try {
    const profile = await apiRequest('/users/me', { token: state.authToken, apiBaseUrl: state.apiBaseUrl });
    const planName = (profile.plan_type || 'free').toLowerCase();
    const syncAllowed = ['personal', 'plus', 'pro'].includes(planName);

    if (!syncAllowed) {
      await chrome.storage.local.set({
        userProfile: profile,
        userInboxes: [],
        activePrivateInboxId: null,
        privacyShield: null,
        accountSyncLocked: true,
      });
      return { profile, inboxes: [], activePrivateInboxId: null, privacyShield: null, accountSyncLocked: true };
    }

    const [inboxes, shield] = await Promise.all([
      apiRequest('/users/me/inboxes', { token: state.authToken, apiBaseUrl: state.apiBaseUrl }),
      apiRequest('/users/me/privacy-shield', { token: state.authToken, apiBaseUrl: state.apiBaseUrl }),
    ]);
    const activeId =
      inboxes.some((ib) => ib.id === state.activePrivateInboxId)
        ? state.activePrivateInboxId
        : inboxes[0]?.id || null;
    await chrome.storage.local.set({
      userProfile: profile,
      userInboxes: inboxes,
      activePrivateInboxId: activeId,
      privacyShield: shield,
      accountSyncLocked: false,
    });
    return { profile, inboxes, activePrivateInboxId: activeId, privacyShield: shield, accountSyncLocked: false };
  } catch (err) {
    if (err?.status === 401) {
      await chrome.storage.local.set({
        authToken: null,
        userProfile: null,
        userInboxes: [],
        activePrivateInboxId: null,
        privacyShield: null,
      });
    }
    throw err;
  }
}

// --- Top-level synchronous listeners ---

chrome.runtime.onInstalled.addListener(async () => {
  await chrome.alarms.create(ALARM_POLL_NAME, { periodInMinutes: 0.5 });

  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({
    id: MENU_FILL_EMAIL,
    title: 'Fill TempMail Shield Email Address',
    contexts: ['editable'],
  });
  chrome.contextMenus.create({
    id: MENU_PASTE_OTP,
    title: 'Paste Latest TempMail OTP Code',
    contexts: ['editable'],
  });
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === ALARM_POLL_NAME) {
    await syncMessages({ notifyNew: true });
  }
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab?.id) return;
  try {
    if (info.menuItemId === MENU_FILL_EMAIL) {
      const inbox = await ensureActiveInbox();
      await chrome.tabs.sendMessage(tab.id, {
        type: 'TEMPMAIL_CONTEXT_FILL',
        kind: 'email',
        value: inbox.address,
      });
      return;
    }

    if (info.menuItemId === MENU_PASTE_OTP) {
      const { latestOtp } = await syncMessages({ notifyNew: false });
      const code = latestOtp?.code || '';
      await chrome.tabs.sendMessage(tab.id, {
        type: 'TEMPMAIL_CONTEXT_FILL',
        kind: code ? 'otp' : 'notice',
        value: code,
        message: code
          ? `Inserted OTP ${code}`
          : 'No verification OTP detected yet — open TempMail popup to refresh.',
      });
    }
  } catch (err) {
    console.warn('Context menu action skipped:', err?.message || err);
  }
});

chrome.notifications.onClicked.addListener(async () => {
  const { apiBaseUrl } = await getConfigAndState();
  const originUrl = (apiBaseUrl || DEFAULT_API_BASE).replace(/\/api\/v1\/?$/, '/');
  await chrome.tabs.create({ url: originUrl });
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    try {
      const state = await getConfigAndState();

      switch (message.type) {
        case 'GET_EXTENSION_STATE': {
          await ensureActiveInbox();
          await syncMessages({ notifyNew: false });
          const fresh = await getConfigAndState();
          sendResponse({ ok: true, state: fresh });
          break;
        }
        case 'ENSURE_EMAIL_FOR_FIELD': {
          const active = message.fresh
            ? await createFreshGuestInbox()
            : await ensureActiveInbox();
          sendResponse({ ok: true, address: active.address, mode: active.mode });
          break;
        }
        case 'GET_LATEST_OTP': {
          const synced = await syncMessages({ notifyNew: false });
          sendResponse({ ok: true, latestOtp: synced.latestOtp });
          break;
        }
        case 'GENERATE_GUEST_INBOX': {
          const created = await createFreshGuestInbox();
          await chrome.action.setBadgeText({ text: '' });
          sendResponse({ ok: true, guestInbox: created });
          break;
        }
        case 'EXTEND_GUEST_INBOX': {
          if (!state.guestInbox?.id) {
            throw new Error('No active guest inbox');
          }
          const updated = await apiRequest(`/inboxes/${state.guestInbox.id}/extend`, {
            method: 'POST',
            token: state.guestInbox.token,
            apiBaseUrl: state.apiBaseUrl,
          });
          const nextGuest = { ...state.guestInbox, expiresAt: updated.expires_at };
          await chrome.storage.local.set({ guestInbox: nextGuest });
          sendResponse({ ok: true, guestInbox: nextGuest });
          break;
        }
        case 'REFRESH_MESSAGES': {
          const synced = await syncMessages({ notifyNew: false });
          sendResponse({ ok: true, ...synced });
          break;
        }
        case 'LOGIN_ACCOUNT': {
          const auth = await apiRequest('/auth/login', {
            method: 'POST',
            body: { email: message.email, password: message.password },
            apiBaseUrl: state.apiBaseUrl,
          });
          await chrome.storage.local.set({ authToken: auth.access_token });
          const synced = await syncAccountSession();
          await syncMessages({ notifyNew: false });
          sendResponse({ ok: true, ...synced });
          break;
        }
        case 'LOGOUT_ACCOUNT': {
          await chrome.storage.local.set({
            authToken: null,
            userProfile: null,
            userInboxes: [],
            activePrivateInboxId: null,
            privacyShield: null,
            accountSyncLocked: false,
          });
          await syncMessages({ notifyNew: false });
          sendResponse({ ok: true });
          break;
        }
        case 'CREATE_MASKED_ALIAS': {
          const active = await ensureActiveInbox();
          const masked = await apiRequest(`/inboxes/${active.id}/masked-alias`, {
            method: 'POST',
            body: { hint: message.hint || 'web' },
            token: active.token,
            apiBaseUrl: state.apiBaseUrl,
          });
          await chrome.storage.local.set({ maskedAlias: masked.masked_address });
          sendResponse({ ok: true, maskedAlias: masked.masked_address });
          break;
        }
        case 'CREATE_PRIVATE_INBOX': {
          if (!state.authToken) throw new Error('Sign in first');
          const created = await apiRequest('/users/me/inboxes', {
            method: 'POST',
            body: {
              custom_label: message.custom_label || undefined,
              custom_alias: message.custom_alias || undefined,
              domain: message.domain || undefined,
            },
            token: state.authToken,
            apiBaseUrl: state.apiBaseUrl,
          });
          const updatedInboxes = [created, ...(state.userInboxes || [])];
          await chrome.storage.local.set({
            userInboxes: updatedInboxes,
            activePrivateInboxId: created.id,
          });
          await syncMessages({ notifyNew: false });
          sendResponse({ ok: true, inbox: created, userInboxes: updatedInboxes });
          break;
        }
        case 'SELECT_PRIVATE_INBOX': {
          await chrome.storage.local.set({ activePrivateInboxId: message.inboxId });
          await syncMessages({ notifyNew: false });
          const fresh = await getConfigAndState();
          sendResponse({ ok: true, state: fresh });
          break;
        }
        case 'SAVE_SETTINGS': {
          const nextUrl = (message.apiBaseUrl || DEFAULT_API_BASE).trim().replace(/\/$/, '');
          await chrome.storage.local.set({ apiBaseUrl: nextUrl });
          sendResponse({ ok: true, apiBaseUrl: nextUrl });
          break;
        }
        default:
          sendResponse({ ok: false, error: 'Unknown message type' });
      }
    } catch (err) {
      sendResponse({ ok: false, error: err?.message || 'Extension action failed' });
    }
  })();
  return true;
});
