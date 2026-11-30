"""Helpers for the ZIP -> congressional district crosswalk (ticket #8).

All functions take and return polars frames or plain values so they can be
tested on tiny fixtures. Pipeline overview is in scripts/gather/30_zip_district.py.
"""
from __future__ import annotations

import polars as pl

# FIPS -> (USPS, name as used in Census folder names, with underscores)
STATES: dict[str, tuple[str, str]] = {
    "01": ("AL", "Alabama"), "02": ("AK", "Alaska"), "04": ("AZ", "Arizona"),
    "05": ("AR", "Arkansas"), "06": ("CA", "California"), "08": ("CO", "Colorado"),
    "09": ("CT", "Connecticut"), "10": ("DE", "Delaware"),
    "11": ("DC", "District_of_Columbia"), "12": ("FL", "Florida"),
    "13": ("GA", "Georgia"), "15": ("HI", "Hawaii"), "16": ("ID", "Idaho"),
    "17": ("IL", "Illinois"), "18": ("IN", "Indiana"), "19": ("IA", "Iowa"),
    "20": ("KS", "Kansas"), "21": ("KY", "Kentucky"), "22": ("LA", "Louisiana"),
    "23": ("ME", "Maine"), "24": ("MD", "Maryland"), "25": ("MA", "Massachusetts"),
    "26": ("MI", "Michigan"), "27": ("MN", "Minnesota"), "28": ("MS", "Mississippi"),
    "29": ("MO", "Missouri"), "30": ("MT", "Montana"), "31": ("NE", "Nebraska"),
    "32": ("NV", "Nevada"), "33": ("NH", "New_Hampshire"), "34": ("NJ", "New_Jersey"),
    "35": ("NM", "New_Mexico"), "36": ("NY", "New_York"), "37": ("NC", "North_Carolina"),
    "38": ("ND", "North_Dakota"), "39": ("OH", "Ohio"), "40": ("OK", "Oklahoma"),
    "41": ("OR", "Oregon"), "42": ("PA", "Pennsylvania"), "44": ("RI", "Rhode_Island"),
    "45": ("SC", "South_Carolina"), "46": ("SD", "South_Dakota"), "47": ("TN", "Tennessee"),
    "48": ("TX", "Texas"), "49": ("UT", "Utah"), "50": ("VT", "Vermont"),
    "51": ("VA", "Virginia"), "53": ("WA", "Washington"), "54": ("WV", "West_Virginia"),
    "55": ("WI", "Wisconsin"), "56": ("WY", "Wyoming"), "60": ("AS", "American_Samoa"),
    "66": ("GU", "Guam"), "69": ("MP", "Northern_Mariana_Islands"),
    "72": ("PR", "Puerto_Rico"), "78": ("VI", "United_States_Virgin_Islands"),
}
USPS_OF = {f: v[0] for f, v in STATES.items()}

# States whose congressional map changed for the 120th Congress (the November
# 2026 election), per the Census Bureau's 120th Congress block equivalency
# files. See docs/district-maps-2026.md for sources and the Missouri note.
REDRAWN_FIPS = ["01", "06", "12", "22", "37", "39", "47", "48", "49"]

OUT_COLUMNS = ["zip", "zcta", "state", "district", "pop_share", "method", "map_vintage", "zip_match"]


def share_within(df: pl.DataFrame, weight: str, group: str = "zcta") -> pl.DataFrame:
    """Add `share` = weight / sum(weight) within `group`; groups with zero total are dropped."""
    tot = pl.col(weight).sum().over(group)
    return df.with_columns((pl.col(weight) / tot).alias("share")).filter(tot > 0)


def census_rel_shares(rel: pl.DataFrame) -> pl.DataFrame:
    """Land-area shares from the Census CD-to-ZCTA relationship file.

    `rel` needs GEOID_CD119_20, GEOID_ZCTA5_20, AREALAND_PART. Rows with no
    ZCTA (district area outside any ZCTA) and the ZZ water code are dropped.
    """
    d = (
        rel.filter(pl.col("GEOID_ZCTA5_20").is_not_null() & (pl.col("GEOID_ZCTA5_20") != ""))
        .filter(~pl.col("GEOID_CD119_20").str.ends_with("ZZ"))
        .select(
            zcta=pl.col("GEOID_ZCTA5_20"),
            fips=pl.col("GEOID_CD119_20").str.slice(0, 2),
            district=pl.col("GEOID_CD119_20").str.slice(2),
            w=pl.col("AREALAND_PART").cast(pl.Float64),
        )
    )
    d = share_within(d, "w")
    return d.select("zcta", "fips", "district", pl.col("share").alias("pop_share"),
                    pl.lit("census_rel").alias("method"))


