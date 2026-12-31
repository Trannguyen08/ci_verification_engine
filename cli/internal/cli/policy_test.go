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

func TestRunCheckDiffWarnAndEnforce(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/policy/check" {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(api.PolicyCheckResponse{
			Passed:            false,
			VerificationScore: 75,
			ScannedTestFiles:  1,
			Violations: []api.PolicyViolation{
				{
					File:        "tests/test_a.py",
					Line:        3,
					RuleID:      "VG-AC01",
					Severity:    "high",
					Explanation: "Removed assertions in test file",
				},
			},
		})
	}))
	defer srv.Close()

	dir := t.TempDir()
	_ = os.MkdirAll(filepath.Join(dir, "tests"), 0o755)
	_ = os.WriteFile(filepath.Join(dir, "tests", "test_a.py"), []byte("def test_x(): pass\n"), 0o644)

	var stdout, stderr bytes.Buffer
	warnCode := Run([]string{
		"check-diff",
		"--api-url", srv.URL,
		"--api-key", "vg_test",
		"--dir", dir,
		"--changed", "tests/test_a.py",
		"--mode", "warn",
		"--fail-open=false",
	}, &stdout, &stderr)
	if warnCode != 0 {
		t.Fatalf("expected warn mode exit 0, got %d", warnCode)
	}
	if !strings.Contains(stderr.String(), "VG-AC01") {
		t.Fatalf("expected VG-AC01 in stderr, got %q", stderr.String())
	}

	stdout.Reset()
	stderr.Reset()
	enforceCode := Run([]string{
		"check-diff",
		"--api-url", srv.URL,
		"--api-key", "vg_test",
		"--dir", dir,
		"--changed", "tests/test_a.py",
		"--mode", "enforce",
		"--fail-open=false",
	}, &stdout, &stderr)
	if enforceCode != 1 {
		t.Fatalf("expected enforce mode exit 1, got %d", enforceCode)
	}
}
