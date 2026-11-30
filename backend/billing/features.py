"""
Centralized Admin-Configurable Feature & Capability Catalog.

Allows Admin to assign, toggle, or move any individual capability or soft cap
across any plan tier (`free`, `personal`, `plus`, `pro`) via the database
`Plan.features` JSON map without touching application code.
"""
from __future__ import annotations

from typing import Any

# Ordered catalog exposed to Admin UI and Public Pricing / Comparison UI
FEATURE_CATALOG: list[dict[str, Any]] = [
    # --- Core / Free Capabilities ---
    {
        "key": "masked_alias",
        "label": "Opaque +mask Alias",
        "description": "Generate unguessable handle+m_<token> sub-addresses mapped to the inbox",
        "category": "core",
        "default_plans": ["free", "personal", "plus", "pro"],
    },
    {
        "key": "link_safety_pill",
        "label": "Link-Safety & Auth Trust Pill",
        "description": "Passive inspection of inbound URLs and sender verification trust indicator",
        "category": "core",
        "default_plans": ["free", "personal", "plus", "pro"],
    },
    {
        "key": "qr_pairing",
        "label": "Mobile QR Pairing",
        "description": "Generate short-lived QR handoff tokens for instant mobile access",
        "category": "core",
        "default_plans": ["free", "personal", "plus", "pro"],
    },
    {
        "key": "grace_vault_recovery",
        "label": "Save / 24h Grace Vault Recovery",
        "description": "Claim active or recently expired Free guest inboxes into account",
        "category": "core",
        "default_plans": ["personal", "plus", "pro"],
    },
    # --- Personal Privacy & Vault ---
    {
        "key": "custom_alias",
        "label": "Custom Handles (handle@domain)",
        "description": "Choose custom inbox local-part aliases instead of random addresses",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "clean_domain_pool",
        "label": "Clean Consumer Domain Pool",
        "description": "Create inboxes on curated non-blocked rotating consumer domains",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "private_subdomain",
        "label": "Private Wildcard Subdomain (*@handle)",
        "description": "Auto-spawn isolated aliases on inbound mail to *@handle.<domain>",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "inbox_kill_switch",
        "label": "Per-Inbox Pause Kill-Switch",
        "description": "Reject new mail immediately on paused inboxes",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "otp_center",
        "label": "Dedicated Smart OTP Center",
        "description": "Cross-inbox unified Smart OTP feed with instant copy",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "owner_self_forward",
        "label": "Tracker-Free Self-Forwarding",
        "description": "Passively forward stripped mail strictly to verified owner email",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "where_used_ledger",
        "label": "Site-to-Alias ('Where Used') Ledger",
        "description": "Auto-catalog merchant sender domains per alias with mute controls",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "pinned_receipts",
        "label": "Pinned Receipts (TTL Exempt)",
        "description": "Pin warranties and receipts so retention cleanup does not delete them",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "sandboxed_preview",
        "label": "Sandboxed PDF & Image Preview",
        "description": "Inspect attachments inline with nosniff and isolated sandbox CSP",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    {
        "key": "inbound_rules_lite",
        "label": "Inbound Rules Lite",
        "description": "Automated auto_tag, mute_push, and auto_drop rules on inbound mail",
        "category": "privacy",
        "default_plans": ["personal", "plus", "pro"],
    },
    # --- Plus Family, AI & Collaboration ---
    {
        "key": "custom_domains",
        "label": "Custom Domains (MX / TXT)",
        "description": "Verify and receive email on user-owned custom domains",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
        "linked_column": "custom_domain_access",
    },
    {
        "key": "team_collaboration",
        "label": "Family / Team Seats & Vault",
        "description": "Invite household or team collaborators and share OTP feeds & inboxes",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "org_rbac",
        "label": "Team RBAC Roles (Admin / Member / Viewer)",
        "description": "Assign scoped admin, member, and read-only viewer roles to seats",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "shared_folders",
        "label": "Member-Scoped Shared Folders",
        "description": "Organize shared vs private inboxes across collections",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "share_links",
        "label": "Read-Only Share Links (+ PIN Lock)",
        "description": "Create read-only share URLs with optional PIN/passcode protection",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "share_links_configurable",
        "label": "Configurable 1–90d Share Expiry",
        "description": "Customize share-link lifetime from 1 to 90 days instead of 7d fixed",
        "category": "collaboration",
        "default_plans": ["pro"],
        "linked_column": "secure_sharing_configurable",
    },
    {
        "key": "ai_summarizer",
        "label": "AI Email Summarizer",
        "description": "On-demand structured bullet-point AI summary of inbound emails",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "custom_tags",
        "label": "Custom Message Tags",
        "description": "Tag and organize messages manually or via automation",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "email_intelligence",
        "label": "Email Intelligence & Phishing Analytics",
        "description": "Domain auth alignment breakdown, top senders, and threat analytics",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "household_cards",
        "label": "Household Receipt, Package & Trial Cards",
        "description": "Structured extraction of receipts, parcel tracking, and trial deadlines",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "chat_bridges",
        "label": "One-Way Chat Alert Bridges",
        "description": "Receive-only Telegram, Discord, and Slack webhook notifications",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "newsletter_digest",
        "label": "Calm Newsletter Digest & Clean Reader",
        "description": "Daily digest with spy-tracker counts and high-contrast clean reader",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "attachment_text_index",
        "label": "Attachment OCR & Text Search",
        "description": "Extract and full-text search inside PDFs and text attachments",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    {
        "key": "sms_otp_bridge",
        "label": "BYO SMS-Webhook OTP Bridge",
        "description": "Mirror private SMS forwarder OTPs into the Shared OTP Vault",
        "category": "collaboration",
        "default_plans": ["plus", "pro"],
    },
    # --- Pro Developer & QA Automation ---
    {
        "key": "rest_api",
        "label": "REST API & X-API-Key Automation",
        "description": "High-scale REST API access with programmable API keys",
        "category": "developer",
        "default_plans": ["pro"],
        "linked_column": "api_access",
    },
    {
        "key": "webhooks",
        "label": "HMAC Webhooks & Live Redelivery",
        "description": "Signed HTTP event webhooks with delivery log inspector & resend",
        "category": "developer",
        "default_plans": ["pro"],
        "linked_column": "webhook_access",
    },
    {
        "key": "ci_wait_for_email",
        "label": "CI waitForEmail & Field Projection",
        "description": "Long-poll message waiters with tag_prefix & ?fields= projection",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "synthetic_inject",
        "label": "Synthetic CI Email Injection",
        "description": "Sub-second POST /inject directly into the receive-only pipeline",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "regex_matcher",
        "label": "Server-Side Regex Body Matcher",
        "description": "HTML-entity-aware regex content matching API",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "json_extractors",
        "label": "Structured JSON Schema Extractors",
        "description": "Reusable named field extraction schemas via API & UI",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "qa_audit",
        "label": "Inbound HTML/CSS & A11y QA Audit",
        "description": "Automated compatibility, ADA/EAA, template token & header checks",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "qa_portals",
        "label": "White-Label Multi-Inbox QA Portals",
        "description": "Shareable read-only QA verification hubs across test inboxes",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "staging_sink",
        "label": "Isolated Staging SMTP Capture Sink",
        "description": "Receive-only local/staging SMTP capture endpoint",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "org_firehose_ws",
        "label": "Org Firehose WebSocket Stream",
        "description": "Single multiplexed real-time WebSocket across all org inboxes",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "audit_logs_export",
        "label": "Customer Audit Logs & JSON Export",
        "description": "Self-serve compliance action trail & JSON/CSV download",
        "category": "developer",
        "default_plans": ["pro"],
    },
    {
        "key": "priority_support",
        "label": "Priority / VIP Support Desk",
        "description": "Priority escalation desk & SLA ticket tracking",
        "category": "developer",
        "default_plans": ["plus", "pro"],
        "linked_column": "priority_support",
    },
]

FEATURE_BY_KEY: dict[str, dict[str, Any]] = {f["key"]: f for f in FEATURE_CATALOG}
LINKED_COLUMN_TO_FEATURE: dict[str, str] = {
    f["linked_column"]: f["key"]
    for f in FEATURE_CATALOG
    if "linked_column" in f
}

DEFAULT_WILDCARD_CAPS: dict[str, int] = {
    "free": 0,
    "personal": 100,
    "plus": 500,
    "pro": -1,
}

# Configurable per-feature numeric counts & durations (-1 = unlimited when allow_unlimited=True)
LIMIT_CATALOG: list[dict[str, Any]] = [
    {
        "key": "grace_vault_hours",
        "label": "Grace Vault Recovery Window (Hours)",
        "description": "Hours after expiry that Free/Guest inbox payloads stay frozen for recovery (0 = disable freeze)",
        "category": "core",
        "min": 0,
        "allow_unlimited": False,
        "default_by_plan": {"free": 24, "personal": 24, "plus": 24, "pro": 24},
    },
    {
        "key": "qr_pair_ttl_minutes",
        "label": "Mobile QR Pair Token TTL (Minutes)",
        "description": "Validity duration in minutes for mobile QR handoff pairing tokens",
        "category": "core",
        "min": 1,
        "allow_unlimited": False,
        "default_by_plan": {"free": 15, "personal": 15, "plus": 15, "pro": 15},
    },
    {
        "key": "extend_step_minutes",
        "label": "Inbox Extend Increment (Minutes)",
        "description": "Minutes added per Extend button click (e.g. 10m Free, 10080 = 7d Personal, 20160 = 14d Plus/Pro)",
        "category": "core",
        "min": 1,
        "allow_unlimited": False,
        "default_by_plan": {"free": 10, "personal": 10080, "plus": 20160, "pro": 20160},
    },
    {
        "key": "extend_max_minutes",
        "label": "Max Extended Lifetime Ceiling (Minutes)",
        "description": "Maximum allowed expiry ceiling from now when extending (e.g. 60 = 1h Free, 43200 = 30d, 129600 = 90d)",
        "category": "core",
        "min": 1,
        "allow_unlimited": False,
        "default_by_plan": {"free": 60, "personal": 43200, "plus": 129600, "pro": 129600},
    },
    {
        "key": "share_link_max_days",
        "label": "Max Share Link Lifetime (Days)",
        "description": "Maximum read-only share link expiration window in days (0 = disabled)",
        "category": "collaboration",
        "min": 0,
        "allow_unlimited": False,
        "default_by_plan": {"free": 0, "personal": 0, "plus": 7, "pro": 90},
    },
    {
        "key": "max_inbound_rules",
        "label": "Max Inbound Triage Rules",
        "description": "Maximum automated auto_tag/mute/drop rules per account (-1 unlimited)",
        "category": "privacy",
        "min": -1,
        "allow_unlimited": True,
        "default_by_plan": {"free": 0, "personal": 25, "plus": 100, "pro": -1},
    },
    {
        "key": "max_shared_folders",
        "label": "Max Shared Folders",
        "description": "Maximum member-scoped household/team folders (-1 unlimited)",
        "category": "collaboration",
        "min": -1,
        "allow_unlimited": True,
        "default_by_plan": {"free": 0, "personal": 0, "plus": 25, "pro": -1},
    },
    {
        "key": "max_chat_bridges",
        "label": "Max Chat Alert Bridges",
        "description": "Maximum Telegram/Discord/Slack notification bridges (-1 unlimited)",
        "category": "collaboration",
        "min": -1,
        "allow_unlimited": True,
        "default_by_plan": {"free": 0, "personal": 0, "plus": 10, "pro": -1},
    },
    {
        "key": "max_api_keys",
        "label": "Max Active API Keys",
        "description": "Maximum concurrent programmable X-API-Key credentials (-1 unlimited)",
        "category": "developer",
        "min": -1,
        "allow_unlimited": True,
        "default_by_plan": {"free": 0, "personal": 0, "plus": 0, "pro": 50},
    },
    {
        "key": "max_webhooks",
        "label": "Max Active Webhooks",
        "description": "Maximum concurrent HMAC-SHA256 webhook endpoints (-1 unlimited)",
        "category": "developer",
        "min": -1,
        "allow_unlimited": True,
        "default_by_plan": {"free": 0, "personal": 0, "plus": 0, "pro": 25},
    },
]

LIMIT_BY_KEY: dict[str, dict[str, Any]] = {l["key"]: l for l in LIMIT_CATALOG}


def default_limits_for_plan(plan_name: str | None) -> dict[str, int]:
    """Return the default per-feature numeric limit map for a tier name."""
    norm = (plan_name or "free").lower()
    return {
        item["key"]: int(item["default_by_plan"].get(norm, 0))
        for item in LIMIT_CATALOG
    }


def resolve_plan_limits(plan: Any | None) -> dict[str, int]:
    """Resolve effective per-feature numeric limits for a Plan ORM object or tier name."""
    if plan is None:
        return default_limits_for_plan("free")
    if isinstance(plan, str):
        return default_limits_for_plan(plan)

    plan_name = getattr(plan, "name", "free") or "free"
    defaults = default_limits_for_plan(plan_name)
    stored = getattr(plan, "feature_limits", None)
    if isinstance(stored, dict):
        for k, v in stored.items():
            if k in LIMIT_BY_KEY and isinstance(v, (int, float)) and not isinstance(v, bool):
                defaults[k] = int(v)
    return defaults


def plan_limit(plan: Any | None, limit_key: str) -> int:
    """Return integer limit for `limit_key` (-1 = unlimited when applicable)."""
    return int(resolve_plan_limits(plan).get(limit_key, 0))


def default_features_for_plan(plan_name: str | None) -> dict[str, bool]:
    """Return the default feature assignment map for a tier name."""
    norm = (plan_name or "free").lower()
    return {
        item["key"]: norm in item["default_plans"]
        for item in FEATURE_CATALOG
    }


def resolve_plan_features(plan: Any | None) -> dict[str, bool]:
    """
    Resolve the effective feature flag map for a Plan ORM object or tier name.
    Respects explicit Admin overrides stored in `Plan.features` AND legacy linked columns
    (`api_access`, `webhook_access`, `custom_domain_access`, `secure_sharing_configurable`, `priority_support`).
    """
    if plan is None:
        return default_features_for_plan("free")
    if isinstance(plan, str):
        return default_features_for_plan(plan)

    plan_name = getattr(plan, "name", "free") or "free"
    defaults = default_features_for_plan(plan_name)
    stored = getattr(plan, "features", None)
    has_explicit_stored = isinstance(stored, dict) and len(stored) > 0
    if isinstance(stored, dict):
        for k, v in stored.items():
            if k in FEATURE_BY_KEY and isinstance(v, bool):
                defaults[k] = v

    # When legacy boolean columns were changed independently (and not overridden in stored dict),
    # keep linked feature flags consistent
    for col_name, feat_key in LINKED_COLUMN_TO_FEATURE.items():
        if not has_explicit_stored or feat_key not in (stored or {}):
            if hasattr(plan, col_name):
                col_val = getattr(plan, col_name)
                if isinstance(col_val, bool):
                    # Preserve default priority_support on plus even if priority_support col is VIP-only
                    if feat_key == "priority_support" and plan_name.lower() == "plus" and not col_val:
                        continue
                    defaults[feat_key] = col_val

    return defaults


def plan_has_feature(plan: Any | None, feature_key: str) -> bool:
    """Return True if the given Plan (or tier name) grants `feature_key`."""
    return bool(resolve_plan_features(plan).get(feature_key, False))


def plan_wildcard_alias_cap(plan: Any | None) -> int:
    """Return effective `*@handle.<domain>` auto-spawn alias cap (-1 = unlimited)."""
    if plan is None:
        return 0
    if isinstance(plan, str):
        return DEFAULT_WILDCARD_CAPS.get(plan.lower(), 0)
    cap = getattr(plan, "max_wildcard_aliases", None)
    if isinstance(cap, int):
        if cap != 0:
            return cap
        stored = getattr(plan, "features", None)
        if isinstance(stored, dict) and len(stored) > 0:
            return 0
    # Unmigrated/legacy row fallback
    plan_name = (getattr(plan, "name", "free") or "free").lower()
    if not plan_has_feature(plan, "private_subdomain"):
        return 0
    return DEFAULT_WILDCARD_CAPS.get(plan_name, 0)
