"""Aggregate-only measurement provenance; never infer freshness from file times."""
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math


def previous_measurement(path):
    if not path.exists():
        return {}
    try:
        meta = json.loads(path.read_text())["snapshot"].get("measurement", {})
        return meta if isinstance(meta, dict) else {}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def timestamp(value):
    try:
        at = datetime.fromisoformat(value)
        return at if at.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def measurement_metadata(sessions, compactions, path, *, reuse_samples=False, now=None):
    now = now or datetime.now(timezone.utc)
    requests = [r for s in sessions for r in s.requests]
    stamps = [r.observed_at for r in requests if r.observed_at is not None
              and math.isfinite(r.observed_at)]
    cutoff = datetime.fromtimestamp(max(stamps), timezone.utc).isoformat() if stamps else None
    # Names/ids/paths never enter persisted provenance. Hash numeric inputs only.
    inputs = [[asdict(r) for r in s.requests] for s in sessions]
    calibration = [[c.input_tokens, c.cached_tokens, c.output_tokens, c.seconds]
                   for c in compactions]
    fingerprint = hashlib.sha256(json.dumps([inputs, calibration], sort_keys=True).encode()).hexdigest()
    old = previous_measurement(path)
    old_cutoff = timestamp(old.get("observed_through"))
    advanced = (cutoff is not None and old_cutoff is not None
                and datetime.fromisoformat(cutoff) > old_cutoff)
    fresh = advanced and not reuse_samples and old.get("input_sha256") != fingerprint
    reason = None if fresh else ("reused_samples" if reuse_samples else
             "request_timestamps_missing" if not cutoff else
             "baseline_unknown" if not old_cutoff else "no_new_observations")
    completed = old.get("completed_at") if timestamp(old.get("completed_at")) else None
    return {"observed_through": cutoff, "completed_at": now.isoformat() if fresh else completed,
            "run_at": now.isoformat(), "result": "success", "mode": "new_sampling" if fresh else "rebuild",
            "missing_reason": reason, "input_sha256": fingerprint}


def record_failure(path, reason):
    """Keep the previous numeric result and successful measurement time on failure."""
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text())
        snapshot = data["snapshot"]
        if not isinstance(snapshot, dict):
            return
    except (ValueError, KeyError, TypeError):
        return
    meta = previous_measurement(path)
    snapshot["measurement"] = meta
    meta.update(run_at=datetime.now(timezone.utc).isoformat(), result="failure",
                mode="failed", missing_reason=reason)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
