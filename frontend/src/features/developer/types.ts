export interface ApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  is_active: boolean;
  last_used_at: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface ApiKeyCreatedResponse extends ApiKeyItem {
  raw_key: string;
}

export interface WebhookEndpointItem {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
  created_at: string;
}

export interface WebhookCreatedResponse extends WebhookEndpointItem {
  secret: string;
}

export interface WebhookTestResponse {
  success: boolean;
  status_code: number | null;
  error: string | null;
}

export interface WebhookEventSummary {
  id: string;
  endpoint_id: string;
  event_type: string;
  delivered: boolean;
  attempts: number;
  last_attempted_at: string | null;
  created_at: string;
}

export interface DnsInstruction {
  record_type: string;
  host: string;
  value: string;
  priority?: number;
  purpose: string;
}

export interface DomainItem {
  id: string;
  domain: string;
  is_verified: boolean;
  is_system_domain: boolean;
  region: string;
  created_at: string;
  health_status?: string;
  health_details?: Record<string, any>;
  last_health_check_at?: string | null;
  is_disposable_risk?: boolean;
  blacklist_status?: string;
  blacklist_details?: Record<string, any>;
  smtp_latency_ms?: number | null;
  dns_instructions: DnsInstruction[];
}

export interface DomainCreatedResponse extends DomainItem {
  verification_token: string;
}

export interface DomainVerifyResponse {
  domain: string;
  is_verified: boolean;
  message: string;
}

export interface TeamMemberItem {
  id: string;
  organization_user_id: string;
  member_user_id: string | null;
  invite_email: string;
  invite_token: string | null;
  role: 'admin' | 'member' | 'viewer';
  status: 'pending' | 'active';
  created_at: string;
}

export interface CustomerAuditLogItem {
  id: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  ip_address: string | null;
  event_metadata: Record<string, any>;
  created_at: string;
}

export interface CustomerAuditLogResponse {
  logs: CustomerAuditLogItem[];
  retention_days: number;
  total_count: number;
}

