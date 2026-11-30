import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import InboxPage from '../pages/Inbox';
import { notifyNewOtpEmail, setOtpPushEnabled, isOtpPushEnabled } from '../utils/notifications';

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe('P0/P1 Consumer Conversion & Browser OTP Notifications', () => {
  it('renders Save-Before-Expiry conversion strip, domain blocklist helper, and OTP Push toggle', () => {
    const onSaveMock = vi.fn();
    const onPricingMock = vi.fn();
    const futureExpiry = new Date(Date.now() + 9 * 60_000).toISOString();

    renderWithQuery(
      <InboxPage
        inboxId="11111111-1111-1111-1111-111111111111"
        address="demo1234@tmpbox.live"
        expiresAt={futureExpiry}
        onBack={() => {}}
        onSaveInbox={onSaveMock}
        onNavigatePricing={onPricingMock}
      />
    );

    const saveBtn = screen.getByRole('button', { name: /Save Inbox/i });
    fireEvent.click(saveBtn);
    expect(onSaveMock).toHaveBeenCalledWith({
      id: '11111111-1111-1111-1111-111111111111',
      address: 'demo1234@tmpbox.live',
    });

    const keepBtn = screen.getByRole('button', { name: /Keep 30 Days \(\$2\.99\)/i });
    fireEvent.click(keepBtn);
    expect(onPricingMock).toHaveBeenCalled();

    expect(screen.getByText(/Site blocked this domain\?/i)).toBeDefined();
    expect(screen.getByRole('button', { name: /OTP Push/i })).toBeDefined();
  });

  it('safely triggers Notification when permission is granted', () => {
    const notifSpy = vi.fn();
    class MockNotification {
      static permission: NotificationPermission = 'granted';
      static requestPermission = vi.fn().mockResolvedValue('granted');
      constructor(title: string, options?: NotificationOptions) {
        notifSpy(title, options);
      }
    }
    vi.stubGlobal('Notification', MockNotification);

    setOtpPushEnabled(true);
    expect(isOtpPushEnabled()).toBe(true);

    notifyNewOtpEmail({
      from: 'accounts@google.com',
      subject: 'Your Google Code',
      otpCode: '849210',
      otpService: 'Google',
    });

    expect(notifSpy).toHaveBeenCalledWith(
      expect.stringContaining('849210'),
      expect.objectContaining({ tag: 'otp-849210' })
    );

    setOtpPushEnabled(false);
    vi.unstubAllGlobals();
  });
});
