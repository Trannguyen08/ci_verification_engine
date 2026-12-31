package api

import (
	"bytes"
	"compress/gzip"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"mime/multipart"
	"net/http"
	"strings"
	"time"
)

// IngestMetadata matches the Control Plane POST /api/v1/ingest metadata schema.
type IngestMetadata struct {
	CommitSHA     string `json:"commit_sha"`
	Branch        string `json:"branch"`
	PRNumber      *int   `json:"pr_number,omitempty"`
	Provider      string `json:"provider"`
	ExternalRunID string `json:"external_run_id"`
	JobName       string `json:"job_name"`
	Framework     string `json:"framework"`
	ReportFormat  string `json:"report_format"`
}

// IngestResponse mirrors the Control Plane 202 response body.
type IngestResponse struct {
	TestRunID        string `json:"test_run_id"`
	Status           string `json:"status"`
	ParsedTests      int    `json:"parsed_tests"`
	FailedTests      int    `json:"failed_tests"`
	IdempotentReplay bool   `json:"idempotent_replay"`
}

// PlanRequest mirrors POST /api/v1/plan.
type PlanRequest struct {
	BaseBranch        string   `json:"base_branch"`
	HeadBranch        string   `json:"head_branch"`
	CommitSHA         string   `json:"commit_sha"`
	ChangedFiles      []string `json:"changed_files"`
	Framework         string   `json:"framework,omitempty"`
	RequireFullOnMain bool     `json:"require_full_on_main"`
	MaxDepth          int      `json:"max_depth,omitempty"`
}

// PlanResponse mirrors the Control Plane POST /api/v1/plan response.
type PlanResponse struct {
	Mode                 string   `json:"mode"`
	Reason               string   `json:"reason"`
	SelectedTests        []string `json:"selected_tests"`
	ExcludedQuarantined  []string `json:"excluded_quarantined"`
	TotalKnownTests      int      `json:"total_known_tests"`
	EstimatedTimeSavedMs int      `json:"estimated_time_saved_ms"`
	EstimatedSavingsPct  float64  `json:"estimated_savings_pct"`
}

// FileDiffInput represents base/head contents for a changed test file (P1.4).
type FileDiffInput struct {
	Path        string `json:"path"`
	BaseContent string `json:"base_content"`
	HeadContent string `json:"head_content"`
}

// PolicyViolation describes one Anti-Cheat policy violation.
type PolicyViolation struct {
	File        string `json:"file"`
	Line        int    `json:"line"`
	RuleID      string `json:"rule_id"`
	Severity    string `json:"severity"`
	Explanation string `json:"explanation"`
}

// PolicyCheckResponse mirrors POST /api/v1/policy/check.
type PolicyCheckResponse struct {
	Passed            bool              `json:"passed"`
	VerificationScore int               `json:"verification_score"`
	ScannedTestFiles  int               `json:"scanned_test_files"`
	Violations        []PolicyViolation `json:"violations"`
}

// Client communicates with the VeriGate Control Plane API.
type Client struct {
	BaseURL      string
	APIKey       string
	HTTPClient   *http.Client
	MaxRetries   int
	RetryBackoff time.Duration
}

// NewClient creates a configured Control Plane API client.
func NewClient(baseURL, apiKey string, timeout time.Duration) *Client {
	if timeout <= 0 {
		timeout = 15 * time.Second
	}
	return &Client{
		BaseURL:      strings.TrimRight(baseURL, "/"),
		APIKey:       apiKey,
		HTTPClient:   &http.Client{Timeout: timeout},
		MaxRetries:   2,
		RetryBackoff: 300 * time.Millisecond,
	}
}

