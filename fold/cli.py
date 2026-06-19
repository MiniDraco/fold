"""`fold` — the requester + node command-line tool."""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import typer
from rich.console import Console
from rich.table import Table

from . import config

app = typer.Typer(add_completion=False, help="Fold — earn gas by running a node, spend it on prompts.")
console = Console()

PROFILE = Path.home() / ".fold" / "profile.json"
TERMINAL = {"verified", "withheld", "rejected", "failed", "expired"}


# --- Profile (local identity) --------------------------------------------------
def _load_profile() -> dict:
    if PROFILE.exists():
        return json.loads(PROFILE.read_text())
    return {}


def _save_profile(p: dict) -> None:
    PROFILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE.write_text(json.dumps(p, indent=2))


def _client(coordinator: str | None = None, *, auth: bool = True) -> httpx.Client:
    prof = _load_profile()
    base = coordinator or prof.get("coordinator", config.COORDINATOR_URL)
    headers = {}
    if auth:
        key = prof.get("api_key")
        if not key:
            console.print("[yellow]No account yet — creating one…[/]")
            key = _ensure_account(base)
        headers["Authorization"] = f"Bearer {key}"
    return httpx.Client(base_url=base.rstrip("/"), headers=headers, timeout=320)


def _ensure_account(base: str) -> str:
    r = httpx.post(base.rstrip("/") + "/accounts", timeout=30)
    r.raise_for_status()
    acct = r.json()
    _save_profile({"coordinator": base, "api_key": acct["api_key"],
                   "account_id": acct["account_id"]})
    console.print(f"[green]Account created:[/] {acct['account_id']}  "
                  f"(welcome grant: {acct['gas_balance']} gas)")
    return acct["api_key"]


# --- Commands ------------------------------------------------------------------
@app.command()
def register(coordinator: str = typer.Option(config.COORDINATOR_URL)):
    """Create a Fold account on the coordinator and save it locally."""
    if _load_profile().get("api_key"):
        console.print("[yellow]A profile already exists.[/] Use `fold whoami`.")
        raise typer.Exit()
    _ensure_account(coordinator)


@app.command()
def whoami():
    """Show your local profile and current balance."""
    prof = _load_profile()
    if not prof:
        console.print("[red]No profile.[/] Run `fold register` or just `fold node …`.")
        raise typer.Exit(1)
    with _client() as c:
        me = c.get("/me").json()
    t = Table(show_header=False, box=None)
    t.add_row("coordinator", prof["coordinator"])
    t.add_row("account", me["account_id"])
    t.add_row("gas", f"[bold green]{me['gas_balance']}[/]")
    t.add_row("reputation", f"{me['reputation']}")
    t.add_row("jobs done", str(me["jobs_done"]))
    console.print(t)


@app.command()
def balance():
    """Show your gas balance."""
    with _client() as c:
        me = c.get("/me").json()
    console.print(f"[bold green]{me['gas_balance']}[/] gas  "
                  f"(reputation {me['reputation']}, {me['jobs_done']} jobs done)")


@app.command()
def models():
    """List the models the network supports."""
    with _client(auth=False) as c:
        rows = c.get("/models").json()
    t = Table(title="Supported models")
    t.add_column("id", style="cyan")
    t.add_column("name")
    t.add_column("ctx", justify="right")
    t.add_column("gas/1k in", justify="right")
    t.add_column("gas/1k out", justify="right")
    for m in rows:
        t.add_row(m["id"], m["name"], str(m["context"]),
                  str(m["gas_per_1k_input"]), str(m["gas_per_1k_output"]))
    console.print(t)


@app.command()
def submit(
    prompt: str = typer.Argument(...),
    model: str = typer.Option("llama3.2:1b", "--model", "-m"),
    max_tokens: int = typer.Option(256, "--max-tokens"),
):
    """Spend gas to run a prompt on the network."""
    with _client() as c:
        r = c.post("/jobs", json={"model": model, "prompt": prompt,
                                  "max_tokens": max_tokens})
        if r.status_code == 402:
            console.print(f"[red]{r.json()['detail']}[/]")
            console.print("Tip: run [bold]fold node --runner mock[/] to earn gas.")
            raise typer.Exit(1)
        r.raise_for_status()
        job = r.json()
        console.print(f"[dim]job {job['id']} submitted · {job['gas_cost']} gas escrowed[/]")

        with console.status("waiting for a node to process it…"):
            while job["status"] not in TERMINAL:
                time.sleep(1.0)
                job = c.get(f"/jobs/{job['id']}").json()

    if job["status"] == "verified":
        console.print(f"\n[bold green]✓ result[/] [dim](refunded "
                      f"{job['gas_cost'] - (job['reward'] or 0)} unused gas of "
                      f"{job['gas_cost']})[/]\n")
        console.print(job["output"])
    else:
        console.print(f"[red]job ended as {job['status']}[/]")
        if job["output"]:
            console.print(job["output"])


@app.command()
def node(
    name: str = typer.Option("fold-node", "--name"),
    model: str = typer.Option("llama3.2:1b", "--model", "-m"),
    runner: str = typer.Option("ollama", "--runner",
                               help="'ollama' (real local model) or 'mock' (no GPU)"),
    coordinator: str = typer.Option(config.COORDINATOR_URL, "--coordinator"),
):
    """Run a volunteer node: process jobs and earn gas."""
    from .node.client import NodeClient

    prof = _load_profile()
    key = prof.get("api_key") or _ensure_account(coordinator)
    nc = NodeClient(coordinator, key, name=name, model=model, runner=runner)
    info = nc.register()
    console.print(f"[green]Node online:[/] {info['name']} ({info['node_id']}) "
                  f"serving [cyan]{model}[/] via [magenta]{runner}[/]")
    console.print("[dim]Ctrl-C to stop. Idle claims become honeypot probes you earn from.[/]\n")

    def on_event(kind: str, data: dict) -> None:
        if kind == "error":
            console.print(f"[red]· {data['error']}[/]")
            return
        tag = {"verified": "green", "rejected": "red",
               "withheld": "yellow"}.get(data["status"], "white")
        console.print(f"[{tag}]· {data['status']}[/] "
                      f"+{data['reward']} gas  rep={data['reputation']}  "
                      f"[dim]{data['note']}[/]")

    try:
        nc.run_forever(on_event=on_event)
    except KeyboardInterrupt:
        console.print("\n[dim]node stopped.[/]")


if __name__ == "__main__":
    app()
