/**
 * TempMail Shield Content Script
 * Injects a Shadow DOM inline autofill trigger on signup email & OTP fields.
 * Uses batched requestAnimationFrame updates and never blocks the host main thread.
 */
(() => {
  const BOUND_ATTR = 'data-tempmail-shield-bound';
  let activeMenuHost = null;

  function isEmailInput(el) {
    if (!(el instanceof HTMLInputElement)) return false;
    if (el.disabled || el.readOnly) return false;
    const type = (el.type || 'text').toLowerCase();
    if (['hidden', 'password', 'checkbox', 'radio', 'submit', 'button', 'file', 'search'].includes(type)) {
      return false;
    }
    if (type === 'email') return true;
    const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
    if (ac.includes('email')) return true;
    const hint = `${el.name || ''} ${el.id || ''} ${el.placeholder || ''} ${el.getAttribute('aria-label') || ''}`.toLowerCase();
    return /\b(e-?mail|mail)\b/.test(hint);
  }

  function isOtpInput(el) {
    if (!(el instanceof HTMLInputElement)) return false;
    if (el.disabled || el.readOnly) return false;
    const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
    if (ac === 'one-time-code') return true;
    const hint = `${el.name || ''} ${el.id || ''} ${el.placeholder || ''} ${el.getAttribute('aria-label') || ''}`.toLowerCase();
    return /\b(otp|verification|verify[-_ ]?code|passcode|2fa|mfa)\b/.test(hint);
  }

  function setInputValueAndNotify(input, value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
    if (setter) {
      setter.call(input, value);
    } else {
      input.value = value;
    }
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
    input.focus();
  }

  function showToast(text) {
    const toast = document.createElement('div');
    toast.className = 'tempmail-toast-banner';
    toast.setAttribute('role', 'status');
    toast.textContent = text;
    document.body.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 2800);
  }

  function closeOpenMenu() {
    if (activeMenuHost) {
      activeMenuHost.remove();
      activeMenuHost = null;
    }
  }

  function openFieldMenu(inputEl, mode) {
    closeOpenMenu();
    const rect = inputEl.getBoundingClientRect();
    const host = document.createElement('div');
    host.style.position = 'fixed';
    host.style.top = `${Math.min(window.innerHeight - 160, rect.bottom + 6)}px`;
    host.style.left = `${Math.max(8, Math.min(window.innerWidth - 260, rect.left))}px`;
    host.style.zIndex = '2147483647';

    const shadow = host.attachShadow({ mode: 'open' });
    const style = document.createElement('style');
    style.textContent = `
      .tm-card {
        width: 248px;
        background: rgba(15, 23, 42, 0.96);
        color: #f8fafc;
        border: 1px solid rgba(34, 211, 238, 0.45);
        border-radius: 14px;
        padding: 10px;
        box-shadow: 0 14px 32px rgba(0, 0, 0, 0.45);
        font-family: Inter, system-ui, -apple-system, sans-serif;
        backdrop-filter: blur(14px);
      }
      .tm-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-size: 11px;
        font-weight: 700;
        color: #67e8f9;
        margin-bottom: 8px;
      }
      .tm-close {
        background: transparent;
        border: none;
        color: #94a3b8;
        cursor: pointer;
        font-size: 13px;
        padding: 2px 5px;
      }
      .tm-btn {
        width: 100%;
        text-align: left;
        background: rgba(30, 41, 59, 0.85);
        color: #f1f5f9;
        border: 1px solid rgba(71, 85, 105, 0.55);
        border-radius: 10px;
        padding: 8px 10px;
        margin-top: 6px;
        font-size: 12px;
        font-weight: 600;
        cursor: pointer;
      }
      .tm-btn:hover, .tm-btn:focus-visible {
        border-color: #22d3ee;
        background: rgba(8, 145, 178, 0.25);
        outline: none;
      }
      .tm-primary {
        background: linear-gradient(135deg, #06b6d4, #2563eb);
        border-color: transparent;
        color: #ffffff;
      }
    `;

    const card = document.createElement('div');
    card.className = 'tm-card';
    card.setAttribute('role', 'dialog');
    card.setAttribute('aria-label', 'TempMail Shield Autofill');

    const head = document.createElement('div');
    head.className = 'tm-head';
    const title = document.createElement('span');
    title.textContent = mode === 'otp' ? 'TempMail Smart OTP' : 'TempMail Shield';
    const closeBtn = document.createElement('button');
    closeBtn.className = 'tm-close';
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Close autofill menu');
    closeBtn.textContent = '×';
    closeBtn.addEventListener('click', closeOpenMenu);
    head.append(title, closeBtn);
    card.appendChild(head);

    if (mode === 'email') {
      const fillCurrentBtn = document.createElement('button');
      fillCurrentBtn.type = 'button';
      fillCurrentBtn.className = 'tm-btn tm-primary';
      fillCurrentBtn.textContent = 'Fill Active Temp Email';
      fillCurrentBtn.addEventListener('click', async () => {
        const res = await chrome.runtime.sendMessage({ type: 'ENSURE_EMAIL_FOR_FIELD', fresh: false });
        if (res?.ok && res.address) {
          setInputValueAndNotify(inputEl, res.address);
          showToast(`Filled ${res.address}`);
        } else {
          showToast(res?.error || 'Could not reach TempMail server');
        }
        closeOpenMenu();
      });

      const fillFreshBtn = document.createElement('button');
      fillFreshBtn.type = 'button';
      fillFreshBtn.className = 'tm-btn';
      fillFreshBtn.textContent = 'Generate New Burner Address';
      fillFreshBtn.addEventListener('click', async () => {
        const res = await chrome.runtime.sendMessage({ type: 'ENSURE_EMAIL_FOR_FIELD', fresh: true });
        if (res?.ok && res.address) {
          setInputValueAndNotify(inputEl, res.address);
          showToast(`Created & filled ${res.address}`);
        } else {
          showToast(res?.error || 'Could not generate inbox');
        }
        closeOpenMenu();
      });
      card.append(fillCurrentBtn, fillFreshBtn);
    }

    const otpBtn = document.createElement('button');
    otpBtn.type = 'button';
    otpBtn.className = mode === 'otp' ? 'tm-btn tm-primary' : 'tm-btn';
    otpBtn.textContent = 'Paste Latest OTP Code';
    otpBtn.addEventListener('click', async () => {
      const res = await chrome.runtime.sendMessage({ type: 'GET_LATEST_OTP' });
      if (res?.ok && res.latestOtp?.code) {
        setInputValueAndNotify(inputEl, res.latestOtp.code);
        showToast(`Inserted OTP ${res.latestOtp.code}`);
      } else {
        showToast('No OTP received yet for active inbox.');
      }
      closeOpenMenu();
    });
    card.appendChild(otpBtn);

    shadow.append(style, card);
    document.body.appendChild(host);
    activeMenuHost = host;
  }

  function attachBadge(inputEl, mode) {
    if (inputEl.getAttribute(BOUND_ATTR)) return;
    inputEl.setAttribute(BOUND_ATTR, mode);

    const badgeHost = document.createElement('span');
    badgeHost.style.position = 'fixed';
    badgeHost.style.zIndex = '2147483646';
    badgeHost.style.display = 'none';

    const shadow = badgeHost.attachShadow({ mode: 'open' });
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = mode === 'otp' ? 'OTP' : 'TM';
    btn.title = mode === 'otp' ? 'Paste latest TempMail OTP' : 'Fill TempMail disposable address';
    btn.setAttribute('aria-label', btn.title);
    btn.style.cssText = `
      height: 22px;
      padding: 0 7px;
      border-radius: 7px;
      border: 1px solid rgba(34, 211, 238, 0.55);
      background: rgba(15, 23, 42, 0.92);
      color: #67e8f9;
      font-family: Inter, system-ui, sans-serif;
      font-size: 10px;
      font-weight: 800;
      letter-spacing: 0.4px;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(0,0,0,0.25);
    `;
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      openFieldMenu(inputEl, mode);
    });
    shadow.appendChild(btn);
    document.body.appendChild(badgeHost);

    const reposition = () => {
      if (!document.contains(inputEl)) {
        badgeHost.remove();
        return;
      }
      const rect = inputEl.getBoundingClientRect();
      if (rect.width < 60 || rect.height < 16) {
        badgeHost.style.display = 'none';
        return;
      }
      badgeHost.style.display = 'inline-block';
      badgeHost.style.top = `${rect.top + (rect.height - 22) / 2}px`;
      badgeHost.style.left = `${rect.right - 42}px`;
    };

    inputEl.addEventListener('focus', reposition);
    inputEl.addEventListener('mouseenter', reposition);
  }

  async function scanInputs() {
    const inputs = Array.from(document.querySelectorAll('input')).filter(
      (el) => !el.getAttribute(BOUND_ATTR) && (isEmailInput(el) || isOtpInput(el))
    );
    const BATCH = 20;
    for (let i = 0; i < inputs.length; i += BATCH) {
      const slice = inputs.slice(i, i + BATCH);
      await new Promise((resolve) =>
        requestAnimationFrame(() => {
          for (const el of slice) {
            attachBadge(el, isOtpInput(el) ? 'otp' : 'email');
          }
          resolve();
        })
      );
      if (globalThis.scheduler?.yield) {
        await scheduler.yield();
      }
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.type === 'TEMPMAIL_CONTEXT_FILL') {
      const target = document.activeElement;
      if ((message.kind === 'email' || message.kind === 'otp') && target instanceof HTMLInputElement && message.value) {
        setInputValueAndNotify(target, message.value);
        showToast(message.kind === 'email' ? `Filled ${message.value}` : `Inserted OTP ${message.value}`);
      } else if (message.value) {
        navigator.clipboard?.writeText(message.value).catch(() => {});
        showToast(`Copied ${message.value} to clipboard`);
      } else if (message.message) {
        showToast(message.message);
      }
      sendResponse({ ok: true });
    }
    return false;
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeOpenMenu();
  });

  scanInputs();
  const observer = new MutationObserver(() => {
    scanInputs();
  });
  observer.observe(document.documentElement, { childList: true, subtree: true });
})();
