package cli

import (
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

func detectFramework(repoDir string) (framework, reportFormat, reportPath string) {
	if fileExists(filepath.Join(repoDir, "playwright.config.ts")) ||
		fileExists(filepath.Join(repoDir, "playwright.config.js")) ||
		fileExists(filepath.Join(repoDir, "playwright.config.mjs")) {
		return "playwright", "playwright_json", "reports/playwright.json"
	}
	if fileExists(filepath.Join(repoDir, "pyproject.toml")) ||
		fileExists(filepath.Join(repoDir, "pytest.ini")) ||
		fileExists(filepath.Join(repoDir, "requirements.txt")) {
		return "pytest", "junit_xml", "reports/junit.xml"
	}
	return "junit", "junit_xml", "reports/junit.xml"
}

func fileExists(path string) bool {
	info, err := os.Stat(path)
	return err == nil && !info.IsDir()
}

func renderWorkflowYAML(framework, reportFormat, reportPath string) string {
	var runStep string
	switch framework {
	case "playwright":
		runStep = `      - name: Run Playwright tests
        run: npx playwright test --reporter=json > ` + reportPath
	case "pytest":
		runStep = `      - name: Run Pytest
        run: pytest --junitxml=` + reportPath
	default:
		runStep = `      - name: Run tests
        run: echo "Replace with your test command outputting ` + reportPath + `"`
	}

	return fmt.Sprintf(`name: VeriGate Verification

on:
  pull_request:
  push:
    branches: [main]

jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Prepare report directory
        run: mkdir -p reports

%s

      - name: Upload results to VeriGate
        if: always()
        uses: Trannguyen08/ci_verification_engine/.github/actions/verigate@main
        with:
          api-url: ${{ vars.VERIGATE_API_URL }}
          api-key: ${{ secrets.VERIGATE_API_KEY }}
          framework: %s
          report-format: %s
          report-path: %s
`, runStep, framework, reportFormat, reportPath)
}

func runInit(args []string, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("init", flag.ContinueOnError)
	fs.SetOutput(stderr)

	dir := fs.String("dir", ".", "Target repository root directory")
	frameworkFlag := fs.String("framework", "", "Override framework (pytest, playwright, junit)")
	force := fs.Bool("force", false, "Overwrite existing .github/workflows/verigate.yml")

	if err := fs.Parse(args); err != nil {
		return 2
	}

	fw, format, reportPath := detectFramework(*dir)
	if custom := strings.TrimSpace(*frameworkFlag); custom != "" {
		fw = strings.ToLower(custom)
		if fw == "playwright" {
			format = "playwright_json"
			reportPath = "reports/playwright.json"
		} else {
			format = "junit_xml"
			reportPath = "reports/junit.xml"
		}
	}

	workflowPath := filepath.Join(*dir, ".github", "workflows", "verigate.yml")
	if fileExists(workflowPath) && !*force {
		fmt.Fprintf(stderr, "file already exists: %s (use --force to overwrite)\n", workflowPath)
		return 1
	}

	if err := os.MkdirAll(filepath.Dir(workflowPath), 0o755); err != nil {
		fmt.Fprintf(stderr, "create workflow dir: %v\n", err)
		return 1
	}

	content := renderWorkflowYAML(fw, format, reportPath)
	if err := os.WriteFile(workflowPath, []byte(content), 0o644); err != nil {
		fmt.Fprintf(stderr, "write workflow file: %v\n", err)
		return 1
	}

	fmt.Fprintf(stdout, "Initialized VeriGate workflow for %s -> %s\n", fw, workflowPath)
	fmt.Fprintln(stdout, "Next steps:")
	fmt.Fprintln(stdout, "  1. Add GitHub Actions Variable: VERIGATE_API_URL (your VeriGate server URL)")
	fmt.Fprintln(stdout, "  2. Add GitHub Actions Secret:   VERIGATE_API_KEY (generated via POST /api/v1/repos)")
	return 0
}
