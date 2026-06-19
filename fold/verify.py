"""Honeypot checking and reputation maintenance — the Phase-1 trust layer."""
from __future__ import annotations

import re
import sqlite3

from . import config


def check_honeypot(check_type: str, expected: str, output: str) -> bool:
    """Deterministic, cheap verification of a probe answer."""
    got = output.strip().lower()
    exp = expected.strip().lower()
    if check_type == "exact":
        return got == exp
    if check_type == "contains":
        # Normalize away punctuation/whitespace so "391." or "3 9 1" still counts.
        norm = re.sub(r"[^a-z0-9]", "", got)
        return re.sub(r"[^a-z0-9]", "", exp) in norm
    if check_type == "regex":
        return re.search(expected, output, re.IGNORECASE) is not None
    return False


def update_reputation(c: sqlite3.Connection, node_id: str, passed: bool) -> float:
    """Exponential moving average of probe pass-rate. Returns new reputation."""
    row = c.execute(
        "SELECT reputation, probes_done FROM nodes WHERE node_id=?", (node_id,)
    ).fetchone()
    rep = row["reputation"] if row else config.REPUTATION_START
    a = config.REPUTATION_ALPHA
    rep = (1 - a) * rep + a * (1.0 if passed else 0.0)
    rep = max(0.0, min(1.0, rep))
    c.execute(
        "UPDATE nodes SET reputation=?, probes_done=probes_done+1 WHERE node_id=?",
        (rep, node_id),
    )
    return rep


def is_trusted(reputation: float) -> bool:
    return reputation >= config.TRUST_THRESHOLD


def should_probe(probes_done: int) -> bool:
    """Whether the next claim from a node should be a honeypot. Always probe during
    warmup; afterwards probe at the configured random rate.

    Randomness is drawn here rather than passed in so callers stay simple."""
    import random

    if probes_done < config.HONEYPOT_WARMUP:
        return True
    return random.random() < config.HONEYPOT_RATE
