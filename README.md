# ClipStream — Scalable Cloud-Native Short-Video Platform

**ClipStream** is a TikTok-style short-video sharing web application built for **COM769 Scalable Advanced Software Solutions** using **React (JavaScript) + Vite + Tailwind CSS** and **Python (FastAPI) + Docker**, targeting **Microsoft Azure**.

## Architecture & RBAC (Option B)

- **Guest (unauthenticated):** Browse, search, and watch `published` videos.
- **User (authenticated):** Watch, like/unlike, comment (and delete own comments), upload videos (up to 50 MB via the **Valet Key / SAS URL** pattern), and delete own videos.
- **Admin (`Admin` role in Entra ID / dev switcher):** Moderate and delete any video or comment.

### Dual Execution Modes
1. **Local Dev Mode (`AUTH_MODE=dev`, `DB_MODE=local`, `STORAGE_MODE=local`):** Zero Azure cost. Uses local JSON storage (`backend/data/db.json`), local disk blob storage (`backend/data/blobs/`), and a built-in Guest/User/Admin header switcher in the UI.
2. **Azure Production Mode (`AUTH_MODE=entra`, `DB_MODE=cosmos`, `STORAGE_MODE=azure`):** Uses Microsoft Entra ID JWTs, Azure Cosmos DB for NoSQL (Free Tier), and Azure Blob Storage with short-lived SAS upload/read URLs (plus optional Azure Storage Queue for async FFmpeg processing).

---

## Local Development

### 1. Backend (Python 3.10+)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

API health check: `http://localhost:8000/health`

### 2. Frontend (React + Vite + Tailwind CSS)

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

App URL: `http://localhost:5173`

---

## Running Tests & Docker Build

```powershell
# Run backend unit/integration tests
backend\.venv\Scripts\pytest backend\tests -v

# Build production frontend bundle
cd frontend; npm run build

# Build backend container image
docker build -t clipstream-api:local backend
```

---

## Azure Deployment Environment Variables

### Backend (`backend/.env.example`)
| Variable | Description |
| --- | --- |
| `APP_REVISION` | Revision identifier returned in `X-App-Revision` header (e.g. `v1-blue`) |
| `AUTH_MODE` | `dev` or `entra` |
| `DB_MODE` | `local` or `cosmos` |
| `STORAGE_MODE` | `local` or `azure` |
| `CORS_ORIGINS` | Comma-separated allowed origins (e.g. your Azure Static Web App URL) |
| `MAX_UPLOAD_MB` | Maximum upload size in MB (default `50`) |
| `SAS_EXPIRY_MINUTES` | SAS token lifetime in minutes (default `15`) |
| `PUBLIC_API_BASE_URL` | Public URL of the API (used in local storage mode) |
| `AZURE_ENTRA_TENANT_ID` | Microsoft Entra ID Tenant ID |
| `AZURE_ENTRA_CLIENT_ID` | Microsoft Entra ID App Registration Client ID / Audience |
| `AZURE_COSMOS_ENDPOINT` | Cosmos DB account URI |
| `AZURE_COSMOS_KEY` | Cosmos DB primary/secondary key |
| `AZURE_COSMOS_DATABASE` | Cosmos DB database name (default `clipstream`) |
| `AZURE_STORAGE_CONNECTION_STRING` | Azure Storage connection string |
| `AZURE_STORAGE_ACCOUNT_NAME` | Azure Storage account name (for SAS generation) |
| `AZURE_STORAGE_ACCOUNT_KEY` | Azure Storage account key (for SAS generation) |
| `AZURE_BLOB_RAW_CONTAINER` | Raw upload container (default `raw-videos`) |
| `AZURE_BLOB_PROCESSED_CONTAINER` | Processed video container (default `processed-videos`) |
| `AZURE_QUEUE_NAME` | Storage queue for async media jobs (default `video-jobs`) |
| `ENABLE_ASYNC_WORKER` | `true` to enqueue jobs and leave videos in `processing` until worker completes |

### Frontend (`frontend/.env.example`)
| Variable | Description |
| --- | --- |
| `VITE_API_BASE_URL` | Backend Container App URL |
| `VITE_AUTH_MODE` | `dev` or `entra` |
| `VITE_ENTRA_CLIENT_ID` | Frontend SPA Entra Client ID |
| `VITE_ENTRA_TENANT_ID` | Microsoft Entra ID Tenant ID |
| `VITE_ENTRA_API_SCOPE` | API scope URI (e.g. `api://<backend-client-id>/access_as_user`) |
