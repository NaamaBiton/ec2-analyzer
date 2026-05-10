from typing import Optional

import boto3
from botocore.exceptions import ClientError

from .metrics import fetch_metrics
from .pricing import get_monthly_cost
from .thresholds import get_verdict, get_cpu_thresholds


def _instance_name(instance: dict) -> str:
    for tag in instance.get("Tags", []):
        if tag["Key"] == "Name":
            return tag["Value"]
    return ""


def _analyze(instance: dict, region: str, days: int, session: boto3.Session) -> dict:
    iid = instance["InstanceId"]
    itype = instance["InstanceType"]
    state = instance["State"]["Name"]
    name = _instance_name(instance)
    _, _, is_burstable = get_cpu_thresholds(itype)

    avg_cpu = None
    network_mb_per_day = None
    network_packets_per_day = None
    datapoints = 0

    if state == "running":
        m = fetch_metrics(iid, region, days, session)
        avg_cpu = m["avg_cpu"]
        network_mb_per_day = m["network_mb_per_day"]
        network_packets_per_day = m["network_packets_per_day"]
        datapoints = m["datapoints"]

    verdict = "STOPPED" if state != "running" else get_verdict(
        avg_cpu, network_mb_per_day, itype, network_packets_per_day
    )

    cost_per_month = get_monthly_cost(itype, region, session) if state == "running" else None

    return {
        "instance_id": iid,
        "name": name,
        "region": region,
        "instance_type": itype,
        "is_burstable": is_burstable,
        "state": state,
        "avg_cpu": avg_cpu,
        "network_mb_per_day": network_mb_per_day,
        "network_packets_per_day": network_packets_per_day,
        "datapoints": datapoints,
        "verdict": verdict,
        "cost_per_month": cost_per_month,
    }


def scan_region(
    region: str,
    days: int,
    session: boto3.Session,
    instance_id: Optional[str] = None,
) -> list[dict]:
    ec2 = session.client("ec2", region_name=region)
    kwargs: dict = {}
    if instance_id:
        kwargs["InstanceIds"] = [instance_id]

    results = []
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate(**kwargs):
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                results.append(_analyze(inst, region, days, session))
    return results


def list_regions(session: boto3.Session) -> list[str]:
    ec2 = session.client("ec2", region_name="us-east-1")
    resp = ec2.describe_regions(
        Filters=[{"Name": "opt-in-status", "Values": ["opt-in-not-required", "opted-in"]}]
    )
    return [r["RegionName"] for r in resp["Regions"]]


def scan_account(days: int, session: boto3.Session, progress_cb=None) -> list[dict]:
    regions = list_regions(session)
    all_results: list[dict] = []

    for region in regions:
        if progress_cb:
            progress_cb(region)
        try:
            all_results.extend(scan_region(region, days, session))
        except ClientError:
            pass  # region inaccessible — skip silently

    return all_results
