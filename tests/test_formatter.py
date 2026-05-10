from ec2_analyzer.formatter import _fmt_cpu, _fmt_network, _fmt_cost, _sort_results


# --- _fmt_cpu ---

def test_fmt_cpu_none():
    assert _fmt_cpu(None) == "N/A"


def test_fmt_cpu_formats_one_decimal():
    assert _fmt_cpu(12.345) == "12.3%"


def test_fmt_cpu_zero():
    assert _fmt_cpu(0.0) == "0.0%"


# --- _fmt_network ---

def test_fmt_network_none():
    assert _fmt_network(None) == "N/A"


def test_fmt_network_sub_mb_shows_kb():
    result = _fmt_network(0.5)
    assert "KB/day" in result


def test_fmt_network_mb_range():
    result = _fmt_network(10.0)
    assert "MB/day" in result


def test_fmt_network_gb_range():
    result = _fmt_network(2048.0)
    assert "GB/day" in result


def test_fmt_network_zero_is_kb():
    result = _fmt_network(0.0)
    assert "KB/day" in result


# --- _fmt_cost ---

def test_fmt_cost_stopped_instance():
    assert _fmt_cost(100.0, "stopped") == "—"


def test_fmt_cost_running_with_no_price():
    assert _fmt_cost(None, "running") == "N/A"


def test_fmt_cost_running_formats_dollars():
    assert _fmt_cost(73.0, "running") == "$73.00/mo"


def test_fmt_cost_running_rounds_correctly():
    assert _fmt_cost(0.5, "running") == "$0.50/mo"


# --- _sort_results ---

def _make_result(verdict, cpu, cost):
    return {
        "verdict": verdict,
        "avg_cpu": cpu,
        "cost_per_month": cost,
        "state": "running",
    }


def test_sort_by_cost_descending():
    rows = [
        _make_result("IDLE", 5.0, 10.0),
        _make_result("ACTIVE", 80.0, 500.0),
        _make_result("UNDERUTILIZED", 20.0, 100.0),
    ]
    sorted_rows = _sort_results(rows, "cost")
    costs = [r["cost_per_month"] for r in sorted_rows]
    assert costs == [500.0, 100.0, 10.0]


def test_sort_by_verdict_groups_idle_first():
    rows = [
        _make_result("ACTIVE", 80.0, 500.0),
        _make_result("IDLE", 5.0, 10.0),
        _make_result("UNDERUTILIZED", 20.0, 100.0),
    ]
    sorted_rows = _sort_results(rows, "verdict")
    verdicts = [r["verdict"] for r in sorted_rows]
    assert verdicts[0] == "IDLE"
    assert verdicts[-1] == "ACTIVE"


def test_sort_by_cpu_ascending():
    rows = [
        _make_result("ACTIVE", 80.0, 500.0),
        _make_result("IDLE", 2.0, 10.0),
        _make_result("UNDERUTILIZED", 20.0, 100.0),
    ]
    sorted_rows = _sort_results(rows, "cpu")
    cpus = [r["avg_cpu"] for r in sorted_rows]
    assert cpus == [2.0, 20.0, 80.0]


def test_sort_by_cpu_puts_none_last():
    rows = [
        _make_result("STOPPED", None, None),
        _make_result("IDLE", 2.0, 10.0),
    ]
    sorted_rows = _sort_results(rows, "cpu")
    assert sorted_rows[0]["avg_cpu"] == 2.0
    assert sorted_rows[1]["avg_cpu"] is None


def test_no_sort_returns_original_order():
    rows = [
        _make_result("ACTIVE", 80.0, 500.0),
        _make_result("IDLE", 5.0, 10.0),
    ]
    sorted_rows = _sort_results(rows, None)
    assert sorted_rows[0]["verdict"] == "ACTIVE"
