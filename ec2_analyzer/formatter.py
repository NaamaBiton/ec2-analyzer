import csv
import io
import json
import sys

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

console = Console()

_VERDICT_STYLE = {
    "IDLE": "bold red",
    "UNDERUTILIZED": "bold yellow",
    "ACTIVE": "bold green",
    "STOPPED": "bold blue",
    "UNKNOWN": "dim",
}


def _fmt_cpu(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.1f}%"


def _fmt_network(value: float | None) -> str:
    if value is None:
        return "N/A"
    if value < 1:
        return f"{value * 1024:.0f} KB/day"
    if value >= 1024:
        return f"{value / 1024:.1f} GB/day"
    return f"{value:.1f} MB/day"


def _fmt_type(instance_type: str, is_burstable: bool) -> str:
    return f"{instance_type} [b]*[/b]" if is_burstable else instance_type


def _fmt_cost(cost_per_month: float | None, state: str) -> str:
    if state != "running":
        return "—"
    if cost_per_month is None:
        return "N/A"
    return f"${cost_per_month:.2f}/mo"


def display_table(results: list[dict]) -> None:
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold cyan", expand=False)
    table.add_column("Instance ID", style="bold white")
    table.add_column("Name")
    table.add_column("Region")
    table.add_column("Type")
    table.add_column("State")
    table.add_column("Avg CPU", justify="right")
    table.add_column("Network/day", justify="right")
    table.add_column("Cost/mo", justify="right")
    table.add_column("Verdict", justify="center")

    for r in results:
        style = _VERDICT_STYLE.get(r["verdict"], "white")
        table.add_row(
            r["instance_id"],
            r["name"] or "-",
            r["region"],
            _fmt_type(r["instance_type"], r["is_burstable"]),
            r["state"],
            _fmt_cpu(r["avg_cpu"]),
            _fmt_network(r["network_mb_per_day"]),
            _fmt_cost(r.get("cost_per_month"), r["state"]),
            Text(r["verdict"], style=style),
        )

    console.print(table)

    if any(r["is_burstable"] for r in results):
        console.print("  [dim]* burstable instance — idle threshold = CPU credit baseline[/dim]")

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    known_costs = [r["cost_per_month"] for r in results if r.get("cost_per_month") is not None]
    if known_costs:
        total = sum(known_costs)
        console.print(f"\n[bold]Estimated running cost: ${total:.2f}/mo[/bold] [dim](on-demand, Linux, running instances only)[/dim]")

    console.print(f"\n[bold]Total: {len(results)} instance(s)[/bold]")
    for verdict in ("IDLE", "UNDERUTILIZED", "ACTIVE", "STOPPED", "UNKNOWN"):
        if verdict in counts:
            style = _VERDICT_STYLE[verdict]
            console.print(f"  [{style}]{verdict}[/{style}]: {counts[verdict]}")


def _serializable(r: dict) -> dict:
    return {
        k: (round(v, 2) if isinstance(v, float) else v)
        for k, v in r.items()
    }


def display_json(results: list[dict]) -> None:
    print(json.dumps([_serializable(r) for r in results], indent=2))


def display_csv(results: list[dict]) -> None:
    if not results:
        return
    fields = ["instance_id", "name", "region", "instance_type", "is_burstable",
              "state", "avg_cpu", "network_mb_per_day", "network_packets_per_day",
              "datapoints", "verdict", "cost_per_month"]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(results)
    sys.stdout.write(out.getvalue())


_VERDICT_ORDER = {"IDLE": 0, "UNDERUTILIZED": 1, "ACTIVE": 2, "STOPPED": 3, "UNKNOWN": 4}


def _sort_results(results: list[dict], sort_by: str | None) -> list[dict]:
    if sort_by == "cost":
        return sorted(results, key=lambda r: r.get("cost_per_month") or 0.0, reverse=True)
    if sort_by == "verdict":
        return sorted(results, key=lambda r: _VERDICT_ORDER.get(r["verdict"], 99))
    if sort_by == "cpu":
        return sorted(results, key=lambda r: r["avg_cpu"] if r["avg_cpu"] is not None else float("inf"))
    return results


def display_results(results: list[dict], fmt: str, sort_by: str | None = None) -> None:
    results = _sort_results(results, sort_by)
    if fmt == "json":
        display_json(results)
    elif fmt == "csv":
        display_csv(results)
    else:
        display_table(results)
