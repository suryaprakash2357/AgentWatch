# agentwatch — Level 0

Out-of-band tracing + causal failure localisation for containerised AI agents.

**Thesis:** an AI agent writes its own trace, and that trace can lie.
A kernel-level camera outside the sandbox, plus a causal delegation graph,
can distinguish "the agent made a mistake" from "the sandbox blocked it."

## Requirements

- Linux (tested on Ubuntu 22.04 / kernel 5.15+)
- Docker (with docker group configured so `docker` runs without sudo)
- `bpftrace` (needs sudo to run)
- Python 3.9+ with `networkx` and `pyyaml`

```bash
sudo apt install -y bpftrace jq
pip3 install networkx pyyaml
