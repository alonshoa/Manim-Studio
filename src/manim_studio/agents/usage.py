"""One authoritative usage source; missing is never silently converted to zero."""
from __future__ import annotations

from .store import digest


FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")


def _canonical(raw):
    raw = raw or {}
    return {field: raw.get("reasoning_output_tokens" if field == "reasoning_tokens" else field) for field in FIELDS}


def account_usage(events: list[dict], record: dict, *, complete: bool) -> dict:
    """Never assume exec's terminal counters are per-invocation on resume."""
    if record.get("offline_fixture"):
        return normalize_usage(events, complete=complete, version=record["client_version"])
    from .audit import usage_evidence
    from .contracts import RunnerError
    evidence = None
    scope = "unknown"
    baseline = None
    completed = [event["usage"] for event in events if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict)]
    if completed and record.get("thread_id"):
        try:
            evidence = usage_evidence(record)
        except (RunnerError, OSError, ValueError):
            pass
        if evidence:
            actual = _canonical(completed[-1])
            if actual == _canonical(evidence["total"]):
                scope = "thread"
                baseline = ({field: 0 for field in FIELDS} if evidence["baseline"] == "new-thread-zero"
                            else _canonical(evidence["baseline"]))
            elif actual == _canonical(evidence["last"]):
                scope = "turn"
    result = normalize_usage(events, complete=complete, version=record["client_version"], scope=scope, baseline=baseline)
    result["provenance"]["scope_evidence"] = evidence
    result["reasoning_is_output_subset"] = evidence.get("reasoning_in_output") if evidence else None
    return result


def normalize_usage(events: list[dict], *, complete: bool, version: str,
                    scope: str = "turn", baseline: dict | None = None) -> dict:
    samples = {}
    positions = []
    ambiguous = False
    for position, event in enumerate(events, 1):
        if event.get("type") != "turn.completed" or not isinstance(event.get("usage"), dict):
            continue
        # One exec invocation submits one turn. Duplicate updates replace, never add.
        key = event.get("turn_id") or "invocation-turn"
        if key in samples and digest(samples[key]) != digest(event["usage"]):
            ambiguous = True
        samples[key] = event["usage"]
        positions.append(position)
    values = {field: None for field in FIELDS}
    missing = {field: "not_exposed" for field in FIELDS}
    valid = bool(samples) and not ambiguous and len(samples) == 1
    if valid:
        raw = next(iter(samples.values()))
        for field in FIELDS:
            key = "reasoning_output_tokens" if field == "reasoning_tokens" else field
            value = raw.get(key)
            if type(value) is int and value >= 0:
                values[field] = value
                missing.pop(field, None)
        if scope == "thread":
            for field in FIELDS:
                before = (baseline or {}).get(field)
                after = values[field]
                if type(before) is int and before >= 0 and after is not None and after >= before:
                    values[field] = after - before
                else:
                    values[field] = None
                    missing[field] = "baseline_missing_or_counter_reset"
        elif scope != "turn":
            valid = False
    if not valid:
        values = {field: None for field in FIELDS}
        missing = {field: "unknown_semantics" if samples else "not_exposed" for field in FIELDS}
    total, cached = values["input_tokens"], values["cached_input_tokens"]
    uncached = total - cached if total is not None and cached is not None and total >= cached else None
    if total is not None and cached is not None and cached > total:
        missing["uncached_input_tokens"] = "inconsistent_counters"
    elif uncached is None:
        missing["uncached_input_tokens"] = "not_exposed"
    return {**values, "uncached_input_tokens": uncached, "missing": missing,
            "coverage": "complete" if complete and valid and all(values[f] is not None for f in FIELDS[:3]) else "partial",
            "reasoning_is_output_subset": True, "quota_observation": None,
            "provenance": {"source": "exec-jsonl:turn.completed", "positions": positions,
                           "scope": scope, "client_version": version, "adapter_version": 1,
                           "provider_replay_visibility": "partial"}}
