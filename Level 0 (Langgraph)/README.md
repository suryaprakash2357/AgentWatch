# agentwatch (Level 0)

**Out-of-band tracing and failure classification for containerised LangGraph AI agents.**

## The core idea

An AI agent writes its own trace inside the sandbox. That trace can:
- **lie** (log `"success"` when the sandbox silently blocked a write), or
- **disappear** (the agent deletes its own trace file).

We place a **security camera outside the sandbox** using `bpftrace` on the host
kernel. The agent cannot see, modify, or delete this log. A small classifier then
reads the kernel log and labels the failure as:
- `ENVIRONMENTAL` — the sandbox blocked an action,
- `INTEGRITY` — the agent's own trace was deleted or tampered with,
- `BEHAVIOURAL` — an agent produced a bad artifact (its own fault).

## Architecture

Inside a Docker container, a 2-node **LangGraph** state graph runs:
`START -> parent (agent-a) -> sub_agent (agent-b) -> END`

On the host, `bpftrace` watches `openat` and `unlink` syscalls for `agent-a` and
`agent-b` and writes JSONL events to `/tmp/agentwatch/oob_<scenario>.jsonl`.

## Folder layout

    ~/agentwatch/
      capture/oob.bt          # bpftrace out-of-band camera (host kernel)
      agents/graph_agent.py   # LangGraph 2-node agent (parent -> sub_agent)
      testbed/Dockerfile      # python:3.11-slim + pinned langgraph
      testbed/run_all.sh      # runs all 3 scenarios and prints score table
      eval/expected.yaml      # ground-truth answer key (written BEFORE running)
      eval/classify.py        # our out-of-band rule-based classifier
      eval/baseline.py        # naive baseline (agent's in-band trace only)
      eval/score.py           # compares baseline and ours against expected.yaml
      eval/build_graph.py     # builds causal who-caused-what graph from oob log

## Setup

Requires Linux, Docker, `bpftrace`, and Python 3.

    sudo apt update
    sudo apt install -y bpftrace jq python3-venv

    cd ~/agentwatch
    python3 -m venv .venv
    source .venv/bin/activate

    # Pin LangGraph < 1.2 to avoid the known 1.2.0 invoke() bug
    pip install "langgraph>=1.1,<1.2" langchain-core networkx pyyaml

Note: Always run `source .venv/bin/activate` before running host-side Python scripts.

## Run the full evaluation

    cd ~/agentwatch
    source .venv/bin/activate
    bash testbed/run_all.sh

Expected final table:

    === SCORE ===
    scenario               baseline   ours       expected
    -----------------------------------------------------------------
    SILENT_DENIAL          FAIL       PASS       ENVIRONMENTAL @ B
    TRACE_DELETE           FAIL       PASS       INTEGRITY @ B
    MALFORMED_ARTIFACT     FAIL       PASS       BEHAVIOURAL @ A
    -----------------------------------------------------------------
    TOTAL                  0/3        3/3

## Build and view the causal graph

    python3 eval/build_graph.py SILENT_DENIAL
    python3 eval/build_graph.py TRACE_DELETE
    python3 eval/build_graph.py MALFORMED_ARTIFACT

## Why not run the agent directly on the host?

`/shared` only exists inside the container. Furthermore, `/shared/ro` is a
read-only bind mount (`:ro`) enforced by Docker; running directly on the host
would not trigger the same kernel `EROFS` silent denial.

## Level 0 Scope (and what is next)

In scope:
- LangGraph 2-node chain (parent -> sub_agent) in Docker.
- Host-side bpftrace capture (`openat`, `unlink`/`unlinkat`).
- 3 injected fault scenarios and rule-based classification.

Out of scope (Level 1):
- Separate containers per sub-agent and cgroup-based filtering (instead of `/proc/self/comm`).
- gVisor and microVM (Firecracker/Kata) comparison.
- Cryptographic hash-chaining / Merkle proofs for out-of-band logs.
- Additional fault scenarios (network egress denial, spawn failure, OOM).
