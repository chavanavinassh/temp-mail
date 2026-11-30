import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, within, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from '../App';
import InboxPage from '../pages/Inbox';
import Dashboard from '../pages/Dashboard';
import { AbuseReportModal } from '../components/AbuseReportModal';
import { AuthProvider } from '../context/AuthContext';
import { abuseApi, inboxApi, messageApi, userApi, domainApi } from '../api';

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
    </QueryClientProvider>
  );
}

describe('App & Phase 2 UI', () => {
  it('renders the brand title and home content', () => {
    renderWithProviders(<App />);
    expect(screen.getByRole('button', { name: /TempMail Home/i })).toBeDefined();
    expect(screen.getByText(/Temporary Email — Instant & Private/i)).toBeDefined();
  });

  it('renders navbar auth buttons (Sign In / Create Account)', () => {
    renderWithProviders(<App />);
    expect(screen.getByRole('button', { name: /sign in/i })).toBeDefined();
    expect(screen.getByRole('button', { name: /create account/i })).toBeDefined();
  });

  it('opens auth modal on Sign In button click', () => {
    renderWithProviders(<App />);
    const signInBtn = screen.getByRole('button', { name: /sign in/i });
    fireEvent.click(signInBtn);
    expect(screen.getByRole('dialog')).toBeDefined();
    expect(screen.getByPlaceholderText(/you@example.com/i)).toBeDefined();
  });
});

describe('Phase 3 Security UI — AbuseReportModal', () => {
  it('renders abuse report modal when isOpen is true', () => {
    render(
      <AbuseReportModal
        isOpen={true}
        onClose={() => {}}
        inboxId="12345678-1234-1234-1234-123456789abc"
      />
    );
    expect(screen.getByRole('dialog')).toBeDefined();
    expect(screen.getByText(/Report Inbox Abuse/i)).toBeDefined();
    expect(screen.getByLabelText(/Report Reason/i)).toBeDefined();
  });

  it('submits abuse report successfully', async () => {
    const reportSpy = vi.spyOn(abuseApi, 'report').mockResolvedValueOnce({
      id: 'rep-1',
      reported_inbox_id: '12345678-1234-1234-1234-123456789abc',
      report_type: 'phishing',
      status: 'open',
      created_at: new Date().toISOString(),
    });

    render(
      <AbuseReportModal
        isOpen={true}
        onClose={() => {}}
        inboxId="12345678-1234-1234-1234-123456789abc"
      />
    );
    const submitBtn = screen.getByRole('button', { name: /Submit Report/i });
    fireEvent.click(submitBtn);

    expect(reportSpy).toHaveBeenCalledWith({
      inbox_id: '12345678-1234-1234-1234-123456789abc',
      report_type: 'phishing',
      description: undefined,
    });
    expect(await screen.findByText(/Report Submitted/i)).toBeDefined();
  });
});

describe('Phase 3 Security UI — Inbox Security Badges', () => {
  it('renders spam warning and quarantined attachment in message reader', async () => {
    vi.spyOn(inboxApi, 'listMessages').mockResolvedValueOnce({
      data: [
        {
          id: 'msg-1',
          subject: 'Phishing Attempt',
          received_at: new Date().toISOString(),
          size_bytes: 100,
          is_read: false,
          is_spam: true,
          is_quarantined: true,
          otp_detected: false,
          verification_link_detected: false,
          has_attachments: true,
          expires_at: new Date().toISOString(),
        },
      ],
    } as any);

    vi.spyOn(messageApi, 'get').mockResolvedValueOnce({
      data: {
        id: 'msg-1',
        subject: 'Phishing Attempt',
        received_at: new Date().toISOString(),
        size_bytes: 100,
        is_read: false,
        is_spam: true,
        is_quarantined: true,
        otp_detected: false,
        verification_link_detected: false,
        has_attachments: true,
        expires_at: new Date().toISOString(),
        body_text: 'Suspicious payload text',
        attachments: [
          {
            id: 'att-1',
            original_filename: 'eicar.com',
            content_type: 'application/octet-stream',
            size_bytes: 68,
            scan_status: 'infected',
            is_quarantined: true,
          },
        ],
      },
    } as any);

    renderWithProviders(
      <InboxPage
        inboxId="inbox-1"
        address="test@example.com"
        expiresAt={new Date(Date.now() + 600000).toISOString()}
        onBack={() => {}}
      />
    );

    const msgBtn = await screen.findByText('Phishing Attempt');
    fireEvent.click(msgBtn);

    expect(await screen.findByText(/Spam Warning:/i)).toBeDefined();
    expect(await screen.findByText(/Quarantined: Malware/i)).toBeDefined();
    expect(screen.getByRole('button', { name: /Report this inbox for abuse/i })).toBeDefined();
  });
});

