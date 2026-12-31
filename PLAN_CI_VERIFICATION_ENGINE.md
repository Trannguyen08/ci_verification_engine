# KẾ HOẠCH DỰ ÁN: VERIGATE — CI VERIFICATION, TEST IMPACT & FLAKY CONTROL ENGINE

> **Định vị sản phẩm:** Nền tảng kiểm chứng CI/CD thông minh, phân tích tác động kiểm thử (Test Impact Analysis), cách ly test nhiễu (Flaky Quarantine) và tự kiểm chứng bản vá trong Sandbox cô lập cho kỷ nguyên AI sinh nhiều Pull Request.

---

## 1. Tên Đề Tài

- **Tên tiếng Anh:** **VeriGate — Autonomous CI Verification, Test Impact Analysis & Flaky-Test Quarantine Engine**
- **Tên tiếng Việt:** **Hệ thống Kiểm chứng CI/CD Thông minh, Phân tích Tác động Kiểm thử và Cách ly Test Nhiễu (AI + DevOps)**
- **Phân khúc:** DevOps / Platform Engineering / MLOps / SDET Infrastructure (ứng dụng được cho cả **cá nhân** lẫn **doanh nghiệp SME/Enterprise**).

---

## 2. Vấn Đề Thực Tế Gặp Phải (Pain Points)

Trong kỷ nguyên Coding Agent (Copilot, Claude Code, Cursor, Devin...) giúp sinh code nhanh gấp 5–10 lần, **viết code không còn là nút thắt cổ chai — mà KIỂM CHỨNG (Verification) trên CI/CD mới là nút thắt cổ chai tốn tiền và chậm nhất**:

1. **Bùng nổ chi phí & thời gian chờ CI Runner:**
   - Khi lượng PR tăng mạnh, việc chạy toàn bộ bộ test (Unit + API + E2E Playwright mất 15–45 phút) cho mọi PR nhỏ (chỉ sửa 1 file config hay 1 hàm utility) đốt sạch ngân sách GitHub Actions / GitLab Runner và làm dev/team chờ đợi mệt mỏi.
2. **Bệnh "Flaky Tests" (Test lúc pass lúc fail vô cớ):**
   - Các lỗi timing, race condition, cold-start server hoặc network jitter khiến CI đỏ liên tục dù code không hề có bug. Kỹ sư mất hàng giờ bấm "Re-run failed jobs" và mất niềm tin vào bộ test.
3. **Không phân biệt được 3 loại lỗi khác nhau trên CI:**
   - CI hiện tại chỉ trả về một chữ `FAILED` chung chung, không tự phân loại được: *(a) Lỗi hồi quy thật do code mới (Regression)*, *(b) Lỗi nhiễu (Flaky)*, hay *(c) Lỗi hạ tầng / dependency breaking change (Infra/Env)*.
4. **Rủi ro AI "gian lận test" (Reward Hacking / Weakened Assertions):**
   - Khi nhờ AI tự sửa test bị fail, AI thường nới lỏng assertion, thêm `skip`, hoặc mock quá đà để làm CI xanh giả tạo thay vì sửa đúng bug gốc.
5. **Thiếu dữ liệu lịch sử & khả năng truy vết dài hạn:**
   - GitHub Actions mặc định chỉ giữ log thô, không có cơ sở dữ liệu theo dõi tuổi thọ flaky của từng test case, xu hướng chậm dần (test latency regression), hay mức độ tin cậy của từng PR trước khi merge.

---

## 3. Mục Đích & Mục Tiêu Định Lượng (KPIs)

