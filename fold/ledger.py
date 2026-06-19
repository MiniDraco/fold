"""Gas accounting. Every balance change goes through here and is audited.

All functions assume they are called inside a `db.tx()` transaction so that a
job's settlement (debit requester / credit node / burn fee) is atomic.
"""
from __future__ import annotations

import sqlite3

from . import config


class InsufficientGas(Exception):
    """Raised when an account cannot cover a charge."""


def _record(c: sqlite3.Connection, account_id: str | None, job_id: str | None,
            delta: int, reason: str) -> None:
    c.execute(
        "INSERT INTO ledger(account_id, job_id, delta, reason, at) "
        "VALUES (?,?,?,?, unixepoch('subsec'))",
        (account_id, job_id, delta, reason),
    )


def balance(c: sqlite3.Connection, account_id: str) -> int:
    row = c.execute(
        "SELECT gas_balance FROM accounts WHERE account_id=?", (account_id,)
    ).fetchone()
    return int(row["gas_balance"]) if row else 0


def credit(c: sqlite3.Connection, account_id: str, amount: int, reason: str,
           job_id: str | None = None) -> None:
    if amount <= 0:
        return
    c.execute(
        "UPDATE accounts SET gas_balance = gas_balance + ? WHERE account_id=?",
        (amount, account_id),
    )
    _record(c, account_id, job_id, amount, reason)


def debit(c: sqlite3.Connection, account_id: str, amount: int, reason: str,
          job_id: str | None = None) -> None:
    """Subtract gas, refusing to go negative."""
    if amount <= 0:
        return
    bal = balance(c, account_id)
    if bal < amount:
        raise InsufficientGas(f"have {bal} gas, need {amount}")
    c.execute(
        "UPDATE accounts SET gas_balance = gas_balance - ? WHERE account_id=?",
        (amount, account_id),
    )
    _record(c, account_id, job_id, -amount, reason)


def estimate_cost(model, prompt: str, max_tokens: int) -> int:
    """Up-front price for a job. ~4 chars/token heuristic for the input; output is
    priced at its ceiling (max_tokens) and the unused remainder is refunded on
    completion. Plus a flat base fee for fixed overhead."""
    input_tokens = max(1, len(prompt) // 4)
    cost = config.BASE_JOB_GAS
    cost += (input_tokens * model.gas_per_1k_input + 999) // 1000
    cost += (max_tokens * model.gas_per_1k_output + 999) // 1000
    return cost


def settle_real_job(c: sqlite3.Connection, *, job_id: str, requester_id: str,
                    node_account_id: str, escrow: int, output_tokens: int,
                    model) -> int:
    """Charge the requester for actual output used, refund the rest, pay the node
    minus the protocol fee. Returns the node's reward."""
    actual = config.BASE_JOB_GAS
    actual += (max(1, len(_prompt(c, job_id)) // 4) * model.gas_per_1k_input + 999) // 1000
    actual += (output_tokens * model.gas_per_1k_output + 999) // 1000
    actual = min(actual, escrow)

    refund = escrow - actual
    if refund > 0:
        credit(c, requester_id, refund, "job_refund", job_id)

    fee = round(actual * config.PROTOCOL_FEE_RATE)
    reward = actual - fee
    if reward > 0:
        credit(c, node_account_id, reward, "job_reward", job_id)
    if fee > 0:
        _record(c, None, job_id, -fee, "protocol_fee_burn")
    return reward


def _prompt(c: sqlite3.Connection, job_id: str) -> str:
    row = c.execute("SELECT prompt FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    return row["prompt"] if row else ""
