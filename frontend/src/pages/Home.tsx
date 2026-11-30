import { useEffect, useState, type MouseEvent, type ReactNode } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { inboxApi } from '../api';
import { ConsumerGuide } from '../components/ConsumerGuide';
import { Icon, type IconName } from '../components/Icons';

interface HomeProps {
  onInboxCreated: (session: { id: string; address: string; token: string; expiresAt: string }) => void;
  onNavigatePricing?: () => void;
  onNavigateDeveloper?: () => void;
  activeInboxAddress?: string | null;
  onResumeInbox?: () => void;
}

type Tone = 'cyan' | 'emerald' | 'purple' | 'amber';

const TONE_CLASS: Record<Tone, string> = {
  cyan: '',
  emerald: 'icon-tile-emerald',
  purple: 'icon-tile-purple',
  amber: 'icon-tile-amber',
};

/** Card with a cursor-following spotlight (updates CSS vars read by .card-glow::before). */
function SpotlightCard({ children, className = '' }: { children: ReactNode; className?: string }) {
  const handleMove = (e: MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--mx', `${e.clientX - rect.left}px`);
    e.currentTarget.style.setProperty('--my', `${e.clientY - rect.top}px`);
  };
  return (
    <div onMouseMove={handleMove} className={`card-glow ${className}`}>
      {children}
    </div>
  );
}

const SECURITY_FEATURES: { icon: IconName; tone: Tone; title: string; desc: string; badge: string }[] = [
  {
    icon: 'eye',
    tone: 'cyan',
    title: 'Tracking Pixel Protection',
    desc: 'Automatically neutralizes 0x0 and 1x1 surveillance web beacons and blocks IP logger trackers before they ever render.',
    badge: 'Privacy Shield',
  },
  {
    icon: 'sparkles',
    tone: 'emerald',
    title: 'HTML Sanitization',
    desc: 'All email HTML bodies are scrubbed server-side to prevent cross-site scripting (XSS), deceptive forms, and clickjacking.',
    badge: 'Safe Render',
  },
  {
    icon: 'bug',
    tone: 'amber',
    title: 'Attachment Malware Scanning',
    desc: 'Incoming file attachments are screened against real-time ClamAV malware signatures. Suspicious payloads are quarantined instantly.',
    badge: 'Zero Infection',
  },
  {
    icon: 'shieldCheck',
    tone: 'purple',
    title: 'SPF, DKIM & DMARC Telemetry',
    desc: 'Cryptographic reverse DNS alignment and DKIM signature verification ensure you know if an email sender was spoofed.',
    badge: 'Sender Verified',
  },
  {
    icon: 'clock',
    tone: 'cyan',
    title: 'Automatic Inbox Expiration',
    desc: 'Temporary mailboxes auto-purge after your selected lifetime (10m to 90 days). Messages, attachments, and tokens are permanently destroyed.',
    badge: 'Zero Traces',
  },
  {
    icon: 'lock',
    tone: 'emerald',
    title: 'Private Inbox Access Controls',
    desc: 'Access tokens guard your mail stream. Generate read-only share URLs and ephemeral QR tokens for mobile handoff.',
    badge: 'Protected Access',
  },
];

const QUICK_FEATURES: { icon: IconName; tone: Tone; title: string; text: string }[] = [
  { icon: 'bolt', tone: 'amber', title: 'Instant Email', text: 'Ready in 0.5s with 1-click copy' },
  { icon: 'clock', tone: 'cyan', title: '+10 Min Timer', text: 'Extend inbox lifetime anytime' },
  { icon: 'bell', tone: 'purple', title: 'Sound Alerts', text: 'Live chime on incoming emails' },
  { icon: 'key', tone: 'emerald', title: 'Smart OTP Extractor', text: '1-click copy for verification codes' },
  { icon: 'shield', tone: 'cyan', title: 'Pixel Stripper', text: '100% tracking pixels blocked' },
  { icon: 'phone', tone: 'purple', title: 'QR Mobile Sync', text: 'Scan to check inbox on your phone' },
  { icon: 'layers', tone: 'amber', title: 'Multi-View Reader', text: 'HTML, Plain Text, & Safe view' },
  { icon: 'trash', tone: 'emerald', title: 'Auto-Purge', text: 'No logs or records left behind' },
];

const TRUST_ITEMS = [
  'Strictly Receive-Only',
  'No Registration Needed',
  'Tracking Pixels Blocked',
  'OTP Auto-Detected',
  'Malware-Scanned Attachments',
  'SPF · DKIM · DMARC Checks',
  'Auto-Purge on Expiry',
  'Developer API & Webhooks',
];

