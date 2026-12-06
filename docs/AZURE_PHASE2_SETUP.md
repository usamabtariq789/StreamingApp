# Phase 2: Azure Setup & CI/CD Deployment Guide (Student Free / Low-Cost)

Follow these steps in the **Azure Portal** (using one region permitted by your Azure for Students policy, e.g. **`Germany West Central`**) to deploy ClipStream at **~\$0/month**.

---

## 1. Cost Protection (Do This First)
1. Open **Cost Management + Billing** → **Budgets** → **+ Add** (under your `Azure for Students` subscription scope).
2. Create a monthly budget of **\$20**, with **Actual cost** alert emails at **25% (\$5)** and **75% (\$15)**.

---

## 2. Resource Group
1. Search **Resource groups** → **+ Create**.
2. Name: `rg-clipstream`
3. Note: Azure for Students subscriptions enforce an **Allowed Regions policy**; deploy all resources below into a permitted region such as **`Germany West Central`**.

---

## 3. Azure Storage Account (Blob Storage + Valet Key CORS)
1. Search **Storage accounts** → **+ Create**.
2. Resource group: `rg-clipstream`, Name: e.g. `clipstreamstore`, Region: **`Germany West Central`**, Primary service: **Azure Blob Storage or Azure Data Lake Storage**, Primary workload: **General purpose**, Performance: **Standard**, Redundancy: **LRS**.
3. Create it, then open **Data storage** → **Containers** and create:
   - `raw-videos` (Private)
   - `processed-videos` (Private)
4. Open **Settings** → **Resource sharing (CORS)** → **Blob service**, and add a rule:
   - **Allowed origins:** `*` (or `https://clipstreamstore.z1.web.core.windows.net,http://localhost:5173`)
   - **Allowed methods:** `GET`, `PUT`, `OPTIONS`
   - **Allowed headers:** `*`
   - **Exposed headers:** `*`
   - **Max age:** `3600`
5. Go to **Security + networking** → **Access keys** and copy:
   - **Storage account name** → `AZURE_STORAGE_ACCOUNT_NAME`
   - **Key** → `AZURE_STORAGE_ACCOUNT_KEY`
   - **Connection string** → `AZURE_STORAGE_CONNECTION_STRING`

---

## 4. Azure Cosmos DB for NoSQL (Free Tier)
1. Search **Azure Cosmos DB** → **+ Create** → **Azure Cosmos DB for NoSQL**.
2. Resource group: `rg-clipstream`, Account Name: e.g. `clipstream-cosmos`, Location: **`Germany West Central`**, Availability Zones: **Disable**.
3. **Capacity mode:** `Provisioned throughput`.
4. **Apply Free Tier Discount:** **`Apply`** *(gives **1,000 RU/s & 25 GB free** — must be selected at creation time)*.
5. **Limit total account throughput:** Check/enable to cap total throughput at **1,000 RU/s**.
   *(Note: `CosmosRepository` in `backend/app/services/db.py` provisions `offer_throughput=400` at the database level so all 3 containers—`videos`, `comments`, and `users`—share `400 RU/s` total, staying safely within the 1,000 RU/s Free Tier cap.)*
6. Once created, open **Settings** → **Keys** and copy:
   - **URI** → `AZURE_COSMOS_ENDPOINT`
   - **Primary Key** → `AZURE_COSMOS_KEY`

---

## 5. OAuth2 / JWT Auth & Admin Role (Cosmos DB-Backed)
*(Note: University Azure for Students tenants restrict Entra ID App Registrations, so ClipStream uses a stateless **OAuth2 Bearer JWT** identity service backed by the Cosmos DB `users` container.)*

1. Generate a strong random `JWT_SECRET_KEY` (32+ random characters).
2. Set `ADMIN_EMAILS` to your email address (e.g. `bintariqusama182@gmail.com`) so registering/logging in with that email automatically grants the **`Admin`** role; all other registered accounts receive the **`User`** role.

---

## 6. Azure Container App (Backend API)
1. Push your repo to GitHub so `.github/workflows/deploy.yml` publishes `ghcr.io/usamabtariq789/clipstream-api:latest` (set the GHCR package visibility to **Public** under your GitHub Profile → **Packages** → **Package settings**).
2. In Azure Portal, search **Container Apps** → **+ Create** → **Container App**:
   - Resource group: `rg-clipstream`, Container app name: `clipstream-api`, Region: **`Germany West Central`**.
   - **Container Apps Environment:** Create `env-clipstream` with **Zone redundancy: Disabled** and **Monitoring → Logs Destination: Don't save logs** *(avoids express-environment log destination errors)*.
   - **Container:** Image source **Other registries** (`Public`), Registry: `ghcr.io`, Image: `usamabtariq789/clipstream-api:latest`, CPU/Memory: **`0.25 CPU cores, 0.5 Gi memory`**.
   - **Ingress:** Enabled, **Accepting traffic from anywhere**, **HTTP**, Target port: **`8000`**.
