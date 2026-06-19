"""Shared wire types between coordinator, node, and CLI."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    queued = "queued"        # waiting in the pool
    claimed = "claimed"      # leased to a node, awaiting result
    verified = "verified"    # completed and accepted; gas settled
    withheld = "withheld"    # completed but payout withheld (low-trust node)
    rejected = "rejected"    # failed verification (honeypot miss)
    failed = "failed"        # node reported an execution error
    expired = "expired"      # lease elapsed, requeued


class ModelInfo(BaseModel):
    id: str                          # public id, e.g. "llama3.2:1b"
    name: str                        # human label
    ollama_name: str                 # tag passed to Ollama
    context: int                     # context window (tokens)
    gas_per_1k_input: int            # pricing
    gas_per_1k_output: int
    description: str = ""


# --- Accounts ------------------------------------------------------------------
class AccountView(BaseModel):
    account_id: str
    gas_balance: int
    reputation: float                # best reputation across this account's nodes
    jobs_done: int                   # verified jobs this account's nodes completed


class NewAccount(AccountView):
    api_key: str                     # returned ONCE at creation


# --- Requester side ------------------------------------------------------------
class JobSubmit(BaseModel):
    model: str
    prompt: str = Field(min_length=1)
    max_tokens: int = Field(default=256, ge=1, le=4096)


class JobView(BaseModel):
    id: str
    model: str
    status: JobStatus
    prompt: str
    output: str | None = None
    gas_cost: int                    # gas the requester paid (escrowed)
    reward: int | None = None        # gas the node earned (None until settled)
    created_at: float
    completed_at: float | None = None


# --- Node side -----------------------------------------------------------------
class NodeRegister(BaseModel):
    name: str
    model: str                       # which model id this node serves
    runner: str = "ollama"           # "ollama" | "mock"


class NodeView(BaseModel):
    node_id: str
    name: str
    model: str
    reputation: float
    probes_done: int
    jobs_done: int


class ClaimedJob(BaseModel):
    """What a node receives. It is NOT told whether this is a honeypot probe."""
    job_id: str
    model: str
    prompt: str
    max_tokens: int


class ResultSubmit(BaseModel):
    output: str
    output_tokens: int = 0
    ms: int = 0                      # wall-clock the node spent


class ResultAck(BaseModel):
    status: JobStatus
    reward: int                      # gas credited for this job (0 if none)
    reputation: float                # node's reputation after this result
    note: str = ""
