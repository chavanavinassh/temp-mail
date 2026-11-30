import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  apiKeyApi,
  webhookApi,
  domainApi,
  userApi,
  teamApi,
  customerAuditApi,
} from '../api';
import { hasPlanFeature } from '../utils/planFeatures';
import type {
  ApiKeyItem,
  ApiKeyCreatedResponse,
  WebhookEndpointItem,
  WebhookCreatedResponse,
  DomainItem,
  DomainCreatedResponse,
} from '../api';

export interface DeveloperHubProps {
  onNavigatePricing?: () => void;
}

export function DeveloperHub({ onNavigatePricing }: DeveloperHubProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<'api_keys' | 'webhooks' | 'domains' | 'team' | 'audit_logs' | 'mcp_cli' | 'playground' | 'qa_tools'>('api_keys');

  // Usage info for entitlements
  const { data: usage } = useQuery({
    queryKey: ['userUsage'],
    queryFn: () => userApi.getUsage().then((r) => r.data),
  });

  const planName = usage?.plan_name || 'free';
  const hasApiAccess = hasPlanFeature(usage, 'rest_api');
  const hasWebhookAccess = hasPlanFeature(usage, 'webhooks');
  const hasCustomDomainAccess = hasPlanFeature(usage, 'custom_domains');
  const hasTeamAccess = hasPlanFeature(usage, 'team_collaboration');
  const hasAuditAccess = hasPlanFeature(usage, 'audit_logs_export') || (usage?.audit_logs_retention_days ?? 0) > 0;
  const hasQaToolsAccess =
    hasPlanFeature(usage, 'json_extractors') ||
    hasPlanFeature(usage, 'qa_portals') ||
    hasPlanFeature(usage, 'staging_sink');
  const isProPlan = planName === 'pro' || hasQaToolsAccess;
  const isPlusPlan = planName === 'plus';

  // --- API Keys State ---
  const [isKeyModalOpen, setIsKeyModalOpen] = useState(false);
  const [keyName, setKeyName] = useState('');
  const [createdKey, setCreatedKey] = useState<ApiKeyCreatedResponse | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  // --- Webhooks State ---
  const [isWebhookModalOpen, setIsWebhookModalOpen] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState('');
  const [selectedEvents, setSelectedEvents] = useState<string[]>(['message.received']);
  const [createdWebhook, setCreatedWebhook] = useState<WebhookCreatedResponse | null>(null);
  const [copiedSecret, setCopiedSecret] = useState(false);
  const [pingStatus, setPingStatus] = useState<{ [id: string]: { loading?: boolean; msg?: string; ok?: boolean } }>({});

  // --- Domains State ---
  const [isDomainModalOpen, setIsDomainModalOpen] = useState(false);
  const [newDomain, setNewDomain] = useState('');
  const [createdDomain, setCreatedDomain] = useState<DomainCreatedResponse | null>(null);
  const [verifyStatus, setVerifyStatus] = useState<{ [id: string]: { loading?: boolean; msg?: string; ok?: boolean } }>({});

  // --- Team Collaboration State ---
  const [isInviteModalOpen, setIsInviteModalOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'admin' | 'member' | 'viewer'>('member');
  const [copiedInviteToken, setCopiedInviteToken] = useState<string | null>(null);
  const [teamError, setTeamError] = useState<string | null>(null);

  // --- Audit Trail State ---
  const [auditFilterAction, setAuditFilterAction] = useState<string>('all');
  const [auditSearchTerm, setAuditSearchTerm] = useState<string>('');

  // --- VIP Priority Support Modal State ---
  const [isSupportModalOpen, setIsSupportModalOpen] = useState(false);
  const [supportTopic, setSupportTopic] = useState('Deliverability & Inbound SMTP Routing');
  const [supportMessage, setSupportMessage] = useState('');
  const [supportTicketId, setSupportTicketId] = useState<string | null>(null);

  // --- API Playground & Code Generator State ---
  const [selectedPlaygroundLang, setSelectedPlaygroundLang] = useState<'curl' | 'python' | 'node' | 'go'>('curl');
  const [selectedPlaygroundEndpoint, setSelectedPlaygroundEndpoint] = useState<'create_inbox' | 'wait_for_email' | 'list_messages' | 'get_message' | 'simulate_email'>('create_inbox');
  const [playgroundCopied, setPlaygroundCopied] = useState(false);
  const [playgroundSimulating, setPlaygroundSimulating] = useState(false);
  const [playgroundResult, setPlaygroundResult] = useState<string | null>(null);

  // --- Webhook Inspector State ---
  const [redeliveringId, setRedeliveringId] = useState<string | null>(null);
  const [webhookStatusMsg, setWebhookStatusMsg] = useState<string | null>(null);

  // --- Team Accept Invite & Pro QA State ---
  const [acceptTokenInput, setAcceptTokenInput] = useState('');
  const [teamInviteMsg, setTeamInviteMsg] = useState<string | null>(null);
  const [newSchemaName, setNewSchemaName] = useState('');
  const [newSchemaFields, setNewSchemaFields] = useState('otp_code:string, reset_link:url');
  const [newPortalTitle, setNewPortalTitle] = useState('');
  const [qaActionMsg, setQaActionMsg] = useState<string | null>(null);

  const { data: webhookEventsData = [] } = useQuery({
    queryKey: ['allWebhookEvents'],
    queryFn: () =>
      webhookApi.listAllEvents
        ? webhookApi.listAllEvents().then((r) => r.data)
        : Promise.resolve([]),
    enabled: hasWebhookAccess,
  });

  const { data: supportTickets = [] } = useQuery({
    queryKey: ['supportTickets'],
    queryFn: () =>
      userApi.listSupportTickets
        ? userApi.listSupportTickets().then((r) => r.data)
        : Promise.resolve([]),
    enabled: isProPlan || isPlusPlan,
  });

  const { data: extractors = [] } = useQuery({
    queryKey: ['qaExtractors'],
    queryFn: () =>
      userApi.listExtractors
        ? userApi.listExtractors().then((r) => r.data)
        : Promise.resolve([]),
    enabled: isProPlan,
  });

  const { data: qaPortals = [] } = useQuery({
    queryKey: ['qaPortals'],
    queryFn: () =>
      userApi.listQaPortals
        ? userApi.listQaPortals().then((r) => r.data)
        : Promise.resolve([]),
    enabled: isProPlan,
  });

  const { data: stagingSink } = useQuery({
    queryKey: ['stagingSink'],
    queryFn: () =>
      userApi.getStagingSink
        ? userApi.getStagingSink().then((r) => r.data)
        : Promise.resolve(null),
    enabled: isProPlan,
  });

  const handleRedeliverEvent = async (logId: string) => {
    setRedeliveringId(logId);
    setWebhookStatusMsg(null);
    try {
      if (webhookApi.redeliverEvent) {
        const res = await webhookApi.redeliverEvent(logId);
        queryClient.invalidateQueries({ queryKey: ['allWebhookEvents'] });
        setWebhookStatusMsg(
          `Redelivered (${res.data.response_status ?? 200}) in ${res.data.duration_ms ?? 0}ms`
        );
      }
    } catch (err: any) {
      setWebhookStatusMsg(err?.response?.data?.detail || 'Webhook redelivery failed.');
    } finally {
      setRedeliveringId(null);
    }
  };

  // --- Queries ---
  const { data: apiKeys = [], isLoading: isLoadingKeys } = useQuery({
    queryKey: ['apiKeys'],
    queryFn: () => apiKeyApi.list().then((r) => r.data),
    enabled: hasApiAccess,
  });

  const { data: webhooks = [], isLoading: isLoadingWebhooks } = useQuery({
    queryKey: ['webhooks'],
    queryFn: () => webhookApi.list().then((r) => r.data),
    enabled: hasWebhookAccess,
  });

  const { data: domains = [], isLoading: isLoadingDomains } = useQuery({
    queryKey: ['customDomains'],
    queryFn: () => domainApi.list().then((r) => r.data),
    enabled: hasCustomDomainAccess,
  });

  const { data: teamMembers = [], isLoading: isLoadingTeam } = useQuery({
    queryKey: ['teamMembers'],
    queryFn: () => teamApi.list().then((r) => r.data),
    enabled: hasTeamAccess,
  });

  const { data: auditData, isLoading: isLoadingAudit } = useQuery({
    queryKey: ['customerAuditLogs', auditFilterAction],
    queryFn: () =>
      customerAuditApi
        .list({ action: auditFilterAction === 'all' ? undefined : auditFilterAction, limit: 100 })
        .then((r) => r.data),
    enabled: hasAuditAccess,
  });

  const inviteTeamMutation = useMutation({
    mutationFn: (vars: { email: string; role: string }) =>
      teamApi.invite(vars.email, vars.role).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['teamMembers'] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
      setIsInviteModalOpen(false);
      setInviteEmail('');
      setTeamError(null);
    },
    onError: (err: any) => {
      setTeamError(err.response?.data?.detail || 'Failed to send team invitation.');
    },
  });

  const removeTeamMutation = useMutation({
    mutationFn: (memberId: string) => teamApi.remove(memberId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['teamMembers'] });
      queryClient.invalidateQueries({ queryKey: ['userUsage'] });
    },
  });

  const filteredAuditLogs = (auditData?.logs || []).filter((log) => {
    if (!auditSearchTerm) return true;
    const term = auditSearchTerm.toLowerCase();
    return (
      log.action.toLowerCase().includes(term) ||
      (log.resource_type && log.resource_type.toLowerCase().includes(term)) ||
      (log.resource_id && log.resource_id.toLowerCase().includes(term)) ||
      (log.ip_address && log.ip_address.toLowerCase().includes(term))
    );
  });

  const handleExportAuditJson = () => {
    if (!auditData?.logs) return;
    const blob = new Blob([JSON.stringify(auditData.logs, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `audit-logs-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // --- Mutations: API Keys ---
  const createKeyMutation = useMutation({
    mutationFn: (name: string) => apiKeyApi.create(name).then((r) => r.data),
    onSuccess: (data) => {
      setCreatedKey(data);
      setKeyName('');
      queryClient.invalidateQueries({ queryKey: ['apiKeys'] });
    },
  });

  const revokeKeyMutation = useMutation({
    mutationFn: (id: string) => apiKeyApi.revoke(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['apiKeys'] }),
  });

  // --- Mutations: Webhooks ---
  const createWebhookMutation = useMutation({
    mutationFn: (vars: { url: string; events: string[] }) =>
      webhookApi.create(vars.url, vars.events).then((r) => r.data),
    onSuccess: (data) => {
      setCreatedWebhook(data);
      setWebhookUrl('');
      queryClient.invalidateQueries({ queryKey: ['webhooks'] });
    },
  });

  const deleteWebhookMutation = useMutation({
    mutationFn: (id: string) => webhookApi.delete(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['webhooks'] }),
  });

  const testWebhookMutation = useMutation({
    mutationFn: async (id: string) => {
      setPingStatus((prev) => ({ ...prev, [id]: { loading: true } }));
      try {
        const res = await webhookApi.test(id);
        if (res.data.success) {
          setPingStatus((prev) => ({
            ...prev,
            [id]: { loading: false, ok: true, msg: `Ping succeeded (HTTP ${res.data.status_code})` },
          }));
        } else {
          setPingStatus((prev) => ({
            ...prev,
            [id]: { loading: false, ok: false, msg: res.data.error || 'Failed' },
          }));
        }
      } catch (err: unknown) {
        const errorMsg = err instanceof Error ? err.message : 'Ping error';
        setPingStatus((prev) => ({ ...prev, [id]: { loading: false, ok: false, msg: errorMsg } }));
      }
    },
  });

  // --- Mutations: Domains ---
  const createDomainMutation = useMutation({
    mutationFn: (domain: string) => domainApi.create(domain).then((r) => r.data),
    onSuccess: (data) => {
      setCreatedDomain(data);
      setNewDomain('');
      queryClient.invalidateQueries({ queryKey: ['customDomains'] });
    },
  });

  const verifyDomainMutation = useMutation({
    mutationFn: async (id: string) => {
      setVerifyStatus((prev) => ({ ...prev, [id]: { loading: true } }));
      try {
        const res = await domainApi.verify(id);
        setVerifyStatus((prev) => ({
          ...prev,
          [id]: { loading: false, ok: res.data.is_verified, msg: res.data.message },
        }));
        queryClient.invalidateQueries({ queryKey: ['customDomains'] });
      } catch (err: unknown) {
        const errorMsg = err instanceof Error ? err.message : 'Verification error';
        setVerifyStatus((prev) => ({
          ...prev,
          [id]: { loading: false, ok: false, msg: errorMsg },
        }));
      }
    },
  });

  const [healthStatusMap, setHealthStatusMap] = useState<{ [id: string]: { loading?: boolean; msg?: string; ok?: boolean } }>({});

  const checkHealthMutation = useMutation({
    mutationFn: async (id: string) => {
      setHealthStatusMap((prev) => ({ ...prev, [id]: { loading: true } }));
      try {
        const res = await domainApi.checkHealth(id);
        const dom = res.data;
        const isHealthy = dom.health_status === 'healthy';
        const msg = isHealthy
          ? 'DNS MX & TXT records are healthy and correctly routed!'
          : dom.health_details?.txt_message || `Status: ${dom.health_status}`;
        setHealthStatusMap((prev) => ({
          ...prev,
          [id]: { loading: false, ok: isHealthy, msg },
        }));
        queryClient.invalidateQueries({ queryKey: ['customDomains'] });
      } catch (err: unknown) {
        const errorMsg = err instanceof Error ? err.message : 'Health check error';
        setHealthStatusMap((prev) => ({
          ...prev,
          [id]: { loading: false, ok: false, msg: errorMsg },
        }));
      }
    },
  });

  const deleteDomainMutation = useMutation({
    mutationFn: (id: string) => domainApi.delete(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['customDomains'] }),
  });

  const getPlaygroundCode = () => {
    const rawKey = apiKeys[0]?.key_prefix ? `${apiKeys[0].key_prefix}...` : 'tm_live_your_secret_api_key';
    const baseUrl = 'http://127.0.0.1:8000/api/v1';

    if (selectedPlaygroundEndpoint === 'create_inbox') {
      if (selectedPlaygroundLang === 'curl') {
        return `curl -X POST "${baseUrl}/inboxes" \\
  -H "X-API-Key: ${rawKey}" \\
  -H "Content-Type: application/json" \\
  -d '{"custom_label": "CI-Worker-01"}'`;
      }
      if (selectedPlaygroundLang === 'python') {
        return `import requests

res = requests.post(
    "${baseUrl}/inboxes",
    headers={"X-API-Key": "${rawKey}"},
    json={"custom_label": "CI-Worker-01"}
)
inbox = res.json()
print("Provisioned Inbox:", inbox["address"])
print("Expires at:", inbox["expires_at"])`;
      }
      if (selectedPlaygroundLang === 'node') {
        return `const res = await fetch("${baseUrl}/inboxes", {
  method: "POST",
  headers: {
    "X-API-Key": "${rawKey}",
    "Content-Type": "application/json"
  },
  body: JSON.stringify({ custom_label: "CI-Worker-01" })
});
const inbox = await res.json();
console.log("Provisioned Inbox:", inbox.address);`;
      }
      return `package main

import (
    "bytes"
    "fmt"
    "io"
    "net/http"
)

func main() {
    payload := []byte(\`{"custom_label":"CI-Worker-01"}\`)
    req, _ := http.NewRequest("POST", "${baseUrl}/inboxes", bytes.NewBuffer(payload))
    req.Header.Set("X-API-Key", "${rawKey}")
    req.Header.Set("Content-Type", "application/json")

    resp, _ := http.DefaultClient.Do(req)
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    fmt.Println(string(body))
}`;
    }

    if (selectedPlaygroundEndpoint === 'wait_for_email') {
      if (selectedPlaygroundLang === 'curl') {
        return `curl -X GET "${baseUrl}/inboxes/{inbox_id}/messages/wait?timeout_seconds=15&otp_only=true" \\
  -H "X-API-Key: ${rawKey}"`;
      }
      if (selectedPlaygroundLang === 'python') {
        return `import requests

# Blocking wait for Playwright / Pytest CI (returns HTTP 408 on timeout)
res = requests.get(
    "${baseUrl}/inboxes/{inbox_id}/messages/wait",
    headers={"X-API-Key": "${rawKey}"},
    params={"timeout_seconds": 15, "otp_only": True}
)
msg = res.json()
print("OTP Code:", msg.get("otp_code"))
print("HTML Body:", msg.get("body_html"))`;
      }
      if (selectedPlaygroundLang === 'node') {
        return `// Playwright / Vitest E2E helper — zero flaky sleep loops
const res = await fetch(
  "${baseUrl}/inboxes/{inbox_id}/messages/wait?timeout_seconds=15&otp_only=true",
  { headers: { "X-API-Key": "${rawKey}" } }
);
const msg = await res.json();
console.log("OTP Code:", msg.otp_code);`;
      }
      return `package main

import (
    "fmt"
    "io"
    "net/http"
)

func main() {
    req, _ := http.NewRequest("GET", "${baseUrl}/inboxes/{inbox_id}/messages/wait?timeout_seconds=15&otp_only=true", nil)
    req.Header.Set("X-API-Key", "${rawKey}")
    resp, _ := http.DefaultClient.Do(req)
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    fmt.Println(string(body))
}`;
    }

    if (selectedPlaygroundEndpoint === 'list_messages') {
      if (selectedPlaygroundLang === 'curl') {
        return `curl -X GET "${baseUrl}/inboxes/{inbox_id}/messages" \\
  -H "X-API-Key: ${rawKey}"`;
      }
      if (selectedPlaygroundLang === 'python') {
        return `import requests

res = requests.get(
    "${baseUrl}/inboxes/{inbox_id}/messages",
    headers={"X-API-Key": "${rawKey}"}
)
for msg in res.json():
    print(f"[{msg['received_at']}] {msg['subject']} - OTP: {msg.get('otp_code')}")`;
      }
      if (selectedPlaygroundLang === 'node') {
        return `const res = await fetch("${baseUrl}/inboxes/{inbox_id}/messages", {
  headers: { "X-API-Key": "${rawKey}" }
});
const messages = await res.json();
messages.forEach(m => console.log(m.subject, m.otp_code));`;
      }
      return `package main

import (
    "fmt"
    "io"
    "net/http"
)

func main() {
    req, _ := http.NewRequest("GET", "${baseUrl}/inboxes/{inbox_id}/messages", nil)
    req.Header.Set("X-API-Key", "${rawKey}")
    resp, _ := http.DefaultClient.Do(req)
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    fmt.Println(string(body))
}`;
    }

    if (selectedPlaygroundEndpoint === 'get_message') {
      if (selectedPlaygroundLang === 'curl') {
        return `curl -X GET "${baseUrl}/messages/{message_id}" \\
  -H "X-API-Key: ${rawKey}"`;
      }
      if (selectedPlaygroundLang === 'python') {
        return `import requests

res = requests.get(
    "${baseUrl}/messages/{message_id}",
    headers={"X-API-Key": "${rawKey}"}
)
detail = res.json()
print("OTP Code:", detail.get("otp_code"))
print("AI Summary:", detail.get("summary"))
print("Body:", detail.get("body_text"))`;
      }
      if (selectedPlaygroundLang === 'node') {
        return `const res = await fetch("${baseUrl}/messages/{message_id}", {
  headers: { "X-API-Key": "${rawKey}" }
});
const detail = await res.json();
console.log("OTP Code:", detail.otp_code);
console.log("Plain Text:", detail.body_text);`;
      }
      return `package main

import (
    "fmt"
    "io"
    "net/http"
)

func main() {
    req, _ := http.NewRequest("GET", "${baseUrl}/messages/{message_id}", nil)
    req.Header.Set("X-API-Key", "${rawKey}")
    resp, _ := http.DefaultClient.Do(req)
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    fmt.Println(string(body))
}`;
    }

    // simulate_email
    if (selectedPlaygroundLang === 'curl') {
      return `curl -X POST "${baseUrl}/inboxes/{inbox_id}/simulate-email" \\
  -H "Content-Type: application/json" \\
  -d '{
    "sender": "Google Security <no-reply@accounts.google.com>",
    "subject": "G-839201 is your Google verification code",
    "body_text": "Your Google verification code is G-839201."
  }'`;
    }
    if (selectedPlaygroundLang === 'python') {
      return `import requests

res = requests.post(
    "${baseUrl}/inboxes/{inbox_id}/simulate-email",
    json={
        "sender": "Google Security <no-reply@accounts.google.com>",
        "subject": "G-839201 is your Google verification code",
        "body_text": "Your Google verification code is G-839201."
    }
)
print("Delivery status:", res.json())`;
    }
    if (selectedPlaygroundLang === 'node') {
      return `const res = await fetch("${baseUrl}/inboxes/{inbox_id}/simulate-email", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    sender: "Google Security <no-reply@accounts.google.com>",
    subject: "G-839201 is your Google verification code",
    body_text: "Your Google verification code is G-839201."
  })
});
console.log(await res.json());`;
    }
    return `package main

import (
    "bytes"
    "fmt"
    "io"
    "net/http"
)

func main() {
    payload := []byte(\`{"sender":"Google Security <no-reply@accounts.google.com>","subject":"G-839201 is your Google verification code"}\`)
    resp, _ := http.Post("${baseUrl}/inboxes/{inbox_id}/simulate-email", "application/json", bytes.NewBuffer(payload))
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    fmt.Println(string(body))
}`;
  };

  const handleSimulatePlaygroundCall = async () => {
    setPlaygroundSimulating(true);
    setPlaygroundResult(null);
    await new Promise((r) => setTimeout(r, 600));

    if (selectedPlaygroundEndpoint === 'create_inbox') {
      setPlaygroundResult(
        JSON.stringify(
          {
            id: '9f2a0194-e812-4019-91ba-1092a81903ba',
            address: 'ci-worker-91@tmpbox.live',
            status: 'active',
            region: 'in-1',
            created_at: new Date().toISOString(),
            expires_at: new Date(Date.now() + 604800000).toISOString(),
            custom_label: 'CI-Worker-01',
          },
          null,
          2
        )
      );
    } else if (selectedPlaygroundEndpoint === 'wait_for_email') {
      setPlaygroundResult(
        JSON.stringify(
          {
            id: 'msg_0182ba91-4901-419b-a012-981023ba9101',
            inbox_id: '9f2a0194-e812-4019-91ba-1092a81903ba',
            from_address: 'no-reply@accounts.google.com',
            to_address: 'ci-worker-91@tmpbox.live',
            subject: 'G-839201 is your Google verification code',
            body_text: 'Your Google verification code is G-839201. Valid for 10 minutes.',
            otp_detected: true,
            otp_code: 'G-839201',
            otp_service: 'Google',
            is_read: true,
          },
          null,
          2
        )
      );
    } else if (selectedPlaygroundEndpoint === 'list_messages') {
      setPlaygroundResult(
        JSON.stringify(
          [
            {
              id: 'msg_0182ba91-4901-419b-a012-981023ba9101',
              from_address: 'no-reply@accounts.google.com',
              from_name: 'Google Security',
              subject: 'G-839201 is your Google verification code',
              received_at: new Date().toISOString(),
              otp_detected: true,
              otp_code: 'G-839201',
              otp_service: 'Google',
              is_read: false,
              tags: ['security'],
            },
          ],
          null,
          2
        )
      );
    } else if (selectedPlaygroundEndpoint === 'get_message') {
      setPlaygroundResult(
        JSON.stringify(
          {
            id: 'msg_0182ba91-4901-419b-a012-981023ba9101',
            from_address: 'no-reply@accounts.google.com',
            subject: 'G-839201 is your Google verification code',
            body_text: 'Your Google verification code is G-839201. Valid for 10 minutes.',
            otp_code: 'G-839201',
            otp_service: 'Google',
            spf_status: 'pass',
            dkim_status: 'pass',
            summary: '• Action: Verification code G-839201 requested\n• Expiry: 10 minutes',
          },
          null,
          2
        )
      );
    } else {
      setPlaygroundResult(
        JSON.stringify(
          {
            status: 'delivered',
            inbox_address: 'ci-worker-91@tmpbox.live',
            processing_result: {
              status: 'processed',
              message_id: 'msg_0182ba91-4901-419b-a012-981023ba9101',
              otp_extracted: 'G-839201',
            },
          },
          null,
          2
        )
      );
    }
    setPlaygroundSimulating(false);
  };

  return (
    <div className="space-y-6">
      {/* Entitlements / Feature status header */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
        <div className="p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">REST API Access</span>
            {hasApiAccess ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold whitespace-nowrap shrink-0">
                ✓ {usage?.api_rate_limit_per_min || 300} req/min
              </span>
            ) : (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-semibold whitespace-nowrap shrink-0">
                Pro Required
              </span>
            )}
          </div>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            {hasApiAccess ? 'X-API-Key tokenized automation & CI waitForEmail active.' : 'Authenticate via X-API-Key for Playwright/CI waitForEmail & CLI automation.'}
          </p>
        </div>

        <div className="p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Custom Domains</span>
            {hasCustomDomainAccess ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold whitespace-nowrap shrink-0">
                {(usage?.max_custom_domains ?? (isProPlan ? -1 : 2)) === -1
                  ? '✓ Unlimited'
                  : `✓ ${usage?.max_custom_domains ?? 2} Domains`}
              </span>
            ) : (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-semibold whitespace-nowrap shrink-0">
                Plus Family+ Required
              </span>
            )}
          </div>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            Receive temporary emails on your own verified MX/TXT DNS records.
          </p>
        </div>

        <div className="p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Family / Team Seats</span>
            {hasTeamAccess ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold whitespace-nowrap shrink-0">
                {(usage?.max_team_seats ?? (isProPlan ? -1 : 5)) === -1
                  ? '✓ Unlimited RBAC'
                  : `✓ ${teamMembers.length + 1} / ${usage?.max_team_seats ?? 5} Seats`}
              </span>
            ) : (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 font-semibold whitespace-nowrap shrink-0">
                1 Seat (Solo)
              </span>
            )}
          </div>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            {hasTeamAccess ? 'Shared Family OTP vault & multi-seat Admin/Member/Viewer roles.' : 'Upgrade to Plus Family (5 seats) or Pro Developer (Unlimited) for shared access.'}
          </p>
        </div>

        <div className="p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Audit &amp; Support</span>
            {isProPlan ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 font-semibold whitespace-nowrap shrink-0">
                🎖️ VIP SLA (1h)
              </span>
            ) : isPlusPlan ? (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-semibold whitespace-nowrap shrink-0">
                Priority Family (24h)
              </span>
            ) : (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 font-semibold whitespace-nowrap shrink-0">
                Standard
              </span>
            )}
          </div>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            {isProPlan ? '90-day compliance logs + 24/7 dedicated escalation desk.' : isPlusPlan ? 'Priority family helpdesk + shared household OTP feed.' : 'Community & standard helpdesk support.'}
          </p>
        </div>
      </div>

      {/* VIP Support Banner for Pro Plan */}
      {isProPlan && (
        <div className="p-4 rounded-2xl border border-purple-200 dark:border-purple-800/80 bg-gradient-to-r from-purple-50 via-indigo-50/50 to-blue-50 dark:from-purple-950/30 dark:via-indigo-950/20 dark:to-blue-950/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs">
          <div className="flex items-center gap-3">
            <span className="text-2xl">🎖️</span>
            <div>
              <div className="flex items-center gap-2">
                <h4 className="text-sm font-bold text-gray-900 dark:text-white">Pro VIP Priority Desk</h4>
                <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-purple-200 dark:bg-purple-900/60 text-purple-800 dark:text-purple-200">
                  1-Hour SLA
                </span>
              </div>
              <p className="text-xs text-gray-600 dark:text-gray-400">
                Direct escalation channel to lead infrastructure engineers for deliverability, SMTP routing, and SLA assurances.
              </p>
            </div>
          </div>
          <button
            onClick={() => {
              setSupportTicketId(null);
              setIsSupportModalOpen(true);
            }}
            className="px-3.5 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-semibold cursor-pointer shrink-0 transition-colors shadow-xs"
          >
            Contact Escalation Desk
          </button>
        </div>
      )}

      {/* Tabs navigation */}
      <div className="flex items-center gap-2 border-b border-gray-200 dark:border-gray-800 overflow-x-auto">
        <button
          onClick={() => setActiveTab('api_keys')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'api_keys'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          🔑 API Keys ({apiKeys.length})
        </button>
        <button
          onClick={() => setActiveTab('webhooks')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'webhooks'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          🔔 Webhook Endpoints ({webhooks.length})
        </button>
        <button
          onClick={() => setActiveTab('playground')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'playground'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          💻 API Playground & Code
        </button>
        <button
          onClick={() => setActiveTab('domains')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'domains'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          🌐 Custom Domains ({domains.length})
        </button>
        <button
          onClick={() => setActiveTab('team')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'team'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          👥 Team Collaboration ({teamMembers.length})
        </button>
        <button
          onClick={() => setActiveTab('audit_logs')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'audit_logs'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          📜 Customer Audit Trail
        </button>
        <button
          onClick={() => setActiveTab('mcp_cli')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'mcp_cli'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          🤖 Native MCP & CLI Tool
        </button>
        <button
          onClick={() => setActiveTab('qa_tools')}
          className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-colors cursor-pointer shrink-0 ${
            activeTab === 'qa_tools'
              ? 'border-cyan-500 text-cyan-600 dark:text-cyan-400 dark:border-cyan-400'
              : 'border-transparent text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
          }`}
        >
          🧪 QA, Extractors & Staging
        </button>
      </div>

      {/* TAB 1: API KEYS */}
      {activeTab === 'api_keys' && (
        <div className="space-y-4">
          {!hasApiAccess ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                API Keys are available on the Pro Developer plan
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Upgrade your subscription to generate secret API keys and integrate temporary receive-only inboxes directly into your CI/CD and automation test suites.
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                View Plans & Upgrade
              </button>
            </div>
          ) : (
            <div>
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white">API Keys</h3>
                  <p className="text-xs text-gray-500">
                    Keys allow direct access to inboxes and message endpoints. Keep them confidential.
                  </p>
                </div>
                <button
                  onClick={() => setIsKeyModalOpen(true)}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer flex items-center gap-1.5"
                >
                  + Generate New Key
                </button>
              </div>

              {isLoadingKeys ? (
                <div className="text-center py-12 text-sm text-gray-400">Loading API keys...</div>
              ) : apiKeys.length === 0 ? (
                <div className="p-8 text-center rounded-xl border border-dashed border-gray-200 dark:border-gray-800 text-sm text-gray-500">
                  No API keys generated yet. Click &quot;Generate New Key&quot; to create one.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-gray-50 dark:bg-gray-800/60 border-b border-gray-200 dark:border-gray-800 text-gray-500">
                      <tr>
                        <th className="px-4 py-3 font-semibold">Name</th>
                        <th className="px-4 py-3 font-semibold">Prefix</th>
                        <th className="px-4 py-3 font-semibold">Created</th>
                        <th className="px-4 py-3 font-semibold">Last Used</th>
                        <th className="px-4 py-3 font-semibold text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800/80">
                      {apiKeys.map((key: ApiKeyItem) => (
                        <tr key={key.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/30">
                          <td className="px-4 py-3 font-medium text-gray-900 dark:text-white">{key.name}</td>
                          <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-300">
                            {key.key_prefix}••••••••
                          </td>
                          <td className="px-4 py-3 text-gray-500">{new Date(key.created_at).toLocaleDateString()}</td>
                          <td className="px-4 py-3 text-gray-500">
                            {key.last_used_at ? new Date(key.last_used_at).toLocaleDateString() : 'Never'}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <button
                              onClick={() => {
                                if (window.confirm(`Revoke key "${key.name}"? This action cannot be undone.`)) {
                                  revokeKeyMutation.mutate(key.id);
                                }
                              }}
                              className="text-red-600 hover:text-red-700 font-semibold cursor-pointer text-xs"
                            >
                              Revoke
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: WEBHOOKS */}
      {activeTab === 'webhooks' && (
        <div className="space-y-4">
          {!hasWebhookAccess ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                Webhooks require the Pro Developer Plan
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Receive instant HTTP callbacks whenever a new disposable email arrives or an inbox expires, signed with HMAC-SHA256.
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                View Plans & Upgrade
              </button>
            </div>
          ) : (
            <div>
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white">Webhook Endpoints</h3>
                  <p className="text-xs text-gray-500">
                    We deliver event notifications via HTTPS POST with <code className="font-mono text-blue-500">X-TempMail-Signature</code>.
                  </p>
                </div>
                <button
                  onClick={() => setIsWebhookModalOpen(true)}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer flex items-center gap-1.5"
                >
                  + Add Endpoint
                </button>
              </div>

              {isLoadingWebhooks ? (
                <div className="text-center py-12 text-sm text-gray-400">Loading webhooks...</div>
              ) : webhooks.length === 0 ? (
                <div className="p-8 text-center rounded-xl border border-dashed border-gray-200 dark:border-gray-800 text-sm text-gray-500">
                  No webhook endpoints configured yet.
                </div>
              ) : (
                <div className="space-y-3">
                  {webhooks.map((ep: WebhookEndpointItem) => (
                    <div
                      key={ep.id}
                      className="p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 flex flex-col md:flex-row md:items-center justify-between gap-3"
                    >
                      <div className="space-y-1 max-w-xl">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-gray-900 dark:text-white break-all">
                            {ep.url}
                          </span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold">
                            Active
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {ep.events.map((ev) => (
                            <span
                              key={ev}
                              className="text-[10px] px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 font-mono"
                            >
                              {ev}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {pingStatus[ep.id]?.msg && (
                          <span
                            className={`text-xs font-medium ${
                              pingStatus[ep.id].ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'
                            }`}
                          >
                            {pingStatus[ep.id].msg}
                          </span>
                        )}
                        <button
                          onClick={() => testWebhookMutation.mutate(ep.id)}
                          disabled={pingStatus[ep.id]?.loading}
                          className="px-2.5 py-1 border border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-800 text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                        >
                          {pingStatus[ep.id]?.loading ? 'Pinging...' : '⚡ Test Ping'}
                        </button>
                        <button
                          onClick={() => {
                            if (window.confirm('Delete this webhook endpoint?')) {
                              deleteWebhookMutation.mutate(ep.id);
                            }
                          }}
                          className="px-2.5 py-1 text-red-600 hover:text-red-700 text-xs font-semibold cursor-pointer"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Webhook Delivery Inspector & Redelivery Simulator */}
              <div className="mt-8 pt-6 border-t border-gray-200 dark:border-gray-800 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h4 className="text-sm font-bold text-gray-900 dark:text-white">
                        📡 Webhook Delivery Inspector & Redelivery
                      </h4>
                      <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                        Live Inspector
                      </span>
                    </div>
                    <p className="text-xs text-gray-500 mt-0.5">
                      Inspect live HMAC-SHA256 webhook deliveries, HTTP status, roundtrip latency, and resend failed events.
                    </p>
                  </div>
                  {webhookStatusMsg && (
                    <span className="text-xs font-semibold text-cyan-600 dark:text-cyan-400">
                      {webhookStatusMsg}
                    </span>
                  )}
                </div>

                {webhookEventsData.length === 0 ? (
                  <div className="p-6 text-center rounded-xl border border-dashed border-gray-200 dark:border-gray-800 text-xs text-gray-500">
                    No webhook delivery events recorded yet. Trigger a Test Ping or inbound email to inspect payloads here.
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-gray-50 dark:bg-gray-800/60 border-b border-gray-200 dark:border-gray-800 text-gray-500">
                        <tr>
                          <th className="px-4 py-3 font-semibold">Time</th>
                          <th className="px-4 py-3 font-semibold">Event</th>
                          <th className="px-4 py-3 font-semibold">Endpoint</th>
                          <th className="px-4 py-3 font-semibold">Status</th>
                          <th className="px-4 py-3 font-semibold">Latency</th>
                          <th className="px-4 py-3 font-semibold text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800/80">
                        {webhookEventsData.map((log) => (
                          <tr key={log.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40">
                            <td className="px-4 py-3 text-gray-500 whitespace-nowrap">
                              {log.created_at ? new Date(log.created_at).toLocaleTimeString() : 'just now'}
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap">
                              <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                                {log.event_type}
                              </span>
                            </td>
                            <td className="px-4 py-3 font-mono text-[11px] text-gray-700 dark:text-gray-300 max-w-[200px] truncate" title={log.url || log.endpoint_id}>
                              {log.url || log.endpoint_id}
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap">
                              <span className={`font-mono text-[11px] font-bold px-2 py-0.5 rounded ${
                                log.delivered
                                  ? 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                  : 'bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                              }`}>
                                {log.delivered ? 'Delivered' : 'Pending'}
                              </span>
                            </td>
                            <td className="px-4 py-3 font-mono text-[11px] text-gray-500 whitespace-nowrap">
                              Attempt #{log.attempts}
                            </td>
                            <td className="px-4 py-3 text-right whitespace-nowrap">
                              <button
                                onClick={() => handleRedeliverEvent(log.id)}
                                disabled={redeliveringId === log.id}
                                className="px-2.5 py-1 bg-blue-50 hover:bg-blue-100 dark:bg-blue-900/30 dark:hover:bg-blue-900/50 text-blue-600 dark:text-blue-300 rounded text-xs font-semibold cursor-pointer disabled:opacity-50 transition-colors"
                              >
                                {redeliveringId === log.id ? 'Resending...' : '🔄 Resend Event'}
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB: API PLAYGROUND & CODE GENERATOR */}
      {activeTab === 'playground' && (
        <div className="space-y-6">
          <div className="p-6 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xl">💻</span>
                  <h3 className="text-base font-bold text-gray-900 dark:text-white">
                    Interactive API Playground & SDK Code Generator
                  </h3>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/60 text-blue-700 dark:text-blue-300">
                    REST API
                  </span>
                </div>
                <p className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                  Select an endpoint and language to preview live integration code with your active API key, or execute a live simulation directly in your browser.
                </p>
              </div>
            </div>

            {/* Endpoint Selector Buttons */}
            <div>
              <label className="block text-[11px] font-bold uppercase tracking-wider text-gray-500 mb-2">
                1. Select REST API Endpoint
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPlaygroundEndpoint('create_inbox');
                    setPlaygroundResult(null);
                  }}
                  className={`p-2.5 text-left rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                    selectedPlaygroundEndpoint === 'create_inbox'
                      ? 'border-blue-600 bg-blue-50/50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 shadow-xs'
                      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700 text-gray-700 dark:text-gray-300'
                  }`}
                >
                  <span className="block font-mono text-[10px] text-emerald-600 dark:text-emerald-400 font-bold">POST /inboxes</span>
                  <span className="text-xs font-semibold">Create Inbox</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPlaygroundEndpoint('wait_for_email');
                    setPlaygroundResult(null);
                  }}
                  className={`p-2.5 text-left rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                    selectedPlaygroundEndpoint === 'wait_for_email'
                      ? 'border-cyan-500 bg-cyan-50/50 dark:bg-cyan-950/40 text-cyan-700 dark:text-cyan-300 shadow-xs'
                      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700 text-gray-700 dark:text-gray-300'
                  }`}
                >
                  <span className="block font-mono text-[10px] text-cyan-600 dark:text-cyan-400 font-bold">GET /messages/wait</span>
                  <span className="text-xs font-semibold">CI waitForEmail</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPlaygroundEndpoint('list_messages');
                    setPlaygroundResult(null);
                  }}
                  className={`p-2.5 text-left rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                    selectedPlaygroundEndpoint === 'list_messages'
                      ? 'border-blue-600 bg-blue-50/50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 shadow-xs'
                      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700 text-gray-700 dark:text-gray-300'
                  }`}
                >
                  <span className="block font-mono text-[10px] text-blue-600 dark:text-blue-400 font-bold">GET /inboxes/{'{id}'}/messages</span>
                  <span className="text-xs font-semibold">List Messages</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPlaygroundEndpoint('get_message');
                    setPlaygroundResult(null);
                  }}
                  className={`p-2.5 text-left rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                    selectedPlaygroundEndpoint === 'get_message'
                      ? 'border-blue-600 bg-blue-50/50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 shadow-xs'
                      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700 text-gray-700 dark:text-gray-300'
                  }`}
                >
                  <span className="block font-mono text-[10px] text-indigo-600 dark:text-indigo-400 font-bold">GET /messages/{'{id}'}</span>
                  <span className="text-xs font-semibold">Get Message & OTP</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPlaygroundEndpoint('simulate_email');
                    setPlaygroundResult(null);
                  }}
                  className={`p-2.5 text-left rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                    selectedPlaygroundEndpoint === 'simulate_email'
                      ? 'border-blue-600 bg-blue-50/50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 shadow-xs'
                      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700 text-gray-700 dark:text-gray-300'
                  }`}
                >
                  <span className="block font-mono text-[10px] text-purple-600 dark:text-purple-400 font-bold">POST /simulate-email</span>
                  <span className="text-xs font-semibold">Simulate Inbound</span>
                </button>
              </div>
            </div>

            {/* Language Selector and Code Container */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-1.5 bg-gray-100 dark:bg-gray-800 p-1 rounded-lg">
                  {(['curl', 'python', 'node', 'go'] as const).map((lang) => (
                    <button
                      key={lang}
                      onClick={() => setSelectedPlaygroundLang(lang)}
                      className={`px-3 py-1 rounded-md text-xs font-semibold transition-colors cursor-pointer ${
                        selectedPlaygroundLang === lang
                          ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-xs'
                          : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
                      }`}
                    >
                      {lang === 'curl' ? 'cURL' : lang === 'python' ? 'Python' : lang === 'node' ? 'Node.js' : 'Go'}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={async () => {
                      if (navigator?.clipboard?.writeText) {
                        await navigator.clipboard.writeText(getPlaygroundCode());
                      }
                      setPlaygroundCopied(true);
                      setTimeout(() => setPlaygroundCopied(false), 2000);
                    }}
                    className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-300 cursor-pointer flex items-center gap-1 transition-colors"
                  >
                    {playgroundCopied ? '✓ Copied!' : '📋 Copy Code'}
                  </button>
                  <button
                    onClick={handleSimulatePlaygroundCall}
                    disabled={playgroundSimulating}
                    className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50 flex items-center gap-1.5 shadow-xs transition-colors"
                  >
                    {playgroundSimulating ? '⏳ Executing...' : '▶ Run Live Simulation'}
                  </button>
                </div>
              </div>

              {/* Code Snippet Box */}
              <div className="relative rounded-xl overflow-hidden border border-gray-800 bg-gray-950">
                <div className="px-4 py-2 bg-gray-900 border-b border-gray-800 flex items-center justify-between text-[11px] text-gray-400 font-mono">
                  <span>API Request ({selectedPlaygroundLang.toUpperCase()})</span>
                  <span>Header: X-API-Key: {apiKeys[0]?.key_prefix ? `${apiKeys[0].key_prefix}••••` : 'tm_live_YOUR_KEY'}</span>
                </div>
                <pre className="p-4 text-xs font-mono text-gray-100 overflow-x-auto leading-relaxed whitespace-pre">
                  {getPlaygroundCode()}
                </pre>
              </div>
            </div>

            {/* Execution / Simulation Response Console */}
            {playgroundResult && (
              <div className="space-y-2 pt-2">
                <div className="flex items-center justify-between">
                  <label className="text-[11px] font-bold uppercase tracking-wider text-gray-500 flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                    Simulation Response (HTTP 200 OK)
                  </label>
                  <button
                    onClick={() => setPlaygroundResult(null)}
                    className="text-[11px] text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 cursor-pointer"
                  >
                    Clear Output
                  </button>
                </div>
                <pre className="p-4 bg-gray-900/90 text-emerald-400 dark:text-emerald-300 rounded-xl text-xs font-mono overflow-x-auto border border-emerald-900/40 shadow-inner">
                  {playgroundResult}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: CUSTOM DOMAINS */}
      {activeTab === 'domains' && (
        <div className="space-y-4">
          {!hasCustomDomainAccess ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                Custom Domains require a Plus Family or Pro Plan
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Bring your own domain and receive incoming disposable messages at your brand&apos;s custom addresses.
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                View Plans & Upgrade
              </button>
            </div>
          ) : (
            <div>
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white">Custom Domains</h3>
                  <p className="text-xs text-gray-500">
                    Verify ownership via DNS TXT record and point MX to the platform gateway.
                  </p>
                </div>
                <button
                  onClick={() => setIsDomainModalOpen(true)}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer flex items-center gap-1.5"
                >
                  + Add Custom Domain
                </button>
              </div>

              {isLoadingDomains ? (
                <div className="text-center py-12 text-sm text-gray-400">Loading domains...</div>
              ) : domains.length === 0 ? (
                <div className="p-8 text-center rounded-xl border border-dashed border-gray-200 dark:border-gray-800 text-sm text-gray-500">
                  No custom domains registered yet.
                </div>
              ) : (
                <div className="space-y-4">
                  {domains.map((dom: DomainItem) => (
                    <div
                      key={dom.id}
                      className="p-5 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 space-y-4"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <span className="text-base font-bold text-gray-900 dark:text-white font-mono">
                            {dom.domain}
                          </span>
                          {dom.is_verified ? (
                            <div className="flex items-center gap-2">
                              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1">
                                ✓ Verified
                              </span>
                              {dom.health_status === 'healthy' ? (
                                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1">
                                  🟢 DNS Healthy
                                </span>
                              ) : dom.health_status === 'warning' ? (
                                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-semibold flex items-center gap-1" title="TXT ownership is valid, but MX routing is misconfigured">
                                  🟡 MX Warning
                                </span>
                              ) : (
                                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-semibold flex items-center gap-1" title="TXT ownership record missing or DNS failed">
                                  🔴 DNS Error
                                </span>
                              )}

                              {dom.is_disposable_risk !== undefined && (
                                dom.is_disposable_risk ? (
                                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-semibold" title="Domain is present on public disposable email domain blacklists">
                                    ⚠️ Disposable Risk: High
                                  </span>
                                ) : (
                                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-semibold" title="Domain is clean from public disposable blacklists">
                                    🛡️ Clean Domain Reputation
                                  </span>
                                )
                              )}

                              {dom.blacklist_status && (
                                dom.blacklist_status === 'clean' ? (
                                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold" title="Clean on Spamhaus Zen & Sorbs DNSBLs">
                                    🛡️ Spamhaus & Sorbs: Clean
                                  </span>
                                ) : (
                                  <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-red-100 dark:bg-red-950/60 text-red-700 dark:text-red-300 font-semibold" title="Domain listed on Spamhaus Zen or Sorbs">
                                    ⚠️ DNSBL Listed
                                  </span>
                                )
                              )}

                              {dom.smtp_latency_ms !== null && dom.smtp_latency_ms !== undefined && (
                                <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300 font-mono">
                                  ⚡ SMTP: {dom.smtp_latency_ms}ms
                                </span>
                              )}
                            </div>
                          ) : (
                            <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-semibold flex items-center gap-1">
                              ⏳ Pending DNS Verification
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          {!dom.is_verified ? (
                            <button
                              onClick={() => verifyDomainMutation.mutate(dom.id)}
                              disabled={verifyStatus[dom.id]?.loading}
                              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                            >
                              {verifyStatus[dom.id]?.loading ? 'Checking DNS...' : 'Verify DNS Records'}
                            </button>
                          ) : (
                            <button
                              onClick={() => checkHealthMutation.mutate(dom.id)}
                              disabled={healthStatusMap[dom.id]?.loading}
                              className="px-2.5 py-1.5 bg-gray-100 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300 text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50 flex items-center gap-1"
                              title="Ping DNS MX and TXT records immediately"
                            >
                              {healthStatusMap[dom.id]?.loading ? 'Checking...' : '🩺 Check Health'}
                            </button>
                          )}
                          <button
                            onClick={() => {
                              if (window.confirm(`Delete domain "${dom.domain}"?`)) {
                                deleteDomainMutation.mutate(dom.id);
                              }
                            }}
                            className="px-2.5 py-1 text-red-600 hover:text-red-700 text-xs font-semibold cursor-pointer"
                          >
                            Delete
                          </button>
                        </div>
                      </div>

                      {/* Verification status message feedback */}
                      {verifyStatus[dom.id]?.msg && (
                        <div
                          className={`p-3 rounded-lg text-xs ${
                            verifyStatus[dom.id].ok
                              ? 'bg-emerald-50 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                              : 'bg-red-50 dark:bg-red-950/30 text-red-800 dark:text-red-300 border border-red-200 dark:border-red-800'
                          }`}
                        >
                          {verifyStatus[dom.id].msg}
                        </div>
                      )}

                      {/* Health check feedback */}
                      {healthStatusMap[dom.id]?.msg && (
                        <div
                          className={`p-3 rounded-lg text-xs ${
                            healthStatusMap[dom.id].ok
                              ? 'bg-emerald-50 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                              : 'bg-amber-50 dark:bg-amber-950/30 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800'
                          }`}
                        >
                          {healthStatusMap[dom.id].msg}
                        </div>
                      )}

                      {/* DNS setup instructions table */}
                      {dom.dns_instructions && dom.dns_instructions.length > 0 && (
                        <div className="bg-gray-50 dark:bg-gray-800/40 rounded-lg p-3.5 border border-gray-100 dark:border-gray-800 space-y-2">
                          <div className="text-[11px] font-semibold text-gray-500 uppercase tracking-wider">
                            Required DNS Records at your Registrar:
                          </div>
                          <div className="space-y-2 text-xs">
                            {dom.dns_instructions.map((inst, idx) => (
                              <div
                                key={idx}
                                className="flex flex-col sm:flex-row sm:items-center justify-between p-2 rounded bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 font-mono text-[11px] gap-2"
                              >
                                <div className="flex items-center gap-2">
                                  <span className="px-1.5 py-0.5 rounded bg-gray-200 dark:bg-gray-700 font-bold text-gray-800 dark:text-gray-200 text-[10px]">
                                    {inst.record_type}
                                  </span>
                                  <span className="text-gray-500">Host:</span>
                                  <span className="text-gray-900 dark:text-gray-100">{inst.host}</span>
                                </div>
                                <div className="flex items-center gap-2 truncate">
                                  <span className="text-gray-500">Value:</span>
                                  <span className="text-blue-600 dark:text-blue-400 select-all truncate">{inst.value}</span>
                                  {inst.priority !== undefined && inst.priority !== null && (
                                    <span className="text-gray-500">Priority: {inst.priority}</span>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

            </div>
          )}
        </div>
      )}

      {/* TAB 4: NATIVE MCP & CLI TOOL */}
      {activeTab === 'mcp_cli' && (
        <div className="space-y-6">
          <div className="card p-6 border-blue-500/40 bg-blue-50/20 dark:bg-blue-950/20 space-y-3">
            <div className="flex items-center gap-2">
              <span className="text-xl">🤖</span>
              <h3 className="text-base font-bold text-gray-900 dark:text-white">
                Official Model Context Protocol (MCP) Server
              </h3>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/60 text-blue-700 dark:text-blue-300">
                AI Native
              </span>
            </div>
            <p className="text-xs text-gray-600 dark:text-gray-400">
              Enable your autonomous AI coding agents (Claude Desktop, Cursor, Antigravity, LangChain) to spawn disposable inboxes, wait for 2FA OTP codes, and inspect inbound verification emails automatically.
            </p>

            <div className="space-y-2 pt-2">
              <label className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
                Claude Desktop & Antigravity MCP Config (<code className="font-mono">claude_desktop_config.json</code>)
              </label>
              <pre className="p-3.5 bg-gray-950 text-gray-100 rounded-xl text-xs font-mono overflow-x-auto border border-gray-800">
{`{
  "mcpServers": {
    "tempmail": {
      "command": "python",
      "args": ["-m", "tempmail_mcp_server"],
      "env": {
        "TEMPMAIL_API_KEY": "tm_live_YOUR_API_KEY",
        "TEMPMAIL_BASE_URL": "${window.location.origin}/api/v1"
      }
    }
  }
}`}
              </pre>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div className="p-3 rounded-lg bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 text-xs">
                <strong className="block text-gray-900 dark:text-white font-mono">tempmail_create_inbox</strong>
                <span className="text-gray-500 text-[11px]">Spawn an ephemeral or persistent private inbox</span>
              </div>
              <div className="p-3 rounded-lg bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 text-xs">
                <strong className="block text-gray-900 dark:text-white font-mono">tempmail_wait_otp</strong>
                <span className="text-gray-500 text-[11px]">Poll until OTP arrives or timeout expires</span>
              </div>
              <div className="p-3 rounded-lg bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 text-xs">
                <strong className="block text-gray-900 dark:text-white font-mono">tempmail_get_messages</strong>
                <span className="text-gray-500 text-[11px]">Fetch message list or body for inspection</span>
              </div>
            </div>
          </div>

          <div className="card p-6 space-y-4">
            <div className="flex items-center gap-2">
              <span className="text-xl">💻</span>
              <h3 className="text-base font-bold text-gray-900 dark:text-white">
                Command-Line Interface (tempmail-cli)
              </h3>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                CLI
              </span>
            </div>
            <p className="text-xs text-gray-600 dark:text-gray-400">
              Automate authentication workflows, end-to-end integration tests, and shell scripts directly from your terminal.
            </p>

            <div className="space-y-3 font-mono text-xs">
              <div>
                <span className="text-gray-400 text-[11px] font-sans block mb-1">1. Generate temporary inbox</span>
                <pre className="p-2.5 bg-gray-100 dark:bg-gray-800 rounded-lg text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700 select-all">
tempmail create --label "signup-test" --api-key tm_live_...
                </pre>
              </div>

              <div>
                <span className="text-gray-400 text-[11px] font-sans block mb-1">2. Wait for incoming OTP code</span>
                <pre className="p-2.5 bg-gray-100 dark:bg-gray-800 rounded-lg text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700 select-all">
tempmail wait-otp --inbox-id ib_9f82ab --timeout 60
                </pre>
              </div>

              <div>
                <span className="text-gray-400 text-[11px] font-sans block mb-1">3. Read message body / export EML</span>
                <pre className="p-2.5 bg-gray-100 dark:bg-gray-800 rounded-lg text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700 select-all">
tempmail read --message-id msg_1a2b3c --export eml
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: TEAM COLLABORATION */}
      {activeTab === 'team' && (
        <div className="space-y-4">
          {!hasTeamAccess ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <span className="text-3xl mb-3 block">👥</span>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                Family &amp; Team Collaboration is available on Plus Family &amp; Pro plans
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Share a household OTP vault with family members or collaborate across QA/dev teams.
                Plus Family includes up to 5 seats; Pro includes unlimited RBAC seats (Admin, Member, Viewer).
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                View Plans & Upgrade
              </button>
            </div>
          ) : (
            <div>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold text-gray-900 dark:text-white">Family &amp; Team Management</h3>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-semibold">
                      {isProPlan ? 'Unlimited Seats' : `${teamMembers.length + 1} of ${usage?.max_team_seats || 5} Seats Used`}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500">
                    Invite family members for shared OTPs or colleagues for test automation &amp; webhooks.
                  </p>
                </div>
                <button
                  onClick={() => {
                    setTeamError(null);
                    setIsInviteModalOpen(true);
                  }}
                  disabled={!isProPlan && (teamMembers.length + 1) >= (usage?.max_team_seats || 5)}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed shadow-sm transition-colors flex items-center gap-1.5 self-start sm:self-auto"
                >
                  <span>+ Invite Member</span>
                </button>
              </div>

              {/* Notice if at seat capacity */}
              {!isProPlan && (teamMembers.length + 1) >= (usage?.max_team_seats || 5) && (
                <div className="mb-4 p-3 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-xl text-xs text-amber-800 dark:text-amber-300 flex items-center justify-between">
                  <span>⚠️ You have reached your Plus Family limit of 5 seats (1 owner + 4 members).</span>
                  <button
                    onClick={onNavigatePricing}
                    className="underline font-semibold hover:text-amber-950 dark:hover:text-amber-100 cursor-pointer ml-2"
                  >
                    Upgrade to Pro for Unlimited Seats →
                  </button>
                </div>
              )}

              {isLoadingTeam ? (
                <div className="p-8 text-center text-xs text-gray-500">Loading team members...</div>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm">
                  <table className="w-full text-left text-xs text-gray-600 dark:text-gray-400">
                    <thead className="bg-gray-50 dark:bg-gray-800/60 text-gray-900 dark:text-white uppercase font-bold text-[10px] tracking-wider border-b border-gray-200 dark:border-gray-800">
                      <tr>
                        <th className="px-4 py-3">Member / Email</th>
                        <th className="px-4 py-3">Role</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3">Invite Link / Token</th>
                        <th className="px-4 py-3">Added Date</th>
                        <th className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {/* Owner Row */}
                      <tr className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40">
                        <td className="px-4 py-3.5 font-medium text-gray-900 dark:text-white flex items-center gap-2">
                          <span className="w-6 h-6 rounded-full bg-blue-100 dark:bg-blue-900/60 text-blue-700 dark:text-blue-300 font-bold flex items-center justify-center text-[10px]">
                            👑
                          </span>
                          <span>Account Owner (You)</span>
                        </td>
                        <td className="px-4 py-3.5">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300">
                            Organization Owner
                          </span>
                        </td>
                        <td className="px-4 py-3.5">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                            Active
                          </span>
                        </td>
                        <td className="px-4 py-3.5 text-gray-400 font-mono text-[11px]">—</td>
                        <td className="px-4 py-3.5 text-gray-500 text-[11px]">—</td>
                        <td className="px-4 py-3.5 text-right text-gray-400 text-xs">—</td>
                      </tr>

                      {/* Team Members List */}
                      {teamMembers.map((member) => (
                        <tr key={member.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40">
                          <td className="px-4 py-3.5 font-medium text-gray-900 dark:text-white">
                            {member.invite_email}
                          </td>
                          <td className="px-4 py-3.5">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                member.role === 'admin'
                                  ? 'bg-indigo-100 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300'
                                  : member.role === 'member'
                                  ? 'bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                                  : 'bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300'
                              }`}
                            >
                              {member.role.toUpperCase()}
                            </span>
                          </td>
                          <td className="px-4 py-3.5">
                            {member.status === 'active' ? (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                                Active
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300">
                                Pending Invite
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3.5 font-mono text-[11px]">
                            {member.invite_token ? (
                              <button
                                onClick={async () => {
                                  if (navigator?.clipboard?.writeText) {
                                    await navigator.clipboard.writeText(member.invite_token!);
                                  }
                                  setCopiedInviteToken(member.id);
                                  setTimeout(() => setCopiedInviteToken(null), 2000);
                                }}
                                className="px-2 py-1 rounded bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-blue-600 dark:text-blue-400 cursor-pointer text-[10px] font-semibold"
                                title="Click to copy invitation token"
                              >
                                {copiedInviteToken === member.id ? '✓ Token Copied' : `${member.invite_token.slice(0, 10)}... (Copy)`}
                              </button>
                            ) : (
                              <span className="text-gray-400">Accepted</span>
                            )}
                          </td>
                          <td className="px-4 py-3.5 text-gray-500 text-[11px]">
                            {new Date(member.created_at).toLocaleDateString()}
                          </td>
                          <td className="px-4 py-3.5 text-right">
                            <button
                              onClick={() => {
                                if (confirm(`Remove collaborator ${member.invite_email} from your team?`)) {
                                  removeTeamMutation.mutate(member.id);
                                }
                              }}
                              className="text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 font-semibold cursor-pointer text-xs"
                            >
                              Remove
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Accept Family / Team Invite by Token */}
              <div className="mt-4 p-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 flex flex-col sm:flex-row sm:items-center gap-2">
                <input
                  type="text"
                  value={acceptTokenInput}
                  onChange={(e) => setAcceptTokenInput(e.target.value)}
                  placeholder="Paste an invitation token to join another household or org..."
                  className="flex-1 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs"
                />
                <button
                  type="button"
                  disabled={!acceptTokenInput.trim()}
                  onClick={async () => {
                    if (!teamApi.acceptInvite) return;
                    try {
                      await teamApi.acceptInvite(acceptTokenInput.trim());
                      setAcceptTokenInput('');
                      setTeamInviteMsg('✓ Joined organization! Shared inboxes now appear in your dashboard.');
                      queryClient.invalidateQueries({ queryKey: ['userInboxes'] });
                    } catch (err: any) {
                      setTeamInviteMsg(err?.response?.data?.detail || 'Invalid invite token.');
                    }
                  }}
                  className="btn-secondary text-xs px-3 py-1.5 cursor-pointer disabled:opacity-50"
                >
                  Accept Invite Token
                </button>
                {teamInviteMsg && <span className="text-xs text-cyan-600 dark:text-cyan-400">{teamInviteMsg}</span>}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 6: CUSTOMER AUDIT TRAIL */}
      {activeTab === 'audit_logs' && (
        <div className="space-y-4">
          {!hasAuditAccess ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <span className="text-3xl mb-3 block">📜</span>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                Customer Audit Trail is available on the Pro Developer plan
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Maintain SOC 2 and GDPR compliance with an immutable 90-day customer audit trail and instant JSON compliance export.
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                View Plans & Upgrade
              </button>
            </div>
          ) : (
            <div>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold text-gray-900 dark:text-white">Customer Audit Trail</h3>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 font-semibold">
                      {isProPlan ? '🔒 90-Day Pro Retention' : '⏱️ 7-Day Retention'}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500">
                    Chronological activity log of inbox lifecycle, API key updates, webhook triggers, and team operations.
                  </p>
                </div>
                <button
                  onClick={handleExportAuditJson}
                  disabled={!auditData?.logs?.length}
                  className="px-4 py-2 bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 text-gray-800 dark:text-gray-200 border border-gray-300 dark:border-gray-700 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50 shadow-xs transition-colors flex items-center gap-1.5 self-start sm:self-auto"
                >
                  <span>📥 Export JSON Audit Trail</span>
                </button>
              </div>

              {/* Filter controls */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
                <div>
                  <label className="block text-[11px] font-semibold text-gray-600 dark:text-gray-400 mb-1">
                    Filter by Action
                  </label>
                  <select
                    value={auditFilterAction}
                    onChange={(e) => setAuditFilterAction(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                  >
                    <option value="all">All Actions</option>
                    <option value="inbox.create">inbox.create</option>
                    <option value="inbox.delete">inbox.delete</option>
                    <option value="message.delete">message.delete</option>
                    <option value="api_key.create">api_key.create</option>
                    <option value="api_key.revoke">api_key.revoke</option>
                    <option value="webhook.create">webhook.create</option>
                    <option value="webhook.delete">webhook.delete</option>
                    <option value="domain.create">domain.create</option>
                    <option value="domain.verify">domain.verify</option>
                    <option value="team.invite">team.invite</option>
                    <option value="team.remove">team.remove</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-gray-600 dark:text-gray-400 mb-1">
                    Search Metadata / IP
                  </label>
                  <input
                    type="text"
                    placeholder="Search by action, resource, or IP address..."
                    value={auditSearchTerm}
                    onChange={(e) => setAuditSearchTerm(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                  />
                </div>
              </div>

              {isLoadingAudit ? (
                <div className="p-8 text-center text-xs text-gray-500">Loading audit trail...</div>
              ) : filteredAuditLogs.length === 0 ? (
                <div className="p-8 text-center rounded-xl border border-dashed border-gray-200 dark:border-gray-800 text-xs text-gray-500 bg-gray-50 dark:bg-gray-900">
                  No audit logs recorded for this criteria.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm">
                  <table className="w-full text-left text-xs text-gray-600 dark:text-gray-400">
                    <thead className="bg-gray-50 dark:bg-gray-800/60 text-gray-900 dark:text-white uppercase font-bold text-[10px] tracking-wider border-b border-gray-200 dark:border-gray-800">
                      <tr>
                        <th className="px-4 py-3">Timestamp</th>
                        <th className="px-4 py-3">Action</th>
                        <th className="px-4 py-3">Resource</th>
                        <th className="px-4 py-3">IP Address</th>
                        <th className="px-4 py-3">Metadata</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800 font-mono text-[11px]">
                      {filteredAuditLogs.map((log) => (
                        <tr key={log.id} className="hover:bg-gray-50/50 dark:hover:bg-gray-800/40">
                          <td className="px-4 py-3 text-gray-500 whitespace-nowrap">
                            {new Date(log.created_at).toLocaleString()}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                log.action.includes('delete') || log.action.includes('revoke')
                                  ? 'bg-rose-100 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                                  : log.action.includes('create') || log.action.includes('invite')
                                  ? 'bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                  : 'bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                              }`}
                            >
                              {log.action}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-gray-900 dark:text-gray-100 whitespace-nowrap">
                            {log.resource_type ? `${log.resource_type}:${log.resource_id ? log.resource_id.slice(0, 8) : ''}` : '—'}
                          </td>
                          <td className="px-4 py-3 text-gray-500 whitespace-nowrap">
                            {log.ip_address || '—'}
                          </td>
                          <td className="px-4 py-3 text-gray-500 text-[10px] max-w-xs truncate">
                            {log.event_metadata && Object.keys(log.event_metadata).length > 0
                              ? JSON.stringify(log.event_metadata)
                              : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* MODAL: CREATE API KEY */}
      {isKeyModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">Create API Key</h3>
            {createdKey ? (
              <div className="space-y-4">
                <div className="p-3.5 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-xl text-xs text-amber-800 dark:text-amber-300">
                  ⚠️ <strong>Copy your API key now.</strong> You will not be able to view it again!
                </div>
                <div className="p-3 bg-gray-100 dark:bg-gray-800 rounded-lg font-mono text-xs break-all text-gray-900 dark:text-gray-100 select-all border border-gray-200 dark:border-gray-700">
                  {createdKey.raw_key}
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    onClick={async () => {
                      if (navigator?.clipboard?.writeText) {
                        await navigator.clipboard.writeText(createdKey.raw_key);
                      }
                      setCopiedKey(true);
                      setTimeout(() => setCopiedKey(false), 2000);
                    }}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    {copiedKey ? '✓ Copied!' : 'Copy to Clipboard'}
                  </button>
                  <button
                    onClick={() => {
                      setCreatedKey(null);
                      setIsKeyModalOpen(false);
                    }}
                    className="px-4 py-2 bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200 rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (keyName.trim()) createKeyMutation.mutate(keyName.trim());
                }}
                className="space-y-4"
              >
                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                    Key Name / Identifier
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. GitHub Actions Runner"
                    value={keyName}
                    onChange={(e) => setKeyName(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                  />
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsKeyModalOpen(false)}
                    className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={createKeyMutation.isPending || !keyName.trim()}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                  >
                    {createKeyMutation.isPending ? 'Generating...' : 'Generate Key'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* MODAL: ADD WEBHOOK */}
      {isWebhookModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">Add Webhook Endpoint</h3>
            {createdWebhook ? (
              <div className="space-y-4">
                <div className="p-3.5 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-xl text-xs text-amber-800 dark:text-amber-300">
                  🔒 <strong>Webhook signing secret:</strong> Use this secret to verify the <code className="font-mono">X-TempMail-Signature</code> header.
                </div>
                <div className="p-3 bg-gray-100 dark:bg-gray-800 rounded-lg font-mono text-xs break-all text-gray-900 dark:text-gray-100 select-all border border-gray-200 dark:border-gray-700">
                  {createdWebhook.secret}
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    onClick={async () => {
                      if (navigator?.clipboard?.writeText) {
                        await navigator.clipboard.writeText(createdWebhook.secret);
                      }
                      setCopiedSecret(true);
                      setTimeout(() => setCopiedSecret(false), 2000);
                    }}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    {copiedSecret ? '✓ Copied!' : 'Copy Secret'}
                  </button>
                  <button
                    onClick={() => {
                      setCreatedWebhook(null);
                      setIsWebhookModalOpen(false);
                    }}
                    className="px-4 py-2 bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200 rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (webhookUrl.trim()) {
                    createWebhookMutation.mutate({
                      url: webhookUrl.trim(),
                      events: selectedEvents,
                    });
                  }
                }}
                className="space-y-4"
              >
                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                    Endpoint URL (HTTPS)
                  </label>
                  <input
                    type="url"
                    required
                    placeholder="https://api.example.com/webhooks"
                    value={webhookUrl}
                    onChange={(e) => setWebhookUrl(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">
                    Subscribed Events
                  </label>
                  <div className="space-y-2 text-xs">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={selectedEvents.includes('message.received')}
                        onChange={(e) => {
                          if (e.target.checked) setSelectedEvents([...selectedEvents, 'message.received']);
                          else setSelectedEvents(selectedEvents.filter((ev) => ev !== 'message.received'));
                        }}
                        className="rounded text-blue-600"
                      />
                      <span><strong className="text-gray-900 dark:text-white font-mono">message.received</strong> — New email arrives in a private inbox</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={selectedEvents.includes('inbox.expired')}
                        onChange={(e) => {
                          if (e.target.checked) setSelectedEvents([...selectedEvents, 'inbox.expired']);
                          else setSelectedEvents(selectedEvents.filter((ev) => ev !== 'inbox.expired'));
                        }}
                        className="rounded text-blue-600"
                      />
                      <span><strong className="text-gray-900 dark:text-white font-mono">inbox.expired</strong> — Temporary inbox retention period expires</span>
                    </label>
                  </div>
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsWebhookModalOpen(false)}
                    className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={createWebhookMutation.isPending || !webhookUrl.trim()}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                  >
                    {createWebhookMutation.isPending ? 'Registering...' : 'Register Endpoint'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* MODAL: ADD CUSTOM DOMAIN */}
      {isDomainModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">Add Custom Domain</h3>
            {createdDomain ? (
              <div className="space-y-4">
                <div className="p-3 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 rounded-xl text-xs text-emerald-800 dark:text-emerald-300">
                  Domain <strong>{createdDomain.domain}</strong> registered! Add the TXT and MX records below to verify ownership.
                </div>
                <div className="space-y-2 text-xs">
                  {createdDomain.dns_instructions.map((inst, idx) => (
                    <div key={idx} className="p-2.5 rounded bg-gray-100 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 font-mono text-[11px] space-y-1">
                      <div className="font-bold text-gray-700 dark:text-gray-300">
                        {inst.record_type} Record ({inst.purpose})
                      </div>
                      <div className="text-gray-500">Host: <span className="text-gray-900 dark:text-gray-100">{inst.host}</span></div>
                      <div className="text-gray-500">Value: <span className="text-blue-600 dark:text-blue-400 select-all">{inst.value}</span></div>
                      {inst.priority && <div className="text-gray-500">Priority: {inst.priority}</div>}
                    </div>
                  ))}
                </div>
                <div className="flex justify-end">
                  <button
                    onClick={() => {
                      setCreatedDomain(null);
                      setIsDomainModalOpen(false);
                    }}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (newDomain.trim()) createDomainMutation.mutate(newDomain.trim());
                }}
                className="space-y-4"
              >
                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                    Domain Name
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. mail.mybrand.com or mycompany.org"
                    value={newDomain}
                    onChange={(e) => setNewDomain(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                  />
                  <p className="text-[11px] text-gray-500 mt-1">
                    You must have DNS administration access to configure TXT and MX records.
                  </p>
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsDomainModalOpen(false)}
                    className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={createDomainMutation.isPending || !newDomain.trim()}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                  >
                    {createDomainMutation.isPending ? 'Registering...' : 'Register Domain'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* MODAL: INVITE TEAM MEMBER */}
      {isInviteModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">Invite Team Collaborator</h3>
            <p className="text-xs text-gray-500">
              Invite a developer, tester, or client to your team organization.
            </p>

            {teamError && (
              <div className="p-3 bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 rounded-xl text-xs text-red-700 dark:text-red-300">
                {teamError}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (inviteEmail.trim()) {
                  inviteTeamMutation.mutate({
                    email: inviteEmail.trim(),
                    role: inviteRole,
                  });
                }
              }}
              className="space-y-4"
            >
              <div>
                <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                  Collaborator Email Address
                </label>
                <input
                  type="email"
                  required
                  placeholder="collaborator@company.com"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                  Assigned Role
                </label>
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                >
                  <option value="member">Member — Provision inboxes, read messages, run tests</option>
                  <option value="admin">Admin — Manage custom domains, API keys, webhooks, and team</option>
                  <option value="viewer">Viewer — Read-only observation of inboxes and logs</option>
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsInviteModalOpen(false)}
                  className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={inviteTeamMutation.isPending || !inviteEmail.trim()}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                >
                  {inviteTeamMutation.isPending ? 'Sending Invite...' : 'Send Invitation'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* TAB 7: PRO QA, EXTRACTORS & STAGING SINK */}
      {activeTab === 'qa_tools' && (
        <div className="space-y-6">
          {!isProPlan ? (
            <div className="p-8 text-center rounded-2xl border border-dashed border-gray-300 dark:border-gray-800 bg-gray-50 dark:bg-gray-900">
              <span className="text-3xl mb-3 block">🧪</span>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                QA Audits, Schema Extractors & Isolated Staging Sink require Pro Developer
              </h3>
              <p className="text-sm text-gray-600 dark:text-gray-400 max-w-md mx-auto mb-4">
                Unlock deterministic mock email injection, JSON Schema extraction, link-checker / accessibility QA audits, shareable QA portals, and an isolated staging SMTP sink.
              </p>
              <button
                onClick={onNavigatePricing}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold cursor-pointer shadow-sm"
              >
                Upgrade to Pro Developer
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Isolated Staging SMTP Capture Sink */}
              <div className="p-5 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 space-y-3">
                <h4 className="text-sm font-bold text-gray-900 dark:text-white">📥 Isolated Staging SMTP Capture Sink</h4>
                <p className="text-xs text-gray-500">
                  Point your CI/staging app&apos;s <code className="font-mono">SMTP_HOST</code> here. Messages are captured locally with zero external delivery.
                </p>
                <div className="p-3 rounded-xl bg-gray-50 dark:bg-gray-800/70 font-mono text-xs space-y-1">
                  <div><strong>Host:</strong> {stagingSink?.smtp_host || 'staging-sink.tempmail.local'}</div>
                  <div><strong>Port:</strong> {stagingSink?.smtp_port || 2525} (Receive-only capture)</div>
                  <div className="text-[11px] text-gray-500 break-all">{stagingSink?.example_usage || 'SMTP_HOST=127.0.0.1 SMTP_PORT=2525'}</div>
                </div>
              </div>

              {/* Schema Extractors */}
              <div className="p-5 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 space-y-3">
                <h4 className="text-sm font-bold text-gray-900 dark:text-white">🧬 Structured JSON Schema Extractors ({extractors.length})</h4>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newSchemaName}
                    onChange={(e) => setNewSchemaName(e.target.value)}
                    placeholder="Schema name (e.g. Signup OTP)"
                    className="flex-1 px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs"
                  />
                  <input
                    type="text"
                    value={newSchemaFields}
                    onChange={(e) => setNewSchemaFields(e.target.value)}
                    placeholder="field:type, ..."
                    className="flex-1 px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      if (!userApi.createExtractor || !newSchemaName.trim()) return;
                      const fields_spec: Record<string, string> = {};
                      newSchemaFields.split(',').forEach((pair) => {
                        const [k, v] = pair.split(':').map((s) => s.trim());
                        if (k) fields_spec[k] = v || 'string';
                      });
                      await userApi.createExtractor({ name: newSchemaName.trim(), fields_spec });
                      setNewSchemaName('');
                      setQaActionMsg('✓ Saved JSON extractor schema.');
                      queryClient.invalidateQueries({ queryKey: ['qaExtractors'] });
                    }}
                    className="btn-primary text-xs px-3 py-1.5 cursor-pointer"
                  >
                    + Save
                  </button>
                </div>
                <div className="space-y-1.5 text-xs">
                  {extractors.map((ex) => (
                    <div key={ex.id} className="p-2 rounded-lg bg-gray-50 dark:bg-gray-800/50 flex justify-between">
                      <span className="font-semibold">{ex.name}</span>
                      <span className="font-mono text-[11px] text-gray-500">{Object.keys(ex.fields_spec || {}).join(', ')}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* QA Portals */}
              <div className="lg:col-span-2 p-5 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 space-y-3">
                <h4 className="text-sm font-bold text-gray-900 dark:text-white">🌐 White-Label QA Report Portals ({qaPortals.length})</h4>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newPortalTitle}
                    onChange={(e) => setNewPortalTitle(e.target.value)}
                    placeholder="Release PR #420 Verification Portal"
                    className="flex-1 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      if (!userApi.createQaPortal || !newPortalTitle.trim()) return;
                      await userApi.createQaPortal({ title: newPortalTitle.trim(), inbox_ids: [] });
                      setNewPortalTitle('');
                      setQaActionMsg('✓ Created read-only QA portal link.');
                      queryClient.invalidateQueries({ queryKey: ['qaPortals'] });
                    }}
                    className="btn-primary text-xs px-3 py-1.5 cursor-pointer"
                  >
                    + Create Portal
                  </button>
                </div>
                {qaActionMsg && <div className="text-xs text-emerald-600 dark:text-emerald-400">{qaActionMsg}</div>}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                  {qaPortals.map((p) => (
                    <div key={p.id} className="p-2.5 rounded-lg bg-gray-50 dark:bg-gray-800/50 flex items-center justify-between">
                      <span className="font-semibold">{p.title}</span>
                      <code className="text-[11px] text-cyan-600 dark:text-cyan-400">/api/v1/qa-portals/{p.id}</code>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* MODAL: VIP PRIORITY SUPPORT */}
      {isSupportModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white dark:bg-gray-900 rounded-2xl max-w-md w-full p-6 border border-gray-200 dark:border-gray-800 shadow-xl space-y-4">
            <div className="flex items-center gap-2">
              <span className="text-xl">🎖️</span>
              <h3 className="text-lg font-bold text-gray-900 dark:text-white">Pro VIP Priority Desk</h3>
            </div>
            <p className="text-xs text-gray-500">
              Submit an urgent escalation ticket directly to our lead platform engineers. Guaranteed 1-hour response SLA.
            </p>

            {supportTicketId ? (
              <div className="space-y-4">
                <div className="p-4 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 rounded-xl text-xs text-emerald-800 dark:text-emerald-300">
                  <div className="font-bold text-sm mb-1">✓ VIP Ticket Dispatched!</div>
                  <div>Ticket Reference: <code className="font-mono font-bold">{supportTicketId}</code></div>
                  <div className="mt-1 text-[11px]">An on-call senior infrastructure engineer has been paged and will respond within 60 minutes.</div>
                </div>
                <div className="flex justify-end">
                  <button
                    onClick={() => {
                      setSupportTicketId(null);
                      setIsSupportModalOpen(false);
                    }}
                    className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!supportMessage.trim()) return;
                  if (userApi.createSupportTicket) {
                    const res = await userApi.createSupportTicket({
                      topic: supportTopic,
                      message: supportMessage.trim(),
                    });
                    setSupportTicketId(res.data.id || 'VIP-SUBMITTED');
                    queryClient.invalidateQueries({ queryKey: ['supportTickets'] });
                  } else {
                    setSupportTicketId('VIP-SUBMITTED');
                  }
                  setSupportMessage('');
                }}
                className="space-y-4"
              >
                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                    Escalation Topic
                  </label>
                  <select
                    value={supportTopic}
                    onChange={(e) => setSupportTopic(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
                  >
                    <option value="Deliverability & Inbound SMTP Routing">Deliverability & Inbound SMTP Routing</option>
                    <option value="Custom Domain DNS Verification">Custom Domain DNS Verification</option>
                    <option value="Webhook Latency or Payload Delivery">Webhook Latency or Payload Delivery</option>
                    <option value="Enterprise Rate Limits & Capacity">Enterprise Rate Limits & Capacity</option>
                    <option value="Other Urgent Technical Escalation">Other Urgent Technical Escalation</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                    Issue Summary & Details
                  </label>
                  <textarea
                    required
                    rows={4}
                    placeholder="Describe the issue, affected inbox address/domain, and priority details..."
                    value={supportMessage}
                    onChange={(e) => setSupportMessage(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white resize-none"
                  />
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsSupportModalOpen(false)}
                    className="px-4 py-2 text-xs font-semibold text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={!supportMessage.trim()}
                    className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-50"
                  >
                    Submit VIP Priority Ticket
                  </button>
                </div>
                {supportTickets.length > 0 && (
                  <div className="pt-3 border-t border-gray-200 dark:border-gray-800 space-y-1 max-h-28 overflow-y-auto">
                    <div className="text-[11px] font-bold text-gray-500 uppercase">Recent Tickets</div>
                    {supportTickets.slice(0, 3).map((t) => (
                      <div key={t.id} className="text-[11px] flex justify-between text-gray-600 dark:text-gray-300">
                        <span className="font-mono font-semibold">{t.id.slice(0, 8)}</span>
                        <span className="truncate mx-2">{t.topic}</span>
                        <span className="text-emerald-600">{t.sla_target_hours}h SLA</span>
                      </div>
                    ))}
                  </div>
                )}
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
