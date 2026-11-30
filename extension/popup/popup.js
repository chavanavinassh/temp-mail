/**
 * TempMail Shield Popup Script
 * Strict MV3 CSP compliant (no inline handlers, all async/await).
 */
const els = {
  planBadge: document.getElementById('plan-badge'),
  activeAddress: document.getElementById('active-address'),
  inboxExpiry: document.getElementById('inbox-expiry'),
  copyAddressBtn: document.getElementById('copy-address-btn'),
  refreshBtn: document.getElementById('refresh-btn'),
  newInboxBtn: document.getElementById('new-inbox-btn'),
  maskAliasBtn: document.getElementById('mask-alias-btn'),
  extendInboxBtn: document.getElementById('extend-inbox-btn'),
  openWebBtn: document.getElementById('open-web-btn'),
  toggleAccountBtn: document.getElementById('toggle-account-btn'),
  inboxSelectWrap: document.getElementById('inbox-select-wrap'),
  privateInboxSelect: document.getElementById('private-inbox-select'),
  otpBanner: document.getElementById('otp-banner'),
  otpService: document.getElementById('otp-service'),
  otpCode: document.getElementById('otp-code'),
  copyOtpBtn: document.getElementById('copy-otp-btn'),
  accountPanel: document.getElementById('account-panel'),
  signedOutView: document.getElementById('signed-out-view'),
  signedInView: document.getElementById('signed-in-view'),
  loginEmail: document.getElementById('login-email'),
  loginPassword: document.getElementById('login-password'),
  loginSubmitBtn: document.getElementById('login-submit-btn'),
  createAliasInput: document.getElementById('create-alias-input'),
  createDomainSelect: document.getElementById('create-domain-select'),
  createPrivateBtn: document.getElementById('create-private-btn'),
  logoutBtn: document.getElementById('logout-btn'),
  apiBaseInput: document.getElementById('api-base-input'),
  saveApiBtn: document.getElementById('save-api-btn'),
  messagesList: document.getElementById('messages-list'),
  msgCount: document.getElementById('msg-count'),
  statusBar: document.getElementById('status-bar'),
};

function setStatus(text) {
  els.statusBar.textContent = text || '';
}

function formatExpiry(iso) {
  if (!iso) return 'Active';
  const diff = new Date(iso).getTime() - Date.now();
  if (Number.isNaN(diff) || diff <= 0) return 'Expired';
  const mins = Math.floor(diff / 60000);
  if (mins >= 1440) return `${Math.floor(mins / 1440)}d left`;
  if (mins >= 60) return `${Math.floor(mins / 60)}h left`;
  return `${mins}m left`;
}

function renderState(state) {
  if (!state) return;
  els.apiBaseInput.value = state.apiBaseUrl || 'http://localhost:5173/api/v1';

  const isSignedIn = Boolean(state.authToken && state.userProfile);
  if (isSignedIn) {
    const planLabel = (state.userProfile.plan_type || 'free').toUpperCase();
    els.planBadge.textContent = state.accountSyncLocked ? `${planLabel} (Upgrade for Sync)` : `${planLabel} Account`;
    els.signedOutView.classList.add('tm-hidden');
    els.signedInView.classList.remove('tm-hidden');
    els.createPrivateBtn.disabled = Boolean(state.accountSyncLocked);
  } else {
    els.planBadge.textContent = 'Guest Mode';
    els.signedOutView.classList.remove('tm-hidden');
    els.signedInView.classList.add('tm-hidden');
  }

  const domains = state.privacyShield?.available_domains || [];
  els.createDomainSelect.textContent = '';
  for (let i = 0; i < domains.length; i += 1) {
    const opt = document.createElement('option');
    opt.value = i === 0 ? '' : domains[i].domain;
    opt.textContent = domains[i].label;
    els.createDomainSelect.appendChild(opt);
  }

  if (isSignedIn && state.userInboxes?.length > 0) {
    els.inboxSelectWrap.classList.remove('tm-hidden');
    els.privateInboxSelect.textContent = '';
    for (const ib of state.userInboxes) {
      const opt = document.createElement('option');
      opt.value = ib.id;
      opt.textContent = `${ib.custom_label ? `${ib.custom_label} — ` : ''}${ib.address}`;
      if (ib.id === state.activePrivateInboxId) opt.selected = true;
      els.privateInboxSelect.appendChild(opt);
    }
    const active =
      state.userInboxes.find((ib) => ib.id === state.activePrivateInboxId) || state.userInboxes[0];
    els.activeAddress.textContent = active.address;
    els.inboxExpiry.textContent = formatExpiry(active.expires_at);
  } else if (state.guestInbox) {
    els.inboxSelectWrap.classList.add('tm-hidden');
    els.activeAddress.textContent = state.guestInbox.address;
    els.inboxExpiry.textContent = formatExpiry(state.guestInbox.expiresAt);
  } else {
    els.inboxSelectWrap.classList.add('tm-hidden');
    els.activeAddress.textContent = 'Click New to generate address';
    els.inboxExpiry.textContent = '';
  }

  if (state.latestOtp?.code) {
    els.otpBanner.classList.remove('tm-hidden');
    els.otpService.textContent = `${state.latestOtp.service || 'Verification'} OTP`;
    els.otpCode.textContent = state.latestOtp.code;
  } else {
    els.otpBanner.classList.add('tm-hidden');
  }

  const msgs = state.messages || [];
  els.msgCount.textContent = String(msgs.length);
  els.messagesList.textContent = '';
  if (msgs.length === 0) {
    const empty = document.createElement('li');
    empty.className = 'tm-msg-item';
    empty.textContent = 'Waiting for incoming emails or OTP verification codes...';
    els.messagesList.appendChild(empty);
  } else {
    for (const msg of msgs) {
      const li = document.createElement('li');
      li.className = 'tm-msg-item';
      const subj = document.createElement('div');
      subj.className = 'tm-msg-subj';
      subj.textContent = msg.subject || '(No Subject)';
      const meta = document.createElement('div');
      meta.className = 'tm-msg-meta';
      meta.textContent = `${msg.from_address || 'Unknown'}${msg.otp_code ? ` · OTP ${msg.otp_code}` : ''}`;
      li.append(subj, meta);
      els.messagesList.appendChild(li);
    }
  }
}

