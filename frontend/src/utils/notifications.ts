const PUSH_ENABLED_KEY = 'tempmail_otp_push_enabled';

export function isBrowserNotificationSupported(): boolean {
  return typeof window !== 'undefined' && 'Notification' in window;
}

export function getBrowserNotificationPermission(): NotificationPermission | 'unsupported' {
  if (!isBrowserNotificationSupported()) return 'unsupported';
  return window.Notification.permission;
}

export function isOtpPushEnabled(): boolean {
  try {
    return (
      localStorage.getItem(PUSH_ENABLED_KEY) === 'true' &&
      getBrowserNotificationPermission() === 'granted'
    );
  } catch {
    return false;
  }
}

export function setOtpPushEnabled(enabled: boolean): void {
  try {
    localStorage.setItem(PUSH_ENABLED_KEY, String(enabled));
  } catch {
    // ignore storage errors
  }
}

export async function requestOtpPushPermission(): Promise<boolean> {
  if (!isBrowserNotificationSupported()) return false;
  if (window.Notification.permission === 'granted') {
    setOtpPushEnabled(true);
    return true;
  }
  if (window.Notification.permission === 'denied') {
    setOtpPushEnabled(false);
    return false;
  }
  try {
    const result = await window.Notification.requestPermission();
    const granted = result === 'granted';
    setOtpPushEnabled(granted);
    return granted;
  } catch {
    return false;
  }
}

export function notifyNewOtpEmail(params: {
  from?: string | null;
  subject?: string | null;
  otpCode?: string | null;
  otpService?: string | null;
}): void {
  if (!isOtpPushEnabled() || getBrowserNotificationPermission() !== 'granted') return;
  const title = params.otpCode
    ? `🔑 ${params.otpCode}${params.otpService ? ` · ${params.otpService}` : ' Verification Code'}`
    : '✉️ New Temporary Email Received';
  const body = params.subject
    ? `${params.subject}${params.from ? ` — ${params.from}` : ''}`
    : `From ${params.from || 'unknown sender'}`;

  try {
    const notifOptions: NotificationOptions & { actions?: Array<{ action: string; title: string }> } = {
      body,
      icon: '/icons/app-192.png',
      tag: params.otpCode ? `otp-${params.otpCode}` : 'tempmail-new-email',
      data: { otpCode: params.otpCode || null },
    };
    if (params.otpCode) {
      notifOptions.actions = [{ action: 'copy-otp', title: `Copy ${params.otpCode}` }];
    }
    if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
      navigator.serviceWorker.ready
        .then((reg) => reg.showNotification(title, notifOptions))
        .catch(() => new window.Notification(title, notifOptions));
    } else {
      new window.Notification(title, notifOptions);
    }
  } catch {
    // gracefully ignore environments rejecting Notification construction
  }
}

export async function cacheOfflineRecentOtps(otps: Array<{ otp_code: string; otp_service?: string | null; received_at: string }>): Promise<void> {
  if (typeof window === 'undefined' || !('caches' in window)) return;
  try {
    const cache = await window.caches.open('tempmail-otp-cache-v1');
    await cache.put(
      '/_offline/recent-otps.json',
      new Response(JSON.stringify(otps.slice(0, 15)), { headers: { 'Content-Type': 'application/json' } })
    );
  } catch {
    // ignore offline cache errors
  }
}