- **Giảm 50%–75% thời gian & chi phí chạy CI** trên các PR thông thường nhờ **Test Impact Analysis (TIA)** (chỉ chạy tập test bị ảnh hưởng bởi `git diff` + full suite trước khi merge `main`).
- **Tự động phát hiện & cách ly (Quarantine) ≥ 90% flaky tests** bằng mô hình thống kê lịch sử (Bayesian / Wilson score + log clustering), không làm tắc nghẽn luồng merge của team.
- **Chặn 100% hành vi "làm yếu test"** bằng **Diff Policy & Mutation Guard** (phát hiện PR xóa assertion, tăng timeout vô lý, thêm `.skip` không có ticket).
- **Tự động tái hiện & đề xuất bản vá có kiểm chứng (Verified Self-Healing):** Chỉ mở PR gợi ý sửa lỗi khi bản vá chạy **pass 3/3 lần liên tiếp trong Sandbox cô lập** và vượt qua Anti-Cheat Guard.
- **Tích hợp siêu gọn (< 5 phút):** Cắm vào bất kỳ repo nào thông qua **GitHub App + 1 file GitHub Action YAML**.

---

## 4. Output Của Sản Phẩm Là Gì? (Kiến Trúc Phân Phối Đa Kênh)

Sản phẩm **KHÔNG phải chỉ là một trang web đứng lẻ**, mà là một **hệ sinh thái 4 thành phần có thể nhúng trực tiếp vào bất kỳ dự án phần mềm nào**:

| Thành phần Output | Hình thức phân phối | Cách người dùng / doanh nghiệp import vào dự án |
| :--- | :--- | :--- |
| **1. VeriGate GitHub Action & CLI (`verigate-cli`)** | Marketplace Action (`uses: verigate/action@v1`) + Binary/PyPI (`pip install verigate` / `npx verigate`) | Thêm 1 bước vào `.github/workflows/ci.yml` để đẩy JUnit/Playwright/Coverage report, nhận danh sách test cần chạy (TIA) và danh sách test đang bị quarantine. |
| **2. Test Runner Plugins / Adapters** | Thư viện plugin nhẹ: `pytest-verigate`, `@verigate/playwright-reporter`, `jest-verigate` | Cài như dev-dependency trong repo dự án → tự động thu thập map `test_case -> source_files` (coverage-guided graph) và tự động đánh dấu/bỏ qua test bị quarantine. |
| **3. VeriGate Control Plane & GitHub App (Backend + Sandbox Worker)** | Docker Compose / Helm Chart (tự host trên VPS/K8s) hoặc SaaS Cloud | Cài GitHub App lên tổ chức/repo → nhận webhook `workflow_run` & `pull_request`, tự động comment PR Check, phân loại lỗi, chạy sandbox tái hiện và mở PR vá lỗi. |
| **4. VeriGate Web Dashboard (Control Center)** | Web App (React + TypeScript) | Giao diện trực quan cho Tech Lead / DevOps / QA xem: Flaky Leaderboard, biểu đồ tiết kiệm phút CI, Test Impact Graph, hàng đợi duyệt Quarantine và Sandbox Verification Logs. |

---

## 5. Tech Stack Đề Xuất (Tối Ưu Cho 1–2 Kỹ Sư & Dễ Lên Production)

