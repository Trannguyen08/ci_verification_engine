# Kiến Trúc Hệ Thống VeriGate

Tài liệu mô tả kiến trúc monorepo, trách nhiệm từng thành phần và luồng dữ liệu cốt lõi cho Giai đoạn 1 (P0).

## 1. Tổng Quan Monorepo

```text
ci_verification_engine/
├── api/                         # Control Plane API & Async Workers (Python 3.11+ / FastAPI)
├── cli/                         # verigate-cli single binary (Go 1.27+)
├── plugins/
│   ├── pytest-verigate/         # Pytest plugin adapter (Python)
│   └── playwright-reporter/     # Playwright reporter adapter (TypeScript)
├── web/                         # Web Dashboard (React 19 + Vite + TypeScript + Tailwind CSS v4)
├── sandbox/                     # Isolated Sandbox Runner (P2)
├── infra/                       # K8s / Helm / Observability (P3)
├── .github/actions/verigate/    # Composite GitHub Action
├── docs/                        # Tài liệu kiến trúc & kế hoạch chi tiết theo giai đoạn
└── docker-compose.yml           # Local PostgreSQL 16 + Redis 7
```

## 2. Tech Stack Đã Chốt

| Thành phần | Công nghệ | Vai trò |
| :--- | :--- | :--- |
| **Control Plane API** | Python + FastAPI + SQLAlchemy 2 (async) + Alembic | REST API, Ingestion, Flaky Scoring, Quarantine API, GitHub integration |
| **Background Worker** | Redis 7 + Arq (hoặc Celery) | Xử lý bất đồng bộ: parse report lớn, tính Flaky Score, post PR comment |
| **Database** | PostgreSQL 16 | Lưu metadata repo, test runs, test results, error clusters, quarantine rules |
| **CLI** | Go (single static binary) | Gắn vào CI runner không cần Python runtime, upload report & đồng bộ quarantine |
| **Test Plugins** | `pytest-verigate`, `@verigate/playwright-reporter` | Tự động đánh dấu/bỏ qua test đang bị quarantine và xuất metadata test |
| **Frontend (`web/`)** | React 19 + Vite + TypeScript + **Tailwind CSS v4** (`@tailwindcss/vite`) | Control Center UI (triển khai màn hình từ P1.5, dùng chung API) |

## 3. Luồng Dữ Liệu Giai Đoạn 1 (P0)

```mermaid
flowchart LR
    CI["GitHub Actions Runner"] -->|1. Fetch quarantine list| CLI["verigate-cli (Go)"]
    CLI -->|GET /api/v1/quarantine| API["Control Plane API (FastAPI)"]
    CI -->|2. Run tests with plugin| Plugin["pytest-verigate / playwright-reporter"]
    Plugin -->|JUnit / Pytest / Playwright / Coverage| CLI
    CLI -->|3. POST /api/v1/ingest| API
    API -->|Store raw & normalized| PG[("PostgreSQL 16")]
    API -->|Enqueue analysis job| Redis[("Redis 7")]
    Redis --> Worker["Flaky & PR Worker"]
    Worker -->|Drain3 + Wilson/Flip-rate| PG
    Worker -->|4. Upsert PR Comment| GH["GitHub PR"]
```

## 4. Nguyên Tắc Thiết Kế Cốt Lõi

1. **Fail-Open cho CI của người dùng:** Nếu Control Plane bị chậm hoặc timeout, `verigate-cli` và plugins **không được làm sập pipeline CI** của repo đích (log warning và cho chạy test bình thường).
2. **Idempotent Ingestion:** Gửi lại cùng 1 `(repo_id, commit_sha, workflow_run_id, job_name)` không tạo dữ liệu trùng lặp.
3. **Deterministic First:** Giai đoạn 1 dùng 100% thuật toán thống kê tất định (flip-rate, Wilson score, Drain3 clustering) — chi phí 0 đồng, giải thích được rõ ràng.
4. **Cấu hình Frontend thống nhất:** `web/` sử dụng **Tailwind CSS v4** qua `@tailwindcss/vite` (`web/src/index.css` dùng `@import "tailwindcss";`), không cần file `tailwind.config.js` kiểu cũ.
