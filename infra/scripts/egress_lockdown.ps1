# =============================================================================
# Global Receive-Only Email Platform — Windows Firewall Egress Lockdown
# =============================================================================
# ARCHITECTURAL MANDATE:
# This platform is strictly RECEIVE-ONLY.
# It MUST NEVER initiate outbound SMTP connections or submit email externally.
#
# This script configures Windows Defender Firewall to:
# 1. HARD-BLOCK all outbound TCP traffic on mail ports: 25, 465, 587, 2525
# 2. Allow inbound SMTP (TCP port 25) for local test deliveries
# =============================================================================

[CmdletBinding()]
param(
    [switch]$Remove
)

$RuleNameOutbound = "TempMail-Strict-Block-Outbound-SMTP"
$RuleNameInbound = "TempMail-Allow-Inbound-SMTP-25"
$SmtpPorts = @("25", "465", "587", "2525")

if ($Remove) {
    Write-Host "Removing TempMail firewall lockdown rules..." -ForegroundColor Yellow
    Remove-NetFirewallRule -DisplayName $RuleNameOutbound -ErrorAction SilentlyContinue
    Remove-NetFirewallRule -DisplayName $RuleNameInbound -ErrorAction SilentlyContinue
    Write-Host "[✓] Rules removed." -ForegroundColor Green
    return
}

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Enforcing TempMail Receive-Only Egress Firewall Rules (Windows)..." -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

# 1. Block outbound SMTP ports
$existingOutbound = Get-NetFirewallRule -DisplayName $RuleNameOutbound -ErrorAction SilentlyContinue
if (-not $existingOutbound) {
    New-NetFirewallRule `
        -DisplayName $RuleNameOutbound `
        -Description "Hard-blocks all outbound SMTP / submission attempts (Receive-Only architecture requirement)" `
        -Direction Outbound `
        -Action Block `
        -Protocol TCP `
        -RemotePort $SmtpPorts `
        -Enabled True | Out-Null
    Write-Host "[✓] Outbound block rule created: Ports $($SmtpPorts -join ', ')" -ForegroundColor Green
} else {
    Write-Host "[✓] Outbound block rule already active." -ForegroundColor Green
}

# 2. Inbound TCP 25 for local mail reception
$existingInbound = Get-NetFirewallRule -DisplayName $RuleNameInbound -ErrorAction SilentlyContinue
if (-not $existingInbound) {
    New-NetFirewallRule `
        -DisplayName $RuleNameInbound `
        -Description "Allows inbound SMTP mail delivery on TCP port 25" `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort 25 `
        -Enabled True | Out-Null
    Write-Host "[✓] Inbound allow rule created for TCP Port 25" -ForegroundColor Green
} else {
    Write-Host "[✓] Inbound allow rule already active." -ForegroundColor Green
}

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Firewall status: Outbound mail blocked; Inbound port 25 open." -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan
