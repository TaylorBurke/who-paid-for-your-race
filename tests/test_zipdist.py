import geopandas as gpd
import polars as pl
import pytest
from shapely.geometry import Point, box

from wpfyr.zipdist import assign_zip_to_zcta, block_shares, census_rel_shares, read_pl_block_pop


def test_census_rel_shares_area_weights_and_filters():
    rel = pl.DataFrame({
        "GEOID_CD119_20": ["3601", "3601", "3602", "3600", "36ZZ", "3601"],
        "GEOID_ZCTA5_20": ["10001", "10002", "10002", "00000", "10001", None],
        "AREALAND_PART": [75.0, 10.0, 30.0, 0.0, 5.0, 99.0],
    })
    out = census_rel_shares(rel).sort("zcta", "district")
    # 10001 only keeps 3601 (ZZ and null-ZCTA rows dropped) -> share 1.0
    assert out.filter(pl.col("zcta") == "10001")["pop_share"].to_list() == [1.0]
    r = out.filter(pl.col("zcta") == "10002")
    assert r["district"].to_list() == ["01", "02"]
    assert r["pop_share"].to_list() == pytest.approx([0.25, 0.75])
    assert set(out["method"]) == {"census_rel"}
    assert out["fips"].to_list()[0] == "36"
    # zero-area ZCTA (00000) is dropped rather than dividing by zero
    assert "00000" not in out["zcta"].to_list()


def test_block_shares_population_and_area_fallback():
    zb = pl.DataFrame({
        "zcta": ["A", "A", "A", "B", "B"],
        "block_geoid": ["b1", "b2", "b3", "b4", "b5"],
        "area": [1, 1, 1, 10, 30],
    })
    bef = pl.DataFrame({
        "block_geoid": ["b1", "b2", "b3", "b4", "b5"],
        "fips": ["48"] * 5,
        "district": ["10", "10", "37", "10", "37"],
    })
    pop = pl.DataFrame({"block_geoid": ["b1", "b2", "b3"], "pop": [30, 10, 60]})  # B has no people
    out = block_shares(zb, bef, pop).sort("zcta", "district")
    a = out.filter(pl.col("zcta") == "A")
    assert a["pop_share"].to_list() == pytest.approx([0.4, 0.6])
    assert set(a["method"]) == {"computed_pop"}
    b = out.filter(pl.col("zcta") == "B")
    assert b["pop_share"].to_list() == pytest.approx([0.25, 0.75])
    assert set(b["method"]) == {"computed_area"}


def test_assign_zip_to_zcta_order_of_preference():
    zctas = gpd.GeoDataFrame(
        {"zcta": ["10001", "10002"]},
        geometry=[box(-74.01, 40.70, -74.00, 40.71), box(-74.00, 40.70, -73.99, 40.71)],
        crs="EPSG:4326",
    )
    zips = gpd.GeoDataFrame(
        {"zip": ["10001", "10118", "10199", "99999"]},
        geometry=[Point(0, 0), Point(-73.995, 40.705), Point(-74.0, 40.7101), Point(-100, 40)],
        crs="EPSG:4326",
    )
    out = assign_zip_to_zcta(zips, zctas, max_nearest_m=500).set_index("zip")
    assert out.loc["10001", "zip_match"] == "zcta_equal"          # same code wins even off-polygon
    assert (out.loc["10118", "zcta"], out.loc["10118", "zip_match"]) == ("10002", "point_in_zcta")
    assert out.loc["10199", "zip_match"] in ("point_in_zcta", "nearest_zcta")
    assert "99999" not in out.index                                # too far from any ZCTA


def test_read_pl_block_pop(tmp_path):
    geo = tmp_path / "xxgeo2020.pl"
    p1 = tmp_path / "xx000012020.pl"
    geo.write_text(
        "PLST|XX|040|00|00|000|00|0000001|0400000US01|01\n"
        "PLST|XX|750|00|00|000|00|0000002|7500000US010010201001000|x\n"
        "PLST|XX|750|00|00|000|00|0000003|7500000US010010201001001|x\n"
    )
    p1.write_text("PLST|XX|000|01|0000001|100|1\nPLST|XX|000|01|0000002|42|1\nPLST|XX|000|01|0000003|0|1\n")
    out = read_pl_block_pop(geo, p1).sort("block_geoid")
    assert out["block_geoid"].to_list() == ["010010201001000", "010010201001001"]
    assert out["pop"].to_list() == [42, 0]
