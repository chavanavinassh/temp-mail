export interface InboxResponse {
  id: string;
  address: string;
  access_token?: string;
  plan_type: string;
  status: string;
  expires_at: string;
  created_at: string;
  custom_label?: string;
  is_paused?: boolean;
  forwarding_enabled?: boolean;
}

export interface InboxStatus {
  id: string;
  address: string;
  status: string;
  expires_at: string;
  message_count: number;
  unread_count: number;
}

export interface InboxShareTokenResponse {
  share_token: string;
  share_url: string;
  expires_at: string;
  is_read_only: boolean;
}

export interface InboxPairResponse {
  inbox_id: string;
  address: string;
  access_token: string;
  plan_type: string;
  expires_at: string;
}

export interface MessageListParams {
  search?: string;
  sender?: string;
  otp_only?: boolean;
  starred_only?: boolean;
  category?: string;
  has_attachments?: boolean;
}
