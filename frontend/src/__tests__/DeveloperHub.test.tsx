import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DeveloperHub } from '../components/DeveloperHub';
import { apiKeyApi, webhookApi, domainApi, userApi, teamApi, customerAuditApi } from '../api';

vi.mock('../api', async () => {
  const actual = await vi.importActual<typeof import('../api')>('../api');
  return {
    ...actual,
    userApi: {
      ...actual.userApi,
      getUsage: vi.fn(),
    },
    apiKeyApi: {
      list: vi.fn(),
      create: vi.fn(),
      revoke: vi.fn(),
    },
    webhookApi: {
      list: vi.fn(),
      create: vi.fn(),
      delete: vi.fn(),
      test: vi.fn(),
      getEvents: vi.fn(),
    },
    domainApi: {
      list: vi.fn(),
      create: vi.fn(),
      verify: vi.fn(),
      delete: vi.fn(),
    },
    teamApi: {
      list: vi.fn(),
      invite: vi.fn(),
      remove: vi.fn(),
    },
    customerAuditApi: {
      list: vi.fn(),
    },
  };
});

describe('DeveloperHub', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    });
    vi.clearAllMocks();

    vi.mocked(userApi.getUsage).mockResolvedValue({
      data: {
        inbox_count: 2,
        max_inboxes: 25,
        message_count: 10,
        storage_bytes: 1024,
        plan_name: 'pro',
        retention_seconds: 7776000,
        max_team_seats: -1,
        team_seats_used: 1,
        api_rate_limit_per_min: 300,
        audit_logs_retention_days: 90,
        secure_sharing_configurable: true,
        priority_support: true,
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(apiKeyApi.list).mockResolvedValue({
      data: [
        {
          id: 'k1',
          name: 'Prod Runner',
          key_prefix: 'tm_live_a1b2',
          is_active: true,
          last_used_at: null,
          expires_at: null,
          created_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(webhookApi.list).mockResolvedValue({
      data: [
        {
          id: 'w1',
          url: 'https://example.com/webhook',
          events: ['message.received'],
          is_active: true,
          created_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(domainApi.list).mockResolvedValue({
      data: [
        {
          id: 'd1',
          domain: 'custom.io',
          is_verified: true,
          is_system_domain: false,
          region: 'in-1',
          created_at: new Date().toISOString(),
          dns_instructions: [],
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(teamApi.list).mockResolvedValue({
      data: [
        {
          id: 'tm-1',
          organization_user_id: 'org-1',
          member_user_id: 'usr-2',
          invite_email: 'teammate@company.com',
          invite_token: 'inv_token_123',
          role: 'member',
          status: 'pending',
          created_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });

    vi.mocked(customerAuditApi.list).mockResolvedValue({
      data: {
        logs: [
          {
            id: 'log-1',
            action: 'inbox.create',
            resource_type: 'inbox',
            resource_id: 'ibx_test_123',
            ip_address: '192.168.1.1',
            event_metadata: { source: 'api' },
            created_at: new Date().toISOString(),
          },
        ],
        retention_days: 90,
        total_count: 1,
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });
  });

  const renderComponent = () =>
    render(
      <QueryClientProvider client={queryClient}>
        <DeveloperHub />
      </QueryClientProvider>
    );

  it('renders entitlements and displays API Keys tab by default', async () => {
    renderComponent();

    expect(screen.getByText(/REST API Access/i)).toBeDefined();
    await waitFor(() => {
      expect(screen.getByText('Prod Runner')).toBeDefined();
    });
    expect(screen.getByText(/tm_live_a1b2/i)).toBeDefined();
  });

  it('switches to Webhooks tab and lists configured endpoints', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Unlimited RBAC/i)).toBeDefined();
    });

    const webhooksTab = screen.getByRole('button', { name: /Webhook Endpoints/i });
    fireEvent.click(webhooksTab);

    await waitFor(() => {
      expect(screen.getByText('https://example.com/webhook')).toBeDefined();
    });
    expect(screen.getAllByText('message.received').length).toBeGreaterThan(0);
  });

  it('switches to Custom Domains tab and displays domain with verified badge', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Unlimited RBAC/i)).toBeDefined();
    });

    const domainsTab = screen.getByRole('button', { name: /Custom Domains/i });
    fireEvent.click(domainsTab);

    await waitFor(() => {
      expect(screen.getByText('custom.io')).toBeDefined();
    });
    expect(screen.getByText(/✓ Verified/i)).toBeDefined();
  });

  it('switches to Team Collaboration tab and lists team members with pending invite token', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Unlimited RBAC/i)).toBeDefined();
    });

    const teamTab = screen.getByRole('button', { name: /Team Collaboration/i });
    fireEvent.click(teamTab);

    expect(screen.getByText(/Family & Team Management/i)).toBeDefined();
    await waitFor(() => {
      expect(screen.getByText('teammate@company.com')).toBeDefined();
    });
    expect(screen.getByText(/Pending Invite/i)).toBeDefined();
    expect(screen.getByText(/Account Owner \(You\)/i)).toBeDefined();
  });

  it('switches to Customer Audit Trail tab and displays chronological events', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Unlimited RBAC/i)).toBeDefined();
    });

    const auditTab = screen.getByRole('button', { name: /Customer Audit Trail/i });
    fireEvent.click(auditTab);

    expect(screen.getByText(/90-Day Pro Retention/i)).toBeDefined();
    await waitFor(() => {
      expect(screen.getAllByText('inbox.create').length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText('192.168.1.1')).toBeDefined();
    expect(screen.getByText(/Export JSON Audit Trail/i)).toBeDefined();
  });

  it('displays VIP Priority Support Desk and opens escalation modal', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Pro VIP Priority Desk/i)).toBeDefined();
    });

    const contactBtn = screen.getByRole('button', { name: /Contact Escalation Desk/i });
    fireEvent.click(contactBtn);

    expect(screen.getByText(/Submit an urgent escalation ticket/i)).toBeDefined();
    expect(screen.getByRole('button', { name: /Submit VIP Priority Ticket/i })).toBeDefined();
  });

  it('switches to Native MCP & CLI Tool tab', async () => {
    renderComponent();

    const mcpTab = screen.getByRole('button', { name: /Native MCP & CLI Tool/i });
    fireEvent.click(mcpTab);

    expect(screen.getByText(/Official Model Context Protocol/i)).toBeDefined();
    expect(screen.getByText(/tempmail_create_inbox/i)).toBeDefined();
    expect(screen.getByText(/Command-Line Interface \(tempmail-cli\)/i)).toBeDefined();
  });

  it('supports CI waitForEmail endpoint in the API Playground', async () => {
    renderComponent();

    const playgroundTab = screen.getByRole('button', { name: /API Playground & Code/i });
    fireEvent.click(playgroundTab);

    const waitBtn = screen.getByRole('button', { name: /CI waitForEmail/i });
    fireEvent.click(waitBtn);

    expect(screen.getAllByText(/messages\/wait/i).length).toBeGreaterThanOrEqual(1);
    fireEvent.click(screen.getByRole('button', { name: /Run Live Simulation/i }));
    await waitFor(() => {
      expect(screen.getByText(/G-839201/)).toBeDefined();
    });
  });
});