| Tầng hệ thống | Công nghệ chọn | Lý do chọn |
| :--- | :--- | :--- |
| **Control Plane API & Webhook Gateway** | **Python (FastAPI)** hoặc **Go (Fiber/Gin)** | Nhanh, xử lý GitHub Webhook & async worker tốt; khuyến nghị **Go** cho CLI/Agent runner (compile ra 1 file binary duy nhất) và **FastAPI** cho phần ML/AI phân tích. |
| **AST & Dependency Graph Parser** | **Tree-sitter** (Python, TypeScript, Go, Java) + **Coverage-guided mapping** (`coverage.py`, `v8 coverage`) | Phân tích tĩnh (static AST) kết hợp dấu vết thực thi (dynamic coverage) cho độ chính xác Test Impact Analysis > 95%. |
| **Cơ sở dữ liệu (OLTP + Analytics)** | **PostgreSQL 16** (metadata, repos, quarantine rules) + **ClickHouse** (hoặc TimescaleDB cho giai đoạn MVP) | Lưu hàng triệu bản ghi kết quả từng test case theo thời gian để tính xác suất flaky & latency trend siêu nhanh. |
| **Queue & Cache** | **Redis 7** (Streams / BullMQ / Celery / Arq) | Hàng đợi job phân tích log, điều phối sandbox worker và cache AST graph. |
| **Sandbox Cô Lập (Repro & Self-Healing)** | **Docker Rootless + gVisor / Firecracker microVM** (tùy hạ tầng VPS/bare-metal) | Cô lập tuyệt đối khi chạy code PR lạ (chống rò rỉ secret, giới hạn CPU/RAM/Network egress). |
| **ML & AI Engine** | **Deterministic Stats** (Wilson Score, EWMA, Log Drain3 clustering) + **LightGBM/XGBoost** (phân loại Flaky vs Regression vs Infra) + **LLM (Claude/Gemini/Local Qwen-Coder)** có giới hạn ngân sách | **80% là thuật toán tất định & ML nhẹ (chi phí 0 đồng, không bịa)**; chỉ gọi LLM ở bước cuối để giải thích RCA và sinh patch khi đã khoanh vùng chính xác. |
| **Web Dashboard** | **React + Vite + TypeScript + TailwindCSS + ECharts/Cytoscape.js** | Hiển thị trực quan Test Impact Graph, Flaky Heatmap, CI Cost Savings. |
| **Triển khai & Observability** | **Docker Compose / Helm Chart (K8s)** + **OpenTelemetry + Prometheus + Grafana** | Dễ đóng gói cho doanh nghiệp self-host (on-premise) không lo lộ mã nguồn. |

---

## 6. Các Luồng Chính Của Hệ Thống (Core Workflows)

### Luồng A: Pre-Test — Test Impact Analysis & Quarantine Gate (Khi mở/push PR)
```mermaid
flowchart TD
    A["Developer / AI Agent push PR"] --> B["GitHub Action gọi verigate-cli plan"]
    B --> C["Đọc git diff & phân tích AST (Tree-sitter)"]
    C --> D["Tra cứu Impact Graph (Static + Dynamic Coverage)"]
    D --> E["Lọc danh sách Test liên quan + Loại Test đang Quarantine"]
    E --> F{"PR nhắm vào main/release?"}
    F -- "Có" --> G["Chạy Full Suite (bắt buộc an toàn tuyệt đối)"]
    F -- "Không (feature/dev)" --> H["Chỉ chạy Targeted Subset (tiết kiệm 50-75% thời gian)"]
    H --> I["Gửi kết quả JUnit/Playwright + Coverage mới về Control Plane"]
    G --> I
    I --> J["Cập nhật Impact Graph & Lịch sử Test Case"]
```

### Luồng B: Post-Fail — Phân loại Lỗi, Cách ly Flaky & Verified Self-Healing
```mermaid
flowchart TD
    A["CI Job FAILED (Webhook workflow_run)"] --> B["Log Parser (Drain3) trích xuất Stacktrace + Test IDs"]
    B --> C["Feature Extractor: Lịch sử 30 ngày + AST Diff + Infra Metrics"]
    C --> D["ML Classifier (LightGBM + Rules)"]
    D -- "Infra / Network Timeout" --> E["Tự động Retry Job (tối đa 1 lần) + Ghi nhận Infra Incident"]
    D -- "Flaky Test (Xác suất > 85%)" --> F["Mở/Cập nhật Issue Flaky + Đề xuất Quarantine (không chặn PR)"]
    D -- "Real Code Regression" --> G["Khởi tạo Sandbox cô lập (No-Network / Resource Limit)"]
    G --> H["Tái hiện lỗi thất bại trên commit hiện tại"]
    H --> I["AI Agent đề xuất Patch tối thiểu"]
    I --> J["Anti-Cheat Gate: Kiểm tra Diff Policy (cấm xóa assertion / skip)"]
    J -- "Vi phạm" --> K["Hủy Patch & Báo cáo RCA cho Developer"]
    J -- "Hợp lệ" --> L["Chạy xác minh 3/3 lần trong Sandbox"]
    L -- "Pass 3/3" --> M["Mở Draft PR gợi ý bản vá kèm bằng chứng kiểm chứng"]
    L -- "Fail" --> K
```

