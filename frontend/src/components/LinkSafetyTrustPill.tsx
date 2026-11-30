import React from 'react';

interface LinkSafetyData {
  auth_trust_pill: 'verified' | 'partial' | 'caution' | 'unverified' | string;
  auth_trust_label: string;
  link_count: number;
  link_warnings: Array<{ type: string; url: string; detail: string }>;
  verification_links?: string[];
}

interface LinkSafetyTrustPillProps {
  linkSafety?: LinkSafetyData;
  spfStatus?: string | null;
  dkimStatus?: string | null;
  dmarcStatus?: string | null;
  isSuspicious?: boolean;
}

export const LinkSafetyTrustPill: React.FC<LinkSafetyTrustPillProps> = ({
  linkSafety,
  spfStatus,
  dkimStatus,
  dmarcStatus,
  isSuspicious,
}) => {
  const pill =
    linkSafety?.auth_trust_pill ||
    (isSuspicious || spfStatus === 'fail' || dkimStatus === 'fail'
      ? 'caution'
      : spfStatus === 'pass' && dkimStatus === 'pass'
      ? 'verified'
      : spfStatus === 'pass' || dkimStatus === 'pass'
      ? 'partial'
      : 'unverified');

  const label =
    linkSafety?.auth_trust_label ||
    (pill === 'verified'
      ? 'Verified Sender'
      : pill === 'caution'
      ? 'Caution'
      : pill === 'partial'
      ? 'Partially Verified'
      : 'Unverified');

  const styles =
    pill === 'verified'
      ? 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-200 border-emerald-300 dark:border-emerald-700'
      : pill === 'caution'
      ? 'bg-red-100 dark:bg-red-950/60 text-red-800 dark:text-red-200 border-red-300 dark:border-red-700'
      : pill === 'partial'
      ? 'bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-200 border-amber-300 dark:border-amber-700'
      : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700';

  const icon = pill === 'verified' ? '✓' : pill === 'caution' ? '⚠️' : pill === 'partial' ? '◐' : '○';
  const warnings = linkSafety?.link_warnings || [];

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2.5 py-0.5 rounded-full border ${styles}`}>
          <span>{icon}</span>
          <span>{label}</span>
        </span>
        {dmarcStatus && dmarcStatus !== 'none' && (
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-semibold uppercase">
            DMARC {dmarcStatus}
          </span>
        )}
        {typeof linkSafety?.link_count === 'number' && linkSafety.link_count > 0 && (
          <span className="text-[10px] text-slate-500 dark:text-slate-400">
            {linkSafety.link_count} link{linkSafety.link_count > 1 ? 's' : ''} scanned passively
          </span>
        )}
      </div>

      {warnings.length > 0 && (
        <div role="alert" className="p-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700 text-[11px] text-amber-900 dark:text-amber-200 space-y-1">
          <div className="font-bold">⚠️ Inbound Link-Safety Inspection Warnings</div>
          {warnings.slice(0, 3).map((w, idx) => (
            <div key={idx} className="font-mono text-[10px] break-all">
              • [{w.type}] {w.detail}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
