"""End-to-end exercise of the contribute-to-consume loop, in-process."""
import pytest
from fastapi.testclient import TestClient

from fold.coordinator.app import app
from fold.node.runner import MockRunner

runner = MockRunner()


@pytest.fixture
def client():
    # `with` triggers the lifespan handler that creates tables + seeds honeypots.
    with TestClient(app) as c:
        yield c


def auth(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _process_one_claim(c: TestClient, key: str, node_id: str) -> dict | None:
    r = c.post(f"/nodes/{node_id}/claim", headers=auth(key))
    if r.status_code == 204:
        return None
    job = r.json()
    comp = runner.generate(job["model"], job["prompt"], job["max_tokens"])
    return c.post(f"/jobs/{job['job_id']}/result", headers=auth(key),
                  json={"output": comp.text, "output_tokens": comp.output_tokens,
                        "ms": comp.ms}).json()


def test_node_earns_trust_and_gas_then_requester_spends_it(client):
    c = client

    # --- A node operator earns gas by passing honeypot probes ---
    op = c.post("/accounts").json()
    start_gas = op["gas_balance"]
    node = c.post("/nodes/register", headers=auth(op["api_key"]),
                  json={"name": "rig", "model": "llama3.2:1b", "runner": "mock"}).json()

    ack = None
    for _ in range(5):
        ack = _process_one_claim(c, op["api_key"], node["node_id"])
    assert ack is not None
    assert ack["reputation"] >= 0.6, "node should be trusted after passing warmup probes"

    me = c.get("/me", headers=auth(op["api_key"])).json()
    assert me["gas_balance"] > start_gas, "node should have earned probe rewards"

    # --- A requester spends gas on a real prompt ---
    req = c.post("/accounts").json()
    job = c.post("/jobs", headers=auth(req["api_key"]),
                 json={"model": "llama3.2:1b",
                       "prompt": "What is 2 * 2? Reply with only the number.",
                       "max_tokens": 16}).json()
    assert job["status"] == "queued"
    assert job["gas_cost"] > 0

    # Drive the node until the real job is settled (claims may be probes first).
    final = None
    for _ in range(30):
        _process_one_claim(c, op["api_key"], node["node_id"])
        jv = c.get(f"/jobs/{job['id']}", headers=auth(req["api_key"])).json()
        if jv["status"] != "queued":
            final = jv
            break
    assert final is not None and final["status"] == "verified"
    assert final["output"] is not None
    assert final["reward"] is not None and final["reward"] > 0


def test_unknown_model_is_rejected(client):
    c = client
    req = c.post("/accounts").json()
    r = c.post("/jobs", headers=auth(req["api_key"]),
               json={"model": "gpt-9", "prompt": "hi", "max_tokens": 8})
    assert r.status_code == 404


def test_cannot_spend_without_gas(client):
    c = client
    req = c.post("/accounts").json()
    big = "x" * 8000
    body = {"model": "phi3.5:3.8b", "prompt": big, "max_tokens": 4096}
    # Spend the welcome grant down; once it's gone the coordinator must refuse.
    saw_402 = False
    for _ in range(50):
        r = c.post("/jobs", headers=auth(req["api_key"]), json=body)
        if r.status_code == 402:
            saw_402 = True
            break
        assert r.status_code == 200
    assert saw_402, "an account with no gas must be unable to submit jobs"
