"""3-class CI Failure Classifier: code_regression vs flaky vs infra_env (P2.1)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

ErrorClass = Literal["code_regression", "flaky", "infra_env"]
RecommendedAction = Literal[
    "retry_once",
    "propose_quarantine",
    "trigger_sandbox_self_healing",
]

_INFRA_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN)\b", re.IGNORECASE),
    re.compile(r"\b(?:ConnectionRefusedError|ConnectionResetError|BrokenPipeError)\b"),
    re.compile(
        r"\b(?:502 Bad Gateway|503 Service Unavailable|504 Gateway Timeout)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(?:No space left on device|MemoryError|OOMKilled|exit code 137)\b", re.IGNORECASE
    ),
    re.compile(r"\b(?:NameResolutionError|Temporary failure in name resolution)\b", re.IGNORECASE),
    re.compile(r"\b(?:rate limit exceeded|Too Many Requests|429)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:pull access denied|docker daemon|runner lost communication)\b", re.IGNORECASE
    ),
)

_REGRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:AssertionError|TypeError|AttributeError|KeyError|ValueError|NameError|"
        r"ImportError|SyntaxError|ZeroDivisionError|ReferenceError)\b"
    ),
)

_TIMING_FLAKY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:TimeoutError|timedOut|waiting for selector|stale element)\b", re.IGNORECASE),
    re.compile(r"\b(?:race condition|deadlock|lock timeout)\b", re.IGNORECASE),
)


@dataclass(frozen=True)
class ErrorFeatures:
    flaky_score: float
    infra_signal: float
    regression_signal: float
    timing_signal: float
    changed_files_hit: bool
    recent_fail_streak: int
    latency_spike_ratio: float


@dataclass(frozen=True)
class ClassificationResult:
    label: ErrorClass
    confidence: float
    probabilities: dict[ErrorClass, float]
    recommended_action: RecommendedAction
    reasons: list[str]


def extract_error_features(
    error_message: str | None,
    stacktrace: str | None,
    flaky_score: float = 0.0,
    changed_files_hit: bool = False,
    recent_fail_streak: int = 1,
    duration_ms: int = 0,
    avg_duration_ms: float = 0.0,
) -> ErrorFeatures:
    text = f"{error_message or ''}\n{stacktrace or ''}"
    infra_hits = sum(1 for pat in _INFRA_PATTERNS if pat.search(text))
    reg_hits = sum(1 for pat in _REGRESSION_PATTERNS if pat.search(text))
    timing_hits = sum(1 for pat in _TIMING_FLAKY_PATTERNS if pat.search(text))

    ratio = (duration_ms / avg_duration_ms) if (avg_duration_ms > 0 and duration_ms > 0) else 1.0
    return ErrorFeatures(
        flaky_score=max(0.0, min(1.0, flaky_score)),
        infra_signal=min(1.0, infra_hits / 1.0),
        regression_signal=min(1.0, reg_hits / 1.0),
        timing_signal=min(1.0, timing_hits / 1.0),
        changed_files_hit=changed_files_hit,
        recent_fail_streak=max(0, recent_fail_streak),
        latency_spike_ratio=round(ratio, 2),
    )


def _softmax(logits: dict[ErrorClass, float]) -> dict[ErrorClass, float]:
    max_v = max(logits.values())
    exps = {k: math.exp(v - max_v) for k, v in logits.items()}
    total = sum(exps.values()) or 1.0
    return {k: round(v / total, 4) for k, v in exps.items()}


def classify_failure(features: ErrorFeatures) -> ClassificationResult:
    """Classify a CI failure into code_regression, flaky, or infra_env."""
    reasons: list[str] = []

    infra_logit = 0.2
    flaky_logit = 0.2
    reg_logit = 0.5

    if features.infra_signal > 0:
        infra_logit += 3.8 * features.infra_signal
        reasons.append("Matched infrastructure/network/OOM error signature")

    if features.flaky_score >= 0.70:
        flaky_logit += 3.4
        reasons.append(f"High historical flaky score ({features.flaky_score:.2f})")
    elif features.flaky_score >= 0.30:
        flaky_logit += 1.6
        reasons.append(f"Moderate historical flaky score ({features.flaky_score:.2f})")

    if features.timing_signal > 0 and features.regression_signal == 0:
        flaky_logit += 1.4
        reasons.append("Timing/selector timeout signature without code assertion error")

    if features.latency_spike_ratio >= 3.0 and features.regression_signal == 0:
        flaky_logit += 0.8
        infra_logit += 0.6
        reasons.append(f"Latency spike {features.latency_spike_ratio:.1f}x above baseline")

    if features.regression_signal > 0:
        reg_logit += 2.6 * features.regression_signal
        reasons.append("Deterministic code/assertion exception detected")

    if features.changed_files_hit:
        reg_logit += 1.8
        reasons.append("Test covers files modified in this PR diff")

    if features.recent_fail_streak >= 3 and features.flaky_score < 0.30:
        reg_logit += 1.2
        reasons.append(f"Consecutive failure streak ({features.recent_fail_streak})")

    probs = _softmax(
        {
            "code_regression": reg_logit,
            "flaky": flaky_logit,
            "infra_env": infra_logit,
        }
    )
    label: ErrorClass = max(probs, key=lambda k: probs[k])
    confidence = probs[label]

    action_map: dict[ErrorClass, RecommendedAction] = {
        "infra_env": "retry_once",
        "flaky": "propose_quarantine",
        "code_regression": "trigger_sandbox_self_healing",
    }

    if not reasons:
        reasons.append("Default classification based on failure signals")

    return ClassificationResult(
        label=label,
        confidence=confidence,
        probabilities=probs,
        recommended_action=action_map[label],
        reasons=reasons,
    )