3. After creation:
   - Open **App** → **Scale** → verify **Min replicas = `0`**, **Max replicas = `3`**, HTTP scaling rule (`http-scaler`).
   - Open **App** → **Containers** → **Environment variables** and add:
     - `APP_REVISION=rev-1`
     - `AUTH_MODE=jwt`
     - `DB_MODE=cosmos`
     - `STORAGE_MODE=azure`
     - `CORS_ORIGINS=http://localhost:5173,https://clipstreamstore.z1.web.core.windows.net`
     - `JWT_SECRET_KEY=<your-strong-random-secret>`
     - `ADMIN_EMAILS=bintariqusama182@gmail.com`
     - `AZURE_COSMOS_ENDPOINT`, `AZURE_COSMOS_KEY`, `AZURE_COSMOS_DATABASE=clipstream`
     - `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_ACCOUNT_KEY`
     - `AZURE_BLOB_RAW_CONTAINER=raw-videos`, `AZURE_BLOB_PROCESSED_CONTAINER=processed-videos`
     - `ENABLE_ASYNC_WORKER=false`
4. Verify `https://<your-container-app-url>/health` returns `{"status":"ok",...}`.

---

## 7. Frontend Hosting: Azure Storage Static Website (`$web` Container)
*(Note: Because university Azure for Students region policies restrict Azure Static Web Apps regions, hosting in `clipstreamstore`'s `$web` container in `Germany West Central` implements the Static Content Hosting pattern at \$0.)*

1. Open **`clipstreamstore`** → **Data management** → **Static website** → **Enabled**.
2. Set both **Index document name** and **Error document path** to `index.html` → **Save**.
3. Copy your **Primary endpoint** (`https://clipstreamstore.z1.web.core.windows.net`) and confirm it is included in **`CORS_ORIGINS`** on `clipstream-api`.

---

## 8. GitHub Actions CI/CD (Passwordless OIDC + Automated Deployment)

### A. Create a User-Assigned Managed Identity for GitHub OIDC
In **Azure Cloud Shell** (`Bash`, `No storage account required`, `Azure for Students` subscription):

```bash
az account set --subscription <SUBSCRIPTION_ID>

# 1. Create Managed Identity inside rg-clipstream (no Entra App Registration required)
az identity create --name clipstream-github-id --resource-group rg-clipstream --location germanywestcentral

# 2. Grant Contributor on rg-clipstream (use principalId from step 1 output)
az role assignment create --assignee <PRINCIPAL_ID> --role Contributor --scope /subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-clipstream

# 3. Trust GitHub Actions OIDC on main branch (use exact owner@owner-id/repo@repo-id subject)
az identity federated-credential create --name github-main-id --identity-name clipstream-github-id --resource-group rg-clipstream --issuer https://token.actions.githubusercontent.com --subject "repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main" --audiences api://AzureADTokenExchange
```

### B. Configure GitHub Repository Secret & Variables
In your GitHub repo (`usamabtariq789/StreamingApp`) → **Settings** → **Secrets and variables** → **Actions**:

#### Repository Secret
* `AZURE_STORAGE_CONNECTION_STRING` — your `clipstreamstore` connection string (deploys `frontend/dist` to `$web`).

#### Repository Variables
* `AZURE_DEPLOY_ENABLED` = `true`
* `AZURE_BACKEND_DEPLOY_ENABLED` = `true`
* `AZURE_CLIENT_ID` = `<managed-identity-clientId>`
* `AZURE_TENANT_ID` = `<managed-identity-tenantId>`
* `AZURE_SUBSCRIPTION_ID` = `<SUBSCRIPTION_ID>`
* `AZURE_RESOURCE_GROUP` = `rg-clipstream`
* `AZURE_CONTAINER_APP_NAME` = `clipstream-api`
* `VITE_API_BASE_URL` = `https://<your-container-app-url>`
* `VITE_AUTH_MODE` = `jwt`

Every push to `main` now runs `test` (`pytest` + `npm run build`), publishes the commit-SHA Docker image to GHCR, updates `clipstream-api` via passwordless OIDC (`deploy-backend-azure`), and deploys the frontend to `$web` (`deploy-frontend-azure`).
