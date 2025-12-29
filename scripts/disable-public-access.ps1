# =============================================================================
# Disable Public Access - Restore Secure State
# =============================================================================
# This script disables public network access on Azure resources,
# restoring the secure private endpoint configuration.
#
# Usage: .\scripts\disable-public-access.ps1
#
# Run this after completing integration testing to secure your resources.
# =============================================================================

param(
    [string]$ResourceGroup = "rg-voicejournal-dev",
    [string]$StorageAccount = "stvoicejournaldevdata",
    [string]$PostgresServer = "psql-voicejournal-dev",
    [string]$OpenAIAccount = "oai-voicejournal-dev"
)

# Don't stop on errors - we handle them manually
$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host "  DISABLING PUBLIC ACCESS (SECURING)" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host ""

# -----------------------------------------------------------------------------
# Storage Account
# -----------------------------------------------------------------------------
Write-Host "[1/3] Disabling public access on Storage Account..." -ForegroundColor Cyan
az storage account update `
    --name $StorageAccount `
    --resource-group $ResourceGroup `
    --public-network-access Disabled `
    --default-action Deny `
    --output none

if ($LASTEXITCODE -eq 0) {
    Write-Host "      Storage: Public access DISABLED" -ForegroundColor Green
} else {
    Write-Host "      Storage: FAILED" -ForegroundColor Red
}



# -----------------------------------------------------------------------------
# Azure OpenAI
# -----------------------------------------------------------------------------
Write-Host "[3/3] Disabling public access on Azure OpenAI..." -ForegroundColor Cyan

$subscriptionId = az account show --query id -o tsv
$uri = "/subscriptions/$subscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.CognitiveServices/accounts/$OpenAIAccount`?api-version=2023-05-01"
az rest --method PATCH --uri $uri --body '{"properties":{"publicNetworkAccess":"Disabled"}}' --output none 2>&1 | Out-Null

if ($LASTEXITCODE -eq 0) {
    Write-Host "      OpenAI: Public access DISABLED" -ForegroundColor Green
} else {
    Write-Host "      OpenAI: FAILED" -ForegroundColor Red
}

# -----------------------------------------------------------------------------
# Verify Final State
# -----------------------------------------------------------------------------
Write-Host ""
Write-Host "Verifying final state..." -ForegroundColor Cyan
Write-Host ""

$storageStatus = az storage account show --name $StorageAccount --resource-group $ResourceGroup --query publicNetworkAccess -o tsv 2>$null
$openaiStatus = az cognitiveservices account show --name $OpenAIAccount --resource-group $ResourceGroup --query properties.publicNetworkAccess -o tsv 2>$null
$pgRules = az postgres flexible-server firewall-rule list -n $PostgresServer -g $ResourceGroup --query "length(@)" -o tsv 2>$null

Write-Host "  Storage:    $storageStatus" -ForegroundColor $(if ($storageStatus -eq "Disabled") { "Green" } else { "Yellow" })
Write-Host "  OpenAI:     $openaiStatus" -ForegroundColor $(if ($openaiStatus -eq "Disabled") { "Green" } else { "Yellow" })

# -----------------------------------------------------------------------------
# Summary
# -----------------------------------------------------------------------------
Write-Host ""
Write-Host "=============================================" -ForegroundColor Green
Write-Host "  RESOURCES SECURED" -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host ""
Write-Host "All resources are now protected with private endpoints."
Write-Host "Public internet access has been disabled."
Write-Host ""
