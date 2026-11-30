export interface PlanTier {
  id: string;
  name: string;
  display_name: string;
  max_inboxes: number;
  retention_seconds: number;
  max_message_size_bytes: number;
  api_access: boolean;
  webhook_access: boolean;
  custom_domain_access: boolean;
  max_storage_bytes?: number;
  max_custom_domains?: number;
  max_team_seats?: number;
  api_rate_limit_per_min?: number;
  otp_extraction_tier?: string;
  auth_signals_tier?: string;
  audit_logs_retention_days?: number;
  secure_sharing_configurable?: boolean;
  priority_support?: boolean;
  max_wildcard_aliases?: number;
  features?: Record<string, boolean>;
  feature_limits?: Record<string, number>;
  price_usd_monthly: number;
  price_inr_monthly: number | null;
  is_active: boolean;
}

export interface CheckoutResponse {
  checkout_url: string;
  session_id: string;
}

export interface PortalResponse {
  portal_url: string;
}

export interface SubscriptionInfo {
  plan: PlanTier;
  status: string;
  payment_provider: string | null;
  provider_subscription_id: string | null;
  current_period_start: string | null;
  current_period_end: string | null;
}

export type SupportedCurrency = 'USD' | 'EUR' | 'GBP' | 'INR';
export type BillingInterval = 'month' | 'year';

export function detectUserCurrency(): SupportedCurrency {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    const lang = (navigator.language || '').toLowerCase();

    // India & South Asia
    if (tz.includes('Kolkata') || tz.includes('Calcutta') || lang.includes('en-in') || lang.startsWith('hi')) {
      return 'INR';
    }
    // United Kingdom
    if (tz.includes('London') || lang === 'en-gb') {
      return 'GBP';
    }
    // European Union
    if (
      tz.startsWith('Europe/') ||
      ['de', 'fr', 'es', 'it', 'nl', 'pt', 'el', 'pl', 'sv', 'da', 'fi'].some((code) => lang.startsWith(code))
    ) {
      return 'EUR';
    }
    return 'USD';
  } catch {
    return 'USD';
  }
}

export type SupportedPlan = 'free' | 'personal' | 'plus' | 'pro';

export const PRICING_AMOUNTS: Record<string, Record<SupportedCurrency, string>> = {
  free: { USD: '$0', EUR: '€0', GBP: '£0', INR: '₹0' },
  personal: { USD: '$2.99', EUR: '€2.79', GBP: '£2.39', INR: '₹149' },
  plus: { USD: '$5.99', EUR: '€5.59', GBP: '£4.79', INR: '₹399' },
  pro: { USD: '$14.99', EUR: '€13.99', GBP: '£11.99', INR: '₹999' },
};

export const PRICING_AMOUNTS_ANNUAL: Record<string, Record<SupportedCurrency, { total: string; effectiveMonthly: string }>> = {
  free: {
    USD: { total: '$0', effectiveMonthly: '$0' },
    EUR: { total: '€0', effectiveMonthly: '€0' },
    GBP: { total: '£0', effectiveMonthly: '£0' },
    INR: { total: '₹0', effectiveMonthly: '₹0' },
  },
  personal: {
    USD: { total: '$29.99', effectiveMonthly: '$2.50' },
    EUR: { total: '€27.99', effectiveMonthly: '€2.33' },
    GBP: { total: '£23.99', effectiveMonthly: '£2.00' },
    INR: { total: '₹1,490', effectiveMonthly: '₹124' },
  },
  plus: {
    USD: { total: '$59.99', effectiveMonthly: '$5.00' },
    EUR: { total: '€55.99', effectiveMonthly: '€4.67' },
    GBP: { total: '£47.99', effectiveMonthly: '£4.00' },
    INR: { total: '₹3,990', effectiveMonthly: '₹333' },
  },
  pro: {
    USD: { total: '$149.99', effectiveMonthly: '$12.50' },
    EUR: { total: '€139.99', effectiveMonthly: '€11.67' },
    GBP: { total: '£119.99', effectiveMonthly: '£10.00' },
    INR: { total: '₹9,990', effectiveMonthly: '₹833' },
  },
};