async function loadState() {
  const res = await chrome.runtime.sendMessage({ type: 'GET_EXTENSION_STATE' });
  if (res?.ok) {
    renderState(res.state);
  } else {
    setStatus(res?.error || 'Could not reach backend');
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadState();
});

els.copyAddressBtn.addEventListener('click', async () => {
  const addr = els.activeAddress.textContent;
  if (!addr || addr.includes(' ')) return;
  await navigator.clipboard.writeText(addr);
  setStatus('Address copied to clipboard!');
});

els.copyOtpBtn.addEventListener('click', async () => {
  const code = els.otpCode.textContent;
  if (!code) return;
  await navigator.clipboard.writeText(code);
  setStatus(`Copied OTP ${code}!`);
});

els.refreshBtn.addEventListener('click', async () => {
  setStatus('Checking for new mail...');
  await chrome.runtime.sendMessage({ type: 'REFRESH_MESSAGES' });
  await loadState();
  setStatus('Inbox synced');
});

els.newInboxBtn.addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'GENERATE_GUEST_INBOX' });
  if (res?.ok) {
    await loadState();
    setStatus('Generated fresh disposable inbox!');
  } else {
    setStatus(res?.error || 'Failed to create inbox');
  }
});

els.maskAliasBtn.addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'CREATE_MASKED_ALIAS', hint: 'shield' });
  if (res?.ok && res.maskedAlias) {
    await navigator.clipboard.writeText(res.maskedAlias);
    setStatus(`Copied masked alias: ${res.maskedAlias}`);
  } else {
    setStatus(res?.error || 'Failed to mask alias');
  }
});

els.extendInboxBtn.addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'EXTEND_GUEST_INBOX' });
  if (res?.ok) {
    await loadState();
    setStatus('Extended timer by +10 minutes');
  } else {
    setStatus(res?.error || 'Extend unavailable');
  }
});

els.openWebBtn.addEventListener('click', async () => {
  const baseUrl = (els.apiBaseInput.value || 'http://localhost:5173/api/v1').replace(/\/api\/v1\/?$/, '/');
  await chrome.tabs.create({ url: baseUrl });
});

els.toggleAccountBtn.addEventListener('click', () => {
  els.accountPanel.classList.toggle('tm-hidden');
});

els.loginSubmitBtn.addEventListener('click', async () => {
  const email = els.loginEmail.value.trim();
  const password = els.loginPassword.value;
  if (!email || !password) return;
  setStatus('Signing in...');
  const res = await chrome.runtime.sendMessage({ type: 'LOGIN_ACCOUNT', email, password });
  if (res?.ok) {
    els.loginPassword.value = '';
    await loadState();
    setStatus('Account synced!');
  } else {
    setStatus(res?.error || 'Sign-in failed');
  }
});

els.logoutBtn.addEventListener('click', async () => {
  await chrome.runtime.sendMessage({ type: 'LOGOUT_ACCOUNT' });
  await loadState();
  setStatus('Signed out');
});

els.privateInboxSelect.addEventListener('change', async (e) => {
  await chrome.runtime.sendMessage({ type: 'SELECT_PRIVATE_INBOX', inboxId: e.target.value });
  await loadState();
});

els.createPrivateBtn.addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({
    type: 'CREATE_PRIVATE_INBOX',
    custom_alias: els.createAliasInput.value.trim(),
    domain: els.createDomainSelect.value || undefined,
  });
  if (res?.ok) {
    els.createAliasInput.value = '';
    await loadState();
    setStatus(`Created ${res.inbox.address}`);
  } else {
    setStatus(res?.error || 'Failed to create private inbox');
  }
});

els.saveApiBtn.addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({
    type: 'SAVE_SETTINGS',
    apiBaseUrl: els.apiBaseInput.value.trim(),
  });
  if (res?.ok) {
    setStatus(`Saved API base URL`);
    await loadState();
  }
});
