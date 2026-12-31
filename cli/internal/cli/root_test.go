package cli

import (
	"bytes"
	"compress/gzip"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/verigate/ci-verification-engine/cli/internal/api"
)

func TestRunVersion(t *testing.T) {
	var stdout, stderr bytes.Buffer
	code := Run([]string{"version"}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d (stderr=%q)", code, stderr.String())
	}
	if !strings.Contains(stdout.String(), Version) {
		t.Fatalf("expected stdout %q to contain version %q", stdout.String(), Version)
	}
}

func TestRunHelp(t *testing.T) {
	var stdout, stderr bytes.Buffer
	code := Run(nil, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}
	if !strings.Contains(stdout.String(), "Usage:") {
		t.Fatalf("expected usage text in stdout, got %q", stdout.String())
	}
}

func TestIngestSuccessAndRetry(t *testing.T) {
	var attempts atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/ingest" {
			t.Errorf("unexpected path: %s", r.URL.Path)
			w.WriteHeader(http.StatusNotFound)
			return
		}
		if r.Header.Get("Authorization") != "Bearer vg_test_key" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		// Simulate transient 503 on first attempt to verify retry
		if attempts.Add(1) == 1 {
			w.WriteHeader(http.StatusServiceUnavailable)
			_, _ = w.Write([]byte("temporary error"))
			return
		}

		if err := r.ParseMultipartForm(4 << 20); err != nil {
			t.Errorf("parse multipart: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var meta api.IngestMetadata
		if err := json.Unmarshal([]byte(r.FormValue("metadata")), &meta); err != nil {
			t.Errorf("unmarshal metadata: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		if meta.CommitSHA != "deadbeef" || meta.ReportFormat != "junit_xml" {
			t.Errorf("unexpected metadata: %+v", meta)
		}

		file, _, err := r.FormFile("file")
		if err != nil {
			t.Errorf("missing file part: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		defer file.Close()
		gz, err := gzip.NewReader(file)
		if err != nil {
			t.Errorf("expected gzipped report: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		defer gz.Close()
		raw, _ := io.ReadAll(gz)
		if !strings.Contains(string(raw), "<testsuite") {
			t.Errorf("unexpected report content: %q", string(raw))
		}

		w.WriteHeader(http.StatusAccepted)
		_ = json.NewEncoder(w).Encode(api.IngestResponse{
			TestRunID:   "run-uuid-123",
			Status:      "accepted",
			ParsedTests: 5,
			FailedTests: 1,
		})
	}))
	defer srv.Close()

	tmpDir := t.TempDir()
	reportPath := filepath.Join(tmpDir, "junit.xml")
	if err := os.WriteFile(reportPath, []byte(`<testsuite name="demo"/>`), 0o644); err != nil {
		t.Fatal(err)
	}

	var stdout, stderr bytes.Buffer
	code := Run([]string{
		"ingest",
		"--api-url", srv.URL,
		"--api-key", "vg_test_key",
		"--format", "junit_xml",
		"--file", reportPath,
		"--commit", "deadbeef",
		"--branch", "main",
		"--run-id", "42",
		"--fail-open=false",
	}, &stdout, &stderr)

	if code != 0 {
		t.Fatalf("expected exit 0, got %d (stderr=%q)", code, stderr.String())
	}
	if attempts.Load() != 2 {
		t.Fatalf("expected 2 attempts (1 retry), got %d", attempts.Load())
	}
	if !strings.Contains(stdout.String(), "parsed=5") {
		t.Fatalf("unexpected stdout: %q", stdout.String())
	}
}

func TestIngestFailOpenVsFailClosed(t *testing.T) {
	tmpDir := t.TempDir()
	reportPath := filepath.Join(tmpDir, "junit.xml")
	_ = os.WriteFile(reportPath, []byte(`<testsuite/>`), 0o644)

	// Closed server to force connection error
	srv := httptest.NewServer(http.NotFoundHandler())
	badURL := srv.URL
	srv.Close()

	var stdout, stderr bytes.Buffer
	openCode := Run([]string{
		"ingest",
		"--api-url", badURL,
		"--api-key", "vg_test_key",
		"--file", reportPath,
		"--timeout", "1s",
		"--fail-open=true",
	}, &stdout, &stderr)
	if openCode != 0 {
		t.Fatalf("expected fail-open exit 0, got %d", openCode)
	}
	if !strings.Contains(stderr.String(), "fail-open") {
		t.Fatalf("expected fail-open warning in stderr, got %q", stderr.String())
	}

	stdout.Reset()
	stderr.Reset()
	closedCode := Run([]string{
		"ingest",
		"--api-url", badURL,
		"--api-key", "vg_test_key",
		"--file", reportPath,
		"--timeout", "1s",
		"--fail-open=false",
	}, &stdout, &stderr)
	if closedCode == 0 {
		t.Fatalf("expected non-zero exit when fail-open=false")
	}
}

func TestQuarantineSyncAndHealth(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/api/v1/quarantine" {
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(`{"repo":"acme/web","rules":[{"test_uid":"t1","action":"xfail"}]}`))
			return
		}
		w.WriteHeader(http.StatusNotFound)
	}))
	defer srv.Close()

	var stdout, stderr bytes.Buffer
	if code := Run([]string{"health", "--api-url", srv.URL, "--api-key", "vg_k", "--fail-open=false"}, &stdout, &stderr); code != 0 {
		t.Fatalf("health failed: code=%d stderr=%q", code, stderr.String())
	}

	outPath := filepath.Join(t.TempDir(), "q.json")
	stdout.Reset()
	stderr.Reset()
	code := Run([]string{"quarantine", "sync", "--api-url", srv.URL, "--api-key", "vg_k", "--out", outPath, "--fail-open=false"}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("quarantine sync failed: code=%d stderr=%q", code, stderr.String())
	}
	data, err := os.ReadFile(outPath)
	if err != nil {
		t.Fatalf("read synced file: %v", err)
	}
	if !strings.Contains(string(data), `"test_uid":"t1"`) {
		t.Fatalf("unexpected synced content: %s", string(data))
	}
}
