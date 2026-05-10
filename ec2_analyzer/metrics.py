from datetime import datetime, timezone, timedelta

import boto3


def fetch_metrics(
    instance_id: str,
    region: str,
    days: int,
    session: boto3.Session,
) -> dict:
    cw = session.client("cloudwatch", region_name=region)
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=days)
    period = 86400  # daily granularity keeps us well under the 1440-datapoint limit

    def _get(metric_name: str, stat: str) -> list[dict]:
        try:
            resp = cw.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName=metric_name,
                Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
                StartTime=start_time,
                EndTime=end_time,
                Period=period,
                Statistics=[stat],
            )
            return resp.get("Datapoints", [])
        except Exception:
            return []

    cpu_points = _get("CPUUtilization", "Average")
    net_in_points = _get("NetworkIn", "Sum")
    net_out_points = _get("NetworkOut", "Sum")
    pkt_in_points = _get("NetworkPacketsIn", "Sum")
    pkt_out_points = _get("NetworkPacketsOut", "Sum")

    avg_cpu = None
    if cpu_points:
        avg_cpu = sum(dp["Average"] for dp in cpu_points) / len(cpu_points)

    network_mb_per_day = None
    if net_in_points or net_out_points:
        total_bytes = sum(dp["Sum"] for dp in net_in_points) + sum(dp["Sum"] for dp in net_out_points)
        day_count = max(len(net_in_points), len(net_out_points), 1)
        network_mb_per_day = (total_bytes / (1024 * 1024)) / day_count

    network_packets_per_day = None
    if pkt_in_points or pkt_out_points:
        total_packets = sum(dp["Sum"] for dp in pkt_in_points) + sum(dp["Sum"] for dp in pkt_out_points)
        pkt_day_count = max(len(pkt_in_points), len(pkt_out_points), 1)
        network_packets_per_day = total_packets / pkt_day_count

    return {
        "avg_cpu": avg_cpu,
        "network_mb_per_day": network_mb_per_day,
        "network_packets_per_day": network_packets_per_day,
        "datapoints": len(cpu_points),
    }
