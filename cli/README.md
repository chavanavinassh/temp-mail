# TempMail CLI (`tempmail`)

A lightweight, zero-dependency command-line interface for the TempMail disposable email platform. Perfect for terminal power users, QA engineers, and automated CI/CD pipelines.

---

## Features

- **Zero External Dependencies**: Works out-of-the-box with standard Python 3.8+.
- **Session Management**: Automatically saves active inbox to `~/.tempmail/session.json` so you don't need to pass `--inbox` to every command.
- **CI/CD Automation Helpers**:
  - `tempmail wait-otp`: Polls inbox and returns **only the OTP code** to stdout for direct capture into shell variables: `OTP=$(tempmail wait-otp)`.
  - `tempmail wait-link`: Polls inbox and returns **only the verification link**: `LINK=$(tempmail wait-link)`.
- **RFC 822 Export**: Export full raw `.eml` files with attachments.
- **Privacy Shield**: Displays hidden tracking pixel neutralization details.

---

## Installation & Quick Start

### Direct Execution
Make the script executable:
```bash
chmod +x cli/tempmail.py
# Or add an alias in your .bashrc / .zshrc / PowerShell profile:
alias tempmail="python /path/to/cli/tempmail.py"
```

---

## Command Reference

### 1. Create a Disposable Inbox
```bash
# Random address
tempmail create

# Custom alias (Premium / Developer)
tempmail create --alias qa-e2e-runner --label "Staging Regression"
```

### 2. Check Session Status
```bash
tempmail status
```

### 3. List Incoming Messages
```bash
# List all messages in current inbox
tempmail messages

# Filter by OTP only
tempmail messages --otp-only

# Search subject or sender
tempmail messages --search "verification"
```

### 4. Read Message Content
```bash
tempmail read <message-id>
```

### 5. Automated CI/CD: Wait for OTP
```bash
# Waits up to 60 seconds (or --timeout 30) for incoming email with OTP
OTP=$(tempmail wait-otp --timeout 45)
echo "Received OTP: $OTP"
```

### 6. Automated CI/CD: Wait for Verification Link
```bash
LINK=$(tempmail wait-link --timeout 60)
curl -X GET "$LINK"
```

### 7. Export .EML File
```bash
tempmail export <message-id> -o test-email.eml
```

### 8. Dispose Inbox
```bash
tempmail delete
```

---

## Environment Variables

| Variable | Description | Default |
| :--- | :--- | :--- |
| `TEMPMAIL_API_URL` | Base URL of the TempMail REST API | `http://localhost:8000/api/v1` |
| `TEMPMAIL_API_KEY` | Optional developer API Key (`tm_live_...`) | None |
