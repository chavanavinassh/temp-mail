import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import api from '../api/client';
import { inboxApi } from '../api';
import type { MessageDetail, MessageSummary } from '../api';
import { SmartOtpCard } from './SmartOtpCard';

interface SharedInboxViewProps {
  shareToken: string;
  onExit: () => void;
}

export const SharedInboxView: React.FC<SharedInboxViewProps> = ({ shareToken, onExit }) => {
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'html' | 'text'>('html');
  const [pinInput, setPinInput] = useState('');
  const [submittedPin, setSubmittedPin] = useState<string | undefined>(undefined);

  const { data, isLoading, error, refetch, isRefetching } = useQuery({
    queryKey: ['sharedInbox', shareToken, submittedPin],
    queryFn: () => inboxApi.getSharedInbox(shareToken, submittedPin).then((r) => r.data),
    retry: false,
    refetchInterval: (query) => (query.state.error ? false : 5000),
  });

  const { data: selectedMessage } = useQuery<MessageDetail>({
    queryKey: ['sharedMessage', selectedMessageId, shareToken],
    queryFn: () =>
      api
        .get<MessageDetail>(`/messages/${selectedMessageId}`, {
          headers: { Authorization: `Bearer ${shareToken}` },
        })
        .then((r) => r.data),
    enabled: !!selectedMessageId,
  });

  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-16 text-center page-enter">
        <div className="card p-10 space-y-3">
          <div className="w-8 h-8 rounded-full border-2 border-cyan-400 border-t-transparent animate-spin mx-auto" />
          <p className="text-sm text-slate-600 dark:text-slate-300 font-medium">
            Loading read-only shared inbox…
          </p>
        </div>
      </div>
    );
  }

  if (error || !data) {
    const errStatus = (error as { response?: { status?: number } })?.response?.status;
    const isPinRequired = errStatus === 401 || (errStatus === 403 && Boolean(submittedPin));
    if (isPinRequired) {
      return (
        <div className="max-w-md mx-auto px-4 py-16 text-center page-enter">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSubmittedPin(pinInput.trim());
            }}
            className="card p-8 space-y-4"
          >
            <div className="text-4xl">🔐</div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">PIN-Protected Shared Inbox</h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {errStatus === 403 ? 'Incorrect PIN/passcode. Please try again.' : 'Enter the PIN or passcode shared by the inbox owner.'}
            </p>
            <input
              type="password"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              placeholder="Enter PIN / Passcode"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm text-center font-mono"
              required
            />
            <div className="flex items-center justify-center gap-2">
              <button type="button" onClick={onExit} className="btn-secondary text-xs px-4 py-2">Cancel</button>
              <button type="submit" className="btn-primary text-xs px-5 py-2">Unlock Shared Inbox</button>
            </div>
          </form>
        </div>
      );
    }

    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center page-enter">
        <div className="card p-8 space-y-4">
          <div className="text-4xl">🔒</div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Shared Inbox Unavailable
          </h2>
          <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400">
            This read-only share link is invalid, revoked, or has expired.
          </p>
          <button onClick={onExit} className="btn-primary text-xs px-5 py-2.5">
            Return to TempMail Home
          </button>
        </div>
      </div>
    );
  }

  const { inbox, messages } = data;

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 page-enter">
      <div className="flex items-center justify-between mb-6">
        <button onClick={onExit} className="btn-secondary text-xs">
          ← TempMail Home
        </button>
        <button
          onClick={() => refetch()}
          disabled={isRefetching}
          className="btn-secondary text-xs px-3 py-1.5"
        >
          {isRefetching ? 'Refreshing…' : '🔄 Refresh'}
        </button>
      </div>

      <div className="card mb-6 relative overflow-hidden">
        <div className="absolute top-0 inset-x-0 h-0.5 bg-gradient-to-r from-cyan-400 to-purple-600" />
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-[10px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border border-purple-300 dark:border-purple-500/40">
                🔗 Read-Only Shared Access
              </span>
              <span className="text-[11px] text-slate-500 dark:text-slate-400">
                Expires {new Date(inbox.expires_at).toLocaleString()}
              </span>
            </div>
            <div className="font-mono font-bold text-base sm:text-lg text-slate-900 dark:text-cyan-300 break-all select-all">
              {inbox.address}
            </div>
          </div>
          <span className="text-xs text-emerald-600 dark:text-emerald-400 font-semibold flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            Receive-Only
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-300 uppercase tracking-wide">
            Messages ({messages.length})
          </h2>
          {messages.length === 0 ? (
            <div className="card text-center py-10 text-xs text-slate-500 dark:text-slate-400">
              No messages in this shared inbox yet.
            </div>
          ) : (
            messages.map((msg: MessageSummary) => (
              <button
                key={msg.id}
                onClick={() => setSelectedMessageId(msg.id)}
                className={`w-full text-left card py-3.5 px-4 cursor-pointer transition-all hover:border-cyan-400/80 ${
                  selectedMessageId === msg.id ? 'border-cyan-500 ring-2 ring-cyan-500/25' : ''
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-semibold text-sm text-slate-900 dark:text-white truncate">
                    {msg.from_name || msg.from_address || 'Unknown sender'}
                  </span>
                  <span className="text-[11px] text-slate-400 shrink-0">
                    {new Date(msg.received_at).toLocaleTimeString()}
                  </span>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 truncate">
                  {msg.subject || '(no subject)'}
                </p>
                {msg.otp_code && (
                  <span className="mt-1.5 inline-block text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950 text-cyan-700 dark:text-cyan-300">
                    🔑 {msg.otp_code}
                  </span>
                )}
              </button>
            ))
          )}
        </div>

        <div>
          <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-300 uppercase tracking-wide mb-2">
            Message Detail
          </h2>
          {!selectedMessageId ? (
            <div className="card text-center py-14 text-xs text-slate-400">
              Select a message to inspect its content.
            </div>
          ) : !selectedMessage ? (
            <div className="card text-center py-14 text-xs text-slate-400">Loading message…</div>
          ) : (
            <div className="card space-y-4">
              {selectedMessage.otp_code && (
                <SmartOtpCard
                  otpCode={selectedMessage.otp_code}
                  service={selectedMessage.otp_service}
                  expiryHint={selectedMessage.otp_expiry_hint}
                />
              )}
              <div className="pb-3 border-b border-slate-200 dark:border-slate-800">
                <h3 className="font-bold text-slate-900 dark:text-white text-sm">
                  {selectedMessage.subject || '(no subject)'}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                  From: {selectedMessage.from_address || 'Unknown'}
                </p>
              </div>
              <div className="flex gap-2 text-xs">
                <button
                  onClick={() => setViewMode('html')}
                  className={`px-2.5 py-1 rounded-md font-medium cursor-pointer ${
                    viewMode === 'html'
                      ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                      : 'text-slate-500'
                  }`}
                >
                  HTML View
                </button>
                <button
                  onClick={() => setViewMode('text')}
                  className={`px-2.5 py-1 rounded-md font-medium cursor-pointer ${
                    viewMode === 'text'
                      ? 'bg-cyan-100 dark:bg-cyan-900/50 text-cyan-700 dark:text-cyan-300'
                      : 'text-slate-500'
                  }`}
                >
                  Plain Text
                </button>
              </div>
              {viewMode === 'html' && selectedMessage.body_html ? (
                <div
                  className="bg-white text-slate-900 rounded-xl p-4 border border-slate-200 dark:border-slate-700 prose prose-sm max-w-none overflow-x-auto"
                  dangerouslySetInnerHTML={{ __html: selectedMessage.body_html }}
                />
              ) : (
                <pre className="whitespace-pre-wrap text-xs font-mono bg-slate-50 dark:bg-slate-900 p-3 rounded-xl text-slate-700 dark:text-slate-300 overflow-x-auto">
                  {selectedMessage.body_text || '(No text body)'}
                </pre>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
