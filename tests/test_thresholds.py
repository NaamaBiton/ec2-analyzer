from ec2_analyzer.thresholds import get_cpu_thresholds, get_verdict, STANDARD_CPU_IDLE, STANDARD_CPU_LOW


# --- get_cpu_thresholds ---

def test_standard_instance_returns_trusted_advisor_thresholds():
    idle, low, burstable = get_cpu_thresholds("m5.large")
    assert idle == STANDARD_CPU_IDLE
    assert low == STANDARD_CPU_LOW
    assert burstable is False


def test_unknown_instance_type_falls_back_to_standard():
    idle, low, burstable = get_cpu_thresholds("x99.ultra")
    assert idle == STANDARD_CPU_IDLE
    assert burstable is False


def test_t3_micro_uses_baseline_as_threshold():
    idle, low, burstable = get_cpu_thresholds("t3.micro")
    assert idle == 10.0
    assert low == 10.0
    assert burstable is True


def test_t2_large_burstable():
    idle, _, burstable = get_cpu_thresholds("t2.large")
    assert idle == 30.0
    assert burstable is True


def test_t4g_xlarge_burstable():
    idle, _, burstable = get_cpu_thresholds("t4g.xlarge")
    assert idle == 40.0
    assert burstable is True


# --- get_verdict: standard instances ---

def test_standard_idle():
    assert get_verdict(5.0, 2.0, "m5.large") == "IDLE"


def test_standard_idle_at_boundary():
    assert get_verdict(9.9, 4.9, "m5.large") == "IDLE"


def test_standard_active_on_high_cpu():
    assert get_verdict(50.0, 0.0, "m5.large") == "ACTIVE"


def test_standard_active_on_high_network_with_packets():
    assert get_verdict(5.0, 100.0, "m5.large", network_packets_per_day=5000) == "ACTIVE"


def test_standard_underutilized_between_thresholds():
    assert get_verdict(15.0, 10.0, "m5.large") == "UNDERUTILIZED"


def test_unknown_when_no_data_at_all():
    assert get_verdict(None, None, "m5.large") == "UNKNOWN"


def test_idle_when_only_cpu_available():
    assert get_verdict(5.0, None, "m5.large") == "IDLE"


def test_underutilized_when_only_cpu_between_thresholds():
    assert get_verdict(15.0, None, "m5.large") == "UNDERUTILIZED"


# --- get_verdict: burstable instances ---

def test_burstable_idle_below_baseline():
    # t3.micro baseline = 10%
    assert get_verdict(8.0, 2.0, "t3.micro") == "IDLE"


def test_burstable_active_above_baseline():
    # t3.micro baseline = 10% — above baseline is ACTIVE (no UNDERUTILIZED band)
    assert get_verdict(12.0, 2.0, "t3.micro") == "ACTIVE"


def test_burstable_t3_large_idle_below_baseline():
    # t3.large baseline = 30%
    assert get_verdict(25.0, 2.0, "t3.large") == "IDLE"


def test_burstable_t3_large_active_above_baseline():
    assert get_verdict(35.0, 2.0, "t3.large") == "ACTIVE"


# --- get_verdict: packet cross-check ---

def test_high_bytes_low_packets_is_not_active():
    # SSM/monitoring: lots of bytes, almost no packets — should NOT be ACTIVE
    result = get_verdict(5.0, 100.0, "m5.large", network_packets_per_day=50)
    assert result != "ACTIVE"


def test_high_bytes_sufficient_packets_is_active():
    result = get_verdict(5.0, 100.0, "m5.large", network_packets_per_day=5000)
    assert result == "ACTIVE"


def test_no_packet_data_falls_back_to_bytes_only():
    # When packet data unavailable, high bytes alone should push to ACTIVE
    result = get_verdict(5.0, 100.0, "m5.large", network_packets_per_day=None)
    assert result == "ACTIVE"
