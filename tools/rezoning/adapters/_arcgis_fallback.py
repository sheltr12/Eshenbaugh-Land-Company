"""Shared helpers for official county/city ArcGIS feeds used as fallbacks when a primary
portal (Accela, Legistar) refuses this server. Not an adapter itself (no JURISDICTIONS).

Fallback records follow SPEC.md, plus two optional flags the pipeline understands:
  keep_status=True    for an existing record, keep the stored status (the feed cannot see outcomes)
  keep_category=True  for an existing record, keep the stored category (the feed cannot tell PD
                      from a standard rezoning)
New records always carry the status and category the feed gives.
"""
import datetime as dt
import sys
import time

import requests

UA = "ELC-RezoningTracker/1.0"  # tampagov.net refuses crawler-style "(compatible; +url)" strings
_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept": "application/json"})


def log(tag, *a):
    print(f"[{tag}]", *a, file=sys.stderr)


def query(layer_url, where="1=1", out_fields="*", geometry=True, page=1000, tries=3):
    """All features matching `where`, paged, geometry in WGS84."""
    feats, offset = [], 0
    while True:
        params = {"where": where, "outFields": out_fields, "returnGeometry": "true" if geometry else "false",
                  "outSR": 4326, "f": "json", "resultOffset": offset, "resultRecordCount": page,
                  "orderByFields": "OBJECTID"}
        last = None
        for i in range(tries):
            try:
                r = _session.get(f"{layer_url}/query", params=params, timeout=60)
                r.raise_for_status()
                d = r.json()
                if "error" in d:
                    raise RuntimeError(d["error"])
                break
            except Exception as e:  # noqa: BLE001
                last, d = e, None
                time.sleep(2 * (i + 1))
        if d is None:
            raise RuntimeError(f"ArcGIS query failed {layer_url}: {last}")
        got = d.get("features") or []
        feats += got
        if not d.get("exceededTransferLimit") or not got:
            return feats
        offset += len(got)
        time.sleep(0.3)


def ms_date(v):
    if v in (None, ""):
        return None
    try:
        return dt.datetime.fromtimestamp(int(v) / 1000, dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def us_date(s):
    """'04/08/2027' -> '2027-04-08'; anything else -> None."""
    try:
        return dt.datetime.strptime((s or "").strip(), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return None


def point(geom):
    """(lat, lon) from a point or polygon geometry, else (None, None)."""
    if not geom:
        return None, None
    if "x" in geom and "y" in geom:
        return round(geom["y"], 6), round(geom["x"], 6)
    rings = geom.get("rings")
    if rings and rings[0]:
        pts = rings[0]
        return (round(sum(p[1] for p in pts) / len(pts), 6), round(sum(p[0] for p in pts) / len(pts), 6))
    return None, None


def blank(**kw):
    rec = {k: None for k in ("jurisdiction", "county", "app_num", "category", "app_type", "project_name",
                             "description", "applicant", "address", "acres", "from_zoning", "to_zoning",
                             "from_flu", "to_flu", "filed_date", "status", "status_raw", "decision_date",
                             "url", "docs_url", "lat", "lon", "source")}
    rec["parcel_ids"], rec["hearings"] = [], []
    rec.update(kw)
    return rec
