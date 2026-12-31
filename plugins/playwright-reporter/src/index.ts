import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

export type QuarantineAction = "xfail" | "skip";

export interface QuarantineRule {
  test_uid: string;
  action: QuarantineAction;
  reason?: string;
  flaky_score?: number;
  expires_at?: string | null;
}

export interface QuarantineFile {
  repo?: string;
  generated_at?: string;
  rules: QuarantineRule[];
}

export interface ReporterOptions {
  quarantineFile?: string;
  outputFile?: string;
}

export interface RecordedTestResult {
  test_uid: string;
  status: string;
  duration_ms: number;
  retry_attempt: number;
  was_quarantined: boolean;
  quarantine_action: QuarantineAction | null;
}

export const DEFAULT_QUARANTINE_FILE = ".verigate-quarantine.json";

/**
 * Load VeriGate quarantine rules from disk. Always fails open if missing or invalid.
 */
export function loadQuarantineRules(
  filePath: string = process.env.VERIGATE_QUARANTINE_FILE || DEFAULT_QUARANTINE_FILE
): Map<string, QuarantineRule> {
  const map = new Map<string, QuarantineRule>();
  if (!filePath || !existsSync(filePath)) {
    return map;
  }
  try {
    const raw = readFileSync(filePath, "utf-8");
    const parsed = JSON.parse(raw) as Partial<QuarantineFile>;
    if (!Array.isArray(parsed.rules)) {
      return map;
    }
    for (const rule of parsed.rules) {
      if (rule && typeof rule.test_uid === "string") {
        const action: QuarantineAction = rule.action === "skip" ? "skip" : "xfail";
        map.set(rule.test_uid, { ...rule, action });
      }
    }
  } catch {
    // Fail open: never crash the Playwright test run because of quarantine metadata.
  }
  return map;
}

export function getQuarantineAction(
  testUid: string,
  rules: Map<string, QuarantineRule>
): QuarantineAction | null {
  return rules.get(testUid)?.action ?? null;
}

/**
 * Playwright Reporter adapter for VeriGate (P0.5).
 * Compatible with Playwright's Reporter lifecycle hooks without requiring @playwright/test at runtime.
 */
export class VeriGatePlaywrightReporter {
  readonly name = "@verigate/playwright-reporter";
  private readonly quarantineFile: string;
  private readonly outputFile?: string;
  private rules: Map<string, QuarantineRule> = new Map();
  private readonly recorded: RecordedTestResult[] = [];

  constructor(options: ReporterOptions = {}) {
    this.quarantineFile =
      options.quarantineFile ?? process.env.VERIGATE_QUARANTINE_FILE ?? DEFAULT_QUARANTINE_FILE;
    this.outputFile = options.outputFile;
  }

  onBegin(): void {
    this.rules = loadQuarantineRules(this.quarantineFile);
  }

  onTestEnd(
    test: { titlePath?: () => string[]; title?: string },
    result: { status?: string; duration?: number; retry?: number }
  ): void {
    const testUid =
      typeof test.titlePath === "function"
        ? test.titlePath().filter(Boolean).join("::")
        : test.title || "unnamed";
    const action = getQuarantineAction(testUid, this.rules);

    this.recorded.push({
      test_uid: testUid,
      status: result.status ?? "unknown",
      duration_ms: Math.max(0, Math.round(result.duration ?? 0)),
      retry_attempt: result.retry ?? 0,
      was_quarantined: action !== null,
      quarantine_action: action,
    });
  }

  onEnd(): void {
    if (!this.outputFile) {
      return;
    }
    try {
      const dir = dirname(this.outputFile);
      if (dir && dir !== ".") {
        mkdirSync(dir, { recursive: true });
      }
      writeFileSync(
        this.outputFile,
        JSON.stringify({ reporter: this.name, results: this.recorded }, null, 2),
        "utf-8"
      );
    } catch {
      // Fail open on report write errors.
    }
  }

  getResults(): readonly RecordedTestResult[] {
    return this.recorded;
  }
}

export default VeriGatePlaywrightReporter;
