import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import {
  VeriGatePlaywrightReporter,
  loadQuarantineRules,
} from "./index.js";

test("loadQuarantineRules fails open when file is missing or invalid", () => {
  assert.equal(loadQuarantineRules("/non-existent/path.json").size, 0);

  const dir = mkdtempSync(join(tmpdir(), "vg-pw-"));
  const bad = join(dir, "bad.json");
  writeFileSync(bad, "{invalid-json", "utf-8");
  assert.equal(loadQuarantineRules(bad).size, 0);
});

test("VeriGatePlaywrightReporter tags quarantined tests and writes report", () => {
  const dir = mkdtempSync(join(tmpdir(), "vg-pw-"));
  const qFile = join(dir, "quarantine.json");
  const outFile = join(dir, "report.json");

  writeFileSync(
    qFile,
    JSON.stringify({
      repo: "acme/web",
      rules: [{ test_uid: "e2e/login.spec.ts::flaky login", action: "xfail" }],
    }),
    "utf-8"
  );

  const reporter = new VeriGatePlaywrightReporter({
    quarantineFile: qFile,
    outputFile: outFile,
  });

  reporter.onBegin();
  reporter.onTestEnd(
    { titlePath: () => ["e2e/login.spec.ts", "flaky login"] },
    { status: "failed", duration: 1200, retry: 0 }
  );
  reporter.onTestEnd(
    { titlePath: () => ["e2e/login.spec.ts", "stable login"] },
    { status: "passed", duration: 300, retry: 0 }
  );
  reporter.onEnd();

  const saved = JSON.parse(readFileSync(outFile, "utf-8"));
  assert.equal(saved.results.length, 2);
  assert.equal(saved.results[0].was_quarantined, true);
  assert.equal(saved.results[0].quarantine_action, "xfail");
  assert.equal(saved.results[1].was_quarantined, false);
});
