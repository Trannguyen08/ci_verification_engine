package config

import (
	"encoding/json"
	"os"
	"strconv"
	"strings"
	"time"
)

// Config holds runtime settings loaded from environment variables and flags.
type Config struct {
	APIURL   string
	APIKey   string
	FailOpen bool
	Timeout  time.Duration
}

// CIContext represents metadata automatically discovered from the CI environment.
type CIContext struct {
	Provider      string
	CommitSHA     string
	Branch        string
	PRNumber      *int
	ExternalRunID string
	JobName       string
}

// LoadFromEnv loads CLI defaults from standard VERIGATE_* environment variables.
func LoadFromEnv() Config {
	cfg := Config{
		APIURL:   strings.TrimRight(os.Getenv("VERIGATE_API_URL"), "/"),
		APIKey:   strings.TrimSpace(os.Getenv("VERIGATE_API_KEY")),
		FailOpen: true,
		Timeout:  15 * time.Second,
	}

	if raw := strings.TrimSpace(os.Getenv("VERIGATE_FAIL_OPEN")); raw != "" {
		if parsed, err := strconv.ParseBool(raw); err == nil {
			cfg.FailOpen = parsed
		}
	}

	if raw := strings.TrimSpace(os.Getenv("VERIGATE_TIMEOUT")); raw != "" {
		if d, err := time.ParseDuration(raw); err == nil && d > 0 {
			cfg.Timeout = d
		}
	}

	return cfg
}

// DetectCIContext inspects GitHub Actions environment variables and event payload.
func DetectCIContext() CIContext {
	ctx := CIContext{
		Provider:      "github_actions",
		CommitSHA:     strings.TrimSpace(os.Getenv("GITHUB_SHA")),
		Branch:        strings.TrimSpace(os.Getenv("GITHUB_HEAD_REF")),
		ExternalRunID: strings.TrimSpace(os.Getenv("GITHUB_RUN_ID")),
		JobName:       strings.TrimSpace(os.Getenv("GITHUB_JOB")),
	}

	if ctx.Branch == "" {
		ctx.Branch = strings.TrimSpace(os.Getenv("GITHUB_REF_NAME"))
	}
	if ctx.JobName == "" {
		ctx.JobName = "default"
	}

	if eventPath := strings.TrimSpace(os.Getenv("GITHUB_EVENT_PATH")); eventPath != "" {
		if prNum, ok := parsePRNumberFromEventFile(eventPath); ok {
			ctx.PRNumber = &prNum
		}
	}

	return ctx
}

type githubEvent struct {
	Number      int `json:"number"`
	PullRequest *struct {
		Number int `json:"number"`
	} `json:"pull_request"`
}

func parsePRNumberFromEventFile(path string) (int, bool) {
	data, err := os.ReadFile(path)
	if err != nil {
		return 0, false
	}
	var ev githubEvent
	if err := json.Unmarshal(data, &ev); err != nil {
		return 0, false
	}
	if ev.PullRequest != nil && ev.PullRequest.Number > 0 {
		return ev.PullRequest.Number, true
	}
	if ev.Number > 0 {
		return ev.Number, true
	}
	return 0, false
}
