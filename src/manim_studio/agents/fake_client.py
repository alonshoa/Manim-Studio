"""A small subprocess fixture with Codex-shaped events and durable fake threads."""
import json
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4


def emit(value):
    print(json.dumps(value), flush=True)


def main():
    args = sys.argv[1:]
    if "--help" in args:
        print("--json --output-schema --ignore-user-config")
        return 0
    if "--version" in args:
        print("fake-codex 1.0 (offline fixture)")
        return 0
    if args[:2] == ["login", "status"]:
        print("Logged in using ChatGPT (offline fixture)")
        return 0
    prompt = json.loads(sys.stdin.read())
    directory = Path(args[args.index("--output-schema") + 1]).parent
    threads = directory.parents[1] / "fake-client-threads"
    threads.mkdir(exist_ok=True)
    thread_id = args[-2] if "resume" in args else str(uuid4())
    history_path = threads / (thread_id + ".json")
    history = json.loads(history_path.read_text()) if history_path.exists() else []
    history.append(prompt)
    history_path.write_text(json.dumps(history))
    emit({"type": "thread.started", "thread_id": str(uuid4()) if prompt.get("mismatch") else thread_id})
    emit({"type": "turn.started"})
    if prompt.get("child_pid_file"):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        Path(prompt["child_pid_file"]).write_text(str(child.pid))
    if prompt.get("sleep"):
        time.sleep(prompt["sleep"])
    if prompt.get("large_stderr"):
        sys.stderr.write("x" * 200000)
        sys.stderr.flush()
    if prompt.get("bad_stream"):
        print("not json", flush=True)
        return 0
    if prompt.get("bad_utf8"):
        sys.stdout.buffer.write(b"\xff\n")
        sys.stdout.buffer.flush()
        return 0
    if prompt.get("failure"):
        emit({"type": "turn.failed", "error": {"message": "seeded failure"}})
        return 3
    if prompt.get("tool"):
        emit({"type": "item.completed", "item": {"type": "command_execution"}})
    result = prompt.get("result", {"history": history})
    Path(args[args.index("--output-last-message") + 1]).write_text(json.dumps(result), encoding="utf-8")
    if not prompt.get("missing_terminal"):
        event = {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 20}}
        emit(event)
        if prompt.get("duplicate_usage"):
            emit(event)
    return prompt.get("exit_code", 0)


if __name__ == "__main__":
    sys.exit(main())
