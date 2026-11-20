"""Aggregate LODES block OD flows to tract OD pairs using crosswalk block centers."""
from pathlib import Path
import argparse, gzip
import pandas as pd

def build(od_path: Path, xwalk_path: Path, output: Path, county: str = "49049"):
    od = pd.read_csv(od_path, dtype={"w_geocode": str, "h_geocode": str})
    required = {"w_geocode", "h_geocode", "S000"}
    if not required.issubset(od): raise ValueError(f"OD file missing {required-set(od)}")
    xw = pd.read_csv(xwalk_path, usecols=["tabblk2020", "blklatdd", "blklondd"], dtype={"tabblk2020": str})
    required_x = {"tabblk2020", "blklatdd", "blklondd"}
    if not required_x.issubset(xw): raise ValueError(f"Crosswalk missing {required_x-set(xw)}")
    xw = xw.drop_duplicates("tabblk2020").set_index("tabblk2020")
    for col in ("w_geocode", "h_geocode"):
        od[col] = od[col].str.zfill(15)
    od["workers"] = pd.to_numeric(od.S000, errors="raise")
    # LODES rows should be unique by workplace/residence block. Reject conflicting duplicates;
    # exact duplicate rows are safely collapsed so they cannot inflate the flow totals.
    duplicated = od.duplicated(["w_geocode", "h_geocode"], keep=False)
    if duplicated.any():
        conflicts = od.loc[duplicated].groupby(["w_geocode", "h_geocode"]).S000.nunique()
        if (conflicts > 1).any():
            raise ValueError(f"Conflicting duplicate OD pairs: {(conflicts > 1).sum():,}")
        before = len(od)
        od = od.drop_duplicates(["w_geocode", "h_geocode"], keep="first")
        print(f"Exact duplicate OD pairs removed={before-len(od):,}")
    od["home_tract"] = od.h_geocode.str[:11]
    od["work_tract"] = od.w_geocode.str[:11]
    home_inside = od.home_tract.str[:5].eq(county)
    work_inside = od.work_tract.str[:5].eq(county)
    keep = home_inside | work_inside
    print(f"LODES rows={len(od):,}; retained_workers={od.loc[keep,'workers'].sum():,.0f}; through_workers={od.loc[~keep,'workers'].sum():,.0f}; total={od.workers.sum():,.0f}")
    od = od.loc[keep].copy()
    before = od.workers.sum()
    od = od.loc[od.home_tract != od.work_tract].copy()
    print(f"Intra-tract workers removed={before-od.workers.sum():,.0f}")
    od = od.loc[od.workers > 0]
    # Zone representative centers are weighted by OD workers at block level. This is a demand-derived proxy,
    # since this supplied OD file alone does not contain complete RAC/WAC totals.
    def weighted(block_col, tract_col, role):
        tmp = od.groupby([tract_col, block_col], as_index=False).workers.sum()
        coords = tmp[block_col].map(xw.blklatdd), tmp[block_col].map(xw.blklondd)
        tmp["lat"], tmp["lon"] = coords
        tmp = tmp.dropna(subset=["lat", "lon"])
        tmp["lat_w"], tmp["lon_w"] = tmp.lat*tmp.workers, tmp.lon*tmp.workers
        out = tmp.groupby(tract_col).agg(weight=("workers","sum"), lat_w=("lat_w","sum"), lon_w=("lon_w","sum"))
        out[role+"_lat"] = out.lat_w/out.weight; out[role+"_lon"] = out.lon_w/out.weight
        return out[[role+"_lat",role+"_lon"]]
    # Work coordinates use workplace blocks, home coordinates use residence blocks.
    homes = weighted("h_geocode", "home_tract", "home")
    works = weighted("w_geocode", "work_tract", "work")
    flows = od.groupby(["home_tract","work_tract"],as_index=False).workers.sum()
    flows = flows.merge(homes,on="home_tract",how="left").merge(works,on="work_tract",how="left")
    output.parent.mkdir(parents=True,exist_ok=True); flows.to_csv(output,index=False)
    print(f"tract pairs={len(flows):,}; missing home/work centers={flows[['home_lat','work_lat']].isna().any(axis=1).sum():,}; output={output}")

if __name__ == "__main__":
    p=argparse.ArgumentParser(); p.add_argument("--od",default="data/raw/ut_od_main_JT00_2023.csv.gz"); p.add_argument("--xwalk",default="data/raw/ut_xwalk.csv.gz"); p.add_argument("--out",default="data/interim/od_zones.csv")
    a=p.parse_args(); build(Path(a.od),Path(a.xwalk),Path(a.out))
