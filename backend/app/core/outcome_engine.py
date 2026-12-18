"""Hybrid Outcome Classification Engine: deterministic rules + optional LLM + human review queue."""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from app.schemas import IndustryConfigSchema, OutcomeClass


@dataclass
class ClassificationResult:
    outcome: OutcomeClass
    method: str  # rules | llm | fallback
    confidence: float
    needs_review: bool
    evidence: Dict[str, Any]


def _extract_signals(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract normalized signals from transaction events for rule evaluation."""
    event_types: List[str] = []
    prompts_or_queries: List[str] = []
    flags: List[str] = []
    has_response = False
    response_count = 0

    for ev in events:
        etype = str(ev.get("event_type", "")).lower()
        event_types.append(etype)
        payload = ev.get("payload") or {}

        if etype in {"ai_response", "agent_response", "response", "decision", "fulfillment"}:
            has_response = True
            response_count += 1

        for key in ("query", "prompt", "message", "intent", "action"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                prompts_or_queries.append(val.strip().lower())

        for key in ("outcome_hint", "status", "flag", "result"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                flags.append(val.strip().lower())

        if payload.get("error") or payload.get("exception"):
            flags.append("error")

    repeat_counts = Counter(prompts_or_queries)
    max_repeats = max(repeat_counts.values(), default=0)

    return {
        "event_types": event_types,
        "flags": flags,
        "max_repeats": max_repeats,
        "repeat_counts": dict(repeat_counts),
        "has_response": has_response,
        "response_count": response_count,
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
    """Classify a transaction into one of the five canonical outcomes using configured rules."""
    rules = config.rules
    signals = _extract_signals(events)
    meta = transaction_metadata or {}
    meta_hint = str(meta.get("outcome_hint", "")).lower().strip()
    all_flags = set(signals["flags"])
    if meta_hint:
        all_flags.add(meta_hint)
    event_types = set(signals["event_types"])

    # 1. Errored: explicit error/exception/timeout events or flags
    if event_types.intersection(set(rules.error_event_types)) or "error" in all_flags or "errored" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.ERRORED,
            method="rules",
            confidence=0.96,
            needs_review=False,
            evidence={"matched_rule": "error_event_or_flag", "signals": signals},
        )

    # 2. Looped: repeated identical queries/intents >= configured threshold or explicit looped flag
    if signals["max_repeats"] >= rules.max_repeated_responses or "looped" in all_flags or "loop_detected" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.LOOPED,
            method="rules",
            confidence=0.94,
            needs_review=False,
            evidence={
                "matched_rule": "max_repeated_responses",
                "threshold": rules.max_repeated_responses,
                "max_repeats": signals["max_repeats"],
                "signals": signals,
            },
        )

    # 3. Wrong: explicit wrong/incorrect/rejected/misrouted signals
    if all_flags.intersection(set(rules.wrong_flags)) or "wrong" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.WRONG,
            method="rules",
            confidence=0.92,
            needs_review=False,
            evidence={"matched_rule": "wrong_outcome_flag", "flags": sorted(all_flags), "signals": signals},
        )

    # 4. No answer: no response produced or explicit abandoned/no_answer flag
    if all_flags.intersection(set(rules.no_answer_flags)) or (signals["event_count"] > 0 and not signals["has_response"] and not all_flags.intersection(set(rules.success_flags))):
        return ClassificationResult(
            outcome=OutcomeClass.NO_ANSWER,
            method="rules",
            confidence=0.88,
            needs_review=False,
            evidence={"matched_rule": "no_response_or_abandoned", "signals": signals},
        )

    # 5. Success: explicit success flag or healthy response without errors/loops
    if all_flags.intersection(set(rules.success_flags)) or "success" in all_flags:
        return ClassificationResult(
            outcome=OutcomeClass.SUCCESS,
            method="rules",
            confidence=0.95,
            needs_review=False,
            evidence={"matched_rule": "success_flag", "flags": sorted(all_flags), "signals": signals},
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
