"""Consent-scoped workflow evidence in the existing research ledger/archive.

No model calls, thread scans or implicit research activation. Observations are
idempotent; missing counters are never converted to zero.
"""
from __future__ import annotations

from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
from uuid import uuid4

from manim_studio.agents.store import digest, now, read_json, safe_id, write_json
from manim_studio.research import ResearchLog, _json
from manim_studio.research_artifacts import ResearchArtifacts
from manim_studio.research_sessions import ResearchSessionError, session_row


def fail(code):
    raise ResearchSessionError(code)


def epoch(db, session):
    enabled = db.execute("SELECT value FROM config WHERE key='enabled'").fetchone()
    row = session_row(db, session)
    if not enabled or enabled[0] != "true" or row["state"] != "active":
        return None
    global_epoch = db.execute("SELECT value FROM config WHERE key='capture_epoch'").fetchone()
    return [global_epoch[0] if global_epoch else "0", row["capture_epoch"]]


def operator_coverage(root, session, thread):
    log = ResearchLog(root)
    if not log.database.exists():
        return {"verified": False, "reason": "database_missing"}
    with log.connection() as db:
        source = db.execute("SELECT * FROM research_sources WHERE session_id=? AND thread_id=?", (session, thread)).fetchone()
        current = session_row(db, session)
        global_epoch = db.execute("SELECT value FROM config WHERE key='capture_epoch'").fetchone()
        expected_epoch = (global_epoch[0] if global_epoch else "0") + ":" + str(current["capture_epoch"])
        kinds = set()
        for row in db.execute("SELECT type,payload FROM events WHERE session_id=? AND type IN ('prompt.recorded','model.responded')", (session,)):
            p = json.loads(row["payload"])
            if (p.get("source", {}).get("thread_id") == thread and p.get("research_epoch") == current["capture_epoch"]
                    and p.get("source_epoch") == expected_epoch):
                kinds.add(row["type"])
        return {"verified": bool(source and kinds == {"prompt.recorded", "model.responded"}),
                "thread_id": thread, "epoch": current["capture_epoch"], "observed_kinds": sorted(kinds)}


