import sys
from datetime import datetime, timedelta, timezone

import boto3
import click
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
from rich.progress import Progress, SpinnerColumn, TextColumn

from .formatter import console, display_results
from .scanner import list_regions, scan_account, scan_region


@click.command()
@click.option("--region", default=None, help="AWS region to scan. Omit to scan all regions.")
@click.option("--ec2-instance", default=None, help="Specific instance ID. Requires --region.")
@click.option("--profile", default=None, envvar="AWS_PROFILE", show_default="$AWS_PROFILE", help="AWS SSO profile name.")
@click.option("--days", default=90, show_default=True, type=click.IntRange(1, 455), help="Days of CloudWatch history to analyze.")
@click.option("--output", "fmt", type=click.Choice(["table", "json", "csv"]), default="table", show_default=True, help="Output format.")
@click.option("--dry-run", is_flag=True, help="Check required AWS permissions without scanning.")
@click.option("--sort", "sort_by", type=click.Choice(["cost", "verdict", "cpu"]), default=None, help="Sort results by cost (desc), verdict (IDLE first), or CPU (asc).")
def main(region: str, ec2_instance: str, profile: str, days: int, fmt: str, dry_run: bool, sort_by: str) -> None:
    """Analyze EC2 instance utilization using CloudWatch metrics.

    Verdicts: IDLE · UNDERUTILIZED · ACTIVE · STOPPED · UNKNOWN

    Burstable instances (t2/t3/t4g) use their CPU credit baseline as the idle
    threshold. All other instances use AWS Trusted Advisor thresholds
    (CPU < 10 % AND network < 5 MB/day = IDLE).
    """
    if ec2_instance and not region:
        console.print("[red]Error:[/red] --ec2-instance requires --region.")
        sys.exit(1)

    try:
        session = boto3.Session(profile_name=profile)
        # Validate credentials eagerly so we give a clear error message
        session.client("sts").get_caller_identity()
    except ProfileNotFound:
        console.print(f"[red]Error:[/red] AWS profile '{profile}' not found in ~/.aws/config.")
        sys.exit(1)
    except (NoCredentialsError, ClientError) as exc:
        console.print(f"[red]Error:[/red] Could not authenticate with AWS — {exc}")
        sys.exit(1)

    if dry_run:
        _dry_run(session, region)
        return

    console.print(f"[cyan]Analyzing EC2 usage ({days}-day lookback)…[/cyan]\n")

    try:
        if ec2_instance:
            results = scan_region(region, days, session, instance_id=ec2_instance)
        elif region:
            with Progress(SpinnerColumn(), TextColumn("{task.description}"), transient=True, console=console) as prog:
                prog.add_task(f"Scanning {region}…")
                results = scan_region(region, days, session)
        else:
            results = _scan_all_regions(session, days)
    except ClientError as exc:
        console.print(f"[red]AWS error:[/red] {exc}")
        sys.exit(1)

    if not results:
        console.print("[yellow]No instances found.[/yellow]")
        return

    display_results(results, fmt, sort_by)


def _scan_all_regions(session: boto3.Session, days: int) -> list[dict]:
    regions = list_regions(session)
    all_results: list[dict] = []

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), transient=True, console=console) as prog:
        task = prog.add_task("", total=len(regions))

        def on_region(region: str) -> None:
            prog.update(task, description=f"Scanning {region}…", advance=1)

        all_results = scan_account(days, session, progress_cb=on_region)

    return all_results


def _dry_run(session: boto3.Session, region: str | None) -> None:
    console.print("[cyan]Checking required AWS permissions…[/cyan]\n")
    check_region = region or "us-east-1"
    all_ok = True

    def check(label: str, fn):
        nonlocal all_ok
        try:
            detail = fn()
            console.print(f"  [green]✓[/green] {label}")
            if detail:
                console.print(f"    [dim]{detail}[/dim]")
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("AccessDenied", "UnauthorizedOperation"):
                console.print(f"  [red]✗[/red] {label}")
                console.print(f"    [red]{exc}[/red]")
                all_ok = False
            else:
                # Other errors (e.g. invalid resource) still mean permission was granted
                console.print(f"  [green]✓[/green] {label} [dim](permission ok, API error ignored)[/dim]")
        except Exception as exc:
            console.print(f"  [red]✗[/red] {label}")
            console.print(f"    [red]{exc}[/red]")
            all_ok = False

    sts = session.client("sts")
    check(
        "sts:GetCallerIdentity",
        lambda: (
            lambda i: f"Account: {i['Account']}  ARN: {i['Arn']}"
        )(sts.get_caller_identity()),
    )

    ec2 = session.client("ec2", region_name=check_region)
    check(
        f"ec2:DescribeInstances ({check_region})",
        lambda: ec2.describe_instances(MaxResults=5) and f"region: {check_region}",
    )

    if not region:
        ec2_global = session.client("ec2", region_name="us-east-1")
        check(
            "ec2:DescribeRegions",
            lambda: ec2_global.describe_regions() and "ok",
        )

    cw = session.client("cloudwatch", region_name=check_region)
    check(
        f"cloudwatch:GetMetricStatistics ({check_region})",
        lambda: cw.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": "i-dryrun00000000000"}],
            StartTime=datetime.now(timezone.utc) - timedelta(days=1),
            EndTime=datetime.now(timezone.utc),
            Period=86400,
            Statistics=["Average"],
        ) and f"region: {check_region}",
    )

    console.print()
    if all_ok:
        console.print("[bold green]All permission checks passed.[/bold green]")
    else:
        console.print("[bold red]One or more permission checks failed.[/bold red]")
        sys.exit(1)
