"""The Fold coordinator HTTP API.

Responsibilities:
  - hand out accounts (with a small welcome grant)
  - price and escrow gas for submitted jobs
  - dispatch jobs to nodes, interleaving honeypot probes
  - verify results, maintain reputation, settle gas

It is deliberately centralized for Phase 1. Decentralizing the coordinator is a
later-phase research problem; shipping this is not.
"""
from __future__ import annotations

import random

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from .. import config, ledger, verify
from ..db import conn, init_db, new_id, now, tx
from ..registry import HONEYPOTS, MODELS_BY_ID, SUPPORTED_MODELS
from ..schemas import (
    AccountView,
    ClaimedJob,
    JobStatus,
    JobSubmit,
    JobView,
    ModelInfo,
    NewAccount,
    NodeRegister,
    NodeView,
    ResultAck,
    ResultSubmit,
)

@asynccontextmanager
async def lifespan(_app: "FastAPI"):
    init_db()
    _seed_honeypots()
    yield


app = FastAPI(title="Fold Coordinator", version="0.1.0", lifespan=lifespan)


def _seed_honeypots() -> None:
    c = conn()
    have = c.execute("SELECT COUNT(*) n FROM honeypots").fetchone()["n"]
    if have:
        return
    with tx() as t:
        for prompt, check_type, answer in HONEYPOTS:
            t.execute(
                "INSERT INTO honeypots(honeypot_id, prompt, check_type, answer, max_tokens) "
                "VALUES (?,?,?,?,?)",
                (new_id("hp"), prompt, check_type, answer, 32),
            )


# --- Auth ----------------------------------------------------------------------
def require_account(authorization: str = Header(default="")) -> dict:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    key = authorization.split(" ", 1)[1].strip()
    row = conn().execute(
        "SELECT * FROM accounts WHERE api_key=?", (key,)
    ).fetchone()
    if not row:
        raise HTTPException(401, "invalid api key")
    return dict(row)


def _account_view(account_id: str) -> AccountView:
    c = conn()
    bal = c.execute(
        "SELECT gas_balance FROM accounts WHERE account_id=?", (account_id,)
    ).fetchone()["gas_balance"]
    agg = c.execute(
        "SELECT COALESCE(MAX(reputation), ?) rep, COALESCE(SUM(jobs_done),0) jobs "
        "FROM nodes WHERE account_id=?",
        (config.REPUTATION_START, account_id),
    ).fetchone()
    return AccountView(
        account_id=account_id,
        gas_balance=int(bal),
        reputation=round(float(agg["rep"]), 3),
        jobs_done=int(agg["jobs"]),
    )


# --- Public / discovery --------------------------------------------------------
@app.get("/")
def root() -> dict:
    return {"service": "fold-coordinator", "version": "0.1.0",
            "models": [m.id for m in SUPPORTED_MODELS]}


@app.get("/models", response_model=list[ModelInfo])
def list_models() -> list[ModelInfo]:
    return SUPPORTED_MODELS


# --- Accounts ------------------------------------------------------------------
@app.post("/accounts", response_model=NewAccount)
def create_account() -> NewAccount:
    account_id = new_id("acct")
    api_key = new_id("key") + new_id("k")[4:]
    with tx() as t:
        # Insert at zero; the ledger credit is the single source of the balance so
        # the audit log always reconciles with gas_balance.
        t.execute(
            "INSERT INTO accounts(account_id, api_key, gas_balance, created_at) "
            "VALUES (?,?,0,?)",
            (account_id, api_key, now()),
        )
        if config.WELCOME_GAS:
            ledger.credit(t, account_id, config.WELCOME_GAS, "welcome_grant")
    v = _account_view(account_id)
    return NewAccount(api_key=api_key, **v.model_dump())


@app.get("/me", response_model=AccountView)
def me(acct: dict = Depends(require_account)) -> AccountView:
    return _account_view(acct["account_id"])