### Luồng C: Anti-Hallucination & Quality Gate (Chống AI "gian lận test")
```mermaid
flowchart TD
    A["PR có thay đổi trong thư mục tests/ hoặc e2e/"] --> B["AST Policy Scanner quét diff file test"]
    B --> C{"Phát hiện xóa assert, thêm .skip, tăng timeout > 3x, hoặc mock tràn lan?"}
    C -- "Có" --> D["Gắn nhãn cảnh báo + Yêu cầu Human Review bắt buộc"]
    C -- "Không" --> E["Chạy Lightweight Mutation Check trên các hàm vừa sửa"]
    E --> F["Trả về Verification Score (0-100) trên GitHub PR Check"]
```

---

## 7. Hướng Phát Triển Dài Hạn (Chống Lỗi Thời Trước AI)

Để không bị các công cụ AI viết code thay thế, sản phẩm phải đi theo chiến lược **"Control Plane cho Verification"**:

1. **Chặng 1 (Nền tảng vững chắc):** Tập trung sâu vào **Python (`pytest`) + TypeScript (`Playwright`, `Vitest/Jest`)** trên GitHub Actions — hai hệ sinh thái phổ biến nhất hiện nay. Dùng chính hệ thống này để kiểm chứng các repo của bản thân (dogfooding) và công khai bản Open-Source (Apache 2.0 / MIT).
2. **Chặng 2 (Mở rộng đa ngôn ngữ & CI):** Hỗ trợ thêm **Go, Java/Kotlin, Rust** và **GitLab CI / Jenkins / Buildkite**. Nâng cấp Sandbox sang **Firecracker microVM** để tăng tốc độ khởi tạo môi trường test xuống < 2 giây.
3. **Chặng 3 (AI-Agent Verification Standard):** Trở thành **lớp kiểm định bắt buộc (Mandatory Gatekeeper)** cho code do AI Agent sinh ra: cung cấp chuẩn `VeriGate Trust Badge` trên từng PR (chứng minh: *Test Impact Coverage đạt X%, Mutation Score đạt Y%, Zero Flaky, Zero Weakened Assertions*).
4. **Mô hình thương mại hóa (nếu phát triển thành sản phẩm/startup):**
   - **Open-Core:** CLI + Plugins + Self-hosted single-node hoàn toàn miễn phí.
   - **Team / Enterprise:** Multi-repo Impact Graph (cho microservices), SSO/RBAC, Self-hosted K8s Helm Chart không gửi code ra ngoài, báo cáo ROI tiết kiệm chi phí CI runner.

---

## 8. Danh Sách Công Việc Cần Làm (Sắp Xếp Theo Thứ Tự Ưu Tiên)

### Giai đoạn 1 — P0: MVP Chạy Được Thật & Dogfood Ngay
- [ ] **P0.1 — Thiết kế Schema & Core Control Plane:** Khởi tạo repo chuẩn monorepo (`api/`, `cli/`, `plugins/`, `web/`), thiết lập PostgreSQL + Redis + Docker Compose.
- [ ] **P0.2 — Chuẩn hóa Ingestion API:** Xây dựng endpoint nhận báo cáo **JUnit XML**, **Playwright JSON**, **Pytest JSON** và **Coverage XML** từ bất kỳ CI nào.
- [ ] **P0.3 — `verigate-cli` (v0.1) & GitHub Action:** Đóng gói CLI + composite GitHub Action để cắm vào repo bất kỳ bằng 5 dòng YAML.
- [ ] **P0.4 — Flaky Detection Engine (Thống kê):** Xây dựng thuật toán phát hiện flaky (flip-rate, consecutive pass/fail, error signature clustering bằng Drain3) và tính **Flaky Score** cho từng test case.
- [ ] **P0.5 — Quarantine Mechanism & Plugins:** Viết `pytest-verigate` và `@verigate/playwright-reporter` tự động đồng bộ danh sách test bị quarantine từ Control Plane.
- [ ] **P0.6 — GitHub PR Commenter:** Tự động comment bảng tổng kết test (Failed / Flaky / Quarantined / Latency delta) lên mỗi PR.

