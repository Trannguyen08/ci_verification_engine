package cli

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/verigate/ci-verification-engine/cli/internal/api"
	"github.com/verigate/ci-verification-engine/cli/internal/config"
	vgit "github.com/verigate/ci-verification-engine/cli/internal/git"
)

func runCheckDiff(args []string, stdout, stderr io.Writer) int {
	cfg := config.LoadFromEnv()
	fs := flag.NewFlagSet("check-diff", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Exit 0 on network/API errors")
	baseRef := fs.String("base", "origin/main", "Base git ref for diff comparison")
	repoDir := fs.String("dir", ".", "Repository root directory")
	mode := fs.String("mode", "warn", "Policy mode: warn or enforce")
	changedCSV := fs.String("changed", "", "Optional comma-separated file paths (skips git diff)")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" || strings.TrimSpace(*apiKey) == "" {
		return handleFailure(fmt.Errorf("api-url and api-key are required"), *failOpen, stderr)
	}

	var paths []string
	if strings.TrimSpace(*changedCSV) != "" {
		for _, p := range strings.Split(*changedCSV, ",") {
			if c := strings.TrimSpace(p); c != "" {
				paths = append(paths, c)
			}
		}
	} else {
		files, err := vgit.ChangedFiles(*repoDir, *baseRef)
		if err != nil {
			return handleFailure(err, *failOpen, stderr)
		}
		paths = files
	}

	var diffs []api.FileDiffInput
	for _, rel := range paths {
		headBytes, _ := os.ReadFile(filepath.Join(*repoDir, filepath.FromSlash(rel)))
		baseContent := vgit.FileContentAtRef(*repoDir, *baseRef, rel)
		diffs = append(diffs, api.FileDiffInput{
			Path:        rel,
			BaseContent: baseContent,
			HeadContent: string(headBytes),
		})
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)
	ctx, cancel := context.WithTimeout(context.Background(), *timeout)
	defer cancel()

	res, err := client.CheckPolicy(ctx, diffs)
	if err != nil {
		return handleFailure(err, *failOpen, stderr)
	}

	fmt.Fprintf(
		stdout,
		"verigate policy: score=%d/100 scanned=%d violations=%d passed=%t\n",
		res.VerificationScore,
		res.ScannedTestFiles,
		len(res.Violations),
		res.Passed,
	)
	for _, v := range res.Violations {
		fmt.Fprintf(stderr, "  [%s][%s] %s:%d — %s\n", v.RuleID, v.Severity, v.File, v.Line, v.Explanation)
	}

	if !res.Passed && strings.ToLower(*mode) == "enforce" {
		return 1
	}
	return 0
}
