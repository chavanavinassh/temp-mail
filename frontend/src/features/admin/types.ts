/**
 * TypeScript type definitions for Module F — Admin and Operations Control Center.
 */

export interface AdminDashboardStats {
  total_inboxes: number;
  active_inboxes: number;
  total_messages: number;
  messages_today: number;
  total_users: number;
  active_users: number;
  paid_subscribers: number;
  total_storage_bytes: number;
  queue_depth: number;
  worker_status: string;
  open_abuse_reports: number;
  system_domains_count: number;
  custom_domains_count: number;
}

export interface AdminDomainItem {
  id: string;
  domain: string;
  is_system: boolean;
  is_active: boolean;
  is_verified: boolean;
  is_clean_pool: boolean;
  allowed_plans: string[];
  verification_token?: string | null;
  health_status: string;
  user_id?: string | null;
  user_email?: string | null;
  created_at: string;
}

export interface AdminDomainCreate {
  domain: string;
  is_system?: boolean;
  is_active?: boolean;
  is_clean_pool?: boolean;
  allowed_plans?: string[];
}

export interface AdminDomainUpdate {
  is_active?: boolean;
  is_verified?: boolean;
  is_system?: boolean;
  is_clean_pool?: boolean;
  allowed_plans?: string[];
}

export interface AdminMailServerHealth {
  celery_status: string;
  redis_status: string;
  queue_depth: number;
  processed_24h: number;
  active_workers: number;
  broker_latency_ms: number;
}

export interface AdminInboxSummary {
  id: string;
  address: string;
  is_guest: boolean;
  user_id?: string | null;
  user_email?: string | null;
  status: string;
  message_count: number;
  created_at: string;
  expires_at: string;
}

export interface AdminInboxPurgeResponse {
  purged_count: number;
  message: string;
}

export interface AdminUserSummary {
  id: string;
  email: string | null;
  is_active: boolean;
  is_verified: boolean;
  is_admin: boolean;
  plan_type: string;
  inboxes_count: number;
  region: string;
  created_at: string;
  updated_at: string;
}

export interface AdminUserStatusUpdate {
  is_active?: boolean;
  is_admin?: boolean;
}

export interface AdminPlanItem {
  id: string;
  name: string;
  display_name: string;
  max_inboxes: number;
  retention_seconds: number;
  max_message_size_bytes: number;
  api_access: boolean;
  webhook_access: boolean;
  custom_domain_access: boolean;
  price_usd_monthly?: number | null;
  price_inr_monthly?: number | null;
  max_storage_bytes: number;
  max_custom_domains: number;
  max_team_seats: number;
  api_rate_limit_per_min: number;
  otp_extraction_tier: string;
  auth_signals_tier: string;
  audit_logs_retention_days: number;
  secure_sharing_configurable: boolean;
  priority_support: boolean;
  max_wildcard_aliases?: number;
  features?: Record<string, boolean>;
  feature_limits?: Record<string, number>;
  is_active: boolean;
}

export interface AdminPlanUpdate {
  display_name?: string;
  max_inboxes?: number;
  retention_seconds?: number;
  max_message_size_bytes?: number;
  api_access?: boolean;
  webhook_access?: boolean;
  custom_domain_access?: boolean;
  price_usd_monthly?: number | null;
  price_inr_monthly?: number | null;
  max_storage_bytes?: number;
  max_custom_domains?: number;
  max_team_seats?: number;
  api_rate_limit_per_min?: number;
  otp_extraction_tier?: string;
  auth_signals_tier?: string;
  audit_logs_retention_days?: number;
  secure_sharing_configurable?: boolean;
  priority_support?: boolean;
  max_wildcard_aliases?: number;
  features?: Record<string, boolean>;
  feature_limits?: Record<string, number>;
  is_active?: boolean;
}

export interface AdminApiKeyItem {
  id: string;
  name: string;
  user_id: string;
  user_email?: string | null;
  key_prefix: string;
  rate_limit_per_min: number;
  is_active: boolean;
  last_used_at?: string | null;
  created_at: string;
}

export interface AdminAbuseReportItem {
  id: string;
  reported_inbox_id?: string | null;
  inbox_address?: string | null;
  report_type: string;
  description?: string | null;
  status: string;
  reporter_ip?: string | null;
  created_at: string;
}

export interface AdminAbuseReportAction {
  status: string;
  action_taken?: string | null;
  freeze_inbox?: boolean;
}

export interface AdminSecurityEventItem {
  id: string;
  event_type: string;
  severity: string;
  source_ip?: string | null;
  user_id?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminEmailFailureItem {
  id: string;
  recipient: string;
  sender?: string | null;
  subject?: string | null;
  reason: string;
  error_details?: string | null;
  source_ip?: string | null;
  created_at: string;
}

export interface AdminStorageStats {
  total_attachments: number;
  total_storage_bytes: number;
  formatted_storage: string;
  orphan_attachments: number;
}

export interface AdminStorageCleanupResponse {
  deleted_count: number;
  bytes_reclaimed: number;
  message: string;
}

export interface AdminSystemSettingItem {
  key: string;
  value: Record<string, unknown>;
  description?: string | null;
  category: string;
  updated_by?: string | null;
  updated_at: string;
}

export interface AdminAuditLogItem {
  id: string;
  actor_user_id?: string | null;
  actor_email?: string | null;
  action: string;
  resource_type?: string | null;
  resource_id?: string | null;
  ip_address?: string | null;
  event_metadata: Record<string, unknown>;
  created_at: string;
}
