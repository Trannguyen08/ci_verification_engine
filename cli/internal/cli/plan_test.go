package cli

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/verigate/ci-verification-engine/cli/internal/api"
)

func TestRunPlanTargetedAndFullAndCoverageUpload(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/v1/plan":
			var req api.PlanRequest
			if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
				w.WriteHeader(http.StatusBadRequest)
				return
			}
			w.Header().Set("Content-Type", "application/json")
			if len(req.ChangedFiles) == 1 && req.ChangedFiles[0] == "pyproject.toml" {
				_ = json.NewEncoder(w).Encode(api.PlanResponse{
					Mode:            "full",
					Reason:          "core_config_changed:pyproject.toml",
					TotalKnownTests: 50,
				})
				return
			}
			_ = json.NewEncoder(w).Encode(api.PlanResponse{
				Mode:                 "targeted",
				Reason:               "matched_1_changed_files",
				SelectedTests:        []string{"tests/test_tax.py::test_vat", "tests/test_tax.py::test_total"},
				TotalKnownTests:      50,
				EstimatedTimeSavedMs: 12000,
				EstimatedSavingsPct:  72.5,
			})
		case "/api/v1/impact/coverage-map":
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"upserted_edges":3,"test_cases_touched":1}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer srv.Close()

	// Targeted pytest output
	var stdout, stderr bytes.Buffer
	code := Run([]string{
		"plan",
		"--api-url", srv.URL,
		"--api-key", "vg_test",
		"--changed", "src/tax.py",
		"--format", "pytest",
		"--fail-open=false",
	}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("expected exit 0, got %d (stderr=%q)", code, stderr.String())
	}
	if strings.TrimSpace(stdout.String()) != "tests/test_tax.py::test_vat tests/test_tax.py::test_total" {
		t.Fatalf("unexpected targeted stdout: %q", stdout.String())
	}
	if !strings.Contains(stderr.String(), "72.5%") {
		t.Fatalf("expected savings pct in stderr, got %q", stderr.String())
	}

	// Core config fallback -> full mode (empty stdout for pytest)
	stdout.Reset()
	stderr.Reset()
	code = Run([]string{
		"plan",
		"--api-url", srv.URL,
		"--api-key", "vg_test",
		"--changed", "pyproject.toml",
		"--format", "pytest",
		"--fail-open=false",
	}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("expected exit 0 on full fallback, got %d", code)
	}
	if strings.TrimSpace(stdout.String()) != "" {
		t.Fatalf("expected empty stdout for full mode, got %q", stdout.String())
	}

	// Coverage map upload
	covPath := filepath.Join(t.TempDir(), "cov.json")
	_ = os.WriteFile(covPath, []byte(`{"edge_source":"dynamic_coverage","items":[]}`), 0o644)
	stdout.Reset()
	stderr.Reset()
	code = Run([]string{
		"coverage-upload",
		"--api-url", srv.URL,
		"--api-key", "vg_test",
		"--file", covPath,
		"--fail-open=false",
	}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("coverage-upload failed: code=%d stderr=%q", code, stderr.String())
	}
}
