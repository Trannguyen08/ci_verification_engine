# VeriGate Isolated Sandbox Runner (P2.2)

Hardened non-root container image used by VeriGate to safely reproduce failing tests and verify candidate patches 3/3 consecutive times before opening a Draft PR.

## Build Sandbox Image
```bash
docker build -f sandbox/Dockerfile.sandbox -t verigate-sandbox:latest sandbox/
```

## Isolation Controls Applied Automatically
- `--network=none` (zero network egress)
- `--read-only` root filesystem + bounded `/tmp` tmpfs
- `--cap-drop=ALL` & `--security-opt=no-new-privileges:true`
- `--cpus`, `--memory`, `--pids-limit`, and strict wall-clock timeout
- All host secret environment variables stripped before execution
