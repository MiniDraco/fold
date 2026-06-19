# Fold

**A volunteer distributed network for LLM inference, powered by earned compute credit ("gas").**

Fold lets people run AI prompts against a swarm of volunteer-operated nodes instead of a
central GPU farm. The twist is the economy: you don't *buy* compute, you *earn* it.

> **Contribute-to-consume.** To spend gas (submit a prompt), you first earn gas by running a
> node and processing other people's jobs. Gas is credit for inference — never cash — which
> is what makes the incentive layer safe to ship without solving trustless crypto-economics.

This is **Phase 1**: a centralized coordinator dispatching whole *tasks* to volunteer nodes
running small local models, with honeypot-based reputation. It deliberately favors patient /
batch throughput over interactive latency, per the feasibility research in `docs/RESEARCH.md`.

## Why this shape (and not "Folding@home for LLMs")

Splitting a *single* inference across the public internet is interconnect-bound and slow.
What *does* work is distributing whole independent **tasks** to nodes that each run a complete
small model locally. Fold is a job queue for agents, not a model-sharding system. See
`docs/ARCHITECTURE.md`.

## Quick start (no GPU required)

```bash
pip install -e .

# 1. Start the coordinator (creates fold.db, seeds models + honeypots)
fold-coordinator
# -> http://127.0.0.1:8000

# 2. In another terminal: create an account, run a node to EARN gas
fold node --name my-rig --model llama3.2:1b --runner mock

# 3. In a third terminal: spend the gas you earned on a prompt
fold submit --model llama3.2:1b "Explain photosynthesis in one sentence."
fold balance
```

With `--runner ollama` the node calls a real local [Ollama](https://ollama.com) model instead
of the mock. Everything else is identical.

## Components

| Component     | What it is                                                            |
|---------------|-----------------------------------------------------------------------|
| `coordinator` | FastAPI server: model registry, gas ledger, job queue, verification.  |
| `node`        | Volunteer worker: claims jobs, runs them locally, earns gas.          |
| `cli`         | Requester tool: create account, submit prompts, check balance.        |

## Status

Phase 1 — runnable end-to-end loop. The trust layer is honeypot reputation; redundant
execution and tokenized value are later phases (see `docs/ROADMAP.md`).

MIT licensed.
