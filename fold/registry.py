"""The catalogue of supported models and the seed set of honeypot probes.

Honeypots are prompts whose answer is cheap to verify deterministically. Nodes
cannot tell a probe from a real job, so a node that fakes work (or quietly runs a
smaller model than it claims) fails probes and loses reputation. This is the
Phase-1 trust mechanism: cheap verification without semantic embedding models.
"""
from __future__ import annotations

from .schemas import ModelInfo

# --- Supported models ----------------------------------------------------------
# Small, volunteer-hostable models (the 1-2 GB "north star"). `ollama_name` is the
# tag a real node pulls; the mock runner ignores it.
SUPPORTED_MODELS: list[ModelInfo] = [
    ModelInfo(
        id="llama3.2:1b",
        name="Llama 3.2 1B",
        ollama_name="llama3.2:1b",
        context=8192,
        gas_per_1k_input=1,
        gas_per_1k_output=4,
        description="Tiny general-purpose model. Fast, cheap, good for short tasks.",
    ),
    ModelInfo(
        id="llama3.2:3b",
        name="Llama 3.2 3B",
        ollama_name="llama3.2:3b",
        context=8192,
        gas_per_1k_input=2,
        gas_per_1k_output=8,
        description="Small general-purpose model with better reasoning.",
    ),
    ModelInfo(
        id="qwen2.5:1.5b",
        name="Qwen 2.5 1.5B",
        ollama_name="qwen2.5:1.5b",
        context=32768,
        gas_per_1k_input=1,
        gas_per_1k_output=4,
        description="Compact model, strong at code and structured output.",
    ),
    ModelInfo(
        id="phi3.5:3.8b",
        name="Phi 3.5 Mini",
        ollama_name="phi3.5:3.8b",
        context=131072,
        gas_per_1k_input=2,
        gas_per_1k_output=8,
        description="Reasoning-focused small model with a large context window.",
    ),
]

MODELS_BY_ID = {m.id: m for m in SUPPORTED_MODELS}


# --- Honeypot probes -----------------------------------------------------------
# Each is (prompt, check_type, answer). Kept deterministic so verification is a
# string comparison, not another model call. The instruction pins the format so a
# correct model produces a checkable answer; a faker or a downgraded model won't.
HONEYPOTS: list[tuple[str, str, str]] = [
    ("What is 17 multiplied by 23? Reply with only the number.", "contains", "391"),
    ("What is 144 divided by 12? Reply with only the number.", "contains", "12"),
    ("Spell the word 'world' backwards. Reply with only the result.", "contains", "dlrow"),
    ("What is the capital of Japan? Reply with only the city name.", "contains", "tokyo"),
    ("How many sides does a hexagon have? Reply with only the number.", "contains", "6"),
    ("What color do you get mixing blue and yellow? Reply with one word.", "contains", "green"),
    ("Complete the sequence: 2, 4, 6, 8, __ . Reply with only the number.", "contains", "10"),
    ("What is the chemical symbol for water? Reply with only the symbol.", "contains", "h2o"),
    ("What is 100 minus 37? Reply with only the number.", "contains", "63"),
    ("Which planet is known as the Red Planet? Reply with only the name.", "contains", "mars"),
]
