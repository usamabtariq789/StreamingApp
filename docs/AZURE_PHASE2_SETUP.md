# Phase 2: Azure Setup & CI/CD Deployment Guide (Student Free / Low-Cost)

Follow these steps in the **Azure Portal** (keep everything in **one region**, e.g., `UK South` or `West Europe`) to deploy ClipStream at **~\$0/month**.

---

## 1. Cost Protection (Do This First)
1. Open **Cost Management + Billing** → **Budgets** → **+ Add**.
2. Create a monthly budget of **\$20**, with alert emails at **25% (\$5)** and **75% (\$15)**.

---

## 2. Resource Group
1. Search **Resource groups** → **+ Create**.
2. Name: `rg-clipstream`
3. Region: `UK South` (or your nearest region; use this exact region for all resources below).

---

## 3. Azure Storage Account (Blob Storage + Valet Key CORS)
1. Search **Storage accounts** → **+ Create**.
2. Resource group: `rg-clipstream`, Name: e.g. `clipstreamstore<unique>`, Performance: **Standard**, Redundancy: **LRS**.
3. Create it, then open **Data storage** → **Containers** and create:
   - `raw-videos` (Private)
   - `processed-videos` (Private)
4. Open **Settings** → **Resource sharing (CORS)** → **Blob service**, and add a rule:
   - **Allowed origins:** `*` (or your Static Web App URL + `http://localhost:5173`)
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
2. Resource group: `rg-clipstream`, Account Name: e.g. `clipstream-cosmos-<unique>`.
3. **Capacity mode:** `Provisioned throughput`.
4. **Apply Free Tier Discount:** **`Apply`** *(gives **1,000 RU/s & 25 GB free** — must be selected at creation time)*.
5. Once created, open **Settings** → **Keys** and copy:
   - **URI** → `AZURE_COSMOS_ENDPOINT`
   - **Primary Key** → `AZURE_COSMOS_KEY`

---

## 5. OAuth2 / JWT Auth & Admin Role (Cosmos DB-Backed)
*(Note: University Azure for Students tenants lock down Entra ID App Registrations, so ClipStream uses a stateless **OAuth2 Bearer JWT** identity service backed by the Cosmos DB `users` container.)*

1. Generate a strong random `JWT_SECRET_KEY` (e.g. 32+ random characters).
2. Set `ADMIN_EMAILS` to your email address (e.g. `bintariqusama182@gmail.com`) so registering/logging in with that email automatically grants the **`Admin`** role; all other registered accounts receive the **`User`** role.

---

## 6. Azure Container App (Backend API)
1. First push your repo to GitHub so `.github/workflows/deploy.yml` publishes `ghcr.io/usamabtariq789/clipstream-api:latest` (make sure the GHCR package visibility is **Public** under your GitHub Profile → Packages → Package settings, or add GHCR pull credentials).
2. In Azure Portal, search **Container Apps** → **+ Create**:
   - Resource group: `rg-clipstream`, Container app name: `clipstream-api`
   - Deployment source: **Container image** → Image source **Other**, Image: `ghcr.io/usamabtariq789/clipstream-api:latest`
   - **CPU and Memory:** `0.25 vCPU`, `0.5 GiB`
   - **Scale:** Min replicas **`0`**, Max replicas **`3`**, HTTP scaling rule (e.g. 10 concurrent requests).
   - **Ingress:** Enabled, **Accepting traffic from anywhere**, Target port: **`8000`**.
3. After creation:
   - Open **Application** → **Revisions and replicas** → **Choose revision mode** → **Multiple** *(enables Blue-Green / traffic splitting in Phase 3)*.
   - Open **Settings** → **Environment variables** and add:
     - `APP_REVISION=rev-1`
     - `AUTH_MODE=jwt`
     - `DB_MODE=cosmos`
     - `STORAGE_MODE=azure`
     - `CORS_ORIGINS=http://localhost:5173,https://<your-swa-url>`
     - `JWT_SECRET_KEY=<your-strong-random-secret>`
     - `ADMIN_EMAILS=bintariqusama182@gmail.com`
     - `AZURE_COSMOS_ENDPOINT`, `AZURE_COSMOS_KEY`, `AZURE_COSMOS_DATABASE=clipstream`
     - `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_ACCOUNT_KEY`
     - `AZURE_BLOB_RAW_CONTAINER=raw-videos`, `AZURE_BLOB_PROCESSED_CONTAINER=processed-videos`
     - `ENABLE_ASYNC_WORKER=false`
4. Copy the Container App **Application URL** (`https://clipstream-api...azurecontainerapps.io`) → `VITE_API_BASE_URL`.

---

## 7. Azure Static Web Apps (Frontend)
1. Search **Static Web Apps** → **+ Create**:
   - Resource group: `rg-clipstream`, Name: `clipstream-web`, Plan type: **Free**.
   - Source: **Other** (since our custom GitHub Actions workflow `.github/workflows/deploy.yml` builds with `VITE_*` variables).
2. Once created, click **Manage deployment token** and copy it → GitHub Secret `AZURE_STATIC_WEB_APPS_API_TOKEN`.
3. Copy the Static Web App URL (`https://<name>.azurestaticapps.net`) and add it to:
   - **Container App → `CORS_ORIGINS`**

---

## 8. Configure GitHub Actions Secrets & Variables
In your GitHub repo (`usamabtariq789/StreamingApp`) → **Settings** → **Secrets and variables** → **Actions**:

### Secrets
1. `AZURE_STATIC_WEB_APPS_API_TOKEN` — token from Step 7.
2. `AZURE_CREDENTIALS` — create a Service Principal in **Azure Cloud Shell** (`az ad sp create-for-rbac --name "clipstream-github-cd" --role contributor --scopes /subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-clipstream --json-auth`) and paste the JSON output.

### Variables
* `AZURE_DEPLOY_ENABLED` = `true`
* `AZURE_RESOURCE_GROUP` = `rg-clipstream`
* `AZURE_CONTAINER_APP_NAME` = `clipstream-api`
* `VITE_API_BASE_URL` = `https://<your-container-app-url>`
* `VITE_AUTH_MODE` = `jwt`

Push to `main` (or trigger **CD - Package & Deploy to Azure** manually) to run automated tests, build the Docker image to GHCR, and deploy both services to Azure!