# --- Requester: submit + read jobs --------------------------------------------
@app.post("/jobs", response_model=JobView)
def submit_job(body: JobSubmit, acct: dict = Depends(require_account)) -> JobView:
    model = MODELS_BY_ID.get(body.model)
    if not model:
        raise HTTPException(404, f"unknown model {body.model!r}")
    cost = ledger.estimate_cost(model, body.prompt, body.max_tokens)
    job_id = new_id("job")
    try:
        with tx() as t:
            ledger.debit(t, acct["account_id"], cost, "job_escrow", job_id)
            t.execute(
                "INSERT INTO jobs(job_id, account_id, model, prompt, max_tokens, "
                "status, is_probe, gas_cost, created_at) VALUES (?,?,?,?,?,?,0,?,?)",
                (job_id, acct["account_id"], body.model, body.prompt,
                 body.max_tokens, JobStatus.queued.value, cost, now()),
            )
    except ledger.InsufficientGas as e:
        raise HTTPException(
            402, f"not enough gas ({e}). Run a node to earn gas first.")
    return _job_view(job_id)


@app.get("/jobs/{job_id}", response_model=JobView)
def get_job(job_id: str, acct: dict = Depends(require_account)) -> JobView:
    row = conn().execute(
        "SELECT * FROM jobs WHERE job_id=? AND account_id=?",
        (job_id, acct["account_id"]),
    ).fetchone()
    if not row:
        raise HTTPException(404, "job not found")
    return _job_view(job_id)


def _job_view(job_id: str) -> JobView:
    r = conn().execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    return JobView(
        id=r["job_id"], model=r["model"], status=JobStatus(r["status"]),
        prompt=r["prompt"], output=r["output"], gas_cost=r["gas_cost"],
        reward=r["reward"], created_at=r["created_at"], completed_at=r["completed_at"],
    )


# --- Node: register, claim, submit result -------------------------------------
@app.post("/nodes/register", response_model=NodeView)
def register_node(body: NodeRegister, acct: dict = Depends(require_account)) -> NodeView:
    if body.model not in MODELS_BY_ID:
        raise HTTPException(404, f"unknown model {body.model!r}")
    node_id = new_id("node")
    with tx() as t:
        t.execute(
            "INSERT INTO nodes(node_id, account_id, name, model, runner, reputation, "
            "last_seen, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (node_id, acct["account_id"], body.name, body.model, body.runner,
             config.REPUTATION_START, now(), now()),
        )
    return _node_view(node_id)


def _node_view(node_id: str) -> NodeView:
    r = conn().execute("SELECT * FROM nodes WHERE node_id=?", (node_id,)).fetchone()
    return NodeView(
        node_id=r["node_id"], name=r["name"], model=r["model"],
        reputation=round(r["reputation"], 3), probes_done=r["probes_done"],
        jobs_done=r["jobs_done"],
    )


@app.post("/nodes/{node_id}/claim")
def claim(node_id: str, acct: dict = Depends(require_account)):
    node = conn().execute(
        "SELECT * FROM nodes WHERE node_id=? AND account_id=?",
        (node_id, acct["account_id"]),
    ).fetchone()
    if not node:
        raise HTTPException(404, "node not found")

    _reclaim_expired()

    with tx() as t:
        t.execute("UPDATE nodes SET last_seen=? WHERE node_id=?", (now(), node_id))

        # Decide probe vs real work. Idle nodes (no real job available) still get a
        # probe so they keep earning and stay continuously verified.
        give_probe = verify.should_probe(node["probes_done"])
        job = None
        if not give_probe:
            job = _take_real_job(t, node["model"], node_id)
            if job is None:
                give_probe = True  # nothing to do -> verify instead of idling
        if give_probe:
            job = _make_probe_job(t, node["model"], node_id)

    if job is None:
        return JSONResponse(status_code=204, content=None)
    return ClaimedJob(job_id=job["job_id"], model=job["model"],
                      prompt=job["prompt"], max_tokens=job["max_tokens"])


def _take_real_job(t, model: str, node_id: str):
    row = t.execute(
        "SELECT * FROM jobs WHERE status=? AND is_probe=0 AND model=? "
        "ORDER BY created_at LIMIT 1",
        (JobStatus.queued.value, model),
    ).fetchone()
    if not row:
        return None
    t.execute(
        "UPDATE jobs SET status=?, claimed_by=?, lease_expires=? WHERE job_id=?",
        (JobStatus.claimed.value, node_id, now() + config.LEASE_SECONDS,
         row["job_id"]),
    )
    return row


