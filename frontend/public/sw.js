// TempMail Shield Service Worker (PWA offline recent OTP cache & Web Push actions)
const CACHE_NAME = 'tempmail-otp-cache-v1';

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('message', async (event) => {
  if (event.data && event.data.type === 'CACHE_RECENT_OTPS') {
    try {
      const cache = await caches.open(CACHE_NAME);
      const res = new Response(JSON.stringify(event.data.otps || []), {
        headers: { 'Content-Type': 'application/json' },
      });
      await cache.put('/_offline/recent-otps.json', res);
    } catch {
      // Ignore cache quota failures gracefully
    }
  }
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const otp = event.notification?.data?.otpCode;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ('focus' in client) {
          client.focus();
          if (otp) {
            client.postMessage({ type: 'COPY_OTP_FROM_NOTIFICATION', otpCode: otp });
          }
          return;
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow('/');
      }
      return undefined;
    })
  );
});
