"""Download public source data and create tract/job destination layers."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from . import config


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, path: Path, params: dict | None = None, force: bool = False) -> None:
    if path.exists() and path.stat().st_size > 0 and not force:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, params=params, timeout=180, stream=True) as response:
        response.raise_for_status()
        with path.open("wb") as destination:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    destination.write(chunk)


def download_sources() -> dict:
    sources = {}
    force_refresh = os.getenv("REFRESH_PUBLIC_DATA", "").lower() in {"1", "true", "yes"}
    files = [
        (config.LODES_URL, config.LODES_FILE),
        (config.ACS_URL, config.ACS_TABLE_FILE),
        (config.TRACT_URL, config.TRACT_FILE),
        (config.BLOCK_GROUP_URL, config.BLOCK_GROUP_FILE),
        (config.BART_GTFS_URL, config.BART_GTFS),
    ]
    for url, path in files:
        download(url, path, force=force_refresh)
        sources[path.name] = {
            "url": url,
            "downloaded_at_utc": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
            "sha256": sha256_file(path),
        }

    token = os.getenv("AC_TRANSIT_API_TOKEN")
    if token:
        download(config.AC_TRANSIT_GTFS_URL, config.AC_TRANSIT_GTFS, params={"token": token}, force=force_refresh)
        sources[config.AC_TRANSIT_GTFS.name] = {
            "url": config.AC_TRANSIT_GTFS_URL,
            "downloaded_at_utc": datetime.fromtimestamp(config.AC_TRANSIT_GTFS.stat().st_mtime, timezone.utc).isoformat(),
            "token_used": True,
            "sha256": sha256_file(config.AC_TRANSIT_GTFS),
        }

    acs_raw = pd.read_csv(
        config.ACS_TABLE_FILE,
        sep="|",
        usecols=["GEO_ID", "B08201_E001", "B08201_E002"],
        dtype=str,
    )
    acs_raw["GEOID"] = acs_raw["GEO_ID"].str.replace(r"^1400000US", "", regex=True)
    acs = acs_raw.loc[
        acs_raw["GEO_ID"].str.match(r"^1400000US06(?:001|013)\d{6}$"),
        ["GEOID", "B08201_E001", "B08201_E002"],
    ].rename(
        columns={
            "B08201_E001": "households_total",
            "B08201_E002": "households_no_vehicle",
        }
    )
    acs["households_total"] = pd.to_numeric(acs["households_total"], errors="coerce")
    acs["households_no_vehicle"] = pd.to_numeric(acs["households_no_vehicle"], errors="coerce")
    acs.loc[acs["households_total"] < 0, "households_total"] = pd.NA
    acs.loc[acs["households_no_vehicle"] < 0, "households_no_vehicle"] = pd.NA
    acs["no_vehicle_share"] = acs["households_no_vehicle"] / acs["households_total"].replace({0: pd.NA})
    acs.to_csv(config.ACS_FILE, index=False)
    sources[config.ACS_FILE.name] = {
        "url": config.ACS_URL,
        "vintage": config.ACS_YEAR,
        "tables": ["B08201_E001", "B08201_E002"],
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256_file(config.ACS_FILE),
    }
    return sources


def make_origin_layer() -> gpd.GeoDataFrame:
    tracts = gpd.read_file(f"zip://{config.TRACT_FILE}")
    tracts = tracts.loc[tracts["COUNTYFP"].isin(config.COUNTY_FIPS)].copy()
    tracts["GEOID"] = tracts["GEOID"].astype(str).str.zfill(11)
    acs = pd.read_csv(config.ACS_FILE, dtype={"GEOID": str})
    tracts = tracts.merge(acs, on="GEOID", how="left", validate="one_to_one")
    valid_households = tracts["households_total"].gt(0) & tracts["no_vehicle_share"].notna()
    excluded = int((~valid_households).sum())
    tracts = tracts.loc[valid_households].copy()
    origins = tracts.to_crs("EPSG:4326")
    origins.attrs["excluded_no_household_estimate"] = excluded
    origins.to_file(config.ORIGINS_FILE, driver="GeoJSON")
    return origins


def make_job_destination_layer() -> gpd.GeoDataFrame:
    wac = pd.read_csv(config.LODES_FILE, compression="gzip", dtype={"w_geocode": str})
    wac["w_geocode"] = wac["w_geocode"].str.zfill(15)
    county_prefixes = tuple(config.STATE_FIPS + county for county in config.COUNTY_FIPS)
    wac = wac.loc[wac["w_geocode"].str.startswith(county_prefixes)].copy()
    wac["GEOID"] = wac["w_geocode"].str[:12]
    for col in config.LODES_JOB_COLUMNS:
        wac[col] = pd.to_numeric(wac[col], errors="coerce").fillna(0)
    jobs = wac.groupby("GEOID", as_index=False)[list(config.LODES_JOB_COLUMNS)].sum()
    jobs = jobs.rename(columns=config.LODES_JOB_COLUMNS)

    bg = gpd.read_file(f"zip://{config.BLOCK_GROUP_FILE}")
    bg = bg.loc[bg["COUNTYFP"].isin(config.COUNTY_FIPS)].copy()
    bg["GEOID"] = bg["GEOID"].astype(str).str.zfill(12)
    unmatched = set(jobs["GEOID"]) - set(bg["GEOID"])
    if unmatched:
        raise ValueError(f"{len(unmatched)} LODES block groups did not match TIGER boundaries.")
    destinations = bg.merge(jobs, on="GEOID", how="left", validate="one_to_one")
    job_cols = list(config.LODES_JOB_COLUMNS.values())
    destinations[job_cols] = destinations[job_cols].fillna(0)
    destinations = destinations.loc[destinations["jobs_all"] > 0].copy()
    projected = destinations.to_crs("EPSG:3310")
    projected["geometry"] = projected.geometry.representative_point()
    destinations = projected.to_crs("EPSG:4326")
    destinations["id"] = destinations["GEOID"]
    destinations.to_file(config.DESTINATIONS_FILE, driver="GeoJSON")
    jobs.to_csv(config.JOBS_FILE, index=False)
    return destinations


def main() -> None:
    config.RAW.mkdir(parents=True, exist_ok=True)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    sources = download_sources()
    origins = make_origin_layer()
    destinations = make_job_destination_layer()
    manifest = {
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_counties": config.COUNTIES,
        "lodes_year": config.LODES_YEAR,
        "tiger_year": config.TIGER_YEAR,
        "acs_year": config.ACS_YEAR,
        "transit_feeds": [p.name for p in (config.BART_GTFS, config.AC_TRANSIT_GTFS) if p.exists()],
        "source_files": sources,
        "origin_tracts": len(origins),
        "origin_tracts_excluded_no_household_estimate": origins.attrs.get("excluded_no_household_estimate", 0),
        "job_destination_block_groups": len(destinations),
        "osm_pbf_expected_at": str(config.OSM_PBF.relative_to(config.ROOT)),
    }
    (config.OUTPUTS / "run_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"Prepared {len(origins)} tract origins and {len(destinations)} job destinations.")
    print("Next: add data/raw/east_bay.osm.pbf, then run python -m src.run_accessibility")


if __name__ == "__main__":
    main()