def block_shares(zb: pl.DataFrame, bef: pl.DataFrame, pop: pl.DataFrame) -> pl.DataFrame:
    """Population (fallback: land-area) shares of each ZCTA by new district.

    zb:  block_geoid, zcta, area (block land area inside the ZCTA; blocks nest in ZCTAs)
    bef: block_geoid, fips, district        (Census block equivalency file)
    pop: block_geoid, pop                   (2020 census P1_001N)
    A ZCTA whose total population is zero is weighted by land area instead.
    Blocks missing from `pop` count as 0 population.
    """
    j = (
        zb.join(bef, on="block_geoid", how="inner")
        .filter(pl.col("district") != "ZZ")
        .join(pop, on="block_geoid", how="left")
        .with_columns(pl.col("pop").fill_null(0).cast(pl.Float64), pl.col("area").cast(pl.Float64))
    )
    g = j.group_by("zcta", "fips", "district").agg(pl.col("pop").sum(), pl.col("area").sum())
    zero = g.group_by("zcta").agg(pl.col("pop").sum().alias("tot")).filter(pl.col("tot") <= 0)["zcta"]
    use_pop = g.filter(~pl.col("zcta").is_in(zero.implode())).with_columns(pl.col("pop").alias("w"), pl.lit("computed_pop").alias("method"))
    use_area = g.filter(pl.col("zcta").is_in(zero.implode())).with_columns(pl.col("area").alias("w"), pl.lit("computed_area").alias("method"))
    d = share_within(pl.concat([use_pop, use_area]), "w")
    return d.filter(pl.col("share") > 0).select(
        "zcta", "fips", "district", pl.col("share").alias("pop_share"), "method"
    )


def assign_zip_to_zcta(zips, zctas, max_nearest_m: float = 50_000.0):
    """Map each ZIP point to a ZCTA.

    zips:  GeoDataFrame with `zip` and point geometry (EPSG:4326)
    zctas: GeoDataFrame with `zcta` and polygon geometry (any CRS)
    Order of preference: same code (`zcta_equal`), point inside a ZCTA
    (`point_in_zcta`), nearest ZCTA within `max_nearest_m` metres (`nearest_zcta`).
    ZIPs with none of these are omitted.
    """
    import geopandas as gpd  # local import so pure-polars tests stay light

    known = set(zctas["zcta"])
    out = []
    eq = zips[zips["zip"].isin(known)]
    out.append(eq[["zip"]].assign(zcta=eq["zip"], zip_match="zcta_equal"))
    rest = zips[~zips["zip"].isin(known)]
    if len(rest):
        z = zctas.to_crs(5070)
        r = rest.to_crs(5070)
        hit = gpd.sjoin(r, z[["zcta", "geometry"]], how="left", predicate="within")
        hit = hit[~hit.index.duplicated(keep="first")]
        inside = hit[hit["zcta"].notna()]
        out.append(inside[["zip", "zcta"]].assign(zip_match="point_in_zcta"))
        miss = r.loc[~r.index.isin(inside.index)]
        if len(miss):
            near = gpd.sjoin_nearest(miss, z[["zcta", "geometry"]], how="inner",
                                     max_distance=max_nearest_m)
            near = near[~near.index.duplicated(keep="first")]
            out.append(near[["zip", "zcta"]].assign(zip_match="nearest_zcta"))
    import pandas as pd
    return pd.concat(out, ignore_index=True)


def _name(df: pl.DataFrame, names: list[str]) -> pl.DataFrame:
    df.columns = names
    return df


def read_pl_block_pop(geo_path, part1_path) -> pl.DataFrame:
    """Block-level total population (P1_001N) from a 2020 PL 94-171 state file pair.

    Both files are headerless, pipe-delimited. Geo: col 2 SUMLEV, 7 LOGRECNO,
    8 GEOID ("7500000US" + 15-digit block). Part 1: col 4 LOGRECNO, 5 P0010001.
    """
    geo = pl.read_csv(
        geo_path, separator="|", has_header=False, infer_schema=False,
        encoding="utf8-lossy", columns=[2, 7, 8], quote_char=None,
    ).pipe(_name, ["sumlev", "logrecno", "geoid"]).filter(pl.col("sumlev") == "750")
    p1 = pl.read_csv(
        part1_path, separator="|", has_header=False, infer_schema=False,
        encoding="utf8-lossy", columns=[4, 5], quote_char=None,
    ).pipe(_name, ["logrecno", "pop"])
    return (
        geo.join(p1, on="logrecno", how="inner")
        .select(block_geoid=pl.col("geoid").str.slice(-15), pop=pl.col("pop").cast(pl.Int64))
    )
