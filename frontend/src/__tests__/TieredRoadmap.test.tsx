import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { LinkSafetyTrustPill } from '../components/LinkSafetyTrustPill';
import { SharedInboxView } from '../components/SharedInboxView';
import { ConsumerHouseholdHub } from '../components/ConsumerHouseholdHub';
import { inboxApi, userApi } from '../api';

vi.mock('../api', async () => {
  const actual = await vi.importActual<typeof import('../api')>('../api');
  return {
    ...actual,
    inboxApi: {
      ...actual.inboxApi,
      getSharedInbox: vi.fn(),
    },
    userApi: {
      ...actual.userApi,
      getWhereUsed: vi.fn(),
      updateWhereUsed: vi.fn(),
      listRules: vi.fn(),
      createRule: vi.fn(),
      deleteRule: vi.fn(),
      getHouseholdCards: vi.fn(),
      listFolders: vi.fn(),
      createFolder: vi.fn(),
      deleteFolder: vi.fn(),
      listChatBridges: vi.fn(),
      createChatBridge: vi.fn(),
      deleteChatBridge: vi.fn(),
      getNewsletterDigest: vi.fn(),
      searchAttachments: vi.fn(),
      listSmsBridges: vi.fn(),
      createSmsBridge: vi.fn(),
      deleteSmsBridge: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

describe('Tiered Roadmap UI Components', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders LinkSafetyTrustPill verified state and passive link warnings', () => {
    render(
      <LinkSafetyTrustPill
        linkSafety={{
          auth_trust_pill: 'caution',
          auth_trust_label: 'Caution',
          link_count: 2,
          link_warnings: [{ type: 'raw_ip', url: 'http://1.2.3.4/login', detail: 'Suspicious IP login link' }],
        }}
        dmarcStatus="fail"
      />
    );
    expect(screen.getByText('Caution')).toBeDefined();
    expect(screen.getByText(/DMARC fail/i)).toBeDefined();
    expect(screen.getByText(/Suspicious IP login link/i)).toBeDefined();
  });

  it('prompts for PIN passcode when SharedInboxView receives 401/403 PIN lock', async () => {
    vi.mocked(inboxApi.getSharedInbox)
      .mockRejectedValueOnce({
        response: { status: 401, data: { detail: 'PIN passcode required' } },
      })
      .mockResolvedValueOnce({
        data: {
          inbox: {
            id: 'ib-shared',
            address: 'family@mail.example.com',
            status: 'active',
            expires_at: new Date(Date.now() + 86400000).toISOString(),
            message_count: 0,
            unread_count: 0,
          },
          messages: [],
        },
        status: 200,
        statusText: 'OK',
        headers: {},
        config: {} as any,
      });

    renderWithQuery(<SharedInboxView shareToken="tok-pin-123" onExit={() => {}} />);
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/Enter PIN \/ Passcode/i)).toBeDefined();
    });

    fireEvent.change(screen.getByPlaceholderText(/Enter PIN \/ Passcode/i), {
      target: { value: '4321' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Unlock Shared Inbox/i }));

    await waitFor(() => {
      expect(inboxApi.getSharedInbox).toHaveBeenCalledWith('tok-pin-123', '4321');
    });
  });

  it('renders ConsumerHouseholdHub ledger and household features for Plus Family', async () => {
    vi.mocked(userApi.getWhereUsed).mockResolvedValue({
      data: [
        {
          id: 'wu-1',
          inbox_id: 'ib-1',
          alias_address: 'shop@mail.example.com',
          sender_domain: 'acme.com',
          service_name: 'Acme Store',
          message_count: 3,
          is_muted: false,
          last_seen_at: new Date().toISOString(),
        },
      ],
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });
    vi.mocked(userApi.listRules).mockResolvedValue({ data: [], status: 200, statusText: 'OK', headers: {}, config: {} as any });
    vi.mocked(userApi.getHouseholdCards).mockResolvedValue({
      data: {
        receipts: [{ message_id: 'm1', merchant: 'Acme Store', currency: '$', amount: '29.00', received_at: new Date().toISOString() }],
        packages: [],
        subscription_trials: [],
      },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });
    vi.mocked(userApi.listFolders).mockResolvedValue({ data: [], status: 200, statusText: 'OK', headers: {}, config: {} as any });
    vi.mocked(userApi.listChatBridges).mockResolvedValue({ data: [], status: 200, statusText: 'OK', headers: {}, config: {} as any });
    vi.mocked(userApi.getNewsletterDigest).mockResolvedValue({
      data: { total_newsletters: 0, total_trackers_blocked: 0, senders: [] },
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as any,
    });
    vi.mocked(userApi.listSmsBridges).mockResolvedValue({ data: [], status: 200, statusText: 'OK', headers: {}, config: {} as any });

    renderWithQuery(<ConsumerHouseholdHub planName="plus" />);
    await waitFor(() => {
      expect(screen.getAllByText(/Acme Store/i).length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText(/Where Used/i)).toBeDefined();
  });
});
