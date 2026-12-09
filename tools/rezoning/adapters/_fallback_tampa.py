"""City of Tampa fallback: the city's own open data layer "Development Coordination Locations"
(arcgis.tampagov.net OpenData/Planning/MapServer/31, refreshed nightly from Accela).
Used by accela_tampa.py only when the Accela portal itself cannot be read.

Gives: case number, address, status text, created date, tentative City Council hearing date,
map point and the Accela link. Does not give acreage, applicant, or current/proposed zoning
(the pipeline's address-to-parcel lookup fills parcel and acreage). It also cannot tell a PD
rezoning from a standard one, and closed cases drop off the layer, so existing records keep
their stored category and (unless a future hearing date is posted) their stored status.
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _arcgis_fallback as A  # noqa: E402

LAYER = "https://arcgis.tampagov.net/arcgis/rest/services/OpenData/Planning/MapServer/31"
SOURCE = "City of Tampa open data (Development Coordination Locations); Accela unavailable"


def fetch(since, refresh):
    today = dt.date.today().isoformat()
    refresh = set(refresh or [])
    feats = A.query(LAYER, "RECORDALIAS = 'Rezoning'")
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        num = (a.get("RECORDID") or "").strip()
        if not num:
            continue
        filed = A.ms_date(a.get("CREATEDDATE"))
        known = num in refresh
        if not known and (not filed or filed < since):
            continue
        hdate = A.us_date(a.get("TENTATIVEHEARING"))
        future = bool(hdate and hdate >= today)
        lat, lon = A.point(f.get("geometry"))
        addr = (a.get("ADDRESS") or "").strip()
        if addr and (a.get("UNIT") or "").strip():
            addr += f" {a['UNIT'].strip()}"
        rec = A.blank(
            jurisdiction="City of Tampa", county="Hillsborough", app_num=num,
            category="Rezoning", app_type="Rezoning", keep_category=True,
            project_name=a.get("NEIGHBORHOOD") and f"{a['NEIGHBORHOOD']} rezoning",
            address=f"{addr}, Tampa, FL" if addr else None,
            filed_date=filed, url=a.get("URL"), lat=lat, lon=lon, source=SOURCE,
            status_raw=f"Open data: {a.get('APPSTATUS') or 'unknown'}"
            + (f"; tentative hearing {hdate}" if hdate else ""),
        )
        if known:  # keep the richer Accela details already stored
            rec["project_name"] = rec["app_type"] = rec["url"] = rec["filed_date"] = rec["address"] = rec["lat"] = rec["lon"] = None
        if hdate:
            rec["hearings"] = [{"body": "City Council", "date": hdate, "result": None}]
        if future:
            rec["status"] = "Hearing Scheduled"
            if known:
                rec["keep_status"] = ["Continued"]
        else:
            rec["status"] = "Filed"
            rec["keep_status"] = True  # an existing record keeps what we already know
        out.append(rec)
    missing = refresh - {r["app_num"] for r in out}
    A.log("tampa-fallback", f"{len(feats)} rezonings in layer, {len(out)} returned, "
          f"{len(missing)} open records not in layer (left unchanged)")
    return out


if __name__ == "__main__":
    import json
    s = sys.argv[1] if len(sys.argv) > 1 else (dt.date.today() - dt.timedelta(days=21)).isoformat()
    print(json.dumps(fetch(s, sys.argv[2].split(",") if len(sys.argv) > 2 else []), indent=2))
