"""Polk County fallback: the county's "Public Hearing Case Locations" layer
(gis.polkfl.gov Planning/Public_Hearing_Case_Locations/FeatureServer/0), the data behind its
Public Hearing Project Viewer. Used by accela_polk.py only when Polk's Accela portal cannot be read.

Gives, for each case currently noticed for hearing: case number (same as Accela, e.g.
LDCPAS-2026-16), case name, type, applicant, DRC / Planning Commission / BoCC / LUHO dates,
map point and a link to the county's case overview PDF. Cases leave the layer after their
hearings, so outcomes are not visible: existing records keep their stored status unless a
future hearing date is posted.
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _arcgis_fallback as A  # noqa: E402

LAYER = "https://gis.polkfl.gov/hosting/rest/services/Planning/Public_Hearing_Case_Locations/FeatureServer/0"
SOURCE = "Polk County Public Hearing Case Locations GIS; Accela unavailable"
TYPES = {  # ProjectType -> category (conditional uses, variances, text changes are out of scope)
    "CPA Small": "Comp Plan Amendment", "CPA Large": "Comp Plan Amendment", "LDCPAL": "Comp Plan Amendment",
    "Planned Development": "PD", "District Change": "Rezoning",
}
BODIES = (("DRC_Dt", "DRC"), ("PlCom_Dt", "Planning Commission"), ("LUHO_Dt", "LUHO"), ("BoCC_Dt", "BOCC"))


def fetch(since, refresh):
    today = dt.date.today().isoformat()
    refresh = set(refresh or [])
    feats = A.query(LAYER)
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        num = (a.get("CsNum") or "").strip()
        cat = TYPES.get((a.get("ProjectType") or "").strip())
        if not num or not cat:
            continue
        hs = []
        for fld, body in BODIES:
            d = A.ms_date(a.get(fld))
            if d:
                hs.append({"body": body, "date": d, "result": None})
        hs.sort(key=lambda h: h["date"])
        future = [h for h in hs if h["date"] >= today and h["body"] != "DRC"]
        lat, lon = A.point(f.get("geometry"))
        link = a.get("Link") or a.get("Link2")
        rec = A.blank(
            jurisdiction="Polk County", county="Polk", app_num=num, category=cat,
            app_type=a.get("ProjectType"), project_name=a.get("CsName"), applicant=a.get("Applcnt"),
            description=a.get("CsName"), filed_date=hs[0]["date"] if hs else None,
            hearings=hs, url=link, docs_url=link, lat=lat, lon=lon, source=SOURCE,
            status_raw="Public hearing layer" + (f"; next {future[0]['body']} {future[0]['date']}" if future else ""),
        )
        if num in refresh:  # keep the richer Accela details already stored
            for k in ("app_type", "description", "filed_date", "project_name", "applicant", "url", "docs_url", "lat", "lon"):
                rec[k] = None
            rec["keep_category"] = True
        if future:
            rec["status"] = "Hearing Scheduled"
            if num in refresh:
                rec["keep_status"] = ["Continued"]
        else:
            rec["status"] = "Filed"
            rec["keep_status"] = True
        out.append(rec)
    A.log("polk-fallback", f"{len(feats)} cases in layer, {len(out)} in scope; "
          f"{len(refresh - {r['app_num'] for r in out})} open records not in layer (left unchanged)")
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(fetch(sys.argv[1] if len(sys.argv) > 1 else "2026-01-01", []), indent=2))
