package git

import (
	"bytes"
	"fmt"
	"os/exec"
	"strings"
)

// ChangedFiles returns repo-relative file paths changed between baseRef and HEAD.
func ChangedFiles(repoDir, baseRef string) ([]string, error) {
	if strings.TrimSpace(baseRef) == "" {
		baseRef = "HEAD~1"
	}

	out, err := runGit(repoDir, "diff", "--name-only", baseRef+"...HEAD")
	if err != nil {
		// Fallback for shallow clones or direct ref comparison
		out, err = runGit(repoDir, "diff", "--name-only", baseRef)
		if err != nil {
			return nil, fmt.Errorf("git diff against %q: %w", baseRef, err)
		}
	}

	var files []string
	for _, line := range strings.Split(out, "\n") {
		cleaned := strings.TrimSpace(strings.ReplaceAll(line, "\\", "/"))
		if cleaned != "" {
			files = append(files, cleaned)
		}
	}
	return files, nil
}

// FileContentAtRef returns the file contents at a given git ref, or empty string if absent.
func FileContentAtRef(repoDir, ref, relPath string) string {
	out, err := runGit(repoDir, "show", fmt.Sprintf("%s:%s", ref, relPath))
	if err != nil {
		return ""
	}
	return out
}

func runGit(dir string, args ...string) (string, error) {
	cmd := exec.Command("git", args...)
	if dir != "" {
		cmd.Dir = dir
	}
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	if err := cmd.Run(); err != nil {
		return "", fmt.Errorf("%w: %s", err, strings.TrimSpace(stderr.String()))
	}
	return stdout.String(), nil
}
