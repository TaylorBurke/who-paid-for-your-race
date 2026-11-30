"""Build data/processed/zip_district.csv: ZIP -> congressional district(s) for the 2026 election.

Steps (see docs/data-sources.md and docs/district-maps-2026.md):
 1. Census 119th CD <-> ZCTA relationship file: land-area shares (`census_rel`)
    for every state whose map did NOT change for the 120th Congress.
 2. Nine states redrew (REDRAWN_FIPS). Census 120th Congress block equivalency
    files + ZCTA<->block relationship file + 2020 block population (PL 94-171)
    give population shares (`computed_pop`; `computed_area` only where a ZCTA has
    zero population). Every ZCTA touching a redrawn state is recomputed from
    blocks, including the out-of-state part, so shares sum to 1.
 3. ZIP -> ZCTA: GeoNames ZIP centroids (CC BY 4.0) + Census cartographic
    ZCTA polygons. Same code, else point-in-polygon, else nearest within 50 km.

Run with WPFYR_RAW_DIR set; downloads are cached and logged in data/manifest.json.
"""
from __future__ import annotations

import io
import sys
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wpfyr.paths import REPO_ROOT, raw_dir
from wpfyr.provenance import download
from wpfyr.zipdist import (
    OUT_COLUMNS, REDRAWN_FIPS, STATES, USPS_OF, assign_zip_to_zcta, block_shares,
    census_rel_shares, read_pl_block_pop,
)

OUT = REPO_ROOT / "data" / "processed" / "zip_district.csv"
CENSUS = "https://www2.census.gov/"
PD = "Public domain (U.S. government work, U.S. Census Bureau)"
VINTAGE = {"census_rel": "119th", "computed_pop": "120th", "computed_area": "120th"}


def fetch_inputs() -> dict[str, Path]:
    return {
        "rel": download(CENSUS + "geo/docs/maps-data/data/rel2020/cd-sld/tab20_cd11920_zcta520_natl.txt",
                        "census/tab20_cd11920_zcta520_natl.txt", license=PD,
                        notes="119th Congress CD to 2020 ZCTA relationship file (land-area parts)"),
        "zb": download(CENSUS + "geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_tabblock20_natl.txt",
                       "census/tab20_zcta520_tabblock20_natl.txt", license=PD,
                       notes="2020 ZCTA to 2020 tabulation block relationship file"),
        "bef": download(CENSUS + "programs-surveys/decennial/rdo/mapping-files/2027/120-congressional-district-befs/cd120.zip",
                        "districts/cd120_befs.zip", license=PD,
                        notes="120th Congress block equivalency files (maps for the Nov 2026 election); regenerated 2026-10-07 for Missouri"),
        "zcta_shp": download(CENSUS + "geo/tiger/GENZ2020/shp/cb_2020_us_zcta520_500k.zip",
                             "census/cb_2020_us_zcta520_500k.zip", license=PD,
                             notes="2020 cartographic boundary ZCTAs, 1:500k"),
        "geonames": download("https://download.geonames.org/export/zip/US.zip", "zip/geonames_US.zip",
                             license="CC BY 4.0, credit GeoNames (https://www.geonames.org)",
                             notes="US postal codes with centroids, used for ZIP to ZCTA"),
    }


def fetch_pl_pop(fips_list: list[str]) -> pl.DataFrame:
    frames = []
    for fips in fips_list:
        usps, name = STATES[fips]
        lo = usps.lower()
        zpath = download(
            f"{CENSUS}programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/{name}/{lo}2020.pl.zip",
            f"census/pl94171/{lo}2020.pl.zip", license=PD,
            notes="2020 Census PL 94-171 redistricting data, block population",
        )
        with tempfile.TemporaryDirectory(dir=raw_dir()) as tmp, zipfile.ZipFile(zpath) as zf:
            zf.extract(f"{lo}geo2020.pl", tmp)
            zf.extract(f"{lo}000012020.pl", tmp)
            frames.append(read_pl_block_pop(Path(tmp) / f"{lo}geo2020.pl", Path(tmp) / f"{lo}000012020.pl"))
    return pl.concat(frames)


