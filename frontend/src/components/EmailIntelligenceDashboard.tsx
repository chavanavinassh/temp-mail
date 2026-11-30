import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { userApi } from '../api';
import type { TopSenderStat } from '../api';
import { hasPlanFeature } from '../utils/planFeatures';

interface EmailIntelligenceDashboardProps {
  planName?: string;
  features?: Record<string, boolean>;
  onNavigatePricing?: () => void;
}

export const EmailIntelligenceDashboard: React.FC<EmailIntelligenceDashboardProps> = ({
  planName = 'free',
  features,
  onNavigatePricing,
}) => {
  const isEligible = hasPlanFeature({ plan_name: planName, features }, 'email_intelligence');

  const { data: stats, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['emailIntelligence'],
    queryFn: () => userApi.getEmailIntelligence().then((r) => r.data),
    enabled: isEligible,
  });

  if (!isEligible) {
    return (
      <div className="p-8 text-center rounded-2xl border border-dashed border-purple-300 dark:border-purple-900 bg-purple-50/40 dark:bg-purple-950/20 max-w-2xl mx-auto my-8">
        <div className="w-12 h-12 mx-auto rounded-full bg-purple-100 dark:bg-purple-900 flex items-center justify-center text-2xl mb-3">
          📊
        </div>
        <h3 className="text-lg font-bold text-gray-900 dark:text-white mb-2">
          Email Intelligence Analytics is a Plus Family & Pro Feature
        </h3>
        <p className="text-sm text-gray-600 dark:text-gray-400 mb-6">
          Gain deep visibility into incoming email traffic, tracking pixel interception rates, top sender distributions, and malware quarantine telemetry.
        </p>
        <button
          onClick={onNavigatePricing}
          className="btn-primary text-xs font-bold px-5 py-2.5 bg-purple-600 hover:bg-purple-700 cursor-pointer shadow-sm"
        >
          Upgrade to Plus Family ($5.99/mo)
        </button>
      </div>
    );
  }

  if (isLoading) {
    return <div className="text-center py-16 text-sm text-gray-400">Loading Email Intelligence...</div>;
  }

  const total = stats?.total_received || 0;
  const categories = stats?.categories || { otp: 0, promotional: 0, social: 0, transactional: 0 };
  const topSenders = stats?.top_senders || [];

  const getPct = (val: number) => (total > 0 ? Math.round((val / total) * 100) : 0);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-gray-900 dark:text-white">
              Email Intelligence Analytics
            </h2>
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300">
              Live Telemetry
            </span>
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
            Real-time traffic categorization, privacy pixel neutralization, and sender behavior telemetry.
          </p>
        </div>

        <button
          onClick={() => refetch()}
          disabled={isRefetching}
          className="btn-secondary text-xs px-3 py-1.5 flex items-center gap-1 cursor-pointer self-start sm:self-auto disabled:opacity-50"
        >
          <span>🔄</span>
          <span>{isRefetching ? 'Updating...' : 'Refresh Metrics'}</span>
        </button>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* KPI 1: Total Received */}
        <div className="card p-5 border-l-4 border-l-cyan-500 flex flex-col justify-between">
          <div className="text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
            Total Messages
          </div>
          <div className="text-3xl font-extrabold text-gray-900 dark:text-white my-2">
            {total}
          </div>
          <div className="text-[11px] text-gray-400">
            Received across all private inboxes
          </div>
        </div>

        {/* KPI 2: OTP Ratio */}
        <div className="card p-5 border-l-4 border-l-amber-500 flex flex-col justify-between">
          <div className="text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
            OTP vs General Ratio
          </div>
          <div className="text-3xl font-extrabold text-amber-600 dark:text-amber-400 my-2">
            {stats?.otp_ratio_percent ?? 0}%
          </div>
          <div className="text-[11px] text-gray-400">
            Automated verification emails detected
          </div>
        </div>

        {/* KPI 3: Spy Pixels Neutralized */}
        <div className="card p-5 border-l-4 border-l-emerald-500 flex flex-col justify-between">
          <div className="text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
            Spy Pixels Neutralized
          </div>
          <div className="text-3xl font-extrabold text-emerald-600 dark:text-emerald-400 my-2">
            {stats?.tracking_pixels_blocked ?? 0}
          </div>
          <div className="text-[11px] text-gray-400">
            Tracking beacons stripped from HTML bodies
          </div>
        </div>

        {/* KPI 4: Attachment Security */}
        <div className="card p-5 border-l-4 border-l-purple-500 flex flex-col justify-between">
          <div className="text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
            Attachment Health
          </div>
          <div className="text-3xl font-extrabold text-purple-600 dark:text-purple-400 my-2">
            {stats?.clean_attachments ?? 0}
            <span className="text-xs font-normal text-gray-400 ml-1">clean</span>
          </div>
          <div className="text-[11px] text-red-500">
            {stats?.quarantined_attachments ?? 0} quarantined threats
          </div>
        </div>
      </div>

      {/* Breakdown Sections */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Category Breakdown Card */}
        <div className="card p-5 space-y-4">
          <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
            Traffic Categorization
          </h3>

          <div className="space-y-3">
            {/* OTP */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-semibold text-gray-700 dark:text-gray-300">🔑 Authentication / OTP</span>
                <span className="font-mono text-gray-500">{categories.otp} ({getPct(categories.otp)}%)</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-800 rounded-full h-2">
                <div
                  className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${getPct(categories.otp)}%` }}
                />
              </div>
            </div>

            {/* Promotional */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-semibold text-gray-700 dark:text-gray-300">🛍️ Marketing / Promotional</span>
                <span className="font-mono text-gray-500">{categories.promotional} ({getPct(categories.promotional)}%)</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-800 rounded-full h-2">
                <div
                  className="bg-purple-600 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${getPct(categories.promotional)}%` }}
                />
              </div>
            </div>

            {/* Social */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-semibold text-gray-700 dark:text-gray-300">💬 Social & Community</span>
                <span className="font-mono text-gray-500">{categories.social} ({getPct(categories.social)}%)</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-800 rounded-full h-2">
                <div
                  className="bg-indigo-500 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${getPct(categories.social)}%` }}
                />
              </div>
            </div>

            {/* Transactional */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-semibold text-gray-700 dark:text-gray-300">📄 System & Transactional</span>
                <span className="font-mono text-gray-500">{categories.transactional} ({getPct(categories.transactional)}%)</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-800 rounded-full h-2">
                <div
                  className="bg-emerald-600 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${getPct(categories.transactional)}%` }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Top Senders Leaderboard */}
        <div className="card p-5 space-y-4">
          <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
            Top 5 Sender Domains
          </h3>

          {topSenders.length === 0 ? (
            <div className="text-center py-8 text-xs text-gray-400">
              No sender activity recorded yet.
            </div>
          ) : (
            <div className="space-y-3">
              {topSenders.map((s: TopSenderStat, idx: number) => (
                <div
                  key={s.sender}
                  className="flex items-center justify-between p-2.5 rounded-xl bg-gray-50 dark:bg-gray-800/50 border border-gray-100 dark:border-gray-800 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded-full bg-blue-100 dark:bg-blue-900/60 text-blue-700 dark:text-blue-300 text-[10px] font-bold flex items-center justify-center">
                      {idx + 1}
                    </span>
                    <span className="font-mono font-medium text-gray-900 dark:text-white truncate max-w-[200px]">
                      {s.sender}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-gray-500">
                    <span className="font-semibold text-gray-900 dark:text-white">{s.count} msgs</span>
                    <span className="text-[10px] text-gray-400">({s.percentage}%)</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
