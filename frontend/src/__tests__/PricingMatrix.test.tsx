import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Pricing } from '../pages/Pricing';
import { AuthProvider } from '../context/AuthContext';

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

describe('20-Capability Unified Feature Matrix & Safety Limitations', () => {
  it('renders the Feature Matrix header and all 4 tier columns', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    expect(screen.getByText(/Plan Feature Matrix & Limitation Comparison/i)).toBeDefined();
    expect(screen.getByRole('columnheader', { name: /Capability \/ Feature/i })).toBeDefined();
    expect(screen.getByRole('columnheader', { name: /Free \/ Guest/i })).toBeDefined();
    expect(screen.getByRole('columnheader', { name: /Personal/i })).toBeDefined();
    expect(screen.getByRole('columnheader', { name: /Plus Family/i })).toBeDefined();
    expect(screen.getByRole('columnheader', { name: /Pro Developer/i })).toBeDefined();
  });

  it('renders all 20 capabilities across the platform tiers', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // 1-8: Core Free / Guest Competitor Parity
    expect(screen.getByText('1-Click Copy')).toBeDefined();
    expect(screen.getByText('Audible Notifications')).toBeDefined();
    expect(screen.getByText('Auto-Refresh')).toBeDefined();
    expect(screen.getByText('Message Deletion')).toBeDefined();
    expect(screen.getByText('Multi-View Modes')).toBeDefined();
    expect(screen.getByText('OTP Extraction')).toBeDefined();
    expect(screen.getByText('Tracking Protection')).toBeDefined();
    expect(screen.getByText('RFC 822 EML Export')).toBeDefined();
    expect(screen.getByText('Mobile QR Pairing')).toBeDefined();

    // 9-14: Intelligence & Security
    expect(screen.getByText('SPF / DKIM / DMARC')).toBeDefined();
    expect(screen.getByText('Maximum Retention')).toBeDefined();
    expect(screen.getByText('Secure Sharing')).toBeDefined();
    expect(screen.getByText('Custom Domains')).toBeDefined();
    expect(screen.getByText('AI Summarization')).toBeDefined();

    // 15-20: API, Enterprise & Team Management
    expect(screen.getByText('REST API Access')).toBeDefined();
    expect(screen.getByText('Webhooks')).toBeDefined();
    expect(screen.getByText('API Analytics & CI')).toBeDefined();
    expect(screen.getByText('Family / Team Management')).toBeDefined();
    expect(screen.getByText('Customer Audit Logs')).toBeDefined();
    expect(screen.getByText('Priority Support')).toBeDefined();
  });

  it('validates tier limitations and safety boundaries in the matrix', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // Retention differences
    expect(screen.getByText('1 Hour (10m base)')).toBeDefined();
    expect(screen.getAllByText('30 Days').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('90 Days').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('90 Days (Custom SLA)')).toBeDefined();

    // Secure Sharing quotas
    expect(screen.getByText('7 Days Fixed')).toBeDefined();
    expect(screen.getAllByText(/1-90 Days Configurable/i).length).toBeGreaterThanOrEqual(1);

    // Custom Domains quotas
    expect(screen.getByText('Up to 2 Domains')).toBeDefined();
    expect(screen.getAllByText(/Unlimited/i).length).toBeGreaterThanOrEqual(1);

    // REST API Access rate limit tiers
    expect(screen.getByText(/High-Scale \+ CI wait/i)).toBeDefined();

    // Team Seats quotas
    expect(screen.getByText(/Up to 5 Family Seats/i)).toBeDefined();
    expect(screen.getByText(/Multi-Seat RBAC/i)).toBeDefined();

    // Customer Audit Trail retention
    expect(screen.getByText(/90 Days \+ Export/i)).toBeDefined();

    // Priority Support levels
    expect(screen.getByText('Community')).toBeDefined();
    expect(screen.getByText('Standard')).toBeDefined();
    expect(screen.getByText('Priority Family (24h)')).toBeDefined();
    expect(screen.getByText(/VIP SLA & Direct/i)).toBeDefined();
  });

  it('dynamically converts pricing across USD, EUR, GBP, and INR in cards', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    // Check USD pricing
    fireEvent.click(screen.getByRole('button', { name: /USD/i }));
    expect(screen.getByText('$2.99')).toBeDefined();
    expect(screen.getByText('$5.99')).toBeDefined();
    expect(screen.getByText('$14.99')).toBeDefined();

    // Check EUR pricing
    fireEvent.click(screen.getByRole('button', { name: /EUR/i }));
    expect(screen.getByText('€2.79')).toBeDefined();
    expect(screen.getByText('€5.59')).toBeDefined();
    expect(screen.getByText('€13.99')).toBeDefined();

    // Check GBP pricing
    fireEvent.click(screen.getByRole('button', { name: /GBP/i }));
    expect(screen.getByText('£2.39')).toBeDefined();
    expect(screen.getByText('£4.79')).toBeDefined();
    expect(screen.getByText('£11.99')).toBeDefined();

    // Check INR pricing
    fireEvent.click(screen.getByRole('button', { name: /INR/i }));
    expect(screen.getByText('₹149')).toBeDefined();
    expect(screen.getByText('₹399')).toBeDefined();
    expect(screen.getByText('₹999')).toBeDefined();
  });

  it('filters matrix capabilities via category tabs', () => {
    renderPricing(<Pricing onOpenAuth={() => {}} onNavigateHome={() => {}} />);

    const devTab = screen.getByRole('tab', { name: /Developer & CI API/i });
    fireEvent.click(devTab);

    expect(screen.getByText('REST API Access')).toBeDefined();
    expect(screen.getByText('Webhooks')).toBeDefined();
    expect(screen.queryByText('1-Click Copy')).toBeNull();

    fireEvent.click(screen.getByRole('tab', { name: /All Features/i }));
    expect(screen.getByText('1-Click Copy')).toBeDefined();
  });
});
