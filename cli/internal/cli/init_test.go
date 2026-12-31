package cli

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestRunInitAutoDetectsPytestAndPlaywright(t *testing.T) {
	// Pytest repo
	pyDir := t.TempDir()
	_ = os.WriteFile(filepath.Join(pyDir, "pyproject.toml"), []byte("[project]\nname='demo'\n"), 0o644)

	var stdout, stderr bytes.Buffer
	code := Run([]string{"init", "--dir", pyDir}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("expected exit 0, got %d (stderr=%q)", code, stderr.String())
	}
	wfPath := filepath.Join(pyDir, ".github", "workflows", "verigate.yml")
	content, err := os.ReadFile(wfPath)
	if err != nil {
		t.Fatalf("expected workflow file created: %v", err)
	}
	if !strings.Contains(string(content), "framework: pytest") || !strings.Contains(string(content), "junit_xml") {
		t.Fatalf("unexpected pytest workflow content:\n%s", string(content))
	}

	// Second call without --force fails safely
	stdout.Reset()
	stderr.Reset()
	if code := Run([]string{"init", "--dir", pyDir}, &stdout, &stderr); code == 0 {
		t.Fatalf("expected non-zero when workflow exists without --force")
	}

	// Playwright repo
	pwDir := t.TempDir()
	_ = os.WriteFile(filepath.Join(pwDir, "playwright.config.ts"), []byte("export default {};"), 0o644)
	stdout.Reset()
	stderr.Reset()
	if code := Run([]string{"init", "--dir", pwDir}, &stdout, &stderr); code != 0 {
		t.Fatalf("expected exit 0 for playwright repo, got %d", code)
	}
	pwContent, _ := os.ReadFile(filepath.Join(pwDir, ".github", "workflows", "verigate.yml"))
	if !strings.Contains(string(pwContent), "playwright_json") {
		t.Fatalf("expected playwright_json in workflow:\n%s", string(pwContent))
	}
}
