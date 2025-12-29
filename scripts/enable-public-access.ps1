# =============================================================================
# Enable Public Access for Integration Testing
# =============================================================================
# This script temporarily enables public network access on Azure resources
# to allow local development and testing without VNet integration.
#
# Usage: .\scripts\enable-public-access.ps1
#
# WARNING: This exposes your resources to the internet. Only use for testing
#          and remember to run disable-public-access.ps1 when done!
# =============================================================================

param(
    [string]$ResourceGroup = "rg-voicejournal-dev",
    [string]$StorageAccount = "stvoicejournaldevdata",
    [string]$PostgresServer = "psql-voicejournal-dev",
    [string]$OpenAIAccount = "oai-voicejournal-dev"
)

$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=============================================" -ForegroundColor Yellow
Write-Host "  ENABLING PUBLIC ACCESS FOR TESTING" -ForegroundColor Yellow
Write-Host "=============================================" -ForegroundColor Yellow
Write-Host ""
Write-Host "WARNING: This will expose your Azure resources to the internet!" -ForegroundColor Red
Write-Host "Remember to run disable-public-access.ps1 when done testing." -ForegroundColor Red
Write-Host ""

# Confirm
$confirm = Read-Host "Continue? (y/N)"
if ($confirm -ne "y" -and $confirm -ne "Y") {
    Write-Host "Aborted." -ForegroundColor Gray
    exit 0
}

Write-Host ""

# -----------------------------------------------------------------------------
# Storage Account
# -----------------------------------------------------------------------------
Write-Host "[1/3] Enabling public access on Storage Account..." -ForegroundColor Cyan
az storage account update `
    --name $StorageAccount `
    --resource-group $ResourceGroup `
    --public-network-access Enabled `
    --default-action Allow `
    --output none

if ($LASTEXITCODE -eq 0) {
    Write-Host "      Storage: Public access ENABLED" -ForegroundColor Green
} else {
    Write-Host "      Storage: FAILED" -ForegroundColor Red
    exit 1
}


# -----------------------------------------------------------------------------
# Azure OpenAI
# -----------------------------------------------------------------------------
Write-Host "[3/3] Enabling public access on Azure OpenAI..." -ForegroundColor Cyan

$subscriptionId = az account show --query id -o tsv
$uri = "/subscriptions/$subscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.CognitiveServices/accounts/$OpenAIAccount`?api-version=2023-05-01"
az rest --method PATCH --uri $uri --body '{"properties":{"publicNetworkAccess":"Enabled"}}' --output none 2>&1 | Out-Null

if ($LASTEXITCODE -eq 0) {
    Write-Host "      OpenAI: Public access ENABLED" -ForegroundColor Green
} else {
    Write-Host "      OpenAI: FAILED" -ForegroundColor Red
    exit 1
}

# -----------------------------------------------------------------------------
# Summary
# -----------------------------------------------------------------------------
Write-Host ""
Write-Host "=============================================" -ForegroundColor Green
Write-Host "  PUBLIC ACCESS ENABLED" -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Resources are now accessible from the internet."
Write-Host ""
Write-Host "To start the API with Azure services:" -ForegroundColor Cyan
Write-Host "  ./scripts/start-api.sh --azure"
Write-Host ""
Write-Host "When done testing, run:" -ForegroundColor Yellow
Write-Host "  .\scripts\disable-public-access.ps1"
Write-Host ""
