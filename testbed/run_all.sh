#!/bin/bash
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p /tmp/agentwatch "$ROOT/shared/ro"

docker build -t agentwatch "$ROOT/testbed" >/dev/null

for scenario in SILENT_DENIAL TRACE_DELETE MALFORMED_ARTIFACT; do
    echo "=== $scenario ==="

    # clean shared folder
    rm -f "$ROOT/shared"/*.jsonl "$ROOT/shared"/*.txt "$ROOT/shared/ro"/* 2>/dev/null

    # start camera
    sudo pkill -x bpftrace 2>/dev/null
    sleep 0.5
    sudo bpftrace "$ROOT/capture/oob.bt" > "/tmp/agentwatch/oob_${scenario}.jsonl" 2>/dev/null &
    sleep 3

    # run agent A then B
    for agent in agent_a.py agent_b.py; do
        docker run --rm \
            -e SCENARIO="$scenario" \
            -v "$ROOT/shared:/shared" \
            -v "$ROOT/shared/ro:/shared/ro:ro" \
            -v "$ROOT/agents:/agents:ro" \
            agentwatch python3 "/agents/$agent"
    done

    # stop camera
    sudo pkill -INT -x bpftrace 2>/dev/null
    sleep 1

    # judge this scenario right now (before shared gets wiped)
    python3 "$ROOT/eval/classify.py" "$scenario"
    python3 "$ROOT/eval/baseline.py" "$scenario"
    echo ""
done

echo "=== SCORE ==="
python3 "$ROOT/eval/score.py"
