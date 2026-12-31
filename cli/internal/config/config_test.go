package config

import (
	"os"
	"path/filepath"
	"testing"
)

func TestDetectCIContextWithPR(t *testing.T) {
	eventFile := filepath.Join(t.TempDir(), "event.json")
	if err := os.WriteFile(eventFile, []byte(`{"pull_request":{"number":88}}`), 0o644); err != nil {
		t.Fatal(err)
	}

	t.Setenv("GITHUB_SHA", "a1b2c3d4")
	t.Setenv("GITHUB_HEAD_REF", "feat/demo")
	t.Setenv("GITHUB_RUN_ID", "5555")
	t.Setenv("GITHUB_JOB", "pytest")
	t.Setenv("GITHUB_EVENT_PATH", eventFile)

	ctx := DetectCIContext()
	if ctx.CommitSHA != "a1b2c3d4" || ctx.Branch != "feat/demo" || ctx.ExternalRunID != "5555" || ctx.JobName != "pytest" {
		t.Fatalf("unexpected CI context: %+v", ctx)
	}
	if ctx.PRNumber == nil || *ctx.PRNumber != 88 {
		t.Fatalf("expected PRNumber 88, got %v", ctx.PRNumber)
	}
}
