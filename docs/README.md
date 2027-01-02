# VeriGate Documentation

Thư mục tài liệu kỹ thuật và kế hoạch triển khai cho **VeriGate — CI Verification, Test Impact & Flaky Control Engine**.

## Mục lục

- [Kế hoạch tổng thể dự án (Master Plan)](../PLAN_CI_VERIFICATION_ENGINE.md)
- [Kiến trúc hệ thống & Stack kỹ thuật](./architecture.md)
- [Kế hoạch Giai đoạn 1 — P0: MVP Chạy Được Thật & Dogfood Ngay](./phase-1/README.md)
  - [P0.1 — Thiết kế Schema & Core Control Plane](./phase-1/p0.1-schema-and-control-plane.md)
  - [P0.2 — Chuẩn hóa Ingestion API](./phase-1/p0.2-ingestion-api.md)
  - [P0.3 — `verigate-cli` (Go v0.1) & GitHub Action](./phase-1/p0.3-cli-and-github-action.md)
  - [P0.4 — Flaky Detection Engine (Thống kê & Drain3)](./phase-1/p0.4-flaky-detection-engine.md)
  - [P0.5 — Quarantine Mechanism & Test Runner Plugins](./phase-1/p0.5-quarantine-and-plugins.md)
  - [P0.6 — GitHub PR Commenter](./phase-1/p0.6-github-pr-commenter.md)
- [Kế hoạch Giai đoạn 2 — P1: Test Impact Analysis, Anti-Cheat Gate & Web Dashboard v1](./phase-2/README.md)
  - [P1.1 — Dynamic Coverage-to-Test Mapper](./phase-2/p1.1-dynamic-coverage-mapper.md)
  - [P1.2 — Static AST Dependency Graph (`tree-sitter`)](./phase-2/p1.2-static-ast-dependency-graph.md)
  - [P1.3 — `verigate plan` (Smart Test Selection)](./phase-2/p1.3-smart-test-selection.md)
  - [P1.4 — Anti-Cheat Diff Policy Gate](./phase-2/p1.4-anti-cheat-diff-policy-gate.md)
  - [P1.5 — Web Dashboard v1 (Tailwind CSS v4)](./phase-2/p1.5-web-dashboard-v1.md)
- [Kế hoạch Giai đoạn 3 — P2: Sandbox Cô Lập & Verified Self-Healing](./phase-3/README.md)
