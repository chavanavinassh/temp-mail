import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Pricing } from '../pages/Pricing';
import { AuthProvider } from '../context/AuthContext';
import { authApi, billingApi } from '../api';

function renderPricing(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>{ui}</AuthProvider>
    </QueryClientProvider>
  );
}

describe('Pricing Page & Subscription Tiers', () => {
  it('renders all 4 subscription tiers and receive-only assurance', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    expect(screen.getByRole('heading', { name: /Free Plan/i })).toBeDefined();
    expect(screen.getByRole('heading', { name: /Personal Plan/i })).toBeDefined();
    expect(screen.getByRole('heading', { name: /Plus Family Plan/i })).toBeDefined();
    expect(screen.getByRole('heading', { name: /Pro Developer Plan/i })).toBeDefined();
    expect(screen.getByText(/Most Popular/i)).toBeDefined();

    // Cumulative plan inheritance highlights
    expect(screen.getByText(/Everything in Free Plan, plus:/i)).toBeDefined();
    expect(screen.getByText(/Everything in Personal & Free Plans, plus:/i)).toBeDefined();
    expect(screen.getByText(/Everything in Plus Family, Personal & Free, plus:/i)).toBeDefined();

    // Check strict receive-only assurance in FAQ
    expect(screen.getByText(/Can I send emails with paid plans\?/i)).toBeDefined();
    expect(screen.getByText(/100% receive-only across all tiers/i)).toBeDefined();
  });

  it('switches currency between USD, EUR, GBP, and INR', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // Switch to USD
    const usdBtn = screen.getByRole('button', { name: /USD/i });
    fireEvent.click(usdBtn);
    expect(screen.getByText('$2.99')).toBeDefined();
    expect(screen.getByText('$5.99')).toBeDefined();
    expect(screen.getByText('$14.99')).toBeDefined();

    // Switch to EUR
    const eurBtn = screen.getByRole('button', { name: /EUR/i });
    fireEvent.click(eurBtn);
    expect(screen.getByText('€2.79')).toBeDefined();
    expect(screen.getByText('€5.59')).toBeDefined();
    expect(screen.getByText('€13.99')).toBeDefined();

    // Switch to GBP
    const gbpBtn = screen.getByRole('button', { name: /GBP/i });
    fireEvent.click(gbpBtn);
    expect(screen.getByText('£2.39')).toBeDefined();
    expect(screen.getByText('£4.79')).toBeDefined();
    expect(screen.getByText('£11.99')).toBeDefined();

    // Switch to INR
    const inrBtn = screen.getByRole('button', { name: /INR/i });
    fireEvent.click(inrBtn);

    expect(screen.getByText('₹149')).toBeDefined();
    expect(screen.getByText('₹399')).toBeDefined();
    expect(screen.getByText('₹999')).toBeDefined();
  });

  it('prompts authentication on upgrade if user is unauthenticated', () => {
    const onOpenAuthMock = vi.fn();
    renderPricing(<Pricing onOpenAuth={onOpenAuthMock} onNavigateHome={() => {}} />);

    const upgradeBtn = screen.getByRole('button', { name: /Upgrade to Personal/i });
    fireEvent.click(upgradeBtn);

    expect(onOpenAuthMock).toHaveBeenCalledWith('login');
  });

  it('triggers checkout API when user is logged in', async () => {
    localStorage.setItem('auth_access_token', 'mock_jwt_token');

    vi.spyOn(authApi, 'getMe').mockResolvedValueOnce({
      data: {
        id: 'user-1',
        email: 'test@example.com',
        is_verified: true,
        plan_type: 'free',
        region: 'in-1',
        created_at: new Date().toISOString(),
      },
    } as any);

    const checkoutSpy = vi.spyOn(billingApi, 'createCheckout').mockResolvedValueOnce({
      data: {
        checkout_url: 'https://checkout.stripe.com/pay/cs_test_mock',
        session_id: 'cs_test_mock',
      },
    } as any);

    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // Wait for auth initialization to complete and populate user
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Current Plan/i })).toBeDefined();
    });

    const upgradeBtn = screen.getByRole('button', { name: /Upgrade to Personal/i });
    fireEvent.click(upgradeBtn);

    await waitFor(() => {
      expect(checkoutSpy).toHaveBeenCalledWith('personal', 'month');
    });

    localStorage.removeItem('auth_access_token');
  });

  it('renders Pro Plan as Dev & On Demand and opens custom quote request modal', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // Check On Demand styling and badges
    expect(screen.getByText(/Dev & On Demand/i)).toBeDefined();
    expect(screen.getByText('Custom / On Demand')).toBeDefined();
    expect(screen.getByText(/Starting at/i)).toBeDefined();

    // Check Request Custom Plan button
    const requestQuoteBtn = screen.getByRole('button', { name: /Request Custom Plan/i });
    expect(requestQuoteBtn).toBeDefined();

    // Click to open modal
    fireEvent.click(requestQuoteBtn);

    // Verify modal is open with form fields
    expect(screen.getByRole('dialog')).toBeDefined();
    expect(screen.getByText(/Request Pro Plan Custom Quote/i)).toBeDefined();
    expect(screen.getByPlaceholderText(/e\.g\. Alex Mercer/i)).toBeDefined();
    expect(screen.getByPlaceholderText(/alex@acmecorp\.com/i)).toBeDefined();
    expect(screen.getByRole('button', { name: /Submit Custom Quote Request/i })).toBeDefined();

    // Close modal via Cancel
    const cancelBtn = screen.getByRole('button', { name: /Cancel/i });
    fireEvent.click(cancelBtn);
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});

