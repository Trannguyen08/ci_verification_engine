# Giai Đoạn 2 (P1): Test Impact Analysis, Anti-Cheat Gate & Web Dashboard v1

- **Mục tiêu:** Cắt giảm **50% – 75% thời gian chạy CI** trên các Pull Request thông thường nhờ chọn lọc test bị ảnh hưởng (Test Impact Analysis), chặn hành vi làm yếu/gian lận test bằng AST Policy Gate, và cung cấp **Web Dashboard v1** (React + Tailwind CSS v4) trực quan cho Tech Lead / DevOps / QA.

## 1. Danh Sách Feature & Thứ Tự Phụ Thuộc

```mermaid
flowchart TD
    P11["P1.1: Dynamic Coverage-to-Test Mapper"] --> P13["P1.3: verigate plan (Smart Test Selection)"]
    P12["P1.2: Static AST Dependency Graph (Tree-sitter)"] --> P13
    P12 --> P14["P1.4: Anti-Cheat Diff Policy Gate"]
    P13 --> P15["P1.5: Web Dashboard v1 (Tailwind CSS v4)"]
    P14 --> P15
```

| Mã | Feature | Thành phần chạm tới | Tài liệu chi tiết |
| :--- | :--- | :--- | :--- |
| **P1.1** | Dynamic Coverage-to-Test Mapper | `api/`, `plugins/` | [p1.1-dynamic-coverage-mapper.md](./p1.1-dynamic-coverage-mapper.md) |
| **P1.2** | Static AST Dependency Graph (`tree-sitter`) | `api/` (hoặc `cli/`) | [p1.2-static-ast-dependency-graph.md](./p1.2-static-ast-dependency-graph.md) |
| **P1.3** | `verigate plan` (Smart Test Selection) | `api/`, `cli/`, `.github/actions/verigate/` | [p1.3-smart-test-selection.md](./p1.3-smart-test-selection.md) |
| **P1.4** | Anti-Cheat Diff Policy Gate | `api/`, `cli/` | [p1.4-anti-cheat-diff-policy-gate.md](./p1.4-anti-cheat-diff-policy-gate.md) |
| **P1.5** | Web Dashboard v1 | `web/`, `api/` | [p1.5-web-dashboard-v1.md](./p1.5-web-dashboard-v1.md) |

## 2. Quy Ước Branch Cho Giai Đoạn 2

- `feat/dynamic-coverage-mapper` (P1.1)
- `feat/static-ast-graph` (P1.2)
- `feat/smart-test-selection` (P1.3)
- `feat/anti-cheat-policy-gate` (P1.4)
- `feat/web-dashboard-v1` (P1.5)

## 3. Tiêu Chí Hoàn Thành Giai Đoạn 2 (Exit Criteria)

- [ ] `verigate plan` đọc `git diff` của PR và xuất danh sách test cần chạy kèm `% thời gian CI ước tính tiết kiệm được`, đạt độ chính xác **≥ 95%** (không bỏ sót regression khi đối chiếu với full run).
- [ ] Tự động fallback về **Full Suite** khi PR chạm vào file core/config (`pyproject.toml`, `package.json`, `Dockerfile`, `.github/workflows/*`) hoặc nhắm vào `main`/`release`.
- [ ] Anti-Cheat Gate phát hiện và gắn cảnh báo khi PR xóa assertion, thêm `.skip`/`.only` hoặc tăng timeout bất thường trong file test.
- [ ] Web Dashboard v1 chạy mượt với Tailwind CSS v4: hiển thị Overview (phút CI tiết kiệm, tỷ lệ pass), Flaky Leaderboard, Impact Graph và nút bấm **Quarantine / Un-quarantine 1-click**.