def _make_probe_job(t, model: str, node_id: str):
    hp = t.execute(
        "SELECT * FROM honeypots ORDER BY RANDOM() LIMIT 1"
    ).fetchone()
    job_id = new_id("job")
    t.execute(
        "INSERT INTO jobs(job_id, account_id, model, prompt, max_tokens, status, "
        "is_probe, honeypot_id, gas_cost, claimed_by, lease_expires, created_at) "
        "VALUES (?,?,?,?,?,?,1,?,0,?,?,?)",
        (job_id, None, model, hp["prompt"], hp["max_tokens"],
         JobStatus.claimed.value, hp["honeypot_id"], node_id,
         now() + config.LEASE_SECONDS, now()),
    )
    return t.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()


def _reclaim_expired() -> None:
    with tx() as t:
        # Real jobs go back in the pool; ephemeral probes are abandoned.
        t.execute(
            "UPDATE jobs SET status=?, claimed_by=NULL, lease_expires=NULL "
            "WHERE status=? AND is_probe=0 AND lease_expires < ?",
            (JobStatus.queued.value, JobStatus.claimed.value, now()),
        )
        t.execute(
            "UPDATE jobs SET status=? WHERE status=? AND is_probe=1 AND lease_expires < ?",
            (JobStatus.expired.value, JobStatus.claimed.value, now()),
        )


@app.post("/jobs/{job_id}/result", response_model=ResultAck)
def submit_result(job_id: str, body: ResultSubmit,
                  acct: dict = Depends(require_account)) -> ResultAck:
    with tx() as t:
        job = t.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "job not found")
        node = t.execute(
            "SELECT * FROM nodes WHERE node_id=? AND account_id=?",
            (job["claimed_by"], acct["account_id"]),
        ).fetchone()
        if not node:
            raise HTTPException(403, "this job is not leased to one of your nodes")
        if job["status"] != JobStatus.claimed.value:
            raise HTTPException(409, f"job is {job['status']}, not claimable")

        if job["is_probe"]:
            return _settle_probe(t, job, node, body)
        return _settle_real(t, job, node, body)


def _settle_probe(t, job, node, body: ResultSubmit) -> ResultAck:
    hp = t.execute(
        "SELECT * FROM honeypots WHERE honeypot_id=?", (job["honeypot_id"],)
    ).fetchone()
    passed = verify.check_honeypot(hp["check_type"], hp["answer"], body.output)
    rep = verify.update_reputation(t, node["node_id"], passed)

    reward = 0
    if passed:
        reward = config.PROBE_REWARD
        ledger.credit(t, node["account_id"], reward, "probe_reward", job["job_id"])
        status = JobStatus.verified
        note = "probe passed"
    else:
        status = JobStatus.rejected
        note = "probe failed — reputation reduced"

    t.execute(
        "UPDATE jobs SET status=?, output=?, reward=?, completed_at=? WHERE job_id=?",
        (status.value, body.output, reward, now(), job["job_id"]),
    )
    return ResultAck(status=status, reward=reward, reputation=round(rep, 3), note=note)


def _settle_real(t, job, node, body: ResultSubmit) -> ResultAck:
    model = MODELS_BY_ID[job["model"]]
    trusted = verify.is_trusted(node["reputation"])

    if trusted:
        reward = ledger.settle_real_job(
            t, job_id=job["job_id"], requester_id=job["account_id"],
            node_account_id=node["account_id"], escrow=job["gas_cost"],
            output_tokens=body.output_tokens, model=model,
        )
        status = JobStatus.verified
        note = "accepted"
    else:
        # Result is stored for the requester, but payout is withheld until the node
        # earns trust through probes. (Warmup means this is rare in practice.)
        reward = 0
        status = JobStatus.withheld
        note = "node below trust threshold; payout withheld"

    t.execute(
        "UPDATE jobs SET status=?, output=?, reward=?, completed_at=? WHERE job_id=?",
        (status.value, body.output, reward, now(), job["job_id"]),
    )
    t.execute(
        "UPDATE nodes SET jobs_done=jobs_done+1 WHERE node_id=?", (node["node_id"],)
    )
    return ResultAck(status=status, reward=reward,
                     reputation=round(node["reputation"], 3), note=note)
