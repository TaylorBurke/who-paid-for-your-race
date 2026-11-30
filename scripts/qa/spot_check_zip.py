"""Spot-check ZIPs in data/processed/zip_district.csv against Census TIGERweb.

TIGERweb "120th Congressional Districts" (layer 0) is the Census Bureau's
published polygon layer for the maps used in November 2026. It is an
independent computation from ours (we aggregate block equivalency files and
2020 block population; this overlays the district polygons on the ZCTA
polygon). Pass rule, per ZIP:
  - every district where our pop_share >= 5% intersects the ZCTA polygon, and
  - every district covering >= 10% of the ZCTA polygon's area is in our output.
Prints a markdown table. The House "Find Your Representative" lookup is a manual
check (see docs/spot-checks-zip.md); nothing here touches house.gov.
Usage: WPFYR_RAW_DIR=... uv run python scripts/qa/spot_check_zip.py [zip ...]
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import polars as pl
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wpfyr.paths import REPO_ROOT, raw_dir

DEFAULT = ["78701", "77002", "90210", "94110", "43215", "28382", "84047", "36785", "33312", "70062",
           "37016", "38103", "63015", "10118", "11358", "48044", "82001", "99501", "05601", "20500"]
URL = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Legislative/MapServer/0/query"


def tiger_districts(geom) -> gpd.GeoDataFrame:
    params = {"f": "geojson", "where": "1=1", "geometry": json.dumps(
        {"rings": [list(map(list, p.exterior.coords)) for p in (geom.geoms if geom.geom_type == "MultiPolygon" else [geom])],
         "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryPolygon", "spatialRel": "esriSpatialRelIntersects", "inSR": "4326",
        "outSR": "4326", "outFields": "GEOID,STATE,BASENAME", "returnGeometry": "true",
        "maxAllowableOffset": "0.0005"}
    req = urllib.request.Request(URL, data=urllib.parse.urlencode(params).encode(),
                                 headers={"User-Agent": "who-paid-for-your-race-spot-check"})
    with urllib.request.urlopen(req, timeout=120) as r:
        gj = json.load(r)
    return gpd.GeoDataFrame.from_features(gj["features"], crs="EPSG:4326")


def main(zips: list[str]) -> None:
    d = pl.read_csv(REPO_ROOT / "data/processed/zip_district.csv",
                    schema_overrides={"zip": pl.String, "zcta": pl.String, "district": pl.String})
    zctas = gpd.read_file(f"zip://{raw_dir()/'census/cb_2020_us_zcta520_500k.zip'}")[["ZCTA5CE20", "geometry"]]
    zctas = zctas.set_index("ZCTA5CE20")
    print("| ZIP | ZCTA | Ours (state-district share) | TIGERweb 120th, area share of ZCTA | Result |\n|---|---|---|---|---|")
    ok = 0
    for z in zips:
        rows = d.filter(pl.col("zip") == z)
        if rows.is_empty():
            print(f"| {z} | - | not in output | - | FAIL |")
            continue
        zcta = rows["zcta"][0]
        ours = {(r["state"], r["district"]): r["pop_share"] for r in rows.iter_rows(named=True)}
        g = zctas.loc[zcta, "geometry"]
        t = tiger_districts(g)
        t["key"] = [(g_[:2], g_[2:]) for g_ in t["GEOID"]]
        from wpfyr.zipdist import USPS_OF
        t["key"] = [(USPS_OF.get(a, a), b) for a, b in t["key"]]
        a = t.to_crs(5070).intersection(gpd.GeoSeries([g], crs="EPSG:4326").to_crs(5070).iloc[0]).area
        tot = gpd.GeoSeries([g], crs="EPSG:4326").to_crs(5070).area.iloc[0]
        tshare = dict(zip(t["key"], (a / tot).round(3)))
        miss1 = [k for k, v in ours.items() if v >= 0.05 and k not in tshare]
        miss2 = [k for k, v in tshare.items() if v >= 0.10 and k not in ours]
        res = "PASS" if not (miss1 or miss2) else f"FAIL {miss1 + miss2}"
        ok += res == "PASS"
        fmt = lambda m: ", ".join(f"{k[0]}-{k[1]} {v:.0%}" for k, v in sorted(m.items(), key=lambda x: -x[1]) if v >= 0.01) or "-"
        print(f"| {z} | {zcta} | {fmt(ours)} | {fmt(tshare)} | {res} |")
    print(f"\n{ok}/{len(zips)} pass")


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT)
