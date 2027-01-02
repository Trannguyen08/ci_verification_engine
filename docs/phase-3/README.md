# Giai Đoạn 3 (P2): Sandbox Cô Lập & Verified Self-Healing

- **Mục tiêu:** Tự động phân loại lỗi CI thành 3 nhóm (*Code Regression* / *Flaky* / *Infra-Env*), tái hiện lỗi thật trong **Sandbox cô lập** (không network egress, giới hạn CPU/RAM/PIDs/timeout, strip toàn bộ secret), sinh bản vá tối thiểu qua LLM có giới hạn ngân sách ngày + RCA Cache, kiểm duyệt bắt buộc qua **Anti-Cheat Gate (P1.4)** và chỉ mở **Draft PR** khi bản vá chạy **pass 3/3 lần liên tiếp**.

## Các Thành Phần Đã Triển Khai

| Mã | Feature | Module chính |
| :--- | :--- | :--- |
| **P2.1** | 3-Class Error Classifier (`code_regression`, `flaky`, `infra_env`) | `api/src/verigate_api/services/classifier.py`, `POST /api/v1/classify` |
| **P2.2** | Isolated Sandbox Runner (Hardened Docker + Sanitized Subprocess + 3/3 Verifier) | `sandbox/Dockerfile.sandbox`, `api/src/verigate_api/services/sandbox_runner.py` |
| **P2.3** | Verified AI Patch Generator & Draft PR Pipeline | `api/src/verigate_api/services/patch_generator.py`, `github_client.py` (`create_draft_pr`) |
| **P2.4** | Cost & Token Guardrail + Drain3 RCA Cache | `api/src/verigate_api/services/guardrail.py`, migration `0003_phase3_self_healing.py`, `GET /api/v1/repos/{id}/budget` |
