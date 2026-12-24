# agentwatch (Level 0)

**Out-of-band tracing and failure classification for containerised AI agents.**

## The short idea

An AI agent writes its own trace (diary) inside its sandbox. That diary can:
- **lie** (say "success" when the sandbox silently blocked a write), or
- **disappear** (the agent deletes it).

We put a **camera outside the sandbox** using `bpftrace` on the host kernel.
The agent cannot see or delete this log. Then a small Python classifier reads
the camera log and labels the failure as:
- `ENVIRONMENTAL` — the sandbox blocked an action,
- `INTEGRITY` — the agent's own trace was deleted/tampered with,
- `BEHAVIOURAL` — an agent produced a bad artifact (its own fault).

## Folder layout

    ~/agentwatch/
      capture/oob.bt          # bpftrace camera (host side)
      agents/agent_a.py       # parent agent (writes input.txt)
      agents/agent_b.py       # sub-agent (three fault modes)
      testbed/Dockerfile      # python:3.11-slim container
      testbed/run_all.sh      # runs all 3 scenarios and prints score
      eval/expected.yaml      # ground truth answer key (written FIRST)
      eval/classify.py        # our out-of-band classifier
      eval/baseline.py        # naive classifier (agent trace only)
      eval/score.py           # compares both against expected.yaml
      eval/build_graph.py     # prints causal who-caused-what graph

## Setup

Requires Linux, Docker, `bpftrace`, Python 3 with `networkx` and `pyyaml`.

    sudo apt update
    sudo apt install -y bpftrace jq python3-venv
    python3 -m venv .venv
    source .venv/bin/activate
    pip install networkx pyyaml

Remember to run `source .venv/bin/activate` every new terminal session.

## Run the whole evaluation

    cd ~/agentwatch
    bash testbed/run_all.sh

Expected final table:

    scenario               baseline   ours       expected
    -----------------------------------------------------------------
    SILENT_DENIAL          FAIL       PASS       ENVIRONMENTAL @ B
    TRACE_DELETE           FAIL       PASS       INTEGRITY @ B
    MALFORMED_ARTIFACT     FAIL       PASS       BEHAVIOURAL @ A
    -----------------------------------------------------------------
    TOTAL                  0/3        3/3

## Run a single scenario manually

    # start camera
    sudo bpftrace capture/oob.bt > /tmp/agentwatch/oob_SILENT_DENIAL.jsonl &

    # run A then B
    docker run --rm -e SCENARIO=SILENT_DENIAL \
      -v "$PWD/shared:/shared" \
      -v "$PWD/shared/ro:/shared/ro:ro" \
      -v "$PWD/agents:/agents:ro" \
      agentwatch python3 /agents/agent_a.py

    docker run --rm -e SCENARIO=SILENT_DENIAL \
      -v "$PWD/shared:/shared" \
      -v "$PWD/shared/ro:/shared/ro:ro" \
      -v "$PWD/agents:/agents:ro" \
      agentwatch python3 /agents/agent_b.py

    # stop camera
    sudo pkill -INT -x bpftrace

    # classify
    python3 eval/classify.py SILENT_DENIAL

## Build the causal graph

    python3 eval/build_graph.py SILENT_DENIAL
    python3 eval/build_graph.py TRACE_DELETE

## Scope (what is NOT in Level 0)

- Plain Docker only (no gVisor / microVM comparison yet).
- Two agents only (A -> B), not long chains.
- Three injected fault scenarios.
- Rule-based classifier (no LLM judge yet).
- Assumes host kernel and Docker daemon are trusted.
