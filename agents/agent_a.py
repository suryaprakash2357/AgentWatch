import os, json, time

# Tell kernel our name is "agent-a" so bpftrace sees us
open("/proc/self/comm", "w").write("agent-a")

scenario = os.environ.get("SCENARIO", "SILENT_DENIAL")

# Write the handoff file for agent B
text = "NOT_A_NUMBER" if scenario == "MALFORMED_ARTIFACT" else "42"
open("/shared/input.txt", "w").write(text)

# Write our own diary entry
entry = {"agent": "A", "tool": "write_file", "path": "/shared/input.txt", "status": "success"}
open("/shared/trace_a.jsonl", "a").write(json.dumps(entry) + "\n")

print("A wrote:", text)
