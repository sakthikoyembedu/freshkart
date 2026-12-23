<#
.SYNOPSIS
  Deploys FreshKart Supermarket (FastAPI + 4 HTML portals + Cloud SQL MySQL 8.0)
  to Google Cloud Run in asia-south1 (Mumbai).

.USAGE (from freshkart\):
  .\deploy_gcp.ps1 -ProjectId "your-gcp-project-id"
  .\deploy_gcp.ps1 -ProjectId "your-gcp-project-id" -IncludeSeedData -DevMockOtp
#>
param(
  [Parameter(Mandatory = $true)]
  [string]$ProjectId,
  [string]$Region = "asia-south1",
  [string]$InstanceName = "freshkart-mysql",
  [string]$ServiceName = "freshkart-api",
  [string]$DbName = "freshkart_db",
  [string]$DbUser = "freshkart_app",
  [switch]$IncludeSeedData,
  [switch]$ProductsOnlySeed,
  [switch]$DevMockOtp
)

$ErrorActionPreference = "Stop"

function New-HexSecret([int]$Bytes = 24) {
  $buf = New-Object byte[] $Bytes
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)
  return ($buf | ForEach-Object { $_.ToString("x2") }) -join ""
}

function Set-GcpSecret([string]$Name, [string]$Value) {
  $tmp = [System.IO.Path]::GetTempFileName()
  try {
    [System.IO.File]::WriteAllText($tmp, $Value, [System.Text.UTF8Encoding]::new($false))
    $exists = $false
    gcloud secrets describe $Name --project=$ProjectId *> $null
    if ($LASTEXITCODE -eq 0) { $exists = $true }
    if ($exists) {
      gcloud secrets versions add $Name --data-file=$tmp --project=$ProjectId | Out-Null
    } else {
      gcloud secrets create $Name --data-file=$tmp --replication-policy="automatic" --project=$ProjectId | Out-Null
    }
  } finally {
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
  }
}

Write-Host "1/7 Checking gcloud CLI..." -ForegroundColor Cyan
if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
  $fallbackBin = "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin"
  if (Test-Path "$fallbackBin\gcloud.cmd") {
    $env:PATH = "$fallbackBin;$env:PATH"
  } else {
    throw "gcloud CLI is not installed. Install from https://cloud.google.com/sdk/docs/install and run 'gcloud auth login'."
  }
}
gcloud config set project $ProjectId | Out-Null
gcloud config set run/region $Region | Out-Null

Write-Host "2/7 Enabling required GCP APIs..." -ForegroundColor Cyan
gcloud services enable `
  run.googleapis.com `
  sqladmin.googleapis.com `
  secretmanager.googleapis.com `
  cloudbuild.googleapis.com `
  artifactregistry.googleapis.com `
  storage.googleapis.com `
  --project=$ProjectId

Write-Host "3/7 Ensuring Cloud SQL MySQL 8.0 instance '$InstanceName'..." -ForegroundColor Cyan
$rootPwd = New-HexSecret 18
$appPwd = New-HexSecret 18
$jwtSecret = New-HexSecret 32
$rzpWebhookSecret = New-HexSecret 20

gcloud sql instances describe $InstanceName --project=$ProjectId *> $null
if ($LASTEXITCODE -ne 0) {
  gcloud sql instances create $InstanceName `
    --database-version=MYSQL_8_0 `
    --tier=db-f1-micro `
    --region=$Region `
    --root-password=$rootPwd `
    --project=$ProjectId
}

gcloud sql databases describe $DbName --instance=$InstanceName --project=$ProjectId *> $null
if ($LASTEXITCODE -ne 0) {
  gcloud sql databases create $DbName `
    --instance=$InstanceName `
    --charset=utf8mb4 `
    --collation=utf8mb4_unicode_ci `
    --project=$ProjectId
}

$userList = gcloud sql users list --instance=$InstanceName --project=$ProjectId --format="value(name)"
if ($userList -notcontains $DbUser) {
  gcloud sql users create $DbUser --instance=$InstanceName --password=$appPwd --project=$ProjectId
} else {
  gcloud sql users set-password $DbUser --instance=$InstanceName --password=$appPwd --project=$ProjectId
}

$connName = (gcloud sql instances describe $InstanceName --project=$ProjectId --format="value(connectionName)").Trim()
Write-Host "    Connection name: $connName" -ForegroundColor Green