def read_zcta_blocks(path: Path) -> pl.DataFrame:
    return (
        pl.read_csv(path, separator="|", infer_schema=False, quote_char=None,
                    columns=["GEOID_ZCTA5_20", "GEOID_TABBLOCK_20", "AREALAND_PART"])
        .filter(pl.col("GEOID_ZCTA5_20").is_not_null() & (pl.col("GEOID_ZCTA5_20") != ""))
        .select(zcta="GEOID_ZCTA5_20", block_geoid="GEOID_TABBLOCK_20", area=pl.col("AREALAND_PART").cast(pl.Float64))
    )


def read_bef(path: Path) -> pl.DataFrame:
    with zipfile.ZipFile(path) as zf, zf.open("NationalCD120.txt") as f:
        return pl.read_csv(io.BytesIO(f.read()), infer_schema=False).select(
            block_geoid="GEOID", fips="STATEFP", district="CDFP")


def read_geonames(path: Path) -> gpd.GeoDataFrame:
    with zipfile.ZipFile(path) as zf, zf.open("US.txt") as f:
        df = pd.read_csv(f, sep="\t", header=None, dtype={1: str}, usecols=[1, 4, 9, 10],
                         names=None)
    df.columns = ["zip", "gn_state", "lat", "lon"]
    df = df.dropna(subset=["lat", "lon"])
    df = df[df["zip"].str.fullmatch(r"\d{5}")].drop_duplicates("zip", keep="first")
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326")


def build() -> pd.DataFrame:
    p = fetch_inputs()
    rel = pl.read_csv(p["rel"], separator="|", infer_schema=False, quote_char=None,
                      columns=["GEOID_CD119_20", "GEOID_ZCTA5_20", "AREALAND_PART"]
                      ).with_columns(pl.col("AREALAND_PART").cast(pl.Float64))
    base = census_rel_shares(rel)

    zb = read_zcta_blocks(p["zb"])
    zb = zb.with_columns(fips=pl.col("block_geoid").str.slice(0, 2))
    affected = zb.filter(pl.col("fips").is_in(REDRAWN_FIPS))["zcta"].unique()
    zb = zb.filter(pl.col("zcta").is_in(affected.implode()))
    need = sorted(zb["fips"].unique().to_list())
    print(f"{len(affected)} ZCTAs touch a redrawn state; fetching block population for {len(need)} states: "
          + " ".join(USPS_OF[f] for f in need))
    pop = fetch_pl_pop(need)
    computed = block_shares(zb.drop("fips"), read_bef(p["bef"]), pop)

    zd = pl.concat([base.filter(~pl.col("zcta").is_in(affected.implode())), computed]).with_columns(
        state=pl.col("fips").replace_strict(USPS_OF, default=None),
        map_vintage=pl.col("method").replace_strict(VINTAGE),
    ).filter(pl.col("state").is_not_null())

    zips = read_geonames(p["geonames"])
    zctas = gpd.read_file(f"zip://{p['zcta_shp']}")[["ZCTA5CE20", "geometry"]].rename(columns={"ZCTA5CE20": "zcta"})
    z2z = assign_zip_to_zcta(zips, zctas)
    print("ZIP match:", z2z["zip_match"].value_counts().to_dict(), "| GeoNames ZIPs:", len(zips))

    out = (
        pl.from_pandas(z2z).join(zd, on="zcta", how="inner")
        .with_columns(pop_share=pl.col("pop_share").round(6))
        .filter(pl.col("pop_share") > 0)
        .select(OUT_COLUMNS)
        .sort(["zip", "state", "district"])
    )
    return out


def main() -> None:
    out = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.write_csv(OUT)
    n = out["zip"].n_unique()
    split = out.group_by("zip").len().filter(pl.col("len") > 1).height
    print(f"wrote {OUT} ({OUT.stat().st_size/1e6:.1f} MB): {out.height} rows, {n} ZIPs, {split} split ZIPs")
    print(out["method"].value_counts().to_dicts())


if __name__ == "__main__":
    main()
