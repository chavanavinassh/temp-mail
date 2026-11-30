# Privacy Policy

**Last Updated:** 2026  
**Applicable Framework:** Global Privacy by Design, EU GDPR (Regulation 2016/679), and California Consumer Privacy Act (CCPA/CPRA)  

This Privacy Policy describes how the **Receive-Only Disposable Email Platform** ("we", "us", or "our") collects, processes, and protects your data.

---

## 1. Principles of Data Processing

We operate strictly under the principles of **Data Minimization** and **Purpose Limitation**:
1. **Zero Logging of Message Bodies:** Email message bodies, parsed HTML, text contents, and sensitive payload tokens (e.g., OTP codes) are **never written to persistent application log files or telemetry systems**.
2. **Strict Receive-Only:** We do not collect recipient address books or outbound messaging data because outbound mail transmission is technically non-existent on this platform.
3. **Automated Ephemeral Lifecycle:** Inbound emails are stored temporarily in encrypted object storage and are purged permanently upon expiration.
4. **Tracking Pixel Neutralization:** Hidden 1x1 tracking beacons in incoming HTML emails are automatically detected and neutralized to protect your IP address and reading habits.

---

## 2. Categories of Data Processed

| Category | Description | Storage | Retention Period |
| :--- | :--- | :--- | :--- |
| **Inbound Messages** | Inbound headers, sender, subject, sanitized body, and attachments | Encrypted Object Storage (MinIO / S3) | 10 minutes to 90 days (per plan tier) |
| **Inbox Metadata** | Ephemeral address, plan tier, expiration timestamp, active status | Relational Database | Expunged with inbox |
| **Security Audit Logs** | Anonymized IP hash, timestamp, endpoint accessed, security events | Relational Database | 90 Days |
| **Abuse Reports** | Reporter email (if provided), reason, timestamp | Relational Database | 90 Days |

---

## 3. Retention and Erasure Schedule

1. **User Inboxes & Message Contents:**  
   Automatically deleted by an asynchronous cleanup worker once the inbox expires. When an inbox is deleted, all associated message contents and attachments in object storage are immediately and permanently erased.
2. **System Audit Logs:**  
   Connection metadata and security events are pruned automatically after their retention window expires. These logs contain only network connection metadata and security events, never email message bodies or OTP values.

---

## 4. User Rights (GDPR & CCPA Aligned)

You have the following rights regarding your data:
- **Right to Erasure:** You can delete your disposable inbox and all contained messages at any time using the "Delete Inbox" action in the user interface.
- **Right to Access Information:** You may review the messages and headers received in your active inbox.
- **Do Not Sell or Share:** We never sell, rent, or monetize your email data, metadata, or reading habits to third parties or data brokers.

---

## 5. Contact Information

For any privacy-related questions or inquiries:
- **Privacy Desk:** `privacy@mail.example.com`
- **Security & Abuse:** `abuse@mail.example.com`

