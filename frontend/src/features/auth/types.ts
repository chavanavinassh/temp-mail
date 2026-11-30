export interface UserPublic {
  id: string;
  email: string | null;
  display_name?: string | null;
  is_verified: boolean;
  is_admin?: boolean;
  plan_type: string;
  region: string;
  alias_subdomain?: string | null;
  forwarding_enabled?: boolean;
  forwarding_target_email?: string | null;
  created_at: string;
}

export interface CleanDomainOption {
  domain: string;
  kind: 'default' | 'clean_pool' | 'personal_subdomain' | 'custom' | string;
  label: string;
  blacklist_status?: string;
  health_status?: string;
}

export interface PrivacyShieldResponse {
  plan_name: string;
  alias_subdomain: string | null;
  subdomain_host: string | null;
  subdomain_unlocked: boolean;
  clean_pool_unlocked: boolean;
  forwarding_unlocked: boolean;
  forwarding_enabled: boolean;
  forwarding_target_email: string | null;
  available_domains: CleanDomainOption[];
  paused_inboxes_count: number;
  forwarding_inboxes_count: number;
}

export interface AuthSuccessResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserPublic;
}

export interface UserUsageResponse {
  inbox_count: number;
  max_inboxes: number;
  message_count: number;
  storage_bytes: number;
  max_storage_bytes?: number;
  max_custom_domains?: number;
  custom_domain_count?: number;
  max_team_seats?: number;
  team_seats_used?: number;
  api_rate_limit_per_min?: number;
  audit_logs_retention_days?: number;
  secure_sharing_configurable?: boolean;
  priority_support?: boolean;
  max_wildcard_aliases?: number;
  features?: Record<string, boolean>;
  feature_limits?: Record<string, number>;
  api_request_count_7d?: number;
  plan_name: string;
  retention_seconds: number;
}

