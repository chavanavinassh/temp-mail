import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Admin from '../pages/Admin';
import { Navbar } from '../components/Navbar';
import { adminApi } from '../features/admin/api';

vi.mock('../features/admin/api', () => ({
  adminApi: {
    getDashboard: vi.fn(),
    getDomains: vi.fn(),
    getMailServerHealth: vi.fn(),
    getInboxes: vi.fn(),
    getUsers: vi.fn(),
    getPlans: vi.fn(),
    getApiKeys: vi.fn(),
    getAbuseReports: vi.fn(),
    getSecurityEvents: vi.fn(),
    getEmailFailures: vi.fn(),
    getStorageStats: vi.fn(),
    getSettings: vi.fn(),
    getAuditLogs: vi.fn(),
    createDomain: vi.fn(),
    updateDomain: vi.fn(),
    deleteDomain: vi.fn(),
    purgeInbox: vi.fn(),
    updateUserStatus: vi.fn(),
    updateUserPlan: vi.fn(),
    updatePlan: vi.fn(),
    revokeApiKey: vi.fn(),
    actionAbuseReport: vi.fn(),
    runStorageCleanup: vi.fn(),
    updateSetting: vi.fn(),
  },
}));

vi.mock('../context/useAuth', () => ({
  useAuth: vi.fn(),
}));

import { useAuth } from '../context/useAuth';

