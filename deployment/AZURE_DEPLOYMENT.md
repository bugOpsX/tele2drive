# Azure Deployment Readiness Runbook (Future Phase)

> **Status:** Planning & readiness only. **No Azure resources have been created.**
> Provisioning will be performed in a later deployment phase via Azure CLI (`az`) only after explicit user approval.

## 1. Pre-Provisioning Discovery (Read-Only)

Before proposing any VM or disk creation, run discovery commands:

```bash
# Verify signed-in account and active subscription
az account show --output table
az account list --output table

# Inspect existing resource groups and resources to avoid duplicates/conflicts
az group list --output table
az resource list --output table
```

## 2. Student Credit & Cost Checks

Before creating any potentially billable resource:
- Check Azure for Students / subscription offer and remaining credit balance in the Azure Portal (**Education → Overview** or **Cost Management + Billing**).
- Confirm spending limit status so surprise overages cannot occur.
- Estimate monthly cost for candidate SKUs using Azure Retail Prices API / Pricing Calculator:
  - **Recommended minimal MVP VPS:** `Standard_B2s` (2 vCPU, 4 GiB RAM) or ARM64 `Standard_B2ps_v2` (if eligible in student credit) with Ubuntu Server 24.04 LTS.
  - **OS / Data SSD:** `StandardSSD_LRS` (`64 GiB` minimum recommended for staging headroom + Docker images).
  - **Networking:** Public IPv4 (Standard Static SKU) + NSG allowing **only** `22/tcp` (restricted to admin IP), `80/tcp`, and `443/tcp+udp`.
- Configure a **Budget Alert** (e.g., 50%, 80%, 95%) before starting steady-state operation.

## 3. Region & VM Quota Checks

Check available VM quotas and SKU availability in candidate regions before picking a region:

```bash
REGION="centralindia"  # replace with your chosen low-latency region

# Check compute vCPU quota usage/limit
az vm list-usage --location "$REGION" \
  --query "[?contains(name.value, 'standardBS') || contains(name.value, 'standardBps') || name.value=='cores'].{Name:name.localizedValue,Used:currentValue,Limit:limit}" \
  --output table

# Confirm SKU is not restricted in the target region
az vm list-skus --location "$REGION" --size Standard_B2s --all --output table
```

## 4. Explicit Approval Gate (Mandatory)

Before executing any command that creates billable resources (`az group create`, `az vm create`, `az disk create`, `az network public-ip create`), the agent **must** present:
1. Target subscription name/ID and region.
2. Exact VM SKU, architecture (`amd64` vs `arm64`), OS image, and disk size/tier.
3. Network exposure plan (NSG rules: 80/443 public, SSH restricted).
4. Estimated monthly cost and student-credit impact.
5. Wait for explicit user approval.

## 5. Planned Provisioning & App Deployment Flow

1. Create resource group, NSG, static IPv4, and Ubuntu Server 24.04 LTS VM.
2. Install Docker Engine + Docker Compose V2 on the VM.
3. Point DNS `A` record to the static IPv4 address.
4. Copy repo and configure `/opt/tele2drive/.env` (`chmod 600 .env`) with generated secrets (`SECRET_KEY`, `SESSION_ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `DOMAIN`, `CADDY_EMAIL`).
5. Build and start: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
6. Run Alembic migrations: `docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api alembic upgrade head`.
7. Run `./deployment/health-check.sh` and confirm HTTPS certificate issuance and `https://<DOMAIN>/api/v1/health`.

## 6. Verification & Rollback

- **Verify:**
  - `./deployment/health-check.sh` returns `status: ok` over HTTPS.
  - Only ports `80`/`443` are publicly reachable (PostgreSQL, Redis, API internal only).
  - Container recreation (`docker compose ... up -d --force-recreate api`) preserves PostgreSQL data and Telegram sessions.
  - `./deployment/backup.sh` creates a checksummed dump.
- **Rollback (Application):**
  - Check out the previous Git tag, rebuild, and run `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`.
  - If a DB migration needs rollback, restore the pre-deploy backup via `./deployment/restore.sh <backup_dir> --yes`.
- **Decommission / Cost Stop:**
  - Stop/deallocate the VM (`az vm deallocate`) when idle if not needed 24/7 (note: static IP and managed disks may still incur small charges).
  - Only delete the resource group after taking an off-VM backup of PostgreSQL dumps and `SESSION_ENCRYPTION_KEY`.
