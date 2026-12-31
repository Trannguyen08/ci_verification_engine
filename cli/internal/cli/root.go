package cli

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/verigate/ci-verification-engine/cli/internal/api"
	"github.com/verigate/ci-verification-engine/cli/internal/config"
)

// Version is the base CLI version (overridable via -ldflags at build time).
var Version = "0.1.0"

// Run executes the VeriGate CLI command dispatcher.
func Run(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 || args[0] == "-h" || args[0] == "--help" || args[0] == "help" {
		printUsage(stdout)
		return 0
	}

	switch args[0] {
	case "version", "--version", "-v":
		fmt.Fprintf(stdout, "verigate %s\n", Version)
		return 0
	case "init":
		return runInit(args[1:], stdout, stderr)
	case "plan":
		return runPlan(args[1:], stdout, stderr)
	case "coverage-upload":
		return runCoverageUpload(args[1:], stdout, stderr)
	case "check-diff":
		return runCheckDiff(args[1:], stdout, stderr)
	case "health":
		return runHealth(args[1:], stdout, stderr)
	case "ingest":
		return runIngest(args[1:], stdout, stderr)
	case "quarantine":
		return runQuarantine(args[1:], stdout, stderr)
	default:
		fmt.Fprintf(stderr, "unknown command: %s\n", args[0])
		printUsage(stderr)
		return 1
	}
}

func printUsage(w io.Writer) {
	fmt.Fprintln(w, "VeriGate — CI Verification, Test Impact & Flaky Control CLI")
	fmt.Fprintln(w, "")
	fmt.Fprintln(w, "Usage:")
	fmt.Fprintln(w, "  verigate <command> [flags]")
	fmt.Fprintln(w, "")
	fmt.Fprintln(w, "Available Commands:")
	fmt.Fprintln(w, "  init             Generate .github/workflows/verigate.yml for the current repo")
	fmt.Fprintln(w, "  plan             Select impacted tests from git diff (Test Impact Analysis)")
	fmt.Fprintln(w, "  coverage-upload  Upload per-test dynamic coverage map JSON")
	fmt.Fprintln(w, "  check-diff       Run Anti-Cheat diff policy gate on modified test files")
	fmt.Fprintln(w, "  ingest           Upload test or coverage reports to VeriGate Control Plane")
	fmt.Fprintln(w, "  quarantine  Manage/sync quarantined tests (subcommand: sync)")
	fmt.Fprintln(w, "  health      Check connectivity and API key against Control Plane")
	fmt.Fprintln(w, "  version     Show the VeriGate CLI version")
}

func handleFailure(err error, failOpen bool, stderr io.Writer) int {
	if failOpen {
		fmt.Fprintf(stderr, "[verigate warning] %v (fail-open enabled, exiting 0)\n", err)
		return 0
	}
	fmt.Fprintf(stderr, "[verigate error] %v\n", err)
	return 1
}