describe('Global Governance & Legal UI', () => {
  it('renders global network indicator and receive-only notice in footer', () => {
    renderWithProviders(<App />);
    expect(screen.getByText(/Global Network Active/i)).toBeDefined();
    expect(screen.getByText(/Strictly Receive-Only Architecture • Zero Outbound Relay Capability/i)).toBeDefined();
  });

  it('opens legal modal with Privacy Policy on clicking footer link', () => {
    renderWithProviders(<App />);
    const privacyBtn = screen.getByRole('button', { name: /^Privacy Policy$/i });
    fireEvent.click(privacyBtn);

    expect(screen.getByRole('dialog', { name: /Terms & Privacy Policy/i })).toBeDefined();
    expect(screen.getByText(/Global Privacy Commitment/i)).toBeDefined();
  });

  it('switches tabs in legal modal to Terms of Service', () => {
    renderWithProviders(<App />);
    const privacyBtn = screen.getByRole('button', { name: /^Privacy Policy$/i });
    fireEvent.click(privacyBtn);

    const dialog = screen.getByRole('dialog', { name: /Terms & Privacy Policy/i });
    expect(within(dialog).getByText(/Global Privacy Commitment/i)).toBeDefined();

    // Switch to Terms of Service tab
    const termsTab = within(dialog).getByRole('button', { name: /Terms of Service/i });
    fireEvent.click(termsTab);
    expect(within(dialog).getByText(/Strict Receive-Only Mandate/i)).toBeDefined();
    expect(within(dialog).getByText(/Prohibited Uses/i)).toBeDefined();

    // Close modal
    const closeBtn = within(dialog).getByRole('button', { name: 'Close' });
    fireEvent.click(closeBtn);
  });
});

