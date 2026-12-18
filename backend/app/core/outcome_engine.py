"""Hybrid Outcome Classification Engine: raw evidence rules + optional LLM + human review queue."""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from app.schemas import IndustryConfigSchema, OutcomeClass

RESPONSE_EVENT_TYPES = {"ai_response", "agent_response", "response", "decision", "fulfillment"}


@dataclass
class ClassificationResult:
    outcome: OutcomeClass
    method: str  # rules | llm | fallback
    confidence: float
    needs_review: bool
    evidence: Dict[str, Any]


def _extract_raw_evidence(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract objective raw operational signals from transaction events."""
    event_types: List[str] = []
    prompts_or_queries: List[str] = []
    flags: List[str] = []
    http_errors: List[int] = []
    has_response = False
    empty_response = False
    response_count = 0
    max_duration = 0.0
    max_retries = 0
    validation_mismatches: List[str] = []
    abandoned = False
    explicit_resolved = False

    for ev in events:
        etype = str(ev.get("event_type", "")).lower()
        event_types.append(etype)
        payload = ev.get("payload") or {}

        if etype in RESPONSE_EVENT_TYPES:
            has_response = True
            response_count += 1
            if "answer" in payload and str(payload.get("answer") or "").strip() == "":
                empty_response = True
            if "response_text" in payload and str(payload.get("response_text") or "").strip() == "":
                empty_response = True

        # HTTP / system status codes
        status_code = payload.get("http_status") or payload.get("status_code")
        if isinstance(status_code, (int, float)) and int(status_code) >= 500:
            http_errors.append(int(status_code))

        if payload.get("error") or payload.get("exception"):
            flags.append("error")

        # Duration / timeout
        dur = payload.get("duration_seconds")
        if isinstance(dur, (int, float)):
            max_duration = max(max_duration, float(dur))

        # Retries
        retries = payload.get("retry_count")
        if isinstance(retries, (int, float)):
            max_retries = max(max_retries, int(retries))

        # Repeated customer queries / intents
        for key in ("query", "prompt", "message", "intent"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                prompts_or_queries.append(val.strip().lower())

        # Objective wrong-outcome evidence
        if payload.get("misrouted") is True or payload.get("correction_requested") is True or payload.get("reopened") is True:
            validation_mismatches.append("misrouted_or_reopened")
        if payload.get("qa_passed") is False:
            validation_mismatches.append("qa_failed")
        if (
            payload.get("expected_action")
            and payload.get("actual_action")
            and payload.get("expected_action") != payload.get("actual_action")
        ):
            validation_mismatches.append(
                f"expected:{payload.get('expected_action')}!=actual:{payload.get('actual_action')}"
            )
        if (
            payload.get("expected_department")
            and payload.get("actual_department")
            and payload.get("expected_department") != payload.get("actual_department")
        ):
            validation_mismatches.append(
                f"expected_dept:{payload.get('expected_department')}!=actual:{payload.get('actual_department')}"
            )

        # Objective abandonment / no-answer evidence
        if payload.get("abandoned") is True or payload.get("unanswered") is True:
            abandoned = True

        # Objective completion evidence
        if (
            payload.get("resolved") is True
            or payload.get("completed") is True
            or payload.get("approved") is True
            or (isinstance(status_code, (int, float)) and 200 <= int(status_code) < 400 and etype in RESPONSE_EVENT_TYPES)
        ):
            explicit_resolved = True

        # Optional secondary string flags
        for key in ("status", "flag", "result", "outcome_hint"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                flags.append(val.strip().lower())

    repeat_counts = Counter(prompts_or_queries)
    max_repeats = max(repeat_counts.values(), default=0)

    return {
        "event_types": event_types,
        "flags": flags,
        "http_errors": http_errors,
        "max_duration": max_duration,
        "max_retries": max_retries,
        "max_repeats": max_repeats,
        "repeat_counts": dict(repeat_counts),
        "validation_mismatches": validation_mismatches,
        "abandoned": abandoned,
        "empty_response": empty_response,
        "has_response": has_response,
        "response_count": response_count,
        "explicit_resolved": explicit_resolved,
        "event_count": len(events),
    }


def _try_groq_classification(
    events: List[Dict[str, Any]],
    config: IndustryConfigSchema,
) -> Optional[ClassificationResult]:
    """Optional Groq LLM semantic classifier for ambiguous transactions when GROQ_API_KEY is set."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None

    summary = [
        {
            "event_type": e.get("event_type"),
            "actor_type": e.get("actor_type"),
            "payload": e.get("payload"),
        }
        for e in events[:15]
    ]
    prompt = (
        f"Classify this {config.industry} transaction into exactly one outcome: "
        "success, wrong, looped, errored, or no_answer.\n"
        f"Events: {json.dumps(summary)}\n"
        'Respond strictly as JSON: {"outcome": "<class>", "confidence": <0.0-1.0>, "reason": "<short>"}'
    )
    try:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "max_tokens": 120,
            },
            timeout=8.0,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        outcome = OutcomeClass(parsed["outcome"])
        confidence = float(parsed.get("confidence", 0.7))
        return ClassificationResult(
            outcome=outcome,
            method="llm",
            confidence=confidence,
            needs_review=confidence < config.rules.min_confidence_for_auto,
            evidence={"llm_reason": parsed.get("reason", ""), "model": os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")},
        )
    except Exception:
        return None


def classify_transaction_outcome(
    events: List[Dict[str, Any]],
    config: IndustryConfigSchema,
    transaction_metadata: Optional[Dict[str, Any]] = None,
) -> ClassificationResult:
    """Classify a transaction from raw operational evidence using configured policy rules."""
    rules = config.rules
    signals = _extract_raw_evidence(events)
    meta = transaction_metadata or {}
    all_flags = set(signals["flags"])
    if isinstance(meta.get("outcome_hint"), str) and meta["outcome_hint"].strip():
        all_flags.add(meta["outcome_hint"].strip().lower())
    event_types = set(signals["event_types"])

    # 1. Errored: HTTP 5xx, error/exception/timeout event, or duration > configured timeout
    if (
        signals["http_errors"]
        or event_types.intersection(set(rules.error_event_types))
        or signals["max_duration"] > float(rules.timeout_seconds)
        or "error" in all_flags
        or "errored" in all_flags
    ):
        return ClassificationResult(
            outcome=OutcomeClass.ERRORED,
            method="rules",
            confidence=0.97,
            needs_review=False,
            evidence={"matched_rule": "raw_error_or_timeout_evidence", "signals": signals},
        )

    # 2. Looped: repeated identical queries/intents or retry count >= configured threshold
    if (
        signals["max_repeats"] >= rules.max_repeated_responses
        or signals["max_retries"] >= rules.max_repeated_responses
        or "looped" in all_flags
        or "loop_detected" in all_flags
    ):
        return ClassificationResult(
            outcome=OutcomeClass.LOOPED,
            method="rules",
            confidence=0.95,
            needs_review=False,
            evidence={
                "matched_rule": "raw_repeat_or_retry_threshold",
                "threshold": rules.max_repeated_responses,
                "max_repeats": signals["max_repeats"],
                "max_retries": signals["max_retries"],
                "signals": signals,
            },
        )

    # 3. Wrong: validation mismatch, misrouting, QA failure, or wrong flags
    if signals["validation_mismatches"] or all_flags.intersection(set(rules.wrong_flags)) or "wrong" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.WRONG,
            method="rules",
            confidence=0.93,
            needs_review=False,
            evidence={
                "matched_rule": "raw_validation_or_misroute_evidence",
                "mismatches": signals["validation_mismatches"],
                "signals": signals,
            },
        )

    # 4. No answer: abandoned, empty response, or no response event produced
    if (
        signals["abandoned"]
        or signals["empty_response"]
        or all_flags.intersection(set(rules.no_answer_flags))
        or (signals["event_count"] > 0 and not signals["has_response"] and not signals["explicit_resolved"])
    ):
        return ClassificationResult(
            outcome=OutcomeClass.NO_ANSWER,
            method="rules",
            confidence=0.90,
            needs_review=False,
            evidence={"matched_rule": "raw_missing_or_abandoned_response", "signals": signals},
        )

    # 5. Success: explicit resolution/HTTP 2xx completion or configured success flags
    if signals["explicit_resolved"] or all_flags.intersection(set(rules.success_flags)) or "success" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.SUCCESS,
            method="rules",
            confidence=0.96,
            needs_review=False,
            evidence={"matched_rule": "raw_completion_evidence", "signals": signals},
        )

    # 6. Ambiguous: try optional Groq LLM, otherwise low-confidence fallback queued for human review
    llm_result = _try_groq_classification(events, config)
    if llm_result is not None:
        return llm_result

    fallback_outcome = OutcomeClass.SUCCESS if signals["has_response"] else OutcomeClass.NO_ANSWER
    confidence = 0.60
    return ClassificationResult(
        outcome=fallback_outcome,
        method="fallback",
        confidence=confidence,
        needs_review=confidence < rules.min_confidence_for_auto,
        evidence={"matched_rule": "ambiguous_fallback_queued_for_review", "signals": signals},
    )
