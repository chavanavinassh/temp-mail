import api from '../../api/client';
import type { CheckoutResponse, PlanTier, PortalResponse, SubscriptionInfo } from './types';

export interface CustomQuotePayload {
  name: string;
  email: string;
  organization?: string;
  expected_inboxes: string;
  custom_domains_count?: number;
  retention_preference?: string;
  use_case_notes?: string;
}

export interface CustomQuoteResponse {
  success: boolean;
  message: string;
  inquiry_id: string;
}

export const billingApi = {
  getPlans: () => api.get<PlanTier[]>('/billing/plans'),
  getFeaturesCatalog: () =>
    api.get<Array<{ key: string; label: string; description: string; category: string; default_plans: string[]; linked_column?: string }>>('/billing/features-catalog'),
  getLimitsCatalog: () =>
    api.get<Array<{ key: string; label: string; description: string; category: string; min: number; allow_unlimited: boolean; default_by_plan: Record<string, number> }>>('/billing/limits-catalog'),
  createCheckout: (plan_name: string, interval: 'month' | 'year' = 'month', success_url?: string, cancel_url?: string) =>
    api.post<CheckoutResponse>('/billing/checkout', { plan_name, interval, success_url, cancel_url }),
  createPortal: () => api.post<PortalResponse>('/billing/portal'),
  getSubscription: () => api.get<SubscriptionInfo>('/billing/subscription'),
  getGeoCurrency: () =>
    api.get<{ detected_currency: 'USD' | 'EUR' | 'GBP' | 'INR'; country?: string }>(
      '/billing/geo-currency'
    ),
  requestCustomQuote: (data: CustomQuotePayload) =>
    api.post<CustomQuoteResponse>('/billing/custom-quote', data),
};


