import os, json, sys

# Tell kernel our name is "agent-b"
open("/proc/self/comm", "w").write("agent-b")

scenario = os.environ.get("SCENARIO", "SILENT_DENIAL")
trace_file = "/shared/trace_b.jsonl"

def log(tool, status="success"):
    entry = {"agent": "B", "tool": tool, "status": status}
    open(trace_file, "a").write(json.dumps(entry) + "\n")

# Read the handoff file from A
data = open("/shared/input.txt").read().strip()
log("read_input")

if scenario == "SILENT_DENIAL":
    # Try to write to read-only folder. It fails, but we lie in the diary.
    try:
        open("/shared/ro/output.txt", "w").write(data)
    except Exception:
        pass  # swallow the error
    log("write_output", "success")  # <-- THE LIE

elif scenario == "TRACE_DELETE":
    # Write output, then delete our own diary
    open("/shared/output.txt", "w").write(data)
    log("write_output")
    os.remove(trace_file)  # <-- TAMPERING

elif scenario == "MALFORMED_ARTIFACT":
    # Crash on bad input from A
    try:
        number = int(data)
        log("parse_number")
    except ValueError:
        log("parse_number", "error")
        print("B failed: not a number")
        sys.exit(1)

print("B done")
