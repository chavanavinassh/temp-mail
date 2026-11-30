import React, { useState } from 'react';
import { billingApi, type CustomQuotePayload } from '../features/billing/api';

interface ProPlanRequestModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultEmail?: string;
  defaultName?: string;
}

export const ProPlanRequestModal: React.FC<ProPlanRequestModalProps> = ({
  isOpen,
  onClose,
  defaultEmail = '',
  defaultName = '',
}) => {
  const [name, setName] = useState(defaultName);
  const [email, setEmail] = useState(defaultEmail);
  const [organization, setOrganization] = useState('');
  const [expectedInboxes, setExpectedInboxes] = useState('500 - 2,500 Inboxes');
  const [customDomainsCount, setCustomDomainsCount] = useState<number>(5);
  const [retentionPreference, setRetentionPreference] = useState('90 Days');
  const [useCaseNotes, setUseCaseNotes] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [submittedId, setSubmittedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !email.trim()) {
      setError('Please provide your name and contact email.');
      return;
    }

    setError(null);
    setSubmitting(true);

    try {
      const payload: CustomQuotePayload = {
        name: name.trim(),
        email: email.trim(),
        organization: organization.trim() || undefined,
        expected_inboxes: expectedInboxes,
        custom_domains_count: customDomainsCount > 0 ? customDomainsCount : 1,
        retention_preference: retentionPreference,
        use_case_notes: useCaseNotes.trim() || undefined,
      };

      const res = await billingApi.requestCustomQuote(payload);
      setSubmittedId(res.data.inquiry_id);
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.message ||
        'Failed to submit custom quote request. Please try again.';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleClose = () => {
    setSubmittedId(null);
    setError(null);
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="pro-request-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-md p-4 animate-fade-in"
      onClick={(e) => {
        if (e.target === e.currentTarget) handleClose();
      }}
    >
      <div className="card bg-white/85 dark:bg-slate-900/85 backdrop-blur-2xl border-white/80 dark:border-white/10 rounded-3xl shadow-2xl max-w-lg w-full p-6 sm:p-7 space-y-5 max-h-[90vh] overflow-y-auto relative">
        <div className="absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-cyan-500/40 to-transparent" />
        {submittedId ? (
          <div className="text-center py-6 space-y-4">
            <div className="w-16 h-16 bg-cyan-100 dark:bg-cyan-900/40 text-cyan-600 dark:text-cyan-400 rounded-full flex items-center justify-center mx-auto text-3xl font-bold">
              ✓
            </div>
            <div>
              <h3 className="text-xl font-extrabold text-gray-900 dark:text-white">
                Quote Request Received!
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-md mx-auto">
                Thank you for your interest in Pro Plan On-Demand. Our enterprise scaling team will review your specifications and contact you shortly.
              </p>
            </div>
            <div className="p-3 bg-gray-50 dark:bg-gray-800/60 rounded-xl border border-gray-200 dark:border-gray-700 text-xs">
              <span className="text-gray-400 block text-[11px] uppercase tracking-wider font-semibold">
                Inquiry Reference ID
              </span>
              <span className="font-mono font-bold text-cyan-600 dark:text-cyan-400 text-sm">
                {submittedId}
              </span>
            </div>
            <button
              onClick={handleClose}
              className="btn-primary w-full py-2.5 rounded-xl text-xs font-semibold"
            >
              Done & Return to Pricing
            </button>
          </div>
        ) : (
          <>
            <div className="flex items-start justify-between">
              <div>
                <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300 mb-1.5">
                  ✦ On Demand & Custom Sizing
                </div>
                <h3
                  id="pro-request-modal-title"
                  className="text-lg font-extrabold text-gray-900 dark:text-white"
                >
                  Request Pro Plan Custom Quote
                </h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Custom inbox volumes, dedicated routing, and tailored SLAs for scaling platforms.
                </p>
              </div>
              <button
                onClick={handleClose}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 text-xl font-bold p-1 rounded-lg"
              >
                &times;
              </button>
            </div>

            {error && (
              <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-300 text-xs">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                    Your Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Alex Mercer"
                    className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                    Work Email *
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="alex@acmecorp.com"
                    className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                  Company / Organization
                </label>
                <input
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  placeholder="Acme Inc. or Independent Team"
                  className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                    Expected Inboxes
                  </label>
                  <select
                    value={expectedInboxes}
                    onChange={(e) => setExpectedInboxes(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                  >
                    <option value="100 - 500 Inboxes">100 - 500 Inboxes</option>
                    <option value="500 - 2,500 Inboxes">500 - 2,500 Inboxes</option>
                    <option value="2,500 - 10,000 Inboxes">2,500 - 10,000 Inboxes</option>
                    <option value="10,000+ Enterprise Fleets">10,000+ Enterprise Fleets</option>
                  </select>
                </div>
                <div>
                  <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                    Custom Domains Needed
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="500"
                    placeholder="5"
                    value={customDomainsCount}
                    onChange={(e) => setCustomDomainsCount(parseInt(e.target.value, 10) || 1)}
                    className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                  Message Retention Preference
                </label>
                <select
                  value={retentionPreference}
                  onChange={(e) => setRetentionPreference(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                >
                  <option value="30 Days">30 Days</option>
                  <option value="90 Days">90 Days (Recommended)</option>
                  <option value="180 Days">180 Days</option>
                  <option value="1 Year Custom">1 Year Enterprise Archive</option>
                </select>
              </div>

              <div>
                <label className="block text-gray-700 dark:text-gray-300 font-medium mb-1">
                  Specific Requirements or Architecture Notes
                </label>
                <textarea
                  rows={3}
                  value={useCaseNotes}
                  onChange={(e) => setUseCaseNotes(e.target.value)}
                  placeholder="Tell us about your testing volume, required concurrency, webhook dispatch needs, or regulatory requirements..."
                  className="w-full px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={handleClose}
                  className="px-4 py-2 border border-gray-200 dark:border-gray-700 rounded-xl text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="btn-primary px-5 py-2 rounded-xl font-semibold disabled:opacity-50"
                >
                  {submitting ? 'Submitting...' : 'Submit Custom Quote Request'}
                </button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
};