describe('Admin Control Center', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    });
    vi.clearAllMocks();

    vi.mocked(adminApi.getDashboard).mockResolvedValue({
      data: {
        total_inboxes: 42,
        active_inboxes: 12,
        total_messages: 128,
        messages_today: 15,
        total_users: 8,
        active_users: 7,
        paid_subscribers: 3,
        total_storage_bytes: 5242880,
        queue_depth: 0,
        worker_status: 'operational',
        open_abuse_reports: 0,
        system_domains_count: 2,
        custom_domains_count: 1,
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(adminApi.getDomains).mockResolvedValue({
      data: [
        {
          id: 'dom-1',
          domain: 'tempmail.dev',
          is_system: true,
          is_active: true,
          is_verified: true,
          is_clean_pool: false,
          allowed_plans: ['free', 'personal', 'plus', 'pro'],
          health_status: 'healthy',
          created_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(adminApi.updateDomain).mockResolvedValue({
      data: {
        id: 'dom-1',
        domain: 'tempmail.dev',
        is_system: true,
        is_active: true,
        is_verified: true,
        is_clean_pool: false,
        allowed_plans: ['personal', 'plus', 'pro'],
        health_status: 'healthy',
        created_at: new Date().toISOString(),
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(adminApi.getUsers).mockResolvedValue({
      data: [
        {
          id: 'usr-1',
          email: 'admin@tempmail.dev',
          is_active: true,
          is_verified: true,
          is_admin: true,
          plan_type: 'pro',
          inboxes_count: 5,
          region: 'in-1',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(adminApi.getSettings).mockResolvedValue({
      data: [
        {
          key: 'feature_flags',
          value: { gemini_ai_enabled: true, maintenance_mode: false },
          description: 'Global flags',
          category: 'features',
          updated_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });
  });

  it('renders control center title and telemetry metrics', async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <Admin onNavigateHome={vi.fn()} />
      </QueryClientProvider>
    );

    expect(screen.getByText('Admin & Operations Control Center')).toBeDefined();
    expect(screen.getByText('Global Dashboard')).toBeDefined();

    await waitFor(() => {
      expect(screen.getByText('42')).toBeDefined();
      expect(screen.getByText('128')).toBeDefined();
      expect(screen.getByText('5.00 MB')).toBeDefined();
    });
  });

  it('switches tabs and displays domains list', async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <Admin onNavigateHome={vi.fn()} />
      </QueryClientProvider>
    );

    const domainTab = screen.getByText('Domain Management');
    fireEvent.click(domainTab);

    await waitFor(() => {
      expect(adminApi.getDomains).toHaveBeenCalled();
      expect(screen.getByText('tempmail.dev')).toBeDefined();
      expect(screen.getByText(/Add System Domain/i)).toBeDefined();
    });

    const freePill = screen.getByTitle('Toggle Free Plan access for tempmail.dev');
    fireEvent.click(freePill);

    await waitFor(() => {
      expect(adminApi.updateDomain).toHaveBeenCalledWith('dom-1', {
        allowed_plans: ['personal', 'plus', 'pro'],
      });
    });
  });

  it('switches to user directory and lists users', async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <Admin onNavigateHome={vi.fn()} />
      </QueryClientProvider>
    );

    const usersTab = screen.getByText('User Directory');
    fireEvent.click(usersTab);

    await waitFor(() => {
      expect(adminApi.getUsers).toHaveBeenCalled();
      expect(screen.getByText('admin@tempmail.dev')).toBeDefined();
      expect(screen.getByText('ADMIN')).toBeDefined();
    });
  });

  it('switches to system settings and displays toggles', async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <Admin onNavigateHome={vi.fn()} />
      </QueryClientProvider>
    );

    const settingsTab = screen.getByText('System Settings');
    fireEvent.click(settingsTab);

    await waitFor(() => {
      expect(adminApi.getSettings).toHaveBeenCalled();
      expect(screen.getByText('gemini ai enabled')).toBeDefined();
    });
  });

  it('switches to plan administration, displays plan cards and opens configuration modal', async () => {
    vi.mocked(adminApi.getPlans).mockResolvedValue({
      data: [
        {
          id: 'plan-1',
          name: 'pro',
          display_name: 'Pro Plan',
          max_inboxes: 100,
          retention_seconds: 7776000,
          max_message_size_bytes: 104857600,
          api_access: true,
          webhook_access: true,
          custom_domain_access: true,
          price_inr_monthly: 2499,
          max_storage_bytes: 53687091200,
          max_custom_domains: -1,
          max_team_seats: -1,
          api_rate_limit_per_min: 300,
          otp_extraction_tier: 'advanced',
          auth_signals_tier: 'advanced',
          audit_logs_retention_days: 90,
          secure_sharing_configurable: true,
          priority_support: true,
          is_active: true,
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(adminApi.updatePlan).mockResolvedValue({
      data: {
        id: 'plan-1',
        name: 'pro',
        display_name: 'Pro Plan Enterprise',
        max_inboxes: 120,
        retention_seconds: 7776000,
        max_message_size_bytes: 104857600,
        api_access: true,
        webhook_access: true,
        custom_domain_access: true,
        price_inr_monthly: 2999,
        max_storage_bytes: 53687091200,
        max_custom_domains: -1,
        max_team_seats: -1,
        api_rate_limit_per_min: 300,
        otp_extraction_tier: 'advanced',
        auth_signals_tier: 'advanced',
        audit_logs_retention_days: 90,
        secure_sharing_configurable: true,
        priority_support: true,
        is_active: true,
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <Admin onNavigateHome={vi.fn()} />
      </QueryClientProvider>
    );

    const plansTab = screen.getByText('Plan & Quotas');
    fireEvent.click(plansTab);

    await waitFor(() => {
      expect(adminApi.getPlans).toHaveBeenCalled();
      expect(screen.getByText('Pro Plan')).toBeDefined();
      expect(screen.getByText(/Configure Plan Limits & Features/i)).toBeDefined();
    });

    const editBtn = screen.getByText(/Configure Plan Limits & Features/i);
    fireEvent.click(editBtn);

    expect(screen.getByText(/Configure Pro Plan/i)).toBeDefined();
    expect(screen.getByText('Save Plan Configuration')).toBeDefined();
    expect(screen.getByText(/Individual Feature & Capability Assignment/i)).toBeDefined();

    // Toggle a specific capability (Pinned Receipts) off for Pro Plan and adjust numeric limits
    const pinnedLabel = screen.getByText('Pinned Receipts (TTL Exempt)');
    const pinnedCheckbox = pinnedLabel.closest('label')?.querySelector('input[type="checkbox"]') as HTMLInputElement;
    expect(pinnedCheckbox.checked).toBe(true);
    fireEvent.click(pinnedCheckbox);
    expect(pinnedCheckbox.checked).toBe(false);

    const graceInput = screen.getByLabelText(/Grace Vault Recovery Window \(Hours\)/i) as HTMLInputElement;
    fireEvent.change(graceInput, { target: { value: '48' } });
    const qrInput = screen.getByLabelText(/Mobile QR Pair Token TTL \(Minutes\)/i) as HTMLInputElement;
    fireEvent.change(qrInput, { target: { value: '30' } });

    const saveBtn = screen.getByText('Save Plan Configuration');
    fireEvent.click(saveBtn);

    await waitFor(() => {
      expect(adminApi.updatePlan).toHaveBeenCalledWith('plan-1', expect.objectContaining({
        max_inboxes: 100,
        price_inr_monthly: 2499,
        max_custom_domains: -1,
        features: expect.objectContaining({ pinned_receipts: false }),
        feature_limits: expect.objectContaining({ grace_vault_hours: 48, qr_pair_ttl_minutes: 30 }),
      }));
    });
  });

  it('renders Admin button in Navbar only for is_admin users', () => {
    // Non-admin user
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 'usr-2',
        email: 'user@example.com',
        is_verified: true,
        is_admin: false,
        plan_type: 'free',
        region: 'in-1',
        created_at: new Date().toISOString(),
      },
      accessToken: 'token-123',
      isLoading: false,
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
    });

    const { rerender } = render(
      <Navbar
        onOpenAuth={vi.fn()}
        currentView="home"
        onNavigate={vi.fn()}
        darkMode={false}
        onToggleDarkMode={vi.fn()}
      />
    );

    expect(screen.queryByText('Admin')).toBeNull();

    // Admin user
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 'usr-1',
        email: 'admin@tempmail.dev',
        is_verified: true,
        is_admin: true,
        plan_type: 'pro',
        region: 'in-1',
        created_at: new Date().toISOString(),
      },
      accessToken: 'token-123',
      isLoading: false,
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
    });

    rerender(
      <Navbar
        onOpenAuth={vi.fn()}
        currentView="home"
        onNavigate={vi.fn()}
        darkMode={false}
        onToggleDarkMode={vi.fn()}
      />
    );

    expect(screen.getByText('Admin')).toBeDefined();
  });
});
