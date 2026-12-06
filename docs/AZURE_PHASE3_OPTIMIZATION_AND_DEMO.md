# Phase 3: Performance Profiling, Optimization, Pricing & COM769 Demo Guide

This guide covers the final **COM769 High Distinction (80–100%)** requirements: profiling live Azure performance, integrating optimizations, documenting cloud pricing, and structuring your PowerPoint deck and 5-minute video demonstration.

---

## 1. Performance Profiling & Baseline Load Test

Before adding optimizations, we benchmark the live `clipstream-api` Azure Container App (`https://clipstream-api.whitewave-f58c5dea.germanywestcentral.azurecontainerapps.io/api/videos`) using `scripts/load_test.py` (uses Python `asyncio` + `httpx`, zero extra installs).

### What We Measure
* **`p50` (Median latency):** Typical response time for 50% of requests.
* **`p95` latency:** Response time under load for 95% of requests.
* **`p99` latency:** Tail latency (captures container cold starts and Cosmos DB query spikes).
* **Throughput (req/sec)** and **Error rate (%)**.
* **Auto-Scaling Proof:** In Azure Portal → **`clipstream-api` → App → Revisions and replicas → Replicas** (or **Metrics → Replica Count**), capture a screenshot showing replicas scaling from **`0 → 1 → 3`** during the load test.

### Running the Baseline Benchmark
```powershell
backend\.venv\Scripts\python.exe scripts\load_test.py `
  --url "https://clipstream-api.whitewave-f58c5dea.germanywestcentral.azurecontainerapps.io/api/videos" `
  --requests 300 `
  --concurrency 30
