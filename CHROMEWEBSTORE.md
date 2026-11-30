# Chrome Web Store Listing — TempMail Shield

> Last Updated: 2026-11-27

## Store Listing

**Extension Name**
TempMail Shield — Disposable Inbox & Smart OTP

**Short Description**
Autofill disposable email addresses on any signup form, capture verification OTP codes in 1 click, and keep your real inbox spam-free.

**Detailed Description**
Protect your primary email address from marketing spam, data brokers, and tracking pixels every time you sign up on a website.

TempMail Shield gives you an instant disposable inbox right inside your browser with zero account required for quick throwaway codes, or seamless Personal/Family sync for persistent 30-day to 90-day private aliases and clean subdomains.

Key features:
Autofill any email input field with 1 click directly from the signup page
Instant Smart OTP code detection and 1-click paste into verification inputs
Right-click any email or code field to insert your active burner address or latest OTP
Automatic tracking pixel protection and receive-only HTML safety
Sync your Personal, Plus Family, or Pro Developer account for custom handles, private clean subdomains, and custom domains

How to use:
1. Click the TempMail button that appears inside any email signup field (or open the toolbar popup).
2. Choose "Fill Active Temp Email" or generate a fresh burner address.
3. Receive your verification email automatically and paste the extracted 6-digit OTP code in one click.

Privacy guarantee:
Strict receive-only architecture. We never read unrelated tabs, sell browsing history, or transmit emails outside your chosen TempMail account server.

**Category**
Privacy & Security / Productivity

**Single Purpose**
Generate disposable receive-only email addresses and fill verification codes into web signup forms cleanly.

**Primary Language**
English

## Graphics & Assets

| Asset | Dimensions | Status | Filename |
|-------|-----------|--------|----------|
| Store Icon | 128×128 PNG | Ready | `extension/icons/icon-128.png` |
| Toolbar Icon 48 | 48×48 PNG | Ready | `extension/icons/icon-48.png` |
| Toolbar Icon 16 | 16×16 PNG | Ready | `extension/icons/icon-16.png` |
| Screenshots (1280×800) | 1280×800 | Pending final capture | — |

## Permissions Justification

| Permission | Type | Justification |
|------------|------|---------------|
| `storage` | permissions | Persists the user's active temporary inbox token, optional signed-in session token, latest OTP preview, and configured API endpoint URL locally in Chrome across popup closes and browser restarts. |
| `alarms` | permissions | Runs lightweight background polling every 30 seconds to check for arriving OTP verification emails while the popup is closed. |
| `notifications` | permissions | Displays desktop notifications containing arriving 6-digit OTP verification codes when new emails arrive. |
| `contextMenus` | permissions | Provides right-click menu shortcuts inside text fields to insert the active disposable email address or paste the latest verification OTP code. |
| `http://localhost/*`, `http://127.0.0.1/*`, `https://*.tmpbox.live/*` | host_permissions | Connects the popup and background worker to the TempMail Shield API server to create inboxes, fetch sanitized messages, and sync account aliases. |

## Privacy & Data Use

### Data Collection

**Does the extension collect user data?** Yes (strictly user-requested account/inbox tokens and email messages fetched from the user's selected TempMail API endpoint).

| Data Type | Collected? | Transmitted Off-Device? | Purpose | Shared with Third Parties? |
|-----------|-----------|------------------------|---------|---------------------------|
| Personally identifiable info | Optional (account email if signed in) | Yes (to configured TempMail backend only) | Authenticate paid Personal/Plus/Pro account aliases | No |
| Authentication info | Optional JWT / anonymous inbox token | Yes (to configured TempMail backend only) | Read messages belonging strictly to user's inbox | No |
| Website content / Web history | No | No | Autofill only inspects visible email/OTP `<input>` elements locally | No |

### Data Use Certification
- [x] Data is NOT sold to third parties
- [x] Data is NOT used for purposes unrelated to the extension's core functionality
- [x] Data is NOT used for creditworthiness or lending purposes

## Version History

| Version | Date | Changes | Status |
|---------|------|---------|--------|
| 1.0.0 | 2026-11-27 | Initial Manifest V3 release: Shadow DOM email/OTP autofill, background alarm OTP notifications, and account subdomain sync. | Draft |
