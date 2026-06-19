"""Local inference backends. A node uses exactly one runner.

  - OllamaRunner: calls a real local Ollama server. Use on a machine with a model.
  - MockRunner: deterministic canned answers so the whole network runs with no GPU.
    It correctly answers the Phase-1 honeypots, so a mock node builds real
    reputation — handy for development and for proving the loop end-to-end.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import httpx


@dataclass
class Completion:
    text: str
    output_tokens: int
    ms: int


class OllamaRunner:
    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")

    def generate(self, model: str, prompt: str, max_tokens: int) -> Completion:
        import time

        t0 = time.time()
        r = httpx.post(
            f"{self.base_url}/api/generate",
            json={"model": model, "prompt": prompt, "stream": False,
                  "options": {"num_predict": max_tokens}},
            timeout=300,
        )
        r.raise_for_status()
        data = r.json()
        ms = int((time.time() - t0) * 1000)
        return Completion(
            text=data.get("response", ""),
            output_tokens=int(data.get("eval_count", 0)),
            ms=ms,
        )


class MockRunner:
    """Answers honeypots correctly; echoes a short canned reply otherwise."""

    def generate(self, model: str, prompt: str, max_tokens: int) -> Completion:
        text = self._answer(prompt)
        return Completion(text=text, output_tokens=max(1, len(text) // 4), ms=5)

    @staticmethod
    def _answer(prompt: str) -> str:
        p = prompt.lower()
        # Honeypot answers (keep in sync with registry.HONEYPOTS).
        table = {
            "17 multiplied by 23": "391",
            "144 divided by 12": "12",
            "backwards": "dlrow",
            "capital of japan": "Tokyo",
            "sides does a hexagon": "6",
            "blue and yellow": "green",
            "2, 4, 6, 8": "10",
            "chemical symbol for water": "H2O",
            "100 minus 37": "63",
            "red planet": "Mars",
        }
        for needle, ans in table.items():
            if needle in p:
                return ans
        # Arbitrary arithmetic fallback "what is A op B".
        m = re.search(r"what is (\d+)\s*([\+\-\*x])\s*(\d+)", p)
        if m:
            a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
            val = {"+": a + b, "-": a - b, "*": a * b, "x": a * b}[op]
            return str(val)
        return "[mock] I processed your prompt locally and returned this placeholder."


def make_runner(kind: str):
    if kind == "ollama":
        return OllamaRunner()
    if kind == "mock":
        return MockRunner()
    raise ValueError(f"unknown runner {kind!r} (use 'ollama' or 'mock')")
