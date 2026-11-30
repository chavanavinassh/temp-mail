import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { QRCodeModal } from '../components/QRCodeModal';
import { SmartOtpCard } from '../components/SmartOtpCard';
import { SmartOtpCenter } from '../components/SmartOtpCenter';
import { EmailIntelligenceDashboard } from '../components/EmailIntelligenceDashboard';
import { userApi } from '../api';

function renderWithQuery(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

describe('Email Intelligence & Smart Inbox UI Components', () => {
  describe('QRCodeModal (Mobile QR Sync & Inbox Sharing)', () => {
    it('renders QR code modal with title, badge and action button', () => {
      render(
        <QRCodeModal
          isOpen={true}
          onClose={() => {}}
          title="Instant Mobile QR Transfer"
          subtitle="Scan to sync your inbox"
          url="https://tempmail.example.com/#pair=pt_test123"
          badgeText="15-Minute Pairing"
          expiresInSeconds={900}
        />
      );

      expect(screen.getByRole('dialog')).toBeDefined();
      expect(screen.getByText('Instant Mobile QR Transfer')).toBeDefined();
      expect(screen.getByText('Scan to sync your inbox')).toBeDefined();
      expect(screen.getByText('15-Minute Pairing')).toBeDefined();
      expect(screen.getByRole('button', { name: /Copy Link/i })).toBeDefined();
    });

    it('does not render when isOpen is false', () => {
      render(
        <QRCodeModal
          isOpen={false}
          onClose={() => {}}
          title="Hidden"
          url="https://tempmail.example.com"
        />
      );
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  describe('SmartOtpCard (OTP Extraction & Highlighting)', () => {
    it('renders OTP code with brand styling and 1-click copy', async () => {
      const copySpy = vi.fn();
      Object.assign(navigator, {
        clipboard: {
          writeText: vi.fn().mockResolvedValue(undefined),
        },
      });

      render(
        <SmartOtpCard
          otpCode="G-849201"
          service="Google"
          expiryHint="10 minutes"
          onCopySuccess={copySpy}
        />
      );

      expect(screen.getByText('G-849201')).toBeDefined();
      expect(screen.getByText('Google')).toBeDefined();
      expect(screen.getByText(/Valid for 10 minutes/i)).toBeDefined();

      const copyBtn = screen.getByRole('button', { name: /Copy verification code/i });
      fireEvent.click(copyBtn);
      await waitFor(() => {
        expect(copySpy).toHaveBeenCalled();
      });
    });
  });

  describe('SmartOtpCenter (Centralized OTP Stream)', () => {
    it('renders plan-gate teaser for free tier users', () => {
      renderWithQuery(
        <SmartOtpCenter planName="free" onNavigatePricing={() => {}} />
      );

      expect(screen.getByText(/Smart OTP Center is a Personal\+ Feature/i)).toBeDefined();
      expect(screen.getByRole('button', { name: /Upgrade to Personal/i })).toBeDefined();
    });

    it('renders OTP stream for eligible Personal, Plus, or Pro users', async () => {
      vi.spyOn(userApi, 'getOtpFeed').mockResolvedValueOnce({
        data: {
          otps: [
            {
              id: 'm1',
              inbox_id: 'ib1',
              inbox_address: 'dev@tempmail.example.com',
              otp_code: '482910',
              otp_service: 'Amazon',
              otp_expiry_hint: '5 minutes',
              received_at: new Date().toISOString(),
              subject: 'Your Amazon OTP',
              from_address: 'account-update@amazon.com',
            },
          ],
        },
      } as any);

      renderWithQuery(
        <SmartOtpCenter planName="personal" onNavigatePricing={() => {}} />
      );

      expect(await screen.findByText('Smart OTP Center')).toBeDefined();
      expect(await screen.findByText('482910')).toBeDefined();
      expect(await screen.findByText('Amazon')).toBeDefined();
      expect(await screen.findByText('dev@tempmail.example.com')).toBeDefined();
    });
  });

  describe('EmailIntelligenceDashboard (Analytics Dashboard)', () => {
    it('renders plan-gate teaser for free and personal tier users', () => {
      renderWithQuery(
        <EmailIntelligenceDashboard planName="personal" onNavigatePricing={() => {}} />
      );

      expect(
        screen.getByText(/Email Intelligence Analytics is a Plus Family & Pro Feature/i)
      ).toBeDefined();
      expect(screen.getByRole('button', { name: /Upgrade to Plus Family/i })).toBeDefined();
    });

    it('renders telemetry and metrics for Plus and Pro tiers', async () => {
      vi.spyOn(userApi, 'getEmailIntelligence').mockResolvedValueOnce({
        data: {
          total_received: 120,
          otp_ratio_percent: 65.5,
          categories: {
            otp: 78,
            promotional: 22,
            social: 12,
            transactional: 8,
          },
          top_senders: [
            { sender: 'accounts.google.com', count: 45, percentage: 37.5 },
            { sender: 'github.com', count: 30, percentage: 25.0 },
          ],
          tracking_pixels_blocked: 42,
          quarantined_attachments: 2,
          clean_attachments: 18,
        },
      } as any);

      renderWithQuery(
        <EmailIntelligenceDashboard planName="pro" onNavigatePricing={() => {}} />
      );

      expect(await screen.findByText('Email Intelligence Analytics')).toBeDefined();
      expect(await screen.findByText('120')).toBeDefined(); // Total messages
      expect(await screen.findByText('65.5%')).toBeDefined(); // OTP ratio
      expect(await screen.findByText('42')).toBeDefined(); // Blocked spy pixels
      expect(await screen.findByText('accounts.google.com')).toBeDefined(); // Top sender
      expect(await screen.findByText('github.com')).toBeDefined();
    });
  });
});
