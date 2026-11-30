import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { userApi } from '../api';
import type { OtpFeedItem } from '../api';
import { SmartOtpCard } from './SmartOtpCard';
import { hasPlanFeature } from '../utils/planFeatures';

interface SmartOtpCenterProps {
  planName?: string;
  features?: Record<string, boolean>;
  onNavigatePricing?: () => void;
}

function formatRelativeTime(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  if (diff < 60000) return 'just now';
  if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
  return new Date(dateStr).toLocaleDateString();
}

export const SmartOtpCenter: React.FC<SmartOtpCenterProps> = ({
  planName = 'free',
  features,
  onNavigatePricing,
}) => {
  const [filterQuery, setFilterQuery] = useState('');
  const isEligible = hasPlanFeature({ plan_name: planName, features }, 'otp_center');

  const { data: otpData, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['otpFeed'],
    queryFn: () => userApi.getOtpFeed().then((r) => r.data),
    enabled: isEligible,
    refetchInterval: isEligible ? 5000 : false,
  });

  if (!isEligible) {
    return (
      <div className="p-8 text-center rounded-2xl border border-dashed border-cyan-300 dark:border-cyan-900 bg-cyan-50/40 dark:bg-cyan-950/20 max-w-2xl mx-auto my-8">
        <div className="w-12 h-12 mx-auto rounded-full bg-cyan-100 dark:bg-cyan-900 flex items-center justify-center text-2xl mb-3">
          🔑
        </div>
        <h3 className="text-lg font-bold text-gray-900 dark:text-white mb-2">
          Smart OTP Center is a Personal+ Feature
        </h3>
        <p className="text-sm text-gray-600 dark:text-gray-400 mb-6">
          Aggregate, extract, and share verification codes from your active private and family inboxes in one real-time stream.
        </p>
        <button
          onClick={onNavigatePricing}
          className="btn-primary text-xs font-bold px-5 py-2.5 cursor-pointer shadow-sm"
        >
          Upgrade to Personal ($2.99/mo)
        </button>
      </div>
    );
  }

  const items = otpData?.otps || [];
  const filteredItems = items.filter((item: OtpFeedItem) => {
    if (!filterQuery) return true;
    const q = filterQuery.toLowerCase();
    return (
      item.otp_code.toLowerCase().includes(q) ||
      (item.otp_service && item.otp_service.toLowerCase().includes(q)) ||
      (item.subject && item.subject.toLowerCase().includes(q)) ||
      item.inbox_address.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-gray-900 dark:text-white">
              Smart OTP Center
            </h2>
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
              Live Stream
            </span>
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
            Real-time feed of parsed 2FA codes, login tokens, and verification keys across all your inboxes.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="text"
            value={filterQuery}
            onChange={(e) => setFilterQuery(e.target.value)}
            placeholder="Filter by service or code..."
            className="input text-xs py-1.5 px-3 w-48 sm:w-64"
          />
          <button
            onClick={() => refetch()}
            disabled={isRefetching}
            className="btn-secondary text-xs px-3 py-1.5 flex items-center gap-1 cursor-pointer disabled:opacity-50"
            title="Refresh OTPs"
          >
            <span>🔄</span>
            <span>{isRefetching ? 'Checking...' : 'Refresh'}</span>
          </button>
        </div>
      </div>

      {/* OTP Stream */}
      {isLoading ? (
        <div className="text-center py-16 text-sm text-gray-400">Loading OTP feed...</div>
      ) : filteredItems.length === 0 ? (
        <div className="card text-center py-16 border-dashed">
          <div className="text-4xl mb-3">🔑</div>
          <p className="text-gray-700 dark:text-gray-300 font-semibold text-sm">
            No OTPs detected yet
          </p>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-sm mx-auto">
            When you register or sign in using any of your private inboxes, verification codes will automatically be detected and stream here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredItems.map((item: OtpFeedItem) => (
            <div
              key={item.id}
              className="card p-4 hover:border-blue-400 dark:hover:border-blue-600 transition-colors"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between text-xs text-gray-500 dark:text-gray-400 mb-2 gap-1">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-gray-900 dark:text-white">
                    {item.inbox_address}
                  </span>
                  {item.from_address && (
                    <span className="text-[11px] text-gray-400">
                      via {item.from_address}
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-gray-400 font-mono">
                  {formatRelativeTime(item.received_at)}
                </div>
              </div>

              <SmartOtpCard
                otpCode={item.otp_code}
                service={item.otp_service}
                expiryHint={item.otp_expiry_hint}
              />

              {item.subject && (
                <div className="text-xs text-gray-600 dark:text-gray-400 mt-1 truncate">
                  Subject: <span className="font-medium">{item.subject}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
