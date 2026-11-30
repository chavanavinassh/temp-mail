import React, { useEffect, useState } from 'react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

/**
 * Progressive PWA Install button following modern Web Install API + beforeinstallprompt fallback.
 * Remains hidden in browsers that support neither mechanism.
 */
export const PwaInstallButton: React.FC = () => {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [supportsNativeInstall] = useState(() => {
    const navProto =
      typeof Navigator !== 'undefined'
        ? (Navigator.prototype as unknown as { install?: () => Promise<void> })
        : null;
    return Boolean(navProto && typeof navProto.install === 'function');
  });
  const [installing, setInstalling] = useState(false);
  const [installed, setInstalled] = useState(false);

  useEffect(() => {
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    return () => window.removeEventListener('beforeinstallprompt', onBeforeInstall);
  }, []);

  if (installed || (!supportsNativeInstall && !deferredPrompt)) {
    return null;
  }

  const handleInstall = async () => {
    if (installing) return;
    setInstalling(true);
    try {
      const navWithInstall = navigator as Navigator & { install?: () => Promise<void> };
      if (supportsNativeInstall && typeof navWithInstall.install === 'function') {
        await navWithInstall.install();
        setInstalled(true);
      } else if (deferredPrompt) {
        const promptEvent = deferredPrompt;
        setDeferredPrompt(null);
        await promptEvent.prompt();
        const { outcome } = await promptEvent.userChoice;
        if (outcome === 'accepted') {
          setInstalled(true);
        }
      }
    } catch {
      // User canceled or browser rejected install cleanly
    } finally {
      setInstalling(false);
    }
  };

  return (
    <button
      type="button"
      onClick={handleInstall}
      aria-disabled={installing}
      className="hidden sm:inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-xl bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 border border-cyan-300/70 dark:border-cyan-500/40 hover:bg-cyan-100 dark:hover:bg-cyan-900/60 cursor-pointer"
      title="Install TempMail Shield Mobile / Desktop App"
    >
      <span>📲</span>
      <span>{installing ? 'Installing…' : 'Install App'}</span>
    </button>
  );
};
