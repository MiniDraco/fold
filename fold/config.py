"""Central configuration. Everything is overridable via FOLD_* environment variables."""
from __future__ import annotations

import os
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# --- Storage -------------------------------------------------------------------
DB_PATH = Path(_env("FOLD_DB", "fold.db")).resolve()

# --- Coordinator network -------------------------------------------------------
COORDINATOR_URL = _env("FOLD_COORDINATOR", "http://127.0.0.1:8000")
HOST = _env("FOLD_HOST", "127.0.0.1")
PORT = _env_int("FOLD_PORT", 8000)

# --- Economy -------------------------------------------------------------------
# New accounts get a small welcome grant so they can try ONE prompt before they
# must earn. The contribute-to-consume rule kicks in after that.
WELCOME_GAS = _env_int("FOLD_WELCOME_GAS", 200)
# Protocol fee skimmed from each job's reward (burned). Keeps requester cost >
# node reward so gas is mildly deflationary and spam costs something real.
PROTOCOL_FEE_RATE = _env_float("FOLD_FEE_RATE", 0.10)
# Flat gas charged per job on top of token cost, to price the fixed overhead.
BASE_JOB_GAS = _env_int("FOLD_BASE_JOB_GAS", 5)

# --- Verification / trust ------------------------------------------------------
# Probability a claim is answered with a honeypot probe instead of a real job.
HONEYPOT_RATE = _env_float("FOLD_HONEYPOT_RATE", 0.15)
# Until a node has completed this many probes, EVERY claim is a probe (warmup).
HONEYPOT_WARMUP = _env_int("FOLD_HONEYPOT_WARMUP", 3)
# Reputation EMA smoothing factor (higher = more weight on recent probes).
REPUTATION_ALPHA = _env_float("FOLD_REP_ALPHA", 0.25)
# Starting reputation for a new node.
REPUTATION_START = _env_float("FOLD_REP_START", 0.5)
# A node must be at/above this reputation for its real-job results to pay out
# immediately. Below it, the result is accepted but payout is withheld.
TRUST_THRESHOLD = _env_float("FOLD_TRUST_THRESHOLD", 0.6)
# Reward (gas) paid for a passed honeypot probe, from the protocol faucet.
PROBE_REWARD = _env_int("FOLD_PROBE_REWARD", 3)

# --- Job lifecycle -------------------------------------------------------------
# Seconds a claimed job may be held before it is requeued for another node.
LEASE_SECONDS = _env_int("FOLD_LEASE_SECONDS", 120)
