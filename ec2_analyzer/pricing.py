import json

import boto3

_REGION_TO_LOCATION: dict[str, str] = {
    "af-south-1": "Africa (Cape Town)",
    "ap-east-1": "Asia Pacific (Hong Kong)",
    "ap-northeast-1": "Asia Pacific (Tokyo)",
    "ap-northeast-2": "Asia Pacific (Seoul)",
    "ap-northeast-3": "Asia Pacific (Osaka)",
    "ap-south-1": "Asia Pacific (Mumbai)",
    "ap-south-2": "Asia Pacific (Hyderabad)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
    "ap-southeast-2": "Asia Pacific (Sydney)",
    "ap-southeast-3": "Asia Pacific (Jakarta)",
    "ca-central-1": "Canada (Central)",
    "eu-central-1": "EU (Frankfurt)",
    "eu-central-2": "Europe (Zurich)",
    "eu-north-1": "EU (Stockholm)",
    "eu-south-1": "Europe (Milan)",
    "eu-south-2": "Europe (Spain)",
    "eu-west-1": "EU (Ireland)",
    "eu-west-2": "EU (London)",
    "eu-west-3": "EU (Paris)",
    "il-central-1": "Israel (Tel Aviv)",
    "me-central-1": "Middle East (UAE)",
    "me-south-1": "Middle East (Bahrain)",
    "sa-east-1": "South America (Sao Paulo)",
    "us-east-1": "US East (N. Virginia)",
    "us-east-2": "US East (Ohio)",
    "us-west-1": "US West (N. California)",
    "us-west-2": "US West (Oregon)",
}

_HOURS_PER_MONTH = 730

_price_cache: dict[tuple[str, str], float | None] = {}


def get_monthly_cost(instance_type: str, region: str, session: boto3.Session) -> float | None:
    hourly = _get_hourly_price(instance_type, region, session)
    return None if hourly is None else hourly * _HOURS_PER_MONTH


def _get_hourly_price(instance_type: str, region: str, session: boto3.Session) -> float | None:
    key = (instance_type, region)
    if key not in _price_cache:
        _price_cache[key] = _fetch_price(instance_type, region, session)
    return _price_cache[key]


def _fetch_price(instance_type: str, region: str, session: boto3.Session) -> float | None:
    location = _REGION_TO_LOCATION.get(region)
    if not location:
        return None
    try:
        pricing = session.client("pricing", region_name="us-east-1")
        resp = pricing.get_products(
            ServiceCode="AmazonEC2",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": "Linux"},
                {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                {"Type": "TERM_MATCH", "Field": "capacityStatus", "Value": "Used"},
            ],
            MaxResults=5,
        )
        for item_str in resp.get("PriceList", []):
            item = json.loads(item_str)
            for term in item.get("terms", {}).get("OnDemand", {}).values():
                for dim in term.get("priceDimensions", {}).values():
                    usd = float(dim["pricePerUnit"].get("USD", 0))
                    if usd > 0:
                        return usd
    except Exception:
        pass
    return None
