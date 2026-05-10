# ec2-analyzer

![CI](https://github.com/NaamaBiton/ec2-analyzer/actions/workflows/ci.yml/badge.svg)

CLI tool that analyzes whether your AWS EC2 instances are actively in use or idle, based on CloudWatch CPU and network metrics. Reports on-demand cost per instance. Uses your existing AWS SSO CLI credentials.

## How it works

For each instance, it fetches CloudWatch metrics over a configurable lookback window and assigns one of these verdicts:

| Verdict | Meaning |
|---|---|
| `IDLE` | Instance is doing nothing — safe to investigate for termination |
| `UNDERUTILIZED` | Low activity but not completely idle |
| `ACTIVE` | Instance is in use |
| `STOPPED` | Instance is stopped (still incurring EBS/EIP costs) |
| `UNKNOWN` | No CloudWatch data available |

### Threshold logic

Thresholds are applied automatically based on instance type — no manual configuration needed.

**Burstable instances (t2 / t3 / t3a / t4g)**
Idle threshold = the instance's own CPU credit baseline (e.g. `t3.micro` → 10%, `t3.large` → 30%). Consistently running below baseline means the instance is barely using what it's paying for.

**All other instances**
Uses AWS Trusted Advisor thresholds: `IDLE` if avg CPU < 10% **and** network < 5 MB/day.

**Traffic cross-check**
Network bytes alone are not enough to mark an instance `ACTIVE` — background processes (SSM agent, CloudWatch agent, health checks) can generate significant bytes with almost no packets. The tool also fetches `NetworkPacketsIn`/`NetworkPacketsOut` and requires ≥ 1,000 packets/day alongside the byte threshold to confirm real traffic. If packet data is unavailable it falls back to bytes only.

### Cost column

The `Cost/mo` column shows the on-demand Linux price for the instance type in its region (hourly rate × 730 h). Prices are fetched once per unique `(instance_type, region)` pair from the AWS Pricing API and cached for the duration of the run. A total estimated running cost is printed below the table.

Stopped instances show `—` — they have no compute cost, but EBS storage charges still apply.

## Installation

Requires Python 3.10+.

```bash
git clone <repo>
cd analyze-ec2-usage

python3 -m venv .venv
source .venv/bin/activate

pip install -e .
```

## Usage

```
ec2-analyzer [OPTIONS]

Options:
  --region TEXT              AWS region to scan. Omit to scan all regions.
  --ec2-instance TEXT        Specific instance ID. Requires --region.
  --profile TEXT             AWS SSO profile name.
  --days INTEGER             Days of CloudWatch history to analyze. [default: 90]
  --output [table|json|csv]  Output format. [default: table]
  --sort [cost|verdict|cpu]  Sort results by cost (desc), verdict (IDLE first), or CPU (asc).
  --dry-run                  Check required AWS permissions without scanning.
  --help                     Show this message and exit.
```

### Examples

```bash
# Check permissions before scanning
ec2-analyzer --profile my-sso-profile --dry-run

# Scan all instances across all regions
ec2-analyzer --profile my-sso-profile

# Scan all instances in a specific region
ec2-analyzer --profile my-sso-profile --region us-east-1

# Scan a single instance
ec2-analyzer --profile my-sso-profile --region us-east-1 --ec2-instance i-0abc1234567890

# Use a shorter lookback window and export to CSV
ec2-analyzer --profile my-sso-profile --days 14 --output csv > report.csv

# Output as JSON for scripting
ec2-analyzer --profile my-sso-profile --region eu-west-1 --output json

# Show most expensive idle instances first
ec2-analyzer --profile my-sso-profile --sort cost
```

## Required IAM permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "ec2:DescribeInstances",
    "ec2:DescribeRegions",
    "cloudwatch:GetMetricStatistics",
    "sts:GetCallerIdentity",
    "pricing:GetProducts"
  ],
  "Resource": "*"
}
```

`pricing:GetProducts` is only needed for the `Cost/mo` column. If your role lacks this permission the column shows `N/A` and the scan continues normally.

Use `--dry-run` to verify your credentials have all required permissions before running a full scan.

## Notes

- CloudWatch metrics are fetched at daily granularity. The maximum lookback is 455 days (CloudWatch retention limit for hourly/daily data).
- Stopped instances are listed but no metrics are fetched for them — they still appear because they incur EBS and Elastic IP costs.
- Regions you don't have access to are silently skipped during an account-wide scan.
