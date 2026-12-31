package cli

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"

	"github.com/verigate/ci-verification-engine/cli/internal/api"
	"github.com/verigate/ci-verification-engine/cli/internal/config"
	vgit "github.com/verigate/ci-verification-engine/cli/internal/git"
)

func runPlan(args []string, stdout, stderr io.Writer) int {
	cfg := config.LoadFromEnv()
	ci := config.DetectCIContext()

	fs := flag.NewFlagSet("plan", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Fallback cleanly to full suite on errors")

	baseRef := fs.String("base", "origin/main", "Base git ref for git diff")
	repoDir := fs.String("dir", ".", "Repository root directory")
	changedCSV := fs.String("changed", "", "Comma-separated changed files (skips git diff if set)")
	format := fs.String("format", "pytest", "Output format: pytest, playwright, json")
	framework := fs.String("framework", "", "Optional framework filter (pytest, playwright)")
	headBranch := fs.String("branch", ci.Branch, "Head branch name")
	commitSHA := fs.String("commit", ci.CommitSHA, "Commit SHA")
	requireFullMain := fs.Bool("require-full-on-main", true, "Always run full suite on main/release branches")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" || strings.TrimSpace(*apiKey) == "" {
		return handleFailure(fmt.Errorf("api-url and api-key are required"), *failOpen, stderr)
	}

	var changedFiles []string
	if strings.TrimSpace(*changedCSV) != "" {
		for _, item := range strings.Split(*changedCSV, ",") {
			if cleaned := strings.TrimSpace(item); cleaned != "" {
				changedFiles = append(changedFiles, cleaned)
			}
		}
	} else {
		files, err := vgit.ChangedFiles(*repoDir, *baseRef)
		if err != nil {
			return handleFailure(err, *failOpen, stderr)
		}
		changedFiles = files
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)
	ctx, cancel := context.WithTimeout(context.Background(), *timeout)
	defer cancel()

	plan, err := client.Plan(ctx, api.PlanRequest{
		BaseBranch:        strings.TrimPrefix(*baseRef, "origin/"),
		HeadBranch:        *headBranch,
		CommitSHA:         *commitSHA,
		ChangedFiles:      changedFiles,
		Framework:         *framework,
		RequireFullOnMain: *requireFullMain,
	})
	if err != nil {
		return handleFailure(err, *failOpen, stderr)
	}

	switch strings.ToLower(*format) {
	case "json":
		enc := json.NewEncoder(stdout)
		enc.SetIndent("", "  ")
		_ = enc.Encode(plan)
	default:
		if plan.Mode == "targeted" && len(plan.SelectedTests) > 0 {
			fmt.Fprintln(stdout, strings.Join(plan.SelectedTests, " "))
			fmt.Fprintf(
				stderr,
				"[verigate plan] targeted %d/%d tests (estimated savings: %.1f%%)\n",
				len(plan.SelectedTests),
				plan.TotalKnownTests,
				plan.EstimatedSavingsPct,
			)
		} else {
			// Empty stdout -> `pytest $(verigate plan)` runs full suite safely
			fmt.Fprintf(stderr, "[verigate plan] mode=full (reason=%s)\n", plan.Reason)
		}
	}
	return 0
}

func runCoverageUpload(args []string, stdout, stderr io.Writer) int {
	cfg := config.LoadFromEnv()
	fs := flag.NewFlagSet("coverage-upload", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Exit 0 with warning on network/API errors")
	filePath := fs.String("file", ".verigate-coverage-map.json", "Path to per-test coverage map JSON")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" || strings.TrimSpace(*apiKey) == "" {
		return handleFailure(fmt.Errorf("api-url and api-key are required"), *failOpen, stderr)
	}

	raw, err := os.ReadFile(*filePath)
	if err != nil {
		return handleFailure(fmt.Errorf("read %s: %w", *filePath, err), *failOpen, stderr)
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)
	ctx, cancel := context.WithTimeout(context.Background(), *timeout)
	defer cancel()

	if err := client.UploadCoverageMap(ctx, raw); err != nil {
		return handleFailure(err, *failOpen, stderr)
	}
	fmt.Fprintf(stdout, "uploaded coverage map -> %s\n", *filePath)
	return 0
}
