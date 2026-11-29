"""One machine-readable line per Silver run: what it did, how long it took, how much memory."""

import json

_RSS_UNIT_BYTES = {"linux": 1024, "darwin": 1}


def peak_rss_mib(ru_maxrss: int, platform: str) -> float:
    """Peak resident memory in mebibytes, rounded to 0.1.

    ``ru_maxrss`` is what ``resource.getrusage`` reports: kibibytes on Linux, bytes on macOS.
    ``platform`` is a ``sys.platform`` value; any other platform is refused, since its unit is
    unknown.
    """
    if platform not in _RSS_UNIT_BYTES:
        raise ValueError(f"peak memory: unknown unit of ru_maxrss on platform {platform!r}")
    return round(ru_maxrss * _RSS_UNIT_BYTES[platform] / 2**20, 1)


def run_line(
    *,
    mode: str,
    outcome: str,
    pending_runs: int | None,
    processed_runs: int,
    affected_listings: int | None,
    duration_seconds: float,
    peak_rss_mib: float,
    transformation_version: str,
) -> str:
    """One line of JSON with ``"event": "silver_run"`` first; the duration in seconds to 0.1.

    A value the run never learned (``None``) is written as ``null``.
    """
    return json.dumps(
        {
            "event": "silver_run",
            "mode": mode,
            "outcome": outcome,
            "pending_runs": pending_runs,
            "processed_runs": processed_runs,
            "affected_listings": affected_listings,
            "duration_seconds": round(duration_seconds, 1),
            "peak_rss_mib": peak_rss_mib,
            "transformation_version": transformation_version,
        }
    )