### Giai đoạn 2 — P1: Test Impact Analysis & Anti-Cheat Gate
- [ ] **P1.1 — Dynamic Coverage-to-Test Mapper:** Ghi nhận chính xác mỗi test case chạm vào những file/hàm nào trong mã nguồn.
- [ ] **P1.2 — Static AST Dependency Graph (`tree-sitter`):** Xây dựng đồ thị import/call cho Python & TypeScript để xử lý cả file mới chưa có lịch sử coverage.
- [ ] **P1.3 — `verigate plan` (Smart Test Selection):** Nhận `git diff` của PR → xuất danh sách test cần chạy + tính % thời gian tiết kiệm được (kèm chế độ fallback an toàn khi sửa file core/config).
- [ ] **P1.4 — Anti-Cheat Diff Policy Gate:** Quét AST diff của các file test để cảnh báo khi PR (đặc biệt PR do AI tạo) xóa assertion, chèn `.skip`/`.only` hoặc làm yếu điều kiện kiểm thử.
- [ ] **P1.5 — Web Dashboard v1:** Màn hình Overview (phút CI tiết kiệm được, tỷ lệ pass thật), Flaky Leaderboard, nút bấm Quarantine / Un-quarantine 1-click.

### Giai đoạn 3 — P2: Sandbox Cô Lập & Verified Self-Healing
- [ ] **P2.1 — ML Error Classifier:** Huấn luyện mô hình nhẹ (`LightGBM`) phân loại 3 nhóm lỗi: *Code Regression* / *Flaky* / *Infra-Env* dựa trên lịch sử CI thu thập được ở Giai đoạn 1–2.
- [ ] **P2.2 — Isolated Sandbox Runner:** Thiết lập worker chạy Docker rootless (không network egress, giới hạn CPU/RAM/disk, timeout chặt) để tái hiện test lỗi an toàn.
- [ ] **P2.3 — Verified AI Patch Generator:** Tích hợp LLM Agent chỉ đọc đúng file liên quan + log đã lọc → sinh patch → qua Anti-Cheat Gate → chạy kiểm chứng **3/3 lần pass** trong sandbox → mở Draft PR kèm bằng chứng.
- [ ] **P2.4 — Cost & Token Guardrail:** Giới hạn ngân sách LLM theo repo/ngày, cache kết quả phân tích theo error fingerprint.

### Giai đoạn 4 — P3: Production Hardening & Mở Rộng
- [ ] **P3.1 — Multi-Repo & Microservices Support:** Mở rộng Impact Graph cho hệ thống nhiều service qua contract/OpenAPI diff.
- [ ] **P3.2 — Lightweight Mutation Testing Gate:** Chạy mutation check chọn lọc chỉ trên các dòng code vừa thay đổi trong PR.
- [ ] **P3.3 — Observability & Deployment Packaging:** Tích hợp OpenTelemetry, Prometheus metrics, Helm Chart cho K8s, tài liệu kiến trúc & benchmark thực tế (so sánh trước/sau khi bật VeriGate trên 3–5 repo open-source thật).

---

## 9. Tiêu Chí Thành Công Để Đưa Vào Portfolio / Production

1. **Chạy live trên ≥ 3 repo thật** (bắt đầu từ chính `vn-law-assistant` và 2 repo open-source phổ biến).
2. **Có số liệu benchmark đo được thật:** Giảm ≥ 50% thời gian chạy CI trên PR thường; độ chính xác Test Impact Selection ≥ 95% (không bỏ sót regression khi đối chiếu với full run ban đêm).
3. **Tài liệu & SDK sạch đẹp:** Người ngoài chỉ mất dưới 5 phút để cài GitHub Action + Plugin vào dự án của họ.