class WorkflowResearch:
    def __init__(self, root):
        self.log = ResearchLog(root)
        self.archive = ResearchArtifacts(root)

    def prepare(self, state, store, *, session_id, expected_revision, consent, operator_thread_id=None,
                experiment=None, required=True, command_id):
        if consent is not True:
            fail("research_consent_required")
        if not self.log.database.exists():
            fail("session_not_found")
        if not Path(state["project_root"]).resolve().is_relative_to(self.log.root):
            fail("research_scope_mismatch")
        binding_id = "binding-" + digest([str(Path(store).resolve()), state["workflow_id"], command_id])[:28]
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT payload FROM workflow_bindings WHERE id=?", (binding_id,)).fetchone()
            requested = {"session_id": session_id, "store": str(Path(store).resolve()), "workflow_id": state["workflow_id"],
                         "workflow_project_root": state["project_root"],
                         "operator_thread_id": operator_thread_id, "experiment": experiment or {}, "required": required}
            if prior:
                binding = json.loads(prior[0])
                if binding["request_hash"] != digest(requested):
                    fail("research_binding_conflict")
                return binding
            row = session_row(db, session_id)
            if row["revision"] != expected_revision:
                fail("stale_revision")
            current = epoch(db, session_id)
            if current is None:
                fail("research_epoch_closed")
            for r in db.execute("SELECT payload FROM workflow_bindings"):
                other = json.loads(r[0])
                if other["workflow_id"] == state["workflow_id"] and other["store"] == requested["store"] and other["status"] in {"prepared", "active"}:
                    fail("research_binding_conflict")
            binding = {"binding_id": binding_id, "status": "prepared", "project_id": state["project_id"],
                       "research_project_id": db.execute("SELECT value FROM config WHERE key='project_id'").fetchone()[0],
                       "root": str(self.log.root), "epoch": current, "first_sequence": len(state["events"]) + 1,
                       "prepared_generation": state["generation"], "consent": True, "created_at": now(),
                       "request_hash": digest(requested), "prior_editions": list(state["editions"]),
                       "baseline_refs": deepcopy(list(state["approved_refs"].values())),
                       "baseline_edition": state["current_edition"], **requested}
            db.execute("INSERT INTO workflow_bindings VALUES (?,?,?)", (binding_id, session_id, _json(binding)))
            self.log._event(db, "workflow.binding.prepared", session_id, binding)
            return binding

    def activate(self, binding):
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM workflow_bindings WHERE id=?", (binding["binding_id"],)).fetchone()
            if not row:
                fail("research_binding_missing")
            stored = json.loads(row[0])
            if stored["status"] == "closed":
                fail("research_epoch_closed")
            if stored["status"] == "prepared":
                if epoch(db, stored["session_id"]) != stored["epoch"]:
                    fail("research_epoch_closed")
                stored["status"] = "active"
                db.execute("UPDATE workflow_bindings SET payload=? WHERE id=?", (_json(stored), stored["binding_id"]))
                self.log._event(db, "workflow.binding.activated", stored["session_id"], stored)
            return stored

    def close(self, binding_id):
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = self._binding(db, binding_id)
            from manim_studio.research_workflow_coverage import read_boundary
            binding['end_boundary'] = read_boundary(binding)
            binding["status"] = "closed"
            db.execute("UPDATE workflow_bindings SET payload=? WHERE id=?", (_json(binding), binding_id))
            self.log._event(db, "workflow.binding.closed", binding["session_id"], {"binding_id": binding_id})

    def _binding(self, db, binding_id):
        row = db.execute("SELECT payload FROM workflow_bindings WHERE id=?", (binding_id,)).fetchone()
        if not row:
            fail("research_binding_missing")
        return json.loads(row[0])

    def permit(self, binding_id, expected_epoch=None):
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = self._binding(db, binding_id)
            current = epoch(db, binding["session_id"])
            if binding["status"] != "active" or current is None or (expected_epoch and expected_epoch != current):
                return None
            permit = {"id": uuid4().hex, "kind": "permit", "binding_id": binding_id, "epoch": current,
                      "timestamp": now()}
            db.execute("INSERT INTO workflow_records VALUES (?,?,?)", (permit["id"], binding["session_id"], _json(permit)))
            return permit

    def seal(self, binding_id, identity, payload, permit):
        """Durable outbox entry for exact bytes, before the workflow CAS commit.

        A seal alone is not a committed transition. Only a controller holding the
        matching committed event may acknowledge it, even after epoch closure.
        """
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = self._binding(db, binding_id)
            if not permit or binding["status"] != "active" or epoch(db, binding["session_id"]) != permit["epoch"]:
                return None
            granted = db.execute("SELECT payload FROM workflow_records WHERE id=?", (permit["id"],)).fetchone()
            if not granted or json.loads(granted[0]) != permit or permit["binding_id"] != binding_id:
                fail("research_permit_invalid")
            sid = "seal-" + digest([binding_id, identity, payload])
            seal = {"kind": "sealed-transition", "binding_id": binding_id, "identity": identity,
                    "epoch": permit["epoch"], "data": deepcopy(payload), "fingerprint": digest(payload)}
            db.execute("INSERT OR IGNORE INTO workflow_records VALUES (?,?,?)", (sid, binding["session_id"], _json(seal)))
            return sid

    def deliver_sealed(self, binding_id, seal_id, committed_event):
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = self._binding(db, binding_id)
            row = db.execute("SELECT payload FROM workflow_records WHERE id=? AND session_id=?", (seal_id, binding["session_id"])).fetchone()
            if not row:
                fail("research_seal_missing")
            sealed = json.loads(row[0])
            if (sealed["binding_id"] != binding_id or sealed["kind"] != "sealed-transition"
                    or sealed["data"] != committed_event or sealed["fingerprint"] != digest(committed_event)):
                fail("research_seal_mismatch")
            oid = "observation-" + digest([binding_id, sealed["identity"]])
            prior = db.execute("SELECT payload FROM workflow_records WHERE id=?", (oid,)).fetchone()
            if prior:
                value = json.loads(prior[0])
                if value["data"] != committed_event:
                    fail("workflow_observation_conflict")
                return value
            value = {**sealed, "kind": "transition", "observed_at": now(), "sealed_id": seal_id}
            value["event_id"] = self.log._event(db, "workflow.transition", binding["session_id"], value,
                                               actor="human" if committed_event.get("actor") == "user" else "system")
            db.execute("INSERT INTO workflow_records VALUES (?,?,?)", (oid, binding["session_id"], _json(value)))
            return value

    def reconcile_sealed(self, binding, state):
        """Closed bindings remain recoverable after unbind/rebind. The durable
        event body proves commit; a prepared seal alone never does.
        """
        with self.log.connection() as db:
            seals = [(r[0], json.loads(r[1])) for r in db.execute(
                "SELECT id,payload FROM workflow_records WHERE session_id=?", (binding["session_id"],))]
        events = {e["id"]: e for e in state.get("events", [])
                  if (e.get("capture") or {}).get("binding_id") == binding["binding_id"]}
        for seal_id, value in seals:
            if value.get("kind") == "sealed-transition" and value.get("binding_id") == binding["binding_id"]:
                event = events.get(value["identity"])
                if event is not None and event == value["data"]:
                    self.deliver_sealed(binding["binding_id"], seal_id, event)

    def observe(self, binding_id, identity, kind, payload, *, content=None, name=None, permit=None, omission=None):
        """Seal this exact observation; callers may deliver a sealed event later.

        Content is written during the transaction that verifies the epoch, not
        imported from a live file after its collection boundary has closed.
        """
        with self.log.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = self._binding(db, binding_id)
            if binding["status"] != "active":
                return None
            current = epoch(db, binding["session_id"])
            if permit is None or current != permit.get("epoch"):
                return None
            granted = db.execute("SELECT payload FROM workflow_records WHERE id=? AND session_id=?",
                                 (permit["id"], binding["session_id"])).fetchone()
            if not granted or json.loads(granted[0]) != permit or permit["binding_id"] != binding_id:
                fail("research_permit_invalid")
            oid = "observation-" + digest([binding_id, identity])
            source_checksum = hashlib.sha256(content).hexdigest() if content is not None else (omission or {}).get("source_checksum")
            fingerprint = digest([kind, payload, source_checksum])
            prior = db.execute("SELECT payload FROM workflow_records WHERE id=?", (oid,)).fetchone()
            if prior:
                value = json.loads(prior[0])
                if value["fingerprint"] != fingerprint:
                    if kind not in {"usage", "run-content"} or value["kind"] != kind:
                        fail("workflow_observation_conflict")
                    # Preserve usage conflicts and successive worker output
                    # snapshots without overwriting the original evidence.
                    oid = "observation-" + digest([binding_id, identity, fingerprint])
                    prior = db.execute("SELECT payload FROM workflow_records WHERE id=?", (oid,)).fetchone()
            if prior:
                value = json.loads(prior[0])
                artifact = db.execute("SELECT payload FROM research_artifacts WHERE id=?",
                                      ((value.get("content") or {}).get("artifact_id"),)).fetchone()
                status = json.loads(artifact[0])["status"] if artifact else None
                if content is None or status in (None, "retained", "purged"):
                    if value.get("content") and status:
                        value["content"]["status"] = status
                    return value
            value = {"kind": kind, "binding_id": binding_id, "identity": identity, "epoch": current,
                     "fingerprint": fingerprint, "data": deepcopy(payload), "observed_at": now()}
            if content is not None or omission:
                policy = self.archive.policy(db, binding["session_id"])["values"]
                limit = policy["video_bytes"] if kind == "media" else policy["log_bytes"] if kind == "stream" else policy["file_bytes"]
                artifact = self.archive.retain(db, binding["session_id"], name or kind, "workflow-evidence",
                    content=content if content is not None and len(content) <= limit else None,
                    reason=(omission or {}).get("reason") or ("omitted_file_limit" if content is not None and len(content) > limit else None),
                    binding_id=binding_id)
                value["content"] = {"artifact_id": artifact["artifact_id"], "sha256": artifact["sha256"],
                                    "size": artifact["size"], "status": artifact["status"], "reason": artifact.get("reason")}
            event_id = self.log._event(db, "workflow." + kind, binding["session_id"], value,
                                      actor="human" if payload.get("actor") == "user" else "system")
            value["event_id"] = event_id
            db.execute("INSERT OR REPLACE INTO workflow_records VALUES (?,?,?)", (oid, binding["session_id"], _json(value)))
            return value

    def file(self, binding, identity, kind, path, *, links=None, expected_epoch=None):
        path = Path(path)
        with self.log.connection() as db:
            policy = self.archive.policy(db, binding["session_id"])["values"]
        limit = policy["video_bytes"] if kind == "media" else policy["log_bytes"] if kind == "stream" else policy["file_bytes"]
        p = self.permit(binding["binding_id"], expected_epoch)
        if not p:
            return None
        size = path.stat().st_size
        if size > limit:
            hashed = hashlib.sha256()
            with path.open("rb") as stream:
                while chunk := stream.read(65536):
                    hashed.update(chunk)
            return self.observe(binding["binding_id"], identity, kind, links or {}, permit=p, name=path.name,
                                omission={"reason": "omitted_file_limit", "size": size, "source_checksum": hashed.hexdigest()})
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        return self.observe(binding["binding_id"], identity, kind, links or {}, permit=p, name=path.name, content=raw)

    def content(self, binding, identity, kind, content, *, name=None, links=None, expected_epoch=None):
        permit = self.permit(binding["binding_id"], expected_epoch)
        return self.observe(binding["binding_id"], identity, kind, links or {}, content=content,
                            name=name, permit=permit) if permit else None

    def lookup(self, binding_id, identity):
        with self.log.connection() as db:
            oid = "observation-" + digest([binding_id, identity])
            row = db.execute("SELECT payload FROM workflow_records WHERE id=?", (oid,)).fetchone()
            value = json.loads(row[0]) if row else None
            if value and value.get("content"):
                artifact = db.execute("SELECT payload FROM research_artifacts WHERE id=?", (value["content"]["artifact_id"],)).fetchone()
                if artifact:
                    value["content"]["status"] = json.loads(artifact[0])["status"]
            return value

    def status(self, binding_id):
        with self.log.connection() as db:
            binding = self._binding(db, binding_id)
            records = [json.loads(r[0]) for r in db.execute("SELECT payload FROM workflow_records WHERE session_id=?", (binding["session_id"],))]
            records = [r for r in records if r.get("binding_id") == binding_id and r["kind"] != "permit"]
            for record in records:
                content = record.get('content')
                if content:
                    item = db.execute('SELECT payload FROM research_artifacts WHERE id=?', (content['artifact_id'],)).fetchone()
                    if item:
                        content['status'] = json.loads(item[0])['status']
            omitted = [r["identity"] for r in records if r.get("content", {}).get("status") not in (None, "retained")]
            active = epoch(db, binding["session_id"]) is not None and binding["status"] == "active"
        operator = (operator_coverage(self.log.root, binding["session_id"], binding["operator_thread_id"])
                    if binding["operator_thread_id"] else {"verified": False, "reason": "operator_not_in_scope"})
        from manim_studio.research_workflow_coverage import coverage, boundary_records, read_boundary
        boundary = read_boundary(binding) if active else binding.get('end_boundary', {'binding_id': binding_id, 'boundary': 'unavailable'})
        capture = coverage(boundary_records([{'payload': r} for r in records], [boundary]),
                           boundaries=[boundary], bindings=[binding])
        return {"binding_id": binding_id, "status": binding["status"], "collecting": active,
                "observations": len(records), "omitted": omitted, "operator": operator,
                "content_ready": active and not omitted and (not binding["operator_thread_id"] or operator["verified"]),
                "coverage": capture['coverage'], "capture_coverage": capture,
                "required": binding["required"]}

    def quality(self, binding_id, report, *, command_id):
        from math import isfinite
        if not isinstance(report, dict) or set(report) - {"report_id", "revision", "scale_id", "scale_version", "value", "ref", "note", "timing_ref"}:
            fail("invalid_quality_report")
        for key in ("report_id", "scale_id"):
            safe_id(report.get(key, ""))
        if type(report.get("revision")) is not int or report["revision"] < 1:
            fail("invalid_quality_report")
        if type(report.get("scale_version")) is not int or report["scale_version"] < 1:
            fail("invalid_quality_report")
        if type(report.get("value")) not in (int, float) or not isfinite(report["value"]):
            fail("invalid_quality_report")
        p = self.permit(binding_id)
        if not p:
            fail("research_epoch_closed")
        with self.log.connection() as db:
            binding = self._binding(db, binding_id)
            timing_ref = report.get("timing_ref")
            if timing_ref is not None and (not isinstance(timing_ref, str) or not any(
                db.execute(f"SELECT 1 FROM {table} WHERE id=? AND session_id=?", (timing_ref, binding["session_id"])).fetchone()
                for table in ("timing_intervals", "timing_reports"))):
                fail("invalid_timing_ref")
            prior = [json.loads(r[0]) for r in db.execute("SELECT payload FROM workflow_records WHERE session_id=?", (binding["session_id"],))]
            versions = [r["data"]["report"]["revision"] for r in prior if r.get("kind") == "quality"
                        and r["binding_id"] == binding_id and r["data"]["report"]["report_id"] == report["report_id"]]
            if versions and report["revision"] not in versions and report["revision"] != max(versions) + 1:
                fail("stale_revision")
            if not versions and report["revision"] != 1:
                fail("stale_revision")
        return self.observe(binding_id, "quality:" + report["report_id"] + ":" + str(report["revision"]),
                            "quality", {"actor": "user", "report": report}, permit=p)


