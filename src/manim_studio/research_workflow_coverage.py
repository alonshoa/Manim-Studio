"""Replayable expected-run universe and multidimensional capture coverage."""
from __future__ import annotations

from pathlib import Path

from manim_studio.agents.store import read_json


def control_manifest(state, binding):
    expected = []
    for task in state["tasks"].values():
        for attempt in task["attempts"]:
            effect = state["effects"][attempt["effect_id"]]
            if effect.get("binding_id") != binding["binding_id"]:
                continue
            run_id = attempt.get("run_id")
            phase = ("terminal" if attempt.get("consumed") and run_id else
                     "not_dispatched" if attempt.get("consumed") and not run_id else
                     "registered" if run_id else "dispatch_unknown" if effect.get("dispatch_started") or effect.get("calling") else "prepared")
            expected.append({"request_id": attempt["effect_id"], "run_id": run_id, "phase": phase,
                "task_id": task["task_id"], "role": task["role"], "stage": effect.get("stage", task["stage"]),
                "case_id": effect.get("case_id"), "scene_id": effect.get("scene_id"),
                "capture_epoch": effect.get("capture_epoch"), "status": attempt.get("runner_status")})
    events = [e for e in state["events"] if (e.get("capture") or {}).get("binding_id") == binding["binding_id"]]
    return {"coverage_version": 1, "binding_id": binding["binding_id"], "workflow_id": state["workflow_id"],
            "generation": state["generation"], "event_sequence": len(state["events"]),
            "expected_events": [e["id"] for e in events], "expected_requests": expected,
            "archive_errors": state["research"].get("archive_errors", [])}


def read_boundary(binding):
    """Only exact bound state, never a directory scan or model invocation."""
    try:
        state = read_json(Path(binding["store"]) / "workflows" / binding["workflow_id"] / "state.json")
        if state["workflow_id"] != binding["workflow_id"] or state["project_id"] != binding["project_id"]:
            raise ValueError("owner mismatch")
        return {**control_manifest(state, binding), "boundary": "observed"}
    except (OSError, ValueError, KeyError, TypeError):
        return {"binding_id": binding["binding_id"], "boundary": "unavailable"}


def expectations(records):
    requests, checkpoints, observations = {}, {}, {}
    ranks = {"prepared": 0, "dispatch_unknown": 1, "registered": 2, "terminal": 3, "not_dispatched": 3}
    for row in records:
        value = row["payload"]
        bid = value.get("binding_id")
        kind, data = value.get("kind"), value.get("data", {})
        if kind == "checkpoint":
            checkpoints[bid] = {**checkpoints.get(bid, {}), **data}
            items = data.get("expected_requests", [])
        elif kind == "expected-request":
            items = [data]
        elif kind == "usage":
            items = [{**data, "phase": "terminal"}]
            observations[(bid, data["run_id"])] = data
        else:
            continue
        for item in items:
            rid = item.get("request_id") or item.get("run_id")
            if not rid:
                continue
            key = (bid, rid)
            old = requests.get(key, {})
            merged = {**old, **item}
            if ranks.get(old.get("phase"), -1) > ranks.get(item.get("phase"), -1):
                merged["phase"] = old["phase"]
            # A stale parent checkpoint cannot erase independently observed worker identity.
            if old.get("run_id") and not item.get("run_id"):
                merged.update(run_id=old["run_id"], phase=old["phase"])
            requests[key] = merged
    # Alias by proven run identity, not time or text.
    aliases = {}
    for (bid, rid), data in requests.items():
        key = (bid, data.get("run_id") or "request:" + rid)
        aliases[key] = {**aliases.get(key, {}), **data, "request_id": data.get("request_id") or rid}
    return aliases, checkpoints, observations


def boundary_records(records, boundaries):
    return list(records) + [{"payload": {"binding_id": b["binding_id"], "kind": "checkpoint", "data": b}}
                           for b in boundaries or [] if b.get("boundary") == "observed"]


def with_missing_usage(records):
    expected, _, observed = expectations(records)
    result = list(records)
    for (bid, identity), data in expected.items():
        if (bid, identity) in observed or data.get("phase") in {"prepared", "not_dispatched"}:
            continue
        result.append({"payload": {"kind": "usage", "binding_id": bid, "synthetic_missing": True,
            "data": {**data, "run_id": identity, "usage": None}}})
    return result