```

---

## 2. Integrated Optimization Approaches

After recording the baseline metrics, we integrate three zero-cost backend optimizations:

1. **Cache-Aside Pattern (In-Memory 30s TTL Cache — `backend/app/services/cache.py`):**
   * **How it works:** Public `GET /api/videos` feed queries check an in-memory TTL cache first.
     * **`X-Cache: MISS`:** First request queries Azure Cosmos DB, caches the response in RAM for `30s`, and returns it.
     * **`X-Cache: HIT`:** Subsequent requests within `30s` skip Cosmos DB completely (`~1–5 ms` server time, **0 Cosmos DB RUs**).
   * **Automatic Invalidation:** Any state-changing action (`complete_video_upload`, `toggle_like`, `add_comment`, `delete_comment`, `delete_video`) immediately clears the feed cache so stale data is never served.
   * **Why in-memory vs. Redis:** Saves ~\$16/month on Azure Cache for Redis for the student deployment, with shared Redis documented on the production scaling roadmap.
2. **GZip Response Compression (`GZipMiddleware`):**
   * Compresses JSON responses larger than `500` bytes over the wire (typically reducing feed JSON payload size by ~70–80%).
3. **Observability Headers (`X-Process-Time-Ms`, `X-Cache`, `X-App-Revision`):**
   * Exposes server execution duration, cache status, and deployed CI/CD revision directly in HTTP response headers for easy verification in `scripts/load_test.py` and Chrome DevTools during the 5-minute demo.

### Before vs. After Results Table *(`150` reqs @ concurrency `25`, `rev-4` vs. `rev-5`)*

| Metric | Baseline (Before, `rev-4`) | Optimized (After Cache-Aside + GZip, `rev-5`) | Improvement |
| :--- | :---: | :---: | :---: |
| **Warm-up / First Request** | `7580.8 ms` *(cold start `0 → 1`)* | `880.1 ms` *(`X-Cache: MISS`, warm)* | — |
| **Total Benchmark Time** | `3.04 s` | `1.69 s` | **44.4% faster** |
| **Throughput (req/sec)** | `49.27 req/sec` | `88.88 req/sec` | **+80.4%** |
| **Mean Latency (ms)** | `482.42 ms` | `259.82 ms` | **-46.1%** |
| **`p50` Latency (ms)** | `244.32 ms` | `197.80 ms` | **-19.0%** |
| **`p95` Latency (ms)** | `1516.03 ms` | `570.57 ms` | **-62.4%** |
| **`p99` Latency (ms)** | `1658.15 ms` | `576.09 ms` | **-65.3%** |
| **Avg Server Processing Time** | *Not instrumented* | `1.76 ms` (`X-Process-Time-Ms`) | — |
| **Cache & Compression** | `X-Cache: NONE`, `Encoding: none` | `X-Cache: HIT (150/150)`, `Encoding: gzip (150/150)` | **0 Cosmos RUs on hits** |

---

## 3. Cloud Pricing Estimate (Task 1 Requirement)

| Component | Student / Free Deployment (Current) | Production Scale (~10K MAU) | High Scale (~100K MAU) |
| :--- | :--- | :--- | :--- |
| **Frontend Hosting** | Azure Storage `$web` (Standard LRS): **~\$0.02/mo** | Azure Static Web Apps Standard + CDN: **~\$9/mo** | Azure Front Door Standard + Storage: **~\$35–\$60/mo** |
| **Backend Compute** | Azure Container Apps Consumption (`0.25 vCPU`, `0.5 GiB`, `minReplicas: 0`, free grant): **\$0/mo** | Container Apps Consumption (`1–5` replicas): **~\$25–\$45/mo** | Container Apps (`3–20` replicas, `0.5 vCPU`): **~\$120–\$220/mo** |
| **Database** | Azure Cosmos DB NoSQL Free Tier (`1,000 RU/s`, `25 GB`, shared `400 RU/s`): **\$0/mo** | Cosmos DB Autoscale (`400–4,000 RU/s`): **~\$24–\$95/mo** | Cosmos DB Autoscale (`1,000–10,000 RU/s`): **~\$150–\$400/mo** |
| **Media Storage & Egress** | Azure Blob Storage Standard LRS (<1 GB test clips): **~\$0.05/mo** | Blob Storage Hot LRS (`100 GB` + egress): **~\$15–\$30/mo** | Blob Storage + Azure CDN (`1 TB` + egress): **~\$90–\$180/mo** |
| **Caching** | In-memory TTL Cache (RAM): **\$0/mo** | Azure Cache for Redis Basic C0 (`250 MB`): **~\$16/mo** | Azure Cache for Redis Standard C1 (`1 GB`): **~\$75/mo** |
| **CI/CD & Registry** | GitHub Actions + GHCR (Public) + OIDC: **\$0/mo** | GitHub Actions + GHCR / ACR Basic: **\$0–\$5/mo** | GitHub Actions + ACR Standard: **~\$20/mo** |
| **Estimated Monthly Total** | **< \$0.20 / month** | **~\$89 – \$200 / month** | **~\$490 – \$955 / month** |

---

## 4. COM769 Presentation Blueprint (PowerPoint — Slides 0–13)

*Follows the exact structure in `COM769 CW2 Excerpt from Handbook.pdf` (Page 13). File name format: `SurnameFirstNameBNumber_AssignmentTwo.pptx`.*

* **Slide 0 — Title Slide:** Project name (`ClipStream`), one-line summary (*Scalable Cloud-Native Short-Video Sharing Platform on Azure*), student name, B-Number.
* **Slides 1–2 — Problem Definition & Scalability Challenges:**
  * Why video-sharing platforms (TikTok-style) fail under naive monolithic architectures: heavy upload/stream I/O saturating API servers, database read/write hotspots, synchronous bottlenecks, and cold-start/downtime risk.
  * Justification for cloud-native horizontal scaling, decoupled storage, and automated delivery.
* **Slides 3–6 — Overview of Technical Solution & Pricing:**
  * System Architecture Diagram + Valet Key Upload Sequence Diagram.
  * Critical comparison of alternatives (why **Container Apps Consumption** vs. AKS/VMs; **Cosmos DB NoSQL** vs. single-node SQL; **Storage `$web`** vs. Nginx container; **GHCR + OIDC** vs. ACR + passwords; **Stateless OAuth2/JWT** vs. locked university Entra ID tenant).
  * Scalable design patterns applied: **Valet Key (SAS URLs)**, **Static Content Hosting**, **Cache-Aside**, **Stateless Services**, **Horizontal Auto-Scaling (`0 → 3`)**.
  * Cloud Pricing Table (Student Free vs. Production Scale).
* **Slides 7–8 — Overview of Advanced Features (4 Integrated Features):**
  1. **OAuth2 / JWT Identity Framework & RBAC:** Guest / User / Admin permissions backed by Cosmos DB `users` container.
  2. **Valet Key Direct-to-Blob Uploads:** 15-minute write-only SAS URLs keeping video bytes completely off the API server.
  3. **Passwordless OIDC CI/CD Pipeline:** GitHub Actions running `pytest` + `vite build`, pushing immutable SHA images to GHCR, and deploying to Azure Container Apps + `$web` via User-Assigned Managed Identity.
  4. **Performance Profiling, Auto-Scaling & Cache-Aside Optimization:** Before/after `p50`/`p95`/`p99` metrics, `GZipMiddleware`, `X-Cache` telemetry, and `0 → 3` replica scaling.
* **Slides 9–10 — Limitations & Prioritized Scalability Roadmap:**
  1. **High Priority — Resumable Chunked Uploads:** Replace single `PUT` (50 MB cap) with Azure Block Blob chunked uploads (`stageBlock` + `commitBlockList`) to survive mid-upload network disconnects.
  2. **High Priority — Distributed Cache (Azure Cache for Redis):** Replace per-replica in-memory TTL cache so all Container App replicas share one cache invalidation state.
  3. **Medium Priority — Async FFmpeg Media Worker:** Activate `ENABLE_ASYNC_WORKER=true` with Azure Storage Queue + Azure Functions (`Queue-Based Load Leveling`) for automated transcoding and thumbnail extraction.
  4. **Low Priority — Multi-Region CDN & Dedicated OIDC/Entra Tenant:** Add Azure Front Door for global edge caching and federated Entra External ID when outside university tenant restrictions.
* **Slide 11 — Recorded 5-Minute Demonstration (15%+25% Rubric Weight):** Embedded 5-minute video (keep under **5:00** to avoid the `-10%` / `-20%` time penalty!).
* **Slide 12 — Concluding Comments:** Reflection on design trade-offs, Azure student region/tenant constraints overcome, and applicability.
* **Slide 13 — References:** Microsoft Azure Architecture Center (Valet Key, Cache-Aside, Static Content Hosting), FastAPI, Azure Cosmos DB, and Container Apps documentation.

---

## 5. Timed 4:45 Video Demo Script (Strictly Under 5 Minutes)

* **[0:00 – 0:45] Live App & Auth RBAC:** Open `https://clipstreamstore.z1.web.core.windows.net/`, browse as **Guest**, then sign in as **Admin** (`bintariqusama182@gmail.com`) showing JWT token in DevTools and the **Manage** tab.
* **[0:45 – 1:45] Valet Key Direct-to-Blob Upload:** Open DevTools **Network** tab, upload a short `.mp4` clip, and point out: `POST /api/videos/init` → direct `PUT` to `clipstreamstore.blob.core.windows.net` (bypassing the API!) → `POST /api/videos/{id}/complete` → video plays on **For You** (`published`), plus Like/Comment/Delete Confirmation.
* **[1:45 – 2:45] Azure Portal Backend Activity:** Show `rg-clipstream` resources (`clipstream-api`, `clipstream-cosmos`, `clipstreamstore`), **Cosmos DB Data Explorer** records (`videos`, `comments`, `users`), and **Container App Log Stream** showing live requests.
* **[2:45 – 3:55] Optimization & Auto-Scaling Proof:** Run `scripts/load_test.py` live (or show live terminal output + DevTools headers `X-Cache: MISS` → `X-Cache: HIT`, `X-Process-Time-Ms`, `Content-Encoding: gzip`) alongside the **Container App Replicas** view scaling up.
* **[3:55 – 4:45] CI/CD Pipeline:** Show GitHub Actions (`test` → `publish-backend-image` → `deploy-backend-azure` via OIDC + `deploy-frontend-azure`) and `/health` returning `X-App-Revision`. **Stop before 5:00.**