class RunObserver:
    """Optional observer enabled only by an exact controller registration."""
    def __init__(self, store, record):
        registration = Path(store) / "research-requests" / (safe_id(record["request_id"]) + ".json")
        self.context = read_json(registration) if registration.is_file() else None
        if self.context:
            request = read_json(Path(store) / "runs" / record["run_id"] / "request.json")
            keys = ("project_id", "task_id", "role", "input_packet", "output_schema", "policy", "request_id", "schema_version")
            if (self.context["binding"]["store"] != str(Path(store).resolve())
                    or self.context["binding"]["project_id"] != record["project_id"]
                    or digest({k: request[k] for k in keys}) != self.context["request_hash"]):
                fail("research_scope_mismatch")
        self.record = record
        self.sequence = 0
        self.last_durable = 0
        self.error = None
        self.research = WorkflowResearch(self.context["root"]) if self.context else None
        if self.context:
            p = self.research.permit(self.context['binding']['binding_id'], self.context['epoch'])
            if p:
                self.research.observe(self.context['binding']['binding_id'], 'registered:' + record['run_id'], 'expected-request',
                    {'request_id': record['request_id'], 'run_id': record['run_id'], 'phase': 'registered',
                     'role': record['role'], 'task_id': record['task_id'], 'stage': self.context.get('stage'),
                     'scene_id': self.context.get('scene_id'), 'case_id': self.context.get('case_id')}, permit=p)

    def event(self, raw):
        if not self.context:
            return
        self.sequence += 1
        try:
            binding = self.context["binding"]
            result = self.research.content(binding, f"{self.record['run_id']}:stream:{self.sequence}", "stream", raw,
                name=f"run-{self.record['run_id']}-event-{self.sequence}.jsonl",
                links={"run_id": self.record["run_id"], "request_id": self.record["request_id"],
                       "sequence": self.sequence, "role": self.record["role"], "task_id": self.record["task_id"]},
                expected_epoch=self.context["epoch"])
            if result and result.get("content", {}).get("status") == "retained":
                self.last_durable = self.sequence
            else:
                self.error = "collection_boundary_or_content_missing"
        except Exception as exc:
            self.error = getattr(exc, "code", "archive_failed")

    def finish(self, directory, record):
        if not self.context:
            return
        try:
            binding = self.context["binding"]
            for name in ("candidate-output.json", "result.json", "stderr.log"):
                path = Path(directory) / name
                if path.is_file():
                    retained = self.research.file(binding, f"{record['run_id']}:{name}", "run-content", path,
                        links={"run_id": record["run_id"]}, expected_epoch=self.context["epoch"])
                    if not retained or retained.get("content", {}).get("status") != "retained":
                        self.error = self.error or "run_content_missing"
            permit = self.research.permit(binding["binding_id"], self.context["epoch"])
            record['research_capture'] = {'last_sequence': self.sequence, 'last_durable_sequence': self.last_durable,
                                          'error': self.error}
            if permit:
                self.research.observe(binding["binding_id"], f"{record['run_id']}:usage", "usage",
                    usage_record(record, self.context, self.error), permit=permit)
            else:
                self.error = self.error or "collection_boundary"
        except Exception as exc:
            self.error = getattr(exc, "code", "archive_failed")
        record["research_capture"] = {"binding_id": self.context["binding"]["binding_id"],
                                      "last_sequence": self.sequence, "error": self.error,
                                      "last_durable_sequence": self.last_durable,
                                      "expected_epoch": self.context["epoch"]}