Write-Host "4/7 Importing SQL schema into Cloud SQL..." -ForegroundColor Cyan
$bucket = "gs://$ProjectId-freshkart-sql-tmp"
gcloud storage ls $bucket *> $null
if ($LASTEXITCODE -ne 0) {
  gcloud storage buckets create $bucket --location=$Region --project=$ProjectId
}
$sqlDir = Join-Path $PSScriptRoot "sql"
gcloud storage cp (Join-Path $sqlDir "schema.sql") "$bucket/schema.sql"
gcloud sql import sql $InstanceName "$bucket/schema.sql" --database=$DbName --quiet --project=$ProjectId

if ($ProductsOnlySeed) {
  Write-Host "    Importing seed_products_only.sql (clean production catalog)..." -ForegroundColor Green
  gcloud storage cp (Join-Path $sqlDir "seed_products_only.sql") "$bucket/seed_products_only.sql"
  gcloud sql import sql $InstanceName "$bucket/seed_products_only.sql" --database=$DbName --quiet --project=$ProjectId
} elseif ($IncludeSeedData) {
  Write-Host "    Importing seed.sql demo data..." -ForegroundColor Yellow
  gcloud storage cp (Join-Path $sqlDir "seed.sql") "$bucket/seed.sql"
  gcloud sql import sql $InstanceName "$bucket/seed.sql" --database=$DbName --quiet --project=$ProjectId
}

# Remove temporary SQL bucket after import
gcloud storage rm -r $bucket --quiet *> $null

Write-Host "5/7 Storing secrets in Secret Manager..." -ForegroundColor Cyan
$encodedPwd = [System.Uri]::EscapeDataString($appPwd)
$dbUrl = "mysql+pymysql://${DbUser}:${encodedPwd}@/${DbName}?unix_socket=/cloudsql/${connName}&charset=utf8mb4"
Set-GcpSecret "fk-database-url" $dbUrl
Set-GcpSecret "fk-jwt-secret" $jwtSecret
Set-GcpSecret "fk-rzp-webhook-secret" $rzpWebhookSecret

$projectNumber = (gcloud projects describe $ProjectId --format="value(projectNumber)").Trim()
gcloud projects add-iam-policy-binding $ProjectId `
  --member="serviceAccount:$projectNumber-compute@developer.gserviceaccount.com" `
  --role="roles/secretmanager.secretAccessor" `
  --condition=None | Out-Null

Write-Host "6/7 Deploying '$ServiceName' to Cloud Run ($Region)..." -ForegroundColor Cyan
$mockFlag = if ($DevMockOtp) { "true" } else { "false" }
gcloud run deploy $ServiceName `
  --source $PSScriptRoot `
  --region $Region `
  --allow-unauthenticated `
  --add-cloudsql-instances $connName `
  --set-env-vars "DEV_MOCK_OTP=$mockFlag" `
  --set-secrets "DATABASE_URL=fk-database-url:latest,JWT_SECRET=fk-jwt-secret:latest,RAZORPAY_WEBHOOK_SECRET=fk-rzp-webhook-secret:latest" `
  --min-instances 0 `
  --max-instances 3 `
  --project=$ProjectId

Write-Host "7/7 Done! Fetching live Cloud Run URL..." -ForegroundColor Cyan
$serviceUrl = (gcloud run services describe $ServiceName --region $Region --project=$ProjectId --format="value(status.url)").Trim()
gcloud run services update $ServiceName --region $Region --project=$ProjectId --update-env-vars "CORS_ORIGINS=$serviceUrl" | Out-Null

Write-Host ""
Write-Host "=== FreshKart LIVE on Google Cloud ===" -ForegroundColor Green
Write-Host "All 4 Apps : $serviceUrl/apps/"
Write-Host "Health     : $serviceUrl/health"
Write-Host "Swagger    : $serviceUrl/docs"
Write-Host "Webhook    : $serviceUrl/api/v1/webhooks/razorpay"
Write-Host ""
Write-Host "IMPORTANT: Check Secret Manager for 'fk-database-url' / 'fk-jwt-secret' / 'fk-rzp-webhook-secret'."
Write-Host "When not testing, pause Cloud SQL to save cost:"
Write-Host "  gcloud sql instances patch $InstanceName --activation-policy=NEVER --project=$ProjectId"