describe('Phase 11 — Free & Guest User Competitor Feature Parity', () => {
  it('renders all 5 classic action buttons and 10MinuteMail timer controls in InboxPage', () => {
    renderWithProviders(
      <InboxPage
        inboxId="inbox-parity-1"
        address="guest@tempmail.dev"
        expiresAt={new Date(Date.now() + 600000).toISOString()}
        onBack={() => {}}
      />
    );

    // 1. Copy button
    expect(screen.getByRole('button', { name: /Copy inbox address/i })).toBeDefined();
    // 2. Refresh button
    expect(screen.getByRole('button', { name: /Refresh inbox/i })).toBeDefined();
    // 3. +10 Min Extend button
    expect(screen.getByRole('button', { name: /Extend inbox timer by 10 minutes/i })).toBeDefined();
    // 4. Change address button
    expect(screen.getByRole('button', { name: /Change email address/i })).toBeDefined();
    // 5. Delete inbox button
    expect(screen.getByRole('button', { name: /Delete this inbox/i })).toBeDefined();
    // 6. QR Code button
    expect(screen.getByRole('button', { name: /Sync inbox to phone via QR code/i })).toBeDefined();
    // 7. Sound alert toggle
    expect(screen.getByTitle(/Toggle audio chime alert on new incoming email/i)).toBeDefined();
  });

  it('triggers extendTimer API on clicking +10 Min button', async () => {
    const extendSpy = vi.spyOn(inboxApi, 'extendTimer').mockResolvedValueOnce({
      data: {
        id: 'inbox-parity-1',
        address: 'guest@tempmail.dev',
        status: 'active',
        plan_type: 'free',
        expires_at: new Date(Date.now() + 1200000).toISOString(),
        created_at: new Date().toISOString(),
        custom_label: null,
      },
    } as any);

    renderWithProviders(
      <InboxPage
        inboxId="inbox-parity-1"
        address="guest@tempmail.dev"
        expiresAt={new Date(Date.now() + 600000).toISOString()}
        onBack={() => {}}
      />
    );

    const extendBtn = screen.getByRole('button', { name: /Extend inbox timer by 10 minutes/i });
    fireEvent.click(extendBtn);

    expect(extendSpy).toHaveBeenCalledWith('inbox-parity-1');
    expect(await screen.findByText(/Added \+10 minutes to inbox lifetime!/i)).toBeDefined();
  });

  it('toggles sound alerts and switches view modes between HTML, Text, and Headers', async () => {
    vi.spyOn(inboxApi, 'listMessages').mockResolvedValueOnce({
      data: [
        {
          id: 'msg-parity-1',
          subject: 'Your 2FA Code',
          received_at: new Date().toISOString(),
          size_bytes: 50,
          is_read: false,
          is_spam: false,
          is_quarantined: false,
          otp_detected: true,
          verification_link_detected: false,
          has_attachments: false,
          expires_at: new Date().toISOString(),
        },
      ],
    } as any);

    vi.spyOn(messageApi, 'get').mockResolvedValueOnce({
      data: {
        id: 'msg-parity-1',
        subject: 'Your 2FA Code',
        from_address: 'auth@service.com',
        to_address: 'guest@tempmail.dev',
        received_at: new Date().toISOString(),
        size_bytes: 50,
        is_read: true,
        body_html: '<p>Your login code is <strong>998877</strong></p>',
        body_text: 'Your login code is 998877',
        spf_status: 'pass',
        dkim_status: 'pass',
        attachments: [],
      },
    } as any);

    const delSpy = vi.spyOn(messageApi, 'delete').mockResolvedValueOnce({} as any);

    renderWithProviders(
      <InboxPage
        inboxId="inbox-parity-1"
        address="guest@tempmail.dev"
        expiresAt={new Date(Date.now() + 600000).toISOString()}
        onBack={() => {}}
      />
    );

    // Toggle sound
    const soundBtn = screen.getByTitle(/Toggle audio chime alert on new incoming email/i);
    fireEvent.click(soundBtn);
    expect(screen.getByText(/Sound OFF/i)).toBeDefined();

    // Click message to inspect
    const msgCard = await screen.findByText('Your 2FA Code');
    fireEvent.click(msgCard);

    // Check HTML view is default
    expect(await screen.findByRole('button', { name: /HTML View/i })).toBeDefined();

    // Switch to Plain Text view
    const textTab = screen.getByRole('button', { name: /Plain Text/i });
    fireEvent.click(textTab);
    expect(screen.getByText('Your login code is 998877')).toBeDefined();

    // Switch to Raw Headers view
    const headersTab = screen.getByRole('button', { name: /Raw Headers/i });
    fireEvent.click(headersTab);
    expect(screen.getByText(/Message-ID:/i)).toBeDefined();
    expect(screen.getAllByText(/auth@service.com/i).length).toBeGreaterThanOrEqual(1);

    // Delete message
    const deleteBtn = screen.getByRole('button', { name: /Delete this message/i });
    fireEvent.click(deleteBtn);
    expect(delSpy).toHaveBeenCalledWith('msg-parity-1');
  });

  it('renders Extend Expiry, Refresh countdown, Sound toggle, and Multi-View modes in Dashboard for paid tiers', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    vi.spyOn(userApi, 'getInboxes').mockResolvedValueOnce({
      data: [
        {
          id: 'inbox-paid-1',
          address: 'pro@tempmail.dev',
          status: 'active',
          plan_type: 'plus',
          expires_at: new Date(Date.now() + 86400000 * 30).toISOString(),
          created_at: new Date().toISOString(),
          custom_label: 'Primary Pro',
        },
      ],
    } as any);

    vi.spyOn(userApi, 'getUsage').mockResolvedValueOnce({
      data: {
        plan_name: 'plus',
        inboxes_used: 1,
        inboxes_max: 25,
        messages_received_today: 5,
        messages_limit_daily: 500,
        retention_days: 30,
        api_rate_limit: 60,
        custom_domains_count: 0,
        custom_domains_max: 5,
      },
    } as any);

    vi.spyOn(domainApi, 'list').mockResolvedValueOnce({ data: [] } as any);

    vi.spyOn(inboxApi, 'listMessages').mockResolvedValueOnce({
      data: [
        {
          id: 'msg-paid-1',
          subject: 'Stripe Invoice Paid',
          received_at: new Date().toISOString(),
          size_bytes: 120,
          is_read: false,
          is_spam: false,
          is_quarantined: false,
          otp_detected: false,
          verification_link_detected: false,
          has_attachments: false,
          expires_at: new Date().toISOString(),
        },
      ],
    } as any);

    vi.spyOn(messageApi, 'get').mockResolvedValueOnce({
      data: {
        id: 'msg-paid-1',
        subject: 'Stripe Invoice Paid',
        from_address: 'billing@stripe.com',
        to_address: 'pro@tempmail.dev',
        received_at: new Date().toISOString(),
        size_bytes: 120,
        is_read: true,
        body_html: '<p>Invoice #1042 has been paid in full.</p>',
        body_text: 'Invoice #1042 has been paid in full.',
        spf_status: 'pass',
        dkim_status: 'pass',
        attachments: [],
      },
    } as any);

    const extendSpy = vi.spyOn(inboxApi, 'extendTimer').mockResolvedValueOnce({
      data: {
        id: 'inbox-paid-1',
        address: 'pro@tempmail.dev',
        status: 'active',
        plan_type: 'plus',
        expires_at: new Date(Date.now() + 86400000 * 37).toISOString(),
        created_at: new Date().toISOString(),
      },
    } as any);

    const delSpy = vi.spyOn(messageApi, 'delete').mockResolvedValueOnce({} as any);

    renderWithProviders(
      <AuthProvider>
        <Dashboard />
      </AuthProvider>
    );

    // Active inbox address displayed
    const addresses = await screen.findAllByText('pro@tempmail.dev');
    expect(addresses.length).toBeGreaterThanOrEqual(1);

    // 1. Extend Expiry button
    const extendBtn = screen.getByRole('button', { name: /Extend inbox expiry/i });
    expect(extendBtn).toBeDefined();
    fireEvent.click(extendBtn);
    expect(extendSpy).toHaveBeenCalledWith('inbox-paid-1');

    // 2. Refresh button with countdown
    expect(screen.getByRole('button', { name: /Refresh inbox/i })).toBeDefined();

    // 3. Sound toggle button
    const soundBtn = screen.getByRole('button', { name: /Toggle sound alerts/i });
    expect(soundBtn).toBeDefined();
    fireEvent.click(soundBtn);

    // 4. Inspect message and verify Multi-View modes
    const msgCard = await screen.findByText('Stripe Invoice Paid');
    fireEvent.click(msgCard);

    // HTML View tab
    expect(await screen.findByRole('button', { name: /HTML View/i })).toBeDefined();

    // Plain Text tab
    const textTab = screen.getByRole('button', { name: /Plain Text/i });
    fireEvent.click(textTab);
    expect(screen.getByText('Invoice #1042 has been paid in full.')).toBeDefined();

    // Raw Headers tab
    const headersTab = screen.getByRole('button', { name: /Raw Headers/i });
    fireEvent.click(headersTab);
    expect(screen.getByText(/Message-ID:/i)).toBeDefined();

    // Message reader Delete button
    const deleteBtn = screen.getByRole('button', { name: /Delete this message/i });
    fireEvent.click(deleteBtn);
    await waitFor(() => expect(delSpy).toHaveBeenCalledWith('msg-paid-1'));
  });
});