USAGE_FIELDS = ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens", "reasoning_tokens")


def usage_record(record, context, archive_error=None):
    return {"run_id": record["run_id"], "task_id": record["task_id"], "role": record["role"],
            "thread_id": record.get("thread_id"), "status": record.get("status"), "usage": record.get("usage"),
            "case_id": context.get("case_id"), "scene_id": context.get("scene_id"), "stage": context.get("stage"),
            "request_id": context.get("request_id"), "archive_error": archive_error,
            "error_code": (record.get("error") or {}).get("code"),
            "stream": ({k: record['research_capture'].get(k) for k in
                ('last_sequence', 'last_durable_sequence', 'error')} if record.get('research_capture') else None)}


def summarize_workflow_v2(records):
    observations = [r["payload"] for r in records if r["payload"].get("kind") == "usage"]
    by_run = {}
    for obs in observations:
        data = obs["data"]
        key = (obs["binding_id"], data["run_id"])
        prior = by_run.get(key)
        if prior and (prior.get("conflict") or prior["data"] != data):
            by_run[key] = {**obs, "conflict": True}
        else:
            by_run[key] = obs
    groups = {}
    for obs in by_run.values():
        data = obs["data"]
        # One accounting unit; grouping dimensions do not duplicate total usage.
        key = (data.get("role", "unknown"), data.get("scene_id") or "shared", data.get("case_id"))
        group = groups.setdefault(key, {"role": key[0], "stage": data.get("stage"), "scene_id": key[1], "case_id": key[2], "runs": [],
                                       "usage": {f: {"known_sum": 0, "known_count": 0, "missing_count": 0} for f in USAGE_FIELDS}})
        group["runs"].append(data["run_id"])
        usage = data.get("usage") or {}
        for field in USAGE_FIELDS:
            value = usage.get(field)
            counter = group["usage"][field]
            if type(value) is int and value >= 0 and not obs.get("conflict"):
                counter["known_sum"] += value
                counter["known_count"] += 1
            else:
                counter["missing_count"] += 1
    for group in groups.values():
        for value in group["usage"].values():
            value["expected_count"] = len(group["runs"])
            value["total"] = value["known_sum"] if not value["missing_count"] else None
    quality = []
    for row in records:
        p = row["payload"]
        if p.get("kind") == "quality":
            quality.append({k: v for k, v in p["data"]["report"].items() if k not in {"note"}})
    renders = {}
    for row in records:
        p = row["payload"]
        if p.get("kind") == "render" and p["data"].get("operation") == "render_scene":
            renders[(p["binding_id"], p["data"]["render_id"])] = p["data"]
    failures = {}
    for obs in by_run.values():
        code = obs["data"].get("error_code")
        if code:
            failures[code] = failures.get(code, 0) + 1
    cases = {}
    for row in records:
        p = row["payload"]
        if p.get("kind") == "transition":
            event = p["data"]
            value = event.get("payload", {})
            cid = value.get("case_id")
            if cid and event["sequence"] >= cases.get(cid, {}).get("sequence", 0):
                route = value.get("route") or {}
                cases[cid] = {"case_id": cid, "sequence": event["sequence"], "state": value.get("case_state"),
                              "outcome": value.get("outcome"), "stage": route.get("stage"), "rework_kind": route.get("rework_kind")}
    return {"aggregation_version": 2, "groups": list(groups.values()), "run_count": len(by_run), "quality_reports": quality,
            "revision_cases": list(cases.values()),
            "render_attempts": list(renders.values()), "model_failures": failures,
            "coverage": "partial" if any(g["usage"][f]["missing_count"] for g in groups.values() for f in USAGE_FIELDS) else "observed"}