// Health verifies connectivity to the Control Plane API and API key if provided.
func (c *Client) Health(ctx context.Context) error {
	endpoint := c.BaseURL + "/health/live"
	if c.APIKey != "" {
		endpoint = c.BaseURL + "/api/v1/quarantine"
	}
	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
		if err != nil {
			return nil, err
		}
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		body, _ := io.ReadAll(io.LimitReader(resp.Body, 1024))
		return fmt.Errorf("health check failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	return nil
}

// Ingest gzip-compresses a report file and uploads it to POST /api/v1/ingest.
func (c *Client) Ingest(ctx context.Context, meta IngestMetadata, filename string, raw []byte) (*IngestResponse, error) {
	metaBytes, err := json.Marshal(meta)
	if err != nil {
		return nil, fmt.Errorf("marshal metadata: %w", err)
	}

	var gzBuf bytes.Buffer
	gzWriter := gzip.NewWriter(&gzBuf)
	if _, err := gzWriter.Write(raw); err != nil {
		return nil, fmt.Errorf("gzip report: %w", err)
	}
	if err := gzWriter.Close(); err != nil {
		return nil, fmt.Errorf("close gzip writer: %w", err)
	}

	var bodyBuf bytes.Buffer
	mp := multipart.NewWriter(&bodyBuf)
	if err := mp.WriteField("metadata", string(metaBytes)); err != nil {
		return nil, fmt.Errorf("write metadata field: %w", err)
	}
	part, err := mp.CreateFormFile("file", filename+".gz")
	if err != nil {
		return nil, fmt.Errorf("create file part: %w", err)
	}
	if _, err := part.Write(gzBuf.Bytes()); err != nil {
		return nil, fmt.Errorf("write file part: %w", err)
	}
	if err := mp.Close(); err != nil {
		return nil, fmt.Errorf("close multipart writer: %w", err)
	}

	payload := bodyBuf.Bytes()
	contentType := mp.FormDataContentType()

	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/v1/ingest", bytes.NewReader(payload))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Content-Type", contentType)
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	respBody, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return nil, fmt.Errorf("read ingest response: %w", err)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("ingest failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(respBody)))
	}

	var out IngestResponse
	if err := json.Unmarshal(respBody, &out); err != nil {
		return nil, fmt.Errorf("decode ingest response: %w", err)
	}
	return &out, nil
}

// FetchQuarantine downloads active quarantine rules JSON from GET /api/v1/quarantine.
func (c *Client) FetchQuarantine(ctx context.Context) ([]byte, error) {
	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.BaseURL+"/api/v1/quarantine", nil)
		if err != nil {
			return nil, err
		}
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 5<<20))
	if err != nil {
		return nil, fmt.Errorf("read quarantine response: %w", err)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("quarantine sync failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	return body, nil
}

// Plan queries POST /api/v1/plan for smart test selection (P1.3).
func (c *Client) Plan(ctx context.Context, reqBody PlanRequest) (*PlanResponse, error) {
	payload, err := json.Marshal(reqBody)
	if err != nil {
		return nil, fmt.Errorf("marshal plan request: %w", err)
	}

	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/v1/plan", bytes.NewReader(payload))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 5<<20))
	if err != nil {
		return nil, fmt.Errorf("read plan response: %w", err)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("plan failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}

	var out PlanResponse
	if err := json.Unmarshal(body, &out); err != nil {
		return nil, fmt.Errorf("decode plan response: %w", err)
	}
	return &out, nil
}

// UploadCoverageMap sends per-test coverage JSON to POST /api/v1/impact/coverage-map (P1.1).
func (c *Client) UploadCoverageMap(ctx context.Context, rawJSON []byte) error {
	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/v1/impact/coverage-map", bytes.NewReader(rawJSON))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		body, _ := io.ReadAll(io.LimitReader(resp.Body, 1024))
		return fmt.Errorf("coverage-map upload failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	return nil
}

// CheckPolicy sends modified test file diffs to POST /api/v1/policy/check (P1.4).
func (c *Client) CheckPolicy(ctx context.Context, files []FileDiffInput) (*PolicyCheckResponse, error) {
	payload, err := json.Marshal(map[string]any{"files": files})
	if err != nil {
		return nil, fmt.Errorf("marshal policy request: %w", err)
	}

	resp, err := c.doWithRetry(ctx, func() (*http.Request, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/v1/policy/check", bytes.NewReader(payload))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		if c.APIKey != "" {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		return req, nil
	})
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 5<<20))
	if err != nil {
		return nil, fmt.Errorf("read policy response: %w", err)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("policy check failed (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}

	var out PolicyCheckResponse
	if err := json.Unmarshal(body, &out); err != nil {
		return nil, fmt.Errorf("decode policy response: %w", err)
	}
	return &out, nil
}

func (c *Client) doWithRetry(ctx context.Context, buildReq func() (*http.Request, error)) (*http.Response, error) {
	var lastErr error
	attempts := c.MaxRetries + 1

	for i := 0; i < attempts; i++ {
		req, err := buildReq()
		if err != nil {
			return nil, err
		}

		resp, err := c.HTTPClient.Do(req)
		if err == nil && resp.StatusCode < 500 {
			return resp, nil
		}

		if err != nil {
			lastErr = err
		} else {
			body, _ := io.ReadAll(io.LimitReader(resp.Body, 512))
			resp.Body.Close()
			lastErr = fmt.Errorf("server error (%d): %s", resp.StatusCode, strings.TrimSpace(string(body)))
		}

		if i < attempts-1 {
			backoff := c.RetryBackoff * time.Duration(i+1)
			select {
			case <-ctx.Done():
				return nil, ctx.Err()
			case <-time.After(backoff):
			}
		}
	}

	return nil, lastErr
}
