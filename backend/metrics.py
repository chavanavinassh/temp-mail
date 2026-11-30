"""
Lightweight in-memory application activity counters.
Zero external monitoring dependency; decoupled from Prometheus/Grafana.
"""
from __future__ import annotations


class _MetricValue:
    def __init__(self) -> None:
        self._val = 0

    def get(self) -> int:
        return self._val


class InMemoryCounter:
    """Zero-dependency counter supporting labels and increments."""

    def __init__(self, name: str, description: str, labelnames: list[str] | None = None) -> None:
        self.name = name
        self.description = description
        self.labelnames = labelnames or []
        self._value = _MetricValue()
        self._labeled: dict[tuple, InMemoryCounter] = {}

    def labels(self, *args, **kwargs) -> InMemoryCounter:
        key = tuple(sorted(kwargs.items()))
        if key not in self._labeled:
            self._labeled[key] = InMemoryCounter(self.name, self.description, self.labelnames)
        return self._labeled[key]

    def inc(self, amount: int = 1) -> None:
        self._value._val += amount


class InMemoryGauge(InMemoryCounter):
    """Zero-dependency gauge supporting labels and set."""

    def set(self, value: int) -> None:
        self._value._val = value


# Ingestion & activity counters
EMAIL_RECEIVED_TOTAL = InMemoryCounter("email_received_total", "Emails received", ["status"])
EMAIL_SPAM_DETECTED_TOTAL = InMemoryCounter("email_spam_detected_total", "Spam emails detected", ["action"])
ATTACHMENT_MALWARE_DETECTED_TOTAL = InMemoryCounter("attachment_malware_detected_total", "Malware detected", ["virus_name"])
OUTBOUND_SMTP_ATTEMPTS_TOTAL = InMemoryCounter("outbound_smtp_attempts_total", "Outbound attempts")
INBOX_CREATED_TOTAL = InMemoryCounter("inbox_created_total", "Inboxes created", ["plan_type", "region"])
ABUSE_REPORTS_TOTAL = InMemoryCounter("abuse_reports_total", "Abuse reports", ["report_type"])
ACTIVE_INBOXES_GAUGE = InMemoryGauge("active_inboxes_total", "Active inboxes", ["region"])