func runHealth(args []string, stdout, stderr io.Writer) int {
	cfg := config.LoadFromEnv()
	fs := flag.NewFlagSet("health", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Exit 0 with warning on network/API errors")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" {
		return handleFailure(fmt.Errorf("api-url is required (set --api-url or VERIGATE_API_URL)"), *failOpen, stderr)
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)
	ctx, cancel := context.WithTimeout(context.Background(), *timeout)
	defer cancel()

	if err := client.Health(ctx); err != nil {
		return handleFailure(err, *failOpen, stderr)
	}
	fmt.Fprintln(stdout, "verigate control plane: ok")
	return 0
}

func runIngest(args []string, stdout, stderr io.Writer) int {
	cfg := config.LoadFromEnv()
	ci := config.DetectCIContext()

	fs := flag.NewFlagSet("ingest", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Exit 0 with warning on network/API errors")

	format := fs.String("format", "junit_xml", "Report format: junit_xml, pytest_json, playwright_json, coverage_xml")
	filePattern := fs.String("file", "", "Path or glob pattern to report file(s)")
	framework := fs.String("framework", "junit", "Test framework name (e.g. pytest, playwright, junit)")
	commit := fs.String("commit", ci.CommitSHA, "Git commit SHA")
	branch := fs.String("branch", ci.Branch, "Git branch name")
	prNum := fs.Int("pr", 0, "Pull request number (optional)")
	runID := fs.String("run-id", ci.ExternalRunID, "External CI workflow run ID")
	jobName := fs.String("job", ci.JobName, "CI job name")
	provider := fs.String("provider", ci.Provider, "CI provider name")

	if err := fs.Parse(args); err != nil {
		return 2
	}

	if strings.TrimSpace(*filePattern) == "" {
		fmt.Fprintln(stderr, "error: --file is required")
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" {
		return handleFailure(fmt.Errorf("api-url is required (set --api-url or VERIGATE_API_URL)"), *failOpen, stderr)
	}
	if strings.TrimSpace(*apiKey) == "" {
		return handleFailure(fmt.Errorf("api-key is required (set --api-key or VERIGATE_API_KEY)"), *failOpen, stderr)
	}

	matches, err := filepath.Glob(*filePattern)
	if err != nil {
		return handleFailure(fmt.Errorf("invalid file pattern %q: %w", *filePattern, err), *failOpen, stderr)
	}
	if len(matches) == 0 {
		return handleFailure(fmt.Errorf("no report files matched %q", *filePattern), *failOpen, stderr)
	}

	commitSHA := strings.TrimSpace(*commit)
	if commitSHA == "" {
		commitSHA = "unknown"
	}
	branchName := strings.TrimSpace(*branch)
	if branchName == "" {
		branchName = "unknown"
	}
	extRunID := strings.TrimSpace(*runID)
	if extRunID == "" {
		extRunID = fmt.Sprintf("local-%d", time.Now().Unix())
	}

	var prPtr *int
	if *prNum > 0 {
		v := *prNum
		prPtr = &v
	} else if ci.PRNumber != nil {
		prPtr = ci.PRNumber
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)

	for _, path := range matches {
		raw, err := os.ReadFile(path)
		if err != nil {
			return handleFailure(fmt.Errorf("read %s: %w", path, err), *failOpen, stderr)
		}

		meta := api.IngestMetadata{
			CommitSHA:     commitSHA,
			Branch:        branchName,
			PRNumber:      prPtr,
			Provider:      *provider,
			ExternalRunID: extRunID,
			JobName:       *jobName,
			Framework:     *framework,
			ReportFormat:  *format,
		}

		ctx, cancel := context.WithTimeout(context.Background(), *timeout)
		res, err := client.Ingest(ctx, meta, filepath.Base(path), raw)
		cancel()
		if err != nil {
			return handleFailure(err, *failOpen, stderr)
		}

		fmt.Fprintf(
			stdout,
			"ingested %s -> run=%s parsed=%d failed=%d replay=%t\n",
			filepath.Base(path),
			res.TestRunID,
			res.ParsedTests,
			res.FailedTests,
			res.IdempotentReplay,
		)
	}

	return 0
}

func runQuarantine(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 || args[0] != "sync" {
		fmt.Fprintln(stderr, "Usage: verigate quarantine sync --out <path> [--api-url ...] [--api-key ...]")
		return 2
	}

	cfg := config.LoadFromEnv()
	fs := flag.NewFlagSet("quarantine sync", flag.ContinueOnError)
	fs.SetOutput(stderr)

	apiURL := fs.String("api-url", cfg.APIURL, "VeriGate Control Plane API URL")
	apiKey := fs.String("api-key", cfg.APIKey, "VeriGate repository API key")
	timeout := fs.Duration("timeout", cfg.Timeout, "HTTP request timeout")
	failOpen := fs.Bool("fail-open", cfg.FailOpen, "Exit 0 with warning on network/API errors")
	outPath := fs.String("out", ".verigate-quarantine.json", "Output JSON file path")

	if err := fs.Parse(args[1:]); err != nil {
		return 2
	}
	if strings.TrimSpace(*apiURL) == "" || strings.TrimSpace(*apiKey) == "" {
		return handleFailure(fmt.Errorf("api-url and api-key are required"), *failOpen, stderr)
	}

	client := api.NewClient(*apiURL, *apiKey, *timeout)
	ctx, cancel := context.WithTimeout(context.Background(), *timeout)
	defer cancel()

	body, err := client.FetchQuarantine(ctx)
	if err != nil {
		return handleFailure(err, *failOpen, stderr)
	}

	if dir := filepath.Dir(*outPath); dir != "" && dir != "." {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			return handleFailure(fmt.Errorf("create output dir: %w", err), *failOpen, stderr)
		}
	}
	if err := os.WriteFile(*outPath, body, 0o644); err != nil {
		return handleFailure(fmt.Errorf("write quarantine file: %w", err), *failOpen, stderr)
	}

	fmt.Fprintf(stdout, "synced quarantine rules -> %s\n", *outPath)
	return 0
}