def summarize_workflow(records, *, boundaries=None, bindings=None):
    from manim_studio.research_workflow_coverage import coverage, with_missing_usage, boundary_records
    records = boundary_records(records, boundaries)
    result = summarize_workflow_v2(with_missing_usage(records))
    report = coverage(records, boundaries=boundaries, bindings=bindings)
    result.update(aggregation_version=3, coverage=report["coverage"], capture_coverage=report)
    return result


def export_members(data, full, aggregation_version=3):
    """Derived solely from the pinned SQLite snapshot; never read live stores."""
    from manim_studio.research_export import metadata
    bindings = data["projections"].get("workflow_bindings", [])
    records = data["projections"].get("workflow_records", [])
    selected = deepcopy([r for r in records if r["payload"].get("kind") != "permit"])
    artifacts = {r['id']: r['payload'] for r in data['projections']['research_artifacts']}
    for row in selected:
        content = row['payload'].get('content')
        if content and content['artifact_id'] in artifacts:
            content['status'] = artifacts[content['artifact_id']]['status']
    summary = (summarize_workflow_v2(selected) if aggregation_version == 2 else
               summarize_workflow(selected, boundaries=data.get('workflow_boundaries'), bindings=bindings))
    from manim_studio.research_time import summarize as summarize_time
    intervals = [r['payload'] for r in data['projections']['timing_intervals']]
    reports = [r['payload'] for r in data['projections']['timing_reports']]
    replaced = {r.get('replaces_interval_id') for r in reports if not r.get('voided')}
    scopes = {json.dumps(r.get('workflow_scope'), sort_keys=True) for r in intervals + reports}
    summary['human_time'] = []
    for scope in sorted(scopes):
        chosen_intervals = [i for i in intervals if json.dumps(i.get('workflow_scope'), sort_keys=True) == scope
                            and i['interval_id'] not in replaced]
        chosen_reports = [r for r in reports if json.dumps(r.get('workflow_scope'), sort_keys=True) == scope]
        summary['human_time'].append({'scope': json.loads(scope) or 'unallocated',
            'measurements': summarize_time(chosen_intervals, chosen_reports, [])})
    summary['global_time_warnings'] = summarize_time(intervals, reports, data['events'])['warnings']
    visible = selected if full else [{**r, "payload": metadata(r["payload"])} for r in selected]
    transitions = [r for r in visible if r["payload"].get("kind") == "transition"]
    cases = [r for r in transitions if r["payload"].get("data", {}).get("payload", {}).get("case_id")]
    inventory = [r for r in visible if r["payload"].get("content")]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["role", "scene_id", "case_id", "field", "known_sum", "known_count", "missing_count", "expected_count"])
    for group in summary["groups"]:
        for field, counts in group["usage"].items():
            # IDs supplied by users are not emitted into spreadsheet formulas.
            safe = lambda x: "id:" + str(x) if str(x).startswith(("=", "+", "-", "@")) else str(x or "")
            writer.writerow([safe(group["role"]), safe(group["scene_id"]), safe(group["case_id"]), field,
                             counts["known_sum"], counts["known_count"], counts["missing_count"], counts["expected_count"]])
    review = ["# Workflow research review", "", "This archive contains historical and draft evidence, not a delivery approval.", ""]
    for row in inventory:
        content = row["payload"]["content"]
        sha = content.get("sha256")
        p = row['payload']
        info = p.get('data', {})
        label = f"{p['kind']} | {info.get('kind', info.get('edition_id', info.get('run_id', (info.get('ref') or {}).get('artifact_id', row['id']))))}"
        import html
        label = html.escape(label).replace('[', '\\[').replace(']', '\\]').replace('\n', ' ')
        review.append(f"- [{label}](../content/sha256/{sha})" if full and sha and content.get("status") == "retained" else f"- {label}: content unavailable in this export")
    json_bytes = lambda value: _json(value).encode("utf-8")
    lines = lambda values: b"".join(json_bytes(v) + b"\n" for v in values)
    return {"workflow/manifest.json": json_bytes({"workflow_schema_version": 1,
                "snapshot_seq": data["snapshot_seq"], "bindings": bindings if full else [metadata(r["payload"]) for r in bindings]}),
            "workflow/events.jsonl": lines(transitions), "workflow/cases.jsonl": lines(cases),
            "workflow/editions.jsonl": lines([r for r in visible if r['payload'].get('kind') == 'edition']),
            "workflow/runs.jsonl": lines([r for r in visible if r["payload"].get("kind") == "usage"]),
            "workflow/content-inventory.json": json_bytes(inventory),
            "workflow/coverage.json": json_bytes({**summary.get('capture_coverage', {}), "coverage": summary["coverage"],
                "mode": "full" if full else "metadata",
                "missing_content": [r["id"] for r in inventory if r["payload"]["content"]["status"] != "retained"]}),
            "workflow/review.md": "\n".join(review).encode("utf-8"),
            "summaries/workflow.json": json_bytes(summary), "summaries/workflow.csv": stream.getvalue().encode("utf-8")}
