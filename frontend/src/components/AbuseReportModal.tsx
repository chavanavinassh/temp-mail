import React, { useState } from 'react';
import { abuseApi } from '../api';

interface AbuseReportModalProps {
  isOpen: boolean;
  onClose: () => void;
  inboxId: string;
}

export const AbuseReportModal: React.FC<AbuseReportModalProps> = ({
  isOpen,
  onClose,
  inboxId,
}) => {
  const [reportType, setReportType] = useState('phishing');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      await abuseApi.report({
        inbox_id: inboxId,
        report_type: reportType,
        description: description.trim() || undefined,
      });
      setSubmitted(true);
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error?.message ||
        'Failed to submit abuse report. Please try again.';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleClose = () => {
    setSubmitted(false);
    setError(null);
    setDescription('');
    setReportType('phishing');
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="abuse-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-md p-4 animate-fade-in"
    >
      <div className="card bg-white/85 dark:bg-slate-900/85 backdrop-blur-2xl border-white/80 dark:border-white/10 rounded-3xl w-full max-w-md shadow-2xl overflow-hidden p-6 relative">
        <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-red-500/40 to-transparent" />
        <button
          onClick={handleClose}
          aria-label="Close modal"
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-colors p-1"
        >
          ✕
        </button>

        <h2
          id="abuse-modal-title"
          className="text-xl font-bold text-slate-900 dark:text-white flex items-center gap-2 mb-2"
        >
          <span role="img" aria-label="shield">🛡️</span> Report Inbox Abuse
        </h2>

        {submitted ? (
          <div className="py-4 text-center space-y-4">
            <div className="w-12 h-12 mx-auto rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 flex items-center justify-center text-2xl font-bold">
              ✓
            </div>
            <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
              Report Submitted
            </h3>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Thank you for keeping our disposable email service safe. Inboxes receiving multiple abuse reports are automatically suspended.
            </p>
            <button
              onClick={handleClose}
              className="w-full mt-4 py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 dark:bg-slate-100 dark:hover:bg-slate-200 text-white dark:text-slate-900 font-medium transition-colors"
            >
              Close
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4 mt-4">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Reporting inbox ID: <code className="font-mono text-emerald-600 dark:text-emerald-400">{inboxId.slice(0, 8)}...</code>
            </p>

            {error && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-900 text-red-700 dark:text-red-300 text-xs"
              >
                {error}
              </div>
            )}

            <div>
              <label
                htmlFor="report-type"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Report Reason
              </label>
              <select
                id="report-type"
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
              >
                <option value="phishing">Phishing / Credential Harvesting</option>
                <option value="malware">Malware / Malicious Attachment</option>
                <option value="spam">Spam / Unsolicited Bulk Email</option>
                <option value="abusive">Harassment or Abusive Content</option>
                <option value="other">Other Violation</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="report-description"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Details / Description (Optional)
              </label>
              <textarea
                id="report-description"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Provide details about why this inbox should be suspended..."
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div className="flex gap-2 justify-end pt-2">
              <button
                type="button"
                onClick={handleClose}
                className="px-4 py-2 text-sm font-medium rounded-xl text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 text-sm font-semibold rounded-xl bg-red-600 hover:bg-red-700 text-white shadow-xs transition-colors disabled:opacity-50"
              >
                {submitting ? 'Submitting...' : 'Submit Report'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