const STATS = [
  { value: '0.5s', label: 'To a fresh inbox' },
  { value: '100%', label: 'Receive-only' },
  { value: '0', label: 'Trackers rendered' },
  { value: '10m', label: 'Default lifetime' },
];

function formatCountdown(totalSeconds: number): string {
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export default function Home({
  onInboxCreated,
  onNavigatePricing,
  onNavigateDeveloper,
  activeInboxAddress,
  onResumeInbox,
}: HomeProps) {
  const [error, setError] = useState<string | null>(null);
  const [copiedPreview, setCopiedPreview] = useState(false);
  const [copiedOtpPreview, setCopiedOtpPreview] = useState(false);
  const [previewSeconds, setPreviewSeconds] = useState(594);
  const [selectedDomain, setSelectedDomain] = useState('');

  const { data: publicDomains = [] } = useQuery({
    queryKey: ['publicDomains'],
    queryFn: async () => {
      const res = await inboxApi.listPublicDomains();
      return res.data;
    },
    staleTime: 60_000,
  });

  // Decorative countdown in the live preview card (loops so it never reaches zero)
  useEffect(() => {
    const id = setInterval(() => {
      setPreviewSeconds((s) => (s <= 1 ? 600 : s - 1));
    }, 1000);
    return () => clearInterval(id);
  }, []);

  const createMutation = useMutation({
    mutationFn: () =>
      inboxApi.create(
        selectedDomain ? { domain: selectedDomain } : undefined
      ),
    onSuccess: (response) => {
      const data = response.data;
      if (!data.access_token) {
        setError('Failed to create inbox: no access token returned.');
        return;
      }
      onInboxCreated({
        id: data.id,
        address: data.address,
        token: data.access_token,
        expiresAt: data.expires_at,
      });
    },
    onError: (err: any) => {
      setError(err?.response?.data?.detail || 'Failed to create inbox. Please try again.');
    },
  });

  const handleCopyPreview = async () => {
    try {
      await navigator.clipboard.writeText('developer.sandbox73@tempmail.live');
      setCopiedPreview(true);
      setTimeout(() => setCopiedPreview(false), 2000);
    } catch {
      // ignore
    }
  };

  const handleCopyOtpPreview = async () => {
    try {
      await navigator.clipboard.writeText('849201');
      setCopiedOtpPreview(true);
      setTimeout(() => setCopiedOtpPreview(false), 2000);
    } catch {
      // ignore
    }
  };

  const startInbox = () => {
    setError(null);
    createMutation.mutate();
  };



  return (
    <main className="w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-16 page-enter">
      {/* ===================== HERO ===================== */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-14 items-center mb-16">
        <div className="lg:col-span-7 text-center lg:text-left">
          <div
            className="reveal inline-flex items-center gap-2 px-3.5 py-1.5 text-xs font-semibold text-cyan-700 dark:text-cyan-300 bg-cyan-50/80 dark:bg-cyan-950/50 border border-cyan-300/70 dark:border-cyan-500/30 rounded-full mb-6 backdrop-blur"
            style={{ ['--reveal-delay' as string]: '0ms' }}
          >
            <span className="relative flex w-2 h-2">
              <span className="pulse-ring w-2 h-2 rounded-full bg-emerald-400 text-emerald-400 absolute" />
              <span className="w-2 h-2 rounded-full bg-emerald-400 relative" />
            </span>
            <span>Temporary Email — Instant &amp; Private</span>
          </div>

          <h1
            className="reveal text-4xl sm:text-5xl lg:text-7xl font-extrabold text-slate-900 dark:text-white mb-6 tracking-tight leading-[1.08]"
            style={{ ['--reveal-delay' as string]: '80ms' }}
          >
            Your inbox,
            <br className="hidden sm:block" />{' '}
            <span className="text-gradient">disposable by design.</span>
          </h1>

          <p
            className="reveal text-slate-600 dark:text-slate-300 text-base sm:text-lg lg:text-xl mb-9 leading-relaxed max-w-2xl mx-auto lg:mx-0"
            style={{ ['--reveal-delay' as string]: '160ms' }}
          >
            Keep spam, trackers and data brokers out of your real inbox. Get a private address in under a second,
            watch OTP codes appear instantly, and let it vanish on its own. 100% receive-only.
          </p>

          <div
            className="reveal flex flex-col sm:flex-row items-center justify-center lg:justify-start gap-3.5 mb-7"
            style={{ ['--reveal-delay' as string]: '240ms' }}
          >
            <button
              onClick={startInbox}
              disabled={createMutation.isPending}
              className="btn-primary btn-shine w-full sm:w-auto text-base py-4 px-8 font-bold gap-2.5 rounded-2xl shadow-glow-cyan"
              aria-label="Create a temporary inbox"
            >
              <Icon name="mail" className="w-5 h-5" />
              <span>{createMutation.isPending ? 'Generating your private inbox…' : 'Create Free Inbox'}</span>
              {!createMutation.isPending && <Icon name="arrowRight" className="w-4 h-4" />}
            </button>

            <button
              onClick={() => {
                if (onNavigateDeveloper) onNavigateDeveloper();
                else if (onNavigatePricing) onNavigatePricing();
              }}
              className="btn-secondary w-full sm:w-auto text-base py-4 px-7 font-semibold gap-2 rounded-2xl"
              aria-label="Explore Developer Platform"
            >
              <Icon name="code" className="w-5 h-5" />
              <span>Explore Developer Platform</span>
            </button>
          </div>

          {publicDomains.length > 0 && (
            <div className="reveal flex flex-wrap items-center justify-center lg:justify-start gap-2 mb-5 text-xs text-slate-600 dark:text-slate-300">
              <span className="font-medium text-slate-500 dark:text-slate-400">Inbox domain:</span>
              {publicDomains.length > 1 ? (
                <select
                  aria-label="Choose disposable email domain"
                  value={selectedDomain || publicDomains[0].domain}
                  onChange={(e) => setSelectedDomain(e.target.value)}
                  className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white/80 dark:bg-slate-900/80 text-xs font-mono text-slate-800 dark:text-slate-100"
                >
                  {publicDomains.map((d) => (
                    <option key={d.domain} value={d.domain}>
                      @{d.domain}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 font-mono text-cyan-700 dark:text-cyan-300">
                  @{publicDomains[0].domain}
                </span>
              )}
            </div>
          )}

          {activeInboxAddress && onResumeInbox && (
            <div className="mb-6 reveal" style={{ ['--reveal-delay' as string]: '280ms' }}>
              <button
                onClick={onResumeInbox}
                className="inline-flex items-center gap-2 text-xs font-semibold px-4 py-2.5 rounded-xl bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/20 hover:-translate-y-0.5 transition-all cursor-pointer"
              >
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span>Resume Active Inbox:</span>
                <span className="font-mono font-bold">{activeInboxAddress}</span>
                <Icon name="arrowRight" className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <ul
            className="reveal flex flex-wrap items-center justify-center lg:justify-start gap-x-5 gap-y-2 text-xs text-slate-500 dark:text-slate-400"
            style={{ ['--reveal-delay' as string]: '320ms' }}
          >
            {['Strictly Receive-Only', 'Zero Registration', 'Auto-Purges on Expiration'].map((t) => (
              <li key={t} className="flex items-center gap-1.5 font-medium">
                <Icon name="check" className="w-4 h-4 text-emerald-500" strokeWidth={2.5} />
                {t}
              </li>
            ))}
          </ul>

          {error && (
            <p
              className="text-red-600 dark:text-red-400 text-xs mt-5 bg-red-50/80 dark:bg-red-950/40 backdrop-blur-sm p-3 rounded-xl border border-red-200 dark:border-red-900 inline-block"
              role="alert"
            >
              {error}
            </p>
          )}
        </div>


        {/* Live inbox preview */}
        <div className="lg:col-span-5 w-full reveal" style={{ ['--reveal-delay' as string]: '200ms' }}>
          <div className="float-soft relative">
            <div aria-hidden="true" className="absolute -inset-4 rounded-[2rem] bg-gradient-to-tr from-cyan-500/25 via-indigo-500/20 to-fuchsia-500/25 blur-2xl" />
            <div className="card relative p-5 sm:p-6 overflow-hidden rounded-3xl border-slate-200 dark:border-cyan-500/30 shadow-glass">
              <div className="absolute top-0 inset-x-0 h-1 bg-gradient-to-r from-cyan-400 via-indigo-400 to-fuchsia-500" />

              <div className="mb-4">
                <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 mb-2">
                  <span className="font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                    <span className="relative flex w-2 h-2">
                      <span className="pulse-ring w-2 h-2 rounded-full bg-emerald-400 text-emerald-400 absolute" />
                      <span className="w-2 h-2 rounded-full bg-emerald-400 relative" />
                    </span>
                    Live Inbox Stream
                  </span>
                  <span className="font-mono text-cyan-600 dark:text-cyan-400 font-bold inline-flex items-center gap-1" aria-label="Preview countdown">
                    <Icon name="clock" className="w-3.5 h-3.5" />
                    {formatCountdown(previewSeconds)}
                  </span>
                </div>
                <div className="progress-track mb-3" aria-hidden="true">
                  <div className="progress-fill" style={{ width: `${(previewSeconds / 600) * 100}%` }} />
                </div>
                <button
                  type="button"
                  onClick={handleCopyPreview}
                  className="inbox-address w-full flex items-center justify-between gap-2 cursor-pointer group hover:border-cyan-400/80 transition-all text-left"
                  title="Click to simulate copy"
                >
                  <span className="truncate font-mono font-bold text-slate-800 dark:text-cyan-300">
                    developer.sandbox73@tempmail.live
                  </span>
                  <span className="shrink-0 text-xs font-bold text-cyan-600 dark:text-cyan-400 inline-flex items-center gap-1 group-hover:scale-105 transition-transform">
                    <Icon name={copiedPreview ? 'check' : 'copy'} className="w-3.5 h-3.5" strokeWidth={2.25} />
                    {copiedPreview ? 'Copied' : 'Copy'}
                  </span>
                </button>
              </div>

              <div className="mail-pop mb-4 p-3.5 rounded-2xl bg-gradient-to-r from-cyan-500/15 via-indigo-500/15 to-fuchsia-500/15 border border-cyan-500/30 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="icon-tile !w-10 !h-10 !rounded-xl">
                    <Icon name="key" className="w-5 h-5" />
                  </span>
                  <div className="min-w-0">
                    <div className="text-[10px] font-bold text-cyan-700 dark:text-cyan-300 truncate">
                      GitHub 2FA Verification · Expires in 5m
                    </div>
                    <div className="font-mono font-black text-xl text-slate-900 dark:text-white tracking-widest">849-201</div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleCopyOtpPreview}
                  className="btn-primary text-[11px] px-3 py-1.5 rounded-lg font-bold shrink-0"
                >
                  {copiedOtpPreview ? '✓ Copied' : 'Copy Code'}
                </button>
              </div>


              <div className="space-y-2 text-xs">
                <div className="p-3 rounded-xl bg-slate-100/80 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/60 hover:border-cyan-500/40 transition-colors">
                  <div className="flex items-center justify-between font-semibold text-slate-900 dark:text-white mb-0.5">
                    <span>GitHub Security</span>
                    <span className="text-[10px] text-slate-400">Just now</span>
                  </div>
                  <p className="text-slate-600 dark:text-slate-400 truncate">Your one-time authentication passcode is 849-201</p>
                  <div className="mt-2 flex gap-1.5">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] bg-cyan-100 dark:bg-cyan-950 text-cyan-700 dark:text-cyan-300 font-bold">
                      <Icon name="key" className="w-3 h-3" strokeWidth={2.25} /> OTP
                    </span>
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 font-bold">
                      <Icon name="shield" className="w-3 h-3" strokeWidth={2.25} /> 1 Pixel Blocked
                    </span>
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-slate-100/80 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/60 hover:border-cyan-500/40 transition-colors">
                  <div className="flex items-center justify-between font-semibold text-slate-900 dark:text-white mb-0.5">
                    <span>Stripe Billing Team</span>
                    <span className="text-[10px] text-slate-400">2m ago</span>
                  </div>
                  <p className="text-slate-600 dark:text-slate-400 truncate">Verify your merchant webhook endpoint</p>
                  <div className="mt-2 flex gap-1.5">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300 font-bold">
                      <Icon name="shieldCheck" className="w-3 h-3" strokeWidth={2.25} /> Verify Link
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200 dark:border-slate-800 text-center">
                <button
                  onClick={startInbox}
                  className="text-xs font-bold text-cyan-600 dark:text-cyan-400 hover:text-cyan-500 inline-flex items-center gap-1.5 cursor-pointer group"
                >
                  <span>Launch Live Disposable Inbox Now</span>
                  <Icon name="arrowRight" className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ===================== STATS ===================== */}
      <section aria-label="Key facts" className="mb-14">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4">
          {STATS.map((s) => (
            <div key={s.label} className="card !p-5 text-center">
              <div className="text-3xl sm:text-4xl font-black tracking-tight text-gradient">{s.value}</div>
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mt-1">{s.label}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ===================== TRUST MARQUEE ===================== */}
      <section
        aria-label="Platform guarantees"
        className="mb-20 overflow-hidden rounded-2xl border border-slate-200/70 dark:border-slate-800/70 bg-white/50 dark:bg-slate-900/40 backdrop-blur py-4"
      >
        <div className="marquee" aria-hidden="true">
          {[...TRUST_ITEMS, ...TRUST_ITEMS].map((t, i) => (
            <span
              key={`${t}-${i}`}
              className="inline-flex items-center gap-2 mx-6 text-sm font-semibold text-slate-600 dark:text-slate-300 whitespace-nowrap"
            >
              <Icon name="shieldCheck" className="w-4 h-4 text-cyan-500" />
              {t}
            </span>
          ))}
        </div>
      </section>


      {/* ===================== SECURITY ===================== */}
      <section className="mb-20">
        <div className="text-center max-w-3xl mx-auto mb-12">
          <span className="text-xs font-bold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 bg-cyan-50 dark:bg-cyan-950/60 px-3.5 py-1.5 rounded-full border border-cyan-300 dark:border-cyan-500/40">
            Enterprise-Grade Inbound Security
          </span>
          <h2 className="text-3xl sm:text-5xl font-extrabold text-slate-900 dark:text-white mt-5 tracking-tight">
            Comprehensive Privacy &amp; Threat Defense
          </h2>
          <p className="text-slate-600 dark:text-slate-400 text-base sm:text-lg mt-3">
            Engineered exclusively as a receive-only platform. Zero spam relaying, zero tracking web beacons, and zero permanent logs.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5 sm:gap-6">
          {SECURITY_FEATURES.map((item) => (
            <SpotlightCard key={item.title} className="p-6 flex flex-col">
              <div className="relative flex items-center justify-between mb-5">
                <span className={`icon-tile ${TONE_CLASS[item.tone]}`}>
                  <Icon name={item.icon} className="w-6 h-6" />
                </span>
                <span className="text-[10px] font-mono font-bold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-cyan-300 border border-slate-300 dark:border-slate-700">
                  {item.badge}
                </span>
              </div>
              <h3 className="relative font-bold text-lg text-slate-900 dark:text-white mb-2">{item.title}</h3>
              <p className="relative text-slate-600 dark:text-slate-400 text-sm leading-relaxed">{item.desc}</p>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* ===================== QUICK FEATURES ===================== */}
      <section className="mb-20">
        <div className="text-center max-w-2xl mx-auto mb-10">
          <h2 className="text-2xl sm:text-4xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            Everything you need, <span className="text-gradient">nothing you don&apos;t</span>
          </h2>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4 w-full">
          {QUICK_FEATURES.map(({ icon, tone, title, text }) => (
            <SpotlightCard key={title} className="py-6 px-4 flex flex-col items-center text-center cursor-default">
              <span className={`icon-tile mb-3 ${TONE_CLASS[tone]}`}>
                <Icon name={icon} className="w-5 h-5" />
              </span>
              <div className="relative text-slate-900 dark:text-white font-bold text-sm">{title}</div>
              <div className="relative text-slate-500 dark:text-slate-400 font-medium text-xs mt-1">{text}</div>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* ===================== FINAL CTA ===================== */}
      <section className="mb-20">
        <div className="relative overflow-hidden rounded-3xl border border-cyan-500/30 bg-gradient-to-br from-cyan-500/15 via-indigo-500/15 to-fuchsia-500/15 px-6 py-12 sm:py-16 text-center">
          <div aria-hidden="true" className="aurora aurora-a -top-20 -left-20 w-72 h-72 bg-cyan-400/40" />
          <div aria-hidden="true" className="aurora aurora-b -bottom-24 -right-16 w-80 h-80 bg-fuchsia-500/30" />
          <div className="relative">
            <h2 className="text-3xl sm:text-5xl font-extrabold text-slate-900 dark:text-white tracking-tight mb-4">
              Ready for a cleaner inbox?
            </h2>
            <p className="text-slate-600 dark:text-slate-300 text-base sm:text-lg max-w-xl mx-auto mb-8">
              No sign-up. No tracking. Your private address is one click away.
            </p>
            <button
              onClick={startInbox}
              disabled={createMutation.isPending}
              className="btn-primary btn-shine text-base py-4 px-9 font-bold gap-2.5 rounded-2xl shadow-glow-cyan"
            >
              <Icon name="bolt" className="w-5 h-5" />
              <span>{createMutation.isPending ? 'Generating…' : 'Get my free address'}</span>
            </button>
          </div>
        </div>
      </section>

      {/* Comprehensive Consumer Guide & FAQ */}
      <ConsumerGuide />
    </main>
  );
}

