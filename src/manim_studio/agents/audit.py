"""Read only this run's rollout; never search conversation contents globally."""
from __future__ import annotations

import json
from pathlib import Path

from .contracts import RunnerError
from .store import digest, safe_id


def rollout_events(auth_home: str, thread_id: str) -> tuple[Path, list[dict]]:
    thread_id = safe_id(thread_id)
    candidates = list((Path(auth_home) / "sessions").glob(f"*/*/*/*{thread_id}.jsonl"))
    if len(candidates) != 1:
        raise RunnerError("policy_unverified", "This client does not expose a unique local rollout for policy verification")
    try:
        events = [json.loads(line) for line in candidates[0].read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as exc:
        raise RunnerError("policy_unverified", "Local rollout is incomplete or unreadable") from exc
    return candidates[0], events


def audit_run(record: dict, prompt: str) -> dict:
    path, events = rollout_events(record["auth_home"], record["thread_id"])
    wanted = record.get("audit", {}).get("turn_id")
    contexts = [event["payload"] for event in events if event.get("type") == "turn_context"
                and (wanted is None or event["payload"].get("turn_id") == wanted)]
    if not contexts:
        raise RunnerError("policy_unverified", "No effective turn policy is visible in the rollout")
    context = contexts[-1]
    if (context.get("approval_policy") != "never" or context.get("sandbox_policy", {}).get("type") != "read-only"
            or context.get("model") != record["policy"]["model"] or context.get("effort") != record["policy"]["reasoning"]):
        raise RunnerError("policy_unverified", "Actual turn policy/model differs from the requested execution policy")
    if context.get("multi_agent_version") != "disabled":
        raise RunnerError("policy_unverified", "Nested agents are not disabled in this rollout")
    metadata = [event["payload"] for event in events if event.get("type") == "session_meta"]
    if not metadata or metadata[0].get("model_provider") != "openai":
        raise RunnerError("policy_unverified", "Cannot verify the intended model provider")
    texts = []
    start = max(i for i, event in enumerate(events) if event.get("type") == "turn_context"
                and event["payload"].get("turn_id") == context.get("turn_id"))
    end = next((i for i in range(start + 1, len(events)) if events[i].get("type") == "turn_context"), len(events))
    for event in events[start:end]:
        payload = event.get("payload", {})
        if event.get("type") == "response_item" and payload.get("role") == "user":
            texts.extend(part.get("text", "") for part in payload.get("content", []) if isinstance(part, dict))
    if prompt not in texts:
        raise RunnerError("policy_unverified", "Submitted input packet was not found in the actual thread rollout")
    return {"verified": True, "source": "local-rollout:turn_context+response_item", "rollout_path": str(path),
            "turn_id": context.get("turn_id"), "approval_policy": context["approval_policy"],
            "sandbox": context["sandbox_policy"], "model": context["model"], "reasoning": context.get("effort"),
            "input_packet_found": True, "user_input_hashes": [digest(text) for text in texts],
            "input_visibility": "partial", "filesystem_isolation": False}


def usage_evidence(record: dict) -> dict:
    """Compare JSONL counters with the exact turn's rollout, including its baseline."""
    _, events = rollout_events(record["auth_home"], record["thread_id"])
    turn_id = record.get("audit", {}).get("turn_id")
    starts = [i for i, event in enumerate(events) if event.get("type") == "turn_context"
              and (turn_id is None or event["payload"].get("turn_id") == turn_id)]
    if not starts:
        raise RunnerError("usage_unverified", "No matching turn context for usage")
    start = starts[-1]
    end = next((i for i in range(start + 1, len(events)) if events[i].get("type") == "turn_context"), len(events))

    def snapshots(section):
        return [event["payload"]["info"] for event in section
                if event.get("type") == "event_msg" and event.get("payload", {}).get("type") == "token_count"
                and isinstance(event["payload"].get("info"), dict)]

    before, current = snapshots(events[:start]), snapshots(events[start:end])
    if not current:
        raise RunnerError("usage_unverified", "No usage snapshot for this turn")
    previous_turn = any(event.get("type") == "turn_context" for event in events[:start])
    return {"total": current[-1].get("total_token_usage"), "last": current[-1].get("last_token_usage"),
            "baseline": before[-1].get("total_token_usage") if before else (None if previous_turn else "new-thread-zero"),
            "reasoning_in_output": current[-1].get("last_usage_includes_reasoning"),
            "source": "local-rollout:token_count", "turn_id": events[start]["payload"].get("turn_id")}
