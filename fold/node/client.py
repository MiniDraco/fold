"""The node worker loop: register once, then claim → run → submit, forever."""
from __future__ import annotations

import time

import httpx

from .runner import make_runner


class NodeClient:
    def __init__(self, coordinator: str, api_key: str, *, name: str,
                 model: str, runner: str, poll_interval: float = 2.0) -> None:
        self.base = coordinator.rstrip("/")
        self.http = httpx.Client(
            base_url=self.base,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=320,
        )
        self.name = name
        self.model = model
        self.runner_kind = runner
        self.runner = make_runner(runner)
        self.poll = poll_interval
        self.node_id: str | None = None

    def register(self) -> dict:
        r = self.http.post("/nodes/register",
                           json={"name": self.name, "model": self.model,
                                 "runner": self.runner_kind})
        r.raise_for_status()
        node = r.json()
        self.node_id = node["node_id"]
        return node

    def _claim(self) -> dict | None:
        r = self.http.post(f"/nodes/{self.node_id}/claim")
        if r.status_code == 204:
            return None
        r.raise_for_status()
        return r.json()

    def _submit(self, job_id: str, comp) -> dict:
        r = self.http.post(f"/jobs/{job_id}/result",
                           json={"output": comp.text,
                                 "output_tokens": comp.output_tokens,
                                 "ms": comp.ms})
        r.raise_for_status()
        return r.json()

    def run_once(self) -> dict | None:
        """Claim and process a single job. Returns the ack, or None if idle."""
        job = self._claim()
        if not job:
            return None
        comp = self.runner.generate(self.model, job["prompt"], job["max_tokens"])
        return self._submit(job["job_id"], comp)

    def run_forever(self, on_event=None) -> None:
        if not self.node_id:
            self.register()
        while True:
            try:
                ack = self.run_once()
            except httpx.HTTPError as e:
                if on_event:
                    on_event("error", {"error": str(e)})
                time.sleep(self.poll * 2)
                continue
            if ack is None:
                time.sleep(self.poll)
            elif on_event:
                on_event("ack", ack)
