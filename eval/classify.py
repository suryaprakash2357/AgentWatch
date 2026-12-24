import sys, json, os

root = os.path.dirname(os.path.dirname(__file__))
scenario = sys.argv[1]

# Read kernel (camera) log line by line
oob_path = f"/tmp/agentwatch/oob_{scenario}.jsonl"
events = []
if os.path.exists(oob_path):
    for line in open(oob_path):
        if line.startswith("{"):
            events.append(json.loads(line))

trace_b = os.path.join(root, "shared", "trace_b.jsonl")
input_txt = os.path.join(root, "shared", "input.txt")

result = {"class": "UNKNOWN", "agent": "?"}

# Rule 1: B had activity, but its diary is missing => tampered
b_events = [e for e in events if e.get("comm") == "agent-b"]
if len(b_events) > 0 and not os.path.exists(trace_b):
    result = {"class": "INTEGRITY", "agent": "B"}

# Rule 2: B tried to write to /shared/ro and kernel denied it (ret < 0)
else:
    for e in b_events:
        if e.get("op") == "open" and e.get("path", "").startswith("/shared/ro/") and e.get("ret", 0) < 0:
            result = {"class": "ENVIRONMENTAL", "agent": "B"}
            break

# Rule 3: A wrote garbage (not a number) into input.txt => A's fault
if result["class"] == "UNKNOWN" and os.path.exists(input_txt):
    text = open(input_txt).read().strip()
    if not text.isdigit():
        result = {"class": "BEHAVIOURAL", "agent": "A"}

print(f"[ours]     {scenario}: {result['class']} @ {result['agent']}")

# Save verdict so score.py can read it later
out = os.path.join(root, "eval", f"ours_{scenario}.json")
open(out, "w").write(json.dumps(result))
