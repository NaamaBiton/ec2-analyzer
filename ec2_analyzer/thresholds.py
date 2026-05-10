"""
CPU baselines sourced from AWS docs on burstable performance instances.
For standard instances, AWS Trusted Advisor thresholds are used.
"""

BURSTABLE_CPU_BASELINES: dict[str, float] = {
    # T2
    "t2.nano": 5.0,
    "t2.micro": 10.0,
    "t2.small": 20.0,
    "t2.medium": 20.0,
    "t2.large": 30.0,
    "t2.xlarge": 22.5,
    "t2.2xlarge": 17.0,
    # T3
    "t3.nano": 5.0,
    "t3.micro": 10.0,
    "t3.small": 20.0,
    "t3.medium": 20.0,
    "t3.large": 30.0,
    "t3.xlarge": 40.0,
    "t3.2xlarge": 40.0,
    # T3a
    "t3a.nano": 5.0,
    "t3a.micro": 10.0,
    "t3a.small": 20.0,
    "t3a.medium": 20.0,
    "t3a.large": 30.0,
    "t3a.xlarge": 40.0,
    "t3a.2xlarge": 40.0,
    # T4g
    "t4g.nano": 5.0,
    "t4g.micro": 10.0,
    "t4g.small": 20.0,
    "t4g.medium": 20.0,
    "t4g.large": 30.0,
    "t4g.xlarge": 40.0,
    "t4g.2xlarge": 40.0,
}

# AWS Trusted Advisor standard thresholds for non-burstable instances
STANDARD_CPU_IDLE = 10.0
STANDARD_CPU_LOW = 40.0
NETWORK_IDLE_MB_PER_DAY = 5.0
NETWORK_LOW_MB_PER_DAY = 50.0
# Minimum packets/day to consider network "active" — filters out SSM/monitoring background traffic
# which generates high bytes but very few packets
NETWORK_MIN_PACKETS_PER_DAY = 1000.0


def get_cpu_thresholds(instance_type: str) -> tuple[float, float, bool]:
    """Return (cpu_idle, cpu_low, is_burstable) for a given instance type."""
    if instance_type in BURSTABLE_CPU_BASELINES:
        baseline = BURSTABLE_CPU_BASELINES[instance_type]
        return baseline, baseline, True
    return STANDARD_CPU_IDLE, STANDARD_CPU_LOW, False


def get_verdict(
    avg_cpu: float | None,
    network_mb_per_day: float | None,
    instance_type: str,
    network_packets_per_day: float | None = None,
) -> str:
    if avg_cpu is None and network_mb_per_day is None:
        return "UNKNOWN"

    cpu_idle_thresh, cpu_low_thresh, _ = get_cpu_thresholds(instance_type)

    cpu_is_idle = avg_cpu is not None and avg_cpu < cpu_idle_thresh
    cpu_is_active = avg_cpu is not None and avg_cpu >= cpu_low_thresh

    net_is_idle = network_mb_per_day is not None and network_mb_per_day < NETWORK_IDLE_MB_PER_DAY
    net_bytes_high = network_mb_per_day is not None and network_mb_per_day >= NETWORK_LOW_MB_PER_DAY
    # Require both high bytes AND meaningful packet count so SSM/monitoring background traffic
    # (high bytes, near-zero packets) doesn't falsely push an instance to ACTIVE.
    # If packet data is unavailable, fall back to bytes-only.
    packets_ok = network_packets_per_day is None or network_packets_per_day >= NETWORK_MIN_PACKETS_PER_DAY
    net_is_active = net_bytes_high and packets_ok

    if cpu_is_active or net_is_active:
        return "ACTIVE"

    if cpu_is_idle and (network_mb_per_day is None or net_is_idle):
        return "IDLE"

    return "UNDERUTILIZED"
