# Giai Đoạn 1 (P0): MVP Chạy Được Thật & Dogfood Ngay

- **Mục tiêu:** Đưa VeriGate từ base monorepo lên trạng thái **chạy thật được trên ít nhất 1 repo GitHub** (dogfooding), thu thập được báo cáo test từ CI, tự động phát hiện flaky test, đồng bộ quarantine xuống plugin và comment tổng kết trực tiếp lên Pull Request.

## 1. Danh Sách Feature & Thứ Tự Phụ Thuộc

```mermaid
flowchart TD
    P01["P0.1: Schema & Core Control Plane"] --> P02["P0.2: Ingestion API"]
    P02 --> P03["P0.3: verigate-cli (Go) & GitHub Action"]
    P02 --> P04["P0.4: Flaky Detection Engine"]
    P04 --> P05["P0.5: Quarantine & Plugins"]
    P03 --> P05
    P04 --> P06["P0.6: GitHub PR Commenter"]
    P05 --> P06
```

| Mã | Feature | Thành phần chạm tới | Tài liệu chi tiết |
| :--- | :--- | :--- | :--- |
| **P0.1** | Thiết kế Schema & Core Control Plane | `api/`, `docker-compose.yml` | [p0.1-schema-and-control-plane.md](./p0.1-schema-and-control-plane.md) |
| **P0.2** | Chuẩn hóa Ingestion API | `api/` | [p0.2-ingestion-api.md](./p0.2-ingestion-api.md) |
| **P0.3** | `verigate-cli` (Go v0.1) & GitHub Action | `cli/`, `.github/actions/verigate/` | [p0.3-cli-and-github-action.md](./p0.3-cli-and-github-action.md) |
| **P0.4** | Flaky Detection Engine (Thống kê & Drain3) | `api/` (services + workers) | [p0.4-flaky-detection-engine.md](./p0.4-flaky-detection-engine.md) |
| **P0.5** | Quarantine Mechanism & Plugins | `api/`, `cli/`, `plugins/` | [p0.5-quarantine-and-plugins.md](./p0.5-quarantine-and-plugins.md) |
| **P0.6** | GitHub PR Commenter | `api/` (services + workers) | [p0.6-github-pr-commenter.md](./p0.6-github-pr-commenter.md) |

## 2. Quy Ước Branch & PR Cho Giai Đoạn 1

Mỗi feature phát triển trên 1 nhánh riêng tách từ `main` (hoặc nhánh tích hợp `dev`), có unit test + integration test trước khi merge:
- `feat/p0.1-schema-control-plane`
- `feat/p0.2-ingestion-api`
- `feat/p0.3-cli-github-action`
- `feat/p0.4-flaky-engine`
- `feat/p0.5-quarantine-plugins`
- `feat/p0.6-github-pr-commenter`

## 3. Tiêu Chí Hoàn Thành Giai Đoạn 1 (Exit Criteria)

- [ ] `docker compose up` khởi chạy sạch PostgreSQL 16 + Redis 7 + Control Plane API + Worker.
- [ ] Cắm `.github/actions/verigate` vào 1 repo thật bằng **≤ 10 dòng YAML** trong `.github/workflows/ci.yml`.
- [ ] Ingest thành công ít nhất 3 định dạng thực tế: **JUnit XML**, **Pytest JSON**, **Playwright JSON** (+ **Coverage XML**).
- [ ] Phát hiện được flaky test trên dữ liệu mô phỏng và dữ liệu thật, lưu **Flaky Score** + **Error Cluster** vào DB.
- [ ] `pytest-verigate` và `@verigate/playwright-reporter` tự động đồng bộ danh sách quarantine và xử lý đúng chính sách (xfail/soft-fail hoặc skip).
- [ ] Mỗi PR có 1 sticky comment từ VeriGate hiển thị bảng tổng kết: Passed / Failed / Flaky / Quarantined / Latency delta.