---

## 6. Deploying the Async FFmpeg Media Worker (`clipstream-worker`)

Follow these steps after pushing `worker/` to `main`:

1. **Make GHCR Package Public:**
   * Open `github.com/usamabtariq789?tab=packages` → click **`clipstream-worker`** → **Package settings** → **Change visibility → Public**.
2. **Create `clipstream-worker` Container App (`rg-clipstream`, `env-clipstream`):**
   * Search **Container Apps** → **+ Create** → **Container App**.
   * **Resource group:** `rg-clipstream`, **Name:** `clipstream-worker`, **Region:** `Germany West Central`, **Container Apps environment:** select existing **`env-clipstream`**.
   * **Container:** Image source **Other registries** (`Public`), Registry: `ghcr.io`, Image: `usamabtariq789/clipstream-worker:latest`, **CPU/Memory:** `0.25 CPU cores, 0.5 Gi memory`.
   * **Environment variables** (same values as `clipstream-api`):
     * `AZURE_STORAGE_CONNECTION_STRING`
     * `AZURE_COSMOS_ENDPOINT`, `AZURE_COSMOS_KEY`, `AZURE_COSMOS_DATABASE=clipstream`
     * `AZURE_BLOB_RAW_CONTAINER=raw-videos`, `AZURE_BLOB_PROCESSED_CONTAINER=processed-videos`
     * `AZURE_QUEUE_NAME=video-jobs`
   * **Ingress:** **Unchecked / Disabled** *(background queue worker — no public HTTP port)*.
   * Click **Review + create** → **Create**.
3. **Configure Queue-Driven Auto-Scaling (`0 → 2`):**
   * Open `clipstream-worker` → **App → Scale** → **Min replicas = `0`**, **Max replicas = `2`**.
   * Click **+ Add** scale rule → Name: `queue-scaler`, Type: **Azure Queue**, Queue name: `video-jobs`, Queue length: `1`, Connection string: your `AZURE_STORAGE_CONNECTION_STRING` → **Save as a new revision**.
4. **Enable Async Worker in `clipstream-api`:**
   * Open **`clipstream-api` → App → Containers → Environment variables** → set `ENABLE_ASYNC_WORKER` = **`true`** → **Save as a new revision**.
5. **Enable Automated Worker CD in GitHub Variables (Optional):**
   * Add `AZURE_WORKER_DEPLOY_ENABLED` = `true` and `AZURE_WORKER_APP_NAME` = `clipstream-worker` in GitHub Repository Variables.
