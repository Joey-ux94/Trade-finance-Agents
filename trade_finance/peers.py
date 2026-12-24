"""Compare reported day ratios within a documented peer group."""

import re
from datetime import date, datetime, timezone
from fractions import Fraction
from statistics import median

from .treasury import _format, calculate_working_capital

_PEER_METRICS = ("dso_days", "dio_days", "dpo_days", "ccc_days")
_PEER_LABELS = ("accounting_standard", "peer_group", "basis")
_MIN_PEERS = 3


def _peer_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("expected YYYY-MM-DD in peer benchmark")
    return date.fromisoformat(value)


def _peer_profile(metadata, key):
    if not isinstance(metadata, dict) or set(metadata) != {*_PEER_LABELS, "publication_date", key}:
        raise ValueError("invalid peer profile")
    for field in _PEER_LABELS:
        value = metadata[field]
        if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value)
                or value.lower() in {"unknown", "none", "na", "other", "unverified"}):
            raise ValueError("expected reviewed peer group, accounting standard and basis")
    return _peer_date(metadata["publication_date"])


def _peer_period_matches(target, peer):
    # Allow a weekly cut-off shift for complete 52/53-week annual reports only.
    days = (target["period_days"], peer["period_days"])
    tolerance = 7 if all(364 <= n <= 371 for n in days) else 0
    return abs(days[0] - days[1]) <= tolerance and all(
        abs((_peer_date(target[k]) - _peer_date(peer[k])).days) <= tolerance
        for k in ("period_start", "period_end")
    )


def _peer_proxy_inputs(record, metric):
    # CCC can use different combinations of fallback denominators.
    proxies = []
    if metric in ("dso_days", "ccc_days") and record.get("credit_sales") is None:
        proxies.append("revenue")
    if metric in ("dpo_days", "ccc_days") and record.get("credit_purchases") is None:
        proxies.append("purchases")
    return proxies


def benchmark(working_capital_record, config):
    """Compare ratios from validated Agent 01 observations. Never aggregate amounts."""
    if (not isinstance(config, dict) or set(config) != {"target", "as_of_date", "peers"}
            or not isinstance(config["peers"], list)):
        raise ValueError("expected target, as_of_date and peers")
    cutoff = _peer_date(config["as_of_date"])
    if cutoff > datetime.now(timezone.utc).date():
        raise ValueError("future peer benchmark")
    target = calculate_working_capital(working_capital_record)
    profile = config["target"]
    publication = _peer_profile(profile, "entity_id")
    if profile["entity_id"] != target["entity_id"]:
        raise ValueError("benchmark target mismatch")
    if not _peer_date(target["period_end"]) <= publication <= cutoff:
        raise ValueError("invalid target publication date")

    seen = {target["entity_id"].casefold()}
    candidates = []
    for peer in config["peers"]:
        published = _peer_profile(peer, "working_capital")
        record = peer["working_capital"]
        result = calculate_working_capital(record)
        identity = result["entity_id"].casefold()
        if identity in seen:
            raise ValueError("duplicate issuer or target in peer sample")
        seen.add(identity)
        if published < _peer_date(result["period_end"]):
            raise ValueError("peer publication predates period end")
        reason = next((label for label in _PEER_LABELS if profile[label] != peer[label]), None)
        if published > cutoff:
            reason = "after_cutoff"
        elif result["scope"] != target["scope"]:
            reason = "scope"
        elif not _peer_period_matches(target, result):
            reason = "period"
        candidates.append((result, record, reason))

    metrics = {}
    for name in _PEER_METRICS:
        basis = _peer_proxy_inputs(working_capital_record, name)
        values, excluded = {}, []
        for result, record, reason in candidates:
            issuer = result["entity_id"]
            if not reason:
                if target[name] is None:
                    reason = "target_missing"
                elif result[name] is None:
                    reason = "metric_missing"
                elif basis != _peer_proxy_inputs(record, name):
                    reason = "proxy_mismatch"
            if reason:
                excluded.append({"entity_id": issuer, "reason": reason})
            else:
                values[issuer] = result[name]

        # Use published two-decimal indicators. Fractions keep even-sample midpoints exact.
        centre = gap = None
        if len(values) >= _MIN_PEERS:
            midpoint = median(Fraction(value) for value in values.values())
            centre = _format(midpoint, 2)
            gap = _format(Fraction(target[name]) - midpoint, 2)
        metrics[name] = {
            "target": target[name], "median": centre, "gap": gap, "count": len(values),
            "proxy": bool(basis) and target[name] is not None,
            "proxy_inputs": basis if target[name] is not None else [],
            "peer_ids": list(values), "peer_values": values, "excluded": excluded,
        }
    return {
        "entity_id": target["entity_id"], "as_of_date": config["as_of_date"],
        "minimum_peers": _MIN_PEERS, "metrics": metrics,
    }
