export interface AttachmentSummary {
  id: string;
  original_filename?: string;
  content_type?: string;
  size_bytes: number;
  scan_status: string;
  is_quarantined: boolean;
  extracted_text?: string | null;
}

export interface MessageSummary {
  id: string;
  from_address?: string;
  from_name?: string;
  subject?: string;
  received_at: string;
  size_bytes: number;
  is_read: boolean;
  is_spam: boolean;
  is_quarantined: boolean;
  otp_detected: boolean;
  otp_code?: string | null;
  otp_service?: string | null;
  otp_expiry_hint?: string | null;
  verification_link_detected: boolean;
  tracking_pixels_stripped?: number;
  is_starred?: boolean;
  is_pinned?: boolean;
  tags?: string[];
  spf_status?: string | null;
  dkim_status?: string | null;
  dmarc_status?: string | null;
  structured_cards?: {
    link_safety?: {
      auth_trust_pill: 'verified' | 'partial' | 'caution' | 'unverified' | string;
      auth_trust_label: string;
      link_count: number;
      link_warnings: Array<{ type: string; url: string; detail: string }>;
      verification_links: string[];
    };
    receipt?: { merchant: string; currency: string; amount: string; order_id?: string | null };
    package?: { merchant: string; tracking_number?: string | null; tracking_url?: string | null };
    subscription_trial?: { service: string; trial_window: string; reminder: string };
  };
  raw_headers?: Record<string, string>;
  is_suspicious_phishing?: boolean;
  category?: string;
  has_attachments: boolean;
  expires_at: string;
}

export interface MessageDetail extends MessageSummary {
  to_address?: string;
  body_html?: string;
  body_text?: string;
  summary?: string | null;
  attachments: AttachmentSummary[];
}

export interface OtpFeedItem {
  id: string;
  inbox_id: string;
  inbox_address: string;
  otp_code: string;
  otp_service?: string | null;
  otp_expiry_hint?: string | null;
  received_at: string;
  subject?: string | null;
  from_address?: string | null;
}

export interface OtpFeedResponse {
  otps: OtpFeedItem[];
}

export interface TopSenderStat {
  sender: string;
  count: number;
  percentage: number;
}

export interface EmailIntelligenceResponse {
  total_received: number;
  otp_ratio_percent: number;
  categories: {
    otp: number;
    promotional: number;
    social: number;
    transactional: number;
  };
  top_senders: TopSenderStat[];
  tracking_pixels_blocked: number;
  quarantined_attachments: number;
  clean_attachments: number;
}