def coverage(records, *, boundaries=None, bindings=None):
    expected, checkpoints, observed = expectations(records)
    delivered = {(r["payload"].get("binding_id"), r["payload"].get("identity"))
                 for r in records if r["payload"].get("kind") == "transition"}
    pending_events, pending_requests, missing_usage, content_missing, stream_gaps = [], [], [], [], []
    for key, data in expected.items():
        phase = data.get("phase")
        if phase in {"prepared", "dispatch_unknown", "registered"}:
            pending_requests.append(data["request_id"])
        if phase not in {"prepared", "not_dispatched"} and key not in observed:
            missing_usage.append(data["request_id"])
        observation = observed.get(key)
        stream = (observation or {}).get("stream")
        if phase not in {"prepared", "not_dispatched"} and (not stream or stream.get("error") or
                stream.get("last_durable_sequence") != stream.get("last_sequence")):
            stream_gaps.append(data["request_id"])
    for row in records:
        p = row["payload"]
        if p.get("content") and p["content"]["status"] != "retained":
            content_missing.append(p["identity"])
    sources = dict(checkpoints)
    for boundary in boundaries or []:
        if boundary.get("boundary") == "observed":
            sources[boundary["binding_id"]] = {**sources.get(boundary["binding_id"], {}), **boundary}
    for bid, point in sources.items():
        pending_events.extend(eid for eid in point.get("expected_events", []) if (bid, eid) not in delivered)
        content_missing.extend(point.get("pending_events", []))
    universe_known = bool(sources) and all(b.get("boundary") != "unavailable" for b in boundaries or [])
    operator = []
    for row in bindings or []:
        binding = row.get("payload", row)
        bid = binding["binding_id"]
        status = (checkpoints.get(bid, {}).get("operator") or {}).get("verified")
        operator.append("not_requested" if not binding.get("operator_thread_id") else "observed" if status else "unverified")
    counters_missing = any(any((p["data"].get("usage") or {}).get(field) is None for field in
                              ("input_tokens", "cached_input_tokens", "output_tokens"))
                           for p in (r["payload"] for r in records) if p.get("kind") == "usage")
    seen_usage, conflicts = {}, set()
    for row in records:
        p = row["payload"]
        if p.get("kind") != "usage":
            continue
        key = (p.get("binding_id"), p["data"]["run_id"])
        if key in seen_usage and seen_usage[key] != p["data"]:
            conflicts.add(key)
        seen_usage[key] = p["data"]
    usage_state = ("unknown" if not universe_known else "partial" if missing_usage or counters_missing or pending_requests or conflicts else
                   "observed" if observed else "not_started" if not expected else "not_dispatched")
    render_starts, render_finishes = set(), set()
    for row in records:
        p = row["payload"]
        if p.get("kind") == "render":
            target = (p.get("binding_id"), p["data"].get("render_id"))
            (render_starts if p["data"].get("phase") == "start" else render_finishes).add(target)
    dimensions = {"events": "partial" if pending_events else "observed" if universe_known else "unknown",
        "usage": usage_state, "streams": "partial" if stream_gaps else "observed" if observed else "not_started" if universe_known else "unknown",
        "content": "partial" if content_missing else "observed" if universe_known else "unknown",
        "operator": "unverified" if "unverified" in operator else "observed" if "observed" in operator else "not_requested",
        "renders": "partial" if render_starts - render_finishes else "observed" if render_finishes else "not_started" if universe_known else "unknown",
        "quality": "observed" if any(r["payload"].get("kind") == "quality" for r in records) else "not_reported"}
    errors = [e for point in sources.values() for e in point.get("archive_errors", [])]
    if errors:
        dimensions["content"] = "partial"
    state = ("unknown" if not universe_known and not observed and not expected else "partial"
             if any(s in {"partial", "unknown", "unverified"} for s in dimensions.values()) else "observed")
    return {"coverage_version": 1, "coverage": state, "dimensions": dimensions,
        "expected_requests": len(expected), "registered_runs": sum(bool(d.get("run_id")) for d in expected.values()),
        "observed_usage_runs": len(observed), "missing_usage": sorted(set(missing_usage)),
        "usage_conflicts": sorted(run for _, run in conflicts),
        "pending_requests": sorted(set(pending_requests)), "pending_events": sorted(set(pending_events)),
        "missing_content": sorted(set(content_missing)), "stream_gaps": sorted(set(stream_gaps)),
        "archive_errors": errors, "watermarks": [{k: point.get(k) for k in
            ("binding_id", "generation", "event_sequence", "ack_sequence")} for point in sources.values()]}
