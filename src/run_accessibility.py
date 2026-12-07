"""Compute scheduled transit job accessibility from tract points."""

from __future__ import annotations

import hashlib
import io
import json
import platform
import sys
from datetime import date, datetime, time, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
import pandas as pd

from . import config

sys.argv.extend(["--max-memory", config.R5_MAX_MEMORY])
import r5py  # noqa: E402


JOB_COLUMNS = list(config.LODES_JOB_COLUMNS.values())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def gtfs_service_summary(feed_path: str) -> dict:
    analysis_date = date.fromisoformat(config.DEPARTURE_DATE)
    date_code = analysis_date.strftime("%Y%m%d")
    weekday = analysis_date.strftime("%A").lower()
    with ZipFile(feed_path) as feed:
        basenames = {Path(name).name: name for name in feed.namelist()}
        calendar = pd.read_csv(
            io.BytesIO(feed.read(basenames["calendar.txt"])),
            dtype={"service_id": str, "start_date": str, "end_date": str},
        ) if "calendar.txt" in basenames else pd.DataFrame()
        exceptions = pd.read_csv(
            io.BytesIO(feed.read(basenames["calendar_dates.txt"])),
            dtype={"service_id": str, "date": str},
        ) if "calendar_dates.txt" in basenames else pd.DataFrame()
        active = set()
        if not calendar.empty:
            active = set(
                calendar.loc[
                    calendar[weekday].astype(int).eq(1)
                    & calendar["start_date"].le(date_code)
                    & calendar["end_date"].ge(date_code),
                    "service_id",
                ]
            )
        if not exceptions.empty:
            day_exceptions = exceptions.loc[exceptions["date"].eq(date_code)]
            active.update(day_exceptions.loc[day_exceptions["exception_type"].eq(1), "service_id"])
            active.difference_update(day_exceptions.loc[day_exceptions["exception_type"].eq(2), "service_id"])
        feed_info = {}
        if "feed_info.txt" in basenames:
            table = pd.read_csv(io.BytesIO(feed.read(basenames["feed_info.txt"])))
            if not table.empty:
                feed_info = {
                    key: str(table.iloc[0][key])
                    for key in ("feed_publisher_name", "feed_version", "feed_start_date", "feed_end_date")
                    if key in table.columns and pd.notna(table.iloc[0][key])
                }
        feed_start = feed_info.get("feed_start_date")
        feed_end = feed_info.get("feed_end_date")
        feed_info_valid_on_analysis_date = (
            feed_start <= date_code <= feed_end
            if feed_start and feed_end
            else None
        )
        return {
            "feed_info": feed_info,
            "calendar_start_date": calendar["start_date"].min() if not calendar.empty else None,
            "calendar_end_date": calendar["end_date"].max() if not calendar.empty else None,
            "analysis_date": config.DEPARTURE_DATE,
            "active_service_ids_on_analysis_date": len(active),
            "has_service_on_analysis_date": bool(active),
            "feed_info_valid_on_analysis_date": feed_info_valid_on_analysis_date,
        }


def get_transit_feeds() -> list[str]:
    feeds = [p for p in (config.BART_GTFS, config.AC_TRANSIT_GTFS) if p.exists()]
    if not feeds:
        raise FileNotFoundError("No GTFS feeds found. Run python -m src.prepare_data first.")
    return [str(path) for path in feeds]


def rank_no_vehicle_quintiles(access: pd.DataFrame) -> pd.DataFrame:
    base = access[["GEOID", "no_vehicle_share"]].drop_duplicates("GEOID").copy()
    base["no_vehicle_quintile"] = pd.qcut(
        base["no_vehicle_share"].rank(method="first"),
        q=5,
        labels=["Q1 lowest", "Q2", "Q3", "Q4", "Q5 highest"],
    )
    access = access.merge(base, on=["GEOID", "no_vehicle_share"], how="left", validate="many_to_one")
    measures = [c for c in access.columns if c.startswith("jobs_") and "within_" in c]
    grouped = access.groupby(["departure_window", "no_vehicle_quintile"], observed=True)
    summary = grouped[measures].median().reset_index()
    share_stats = grouped["no_vehicle_share"].agg(
        no_vehicle_share_min="min",
        no_vehicle_share_median="median",
        no_vehicle_share_max="max",
    ).reset_index()
    summary = summary.merge(share_stats, on=["departure_window", "no_vehicle_quintile"], validate="one_to_one")
    counts = access.groupby("no_vehicle_quintile", observed=True)["GEOID"].nunique()
    summary["tract_count"] = summary["no_vehicle_quintile"].map(counts)
    return summary


def main() -> None:
    required = [config.OSM_PBF, config.ORIGINS_FILE, config.DESTINATIONS_FILE]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing inputs:\n- " + "\n- ".join(missing))

    origins = gpd.read_file(config.ORIGINS_FILE)
    destinations = gpd.read_file(config.DESTINATIONS_FILE)
    origins["id"] = origins["GEOID"].astype(str)
    destinations["id"] = destinations["GEOID"].astype(str)
    feeds = get_transit_feeds()
    feed_summaries = {Path(path).name: gtfs_service_summary(path) for path in feeds}
    for name, coverage in feed_summaries.items():
        if not coverage["has_service_on_analysis_date"]:
            raise ValueError(f"GTFS feed {name} has no scheduled service on {config.DEPARTURE_DATE}.")
        if coverage["feed_info_valid_on_analysis_date"] is False:
            raise ValueError(
                f"Analysis date {config.DEPARTURE_DATE} is outside {name}'s stated GTFS feed validity. "
                "Choose a weekday inside the feed_info date range or refresh the feed."
            )
    route_origins = origins.to_crs("EPSG:3310")
    route_origins["geometry"] = route_origins.geometry.representative_point()
    route_origins = route_origins.to_crs("EPSG:4326")
    departures = [config.DEPARTURE_TIME]
    service_date = date.fromisoformat(config.DEPARTURE_DATE)
    if service_date.weekday() >= 5:
        raise ValueError("DEPARTURE_DATE must be a weekday. Check GTFS service calendars too.")

    network = r5py.TransportNetwork(config.OSM_PBF, get_transit_feeds())
    run_results = []
    for departure_label in departures:
        hour, minute = (int(part) for part in departure_label.split(":"))
        departure = datetime.combine(service_date, time(hour, minute))
        travel_times = r5py.TravelTimeMatrix(
            network,
            origins=route_origins[["id", "geometry"]],
            destinations=destinations[["id", "geometry"]],
            transport_modes=[r5py.TransportMode.TRANSIT],
            access_modes=[r5py.TransportMode.WALK],
            egress_modes=[r5py.TransportMode.WALK],
            departure=departure,
            departure_time_window=timedelta(minutes=config.DEPARTURE_WINDOW_MINUTES),
            percentiles=[50],
            max_time=timedelta(minutes=config.MAX_TRAVEL_MINUTES),
            speed_walking=config.WALK_SPEED_KMH,
        )
        travel_times = pd.DataFrame(travel_times)
        travel_times = travel_times.rename(columns={"from_id": "GEOID", "to_id": "destination_id"})
        jobs = destinations[["id", *JOB_COLUMNS]].rename(columns={"id": "destination_id"})
        joined = travel_times.merge(jobs, on="destination_id", how="left", validate="many_to_one")
        cutoff_results = []
        for cutoff in config.ACCESS_CUTOFFS:
            reachable = joined.loc[joined["travel_time"] <= cutoff]
            sums = reachable.groupby("GEOID")[JOB_COLUMNS].sum().add_suffix(f"_within_{cutoff}min")
            cutoff_results.append(sums)
        result = pd.concat(cutoff_results, axis=1).reset_index()
        origin_attributes = origins.drop(columns="geometry").copy()
        result = origin_attributes.merge(result, on="GEOID", how="left", validate="one_to_one")
        result["departure_window"] = f"{departure:%Y-%m-%d %H:%M} to {(departure + timedelta(minutes=config.DEPARTURE_WINDOW_MINUTES)):%H:%M}"
        run_results.append(result)

    access = pd.concat(run_results, ignore_index=True)
    metric_columns = [f"{job}_within_{cutoff}min" for job in JOB_COLUMNS for cutoff in config.ACCESS_CUTOFFS]
    access[metric_columns] = access[metric_columns].fillna(0).astype("int64")
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    access.to_csv(config.OUTPUTS / "accessibility_by_tract.csv", index=False)
    summary = rank_no_vehicle_quintiles(access)
    summary.to_csv(config.OUTPUTS / "no_vehicle_quintiles.csv", index=False)

    map_fields = ["GEOID", "NAME", "no_vehicle_share", *[f"jobs_all_within_{t}min" for t in config.ACCESS_CUTOFFS]]
    map_layer = origins.merge(
        access[map_fields].drop(columns=["NAME", "no_vehicle_share"]),
        on="GEOID",
        how="left",
        validate="one_to_one",
    )
    map_layer.to_file(config.OUTPUTS / "tract_accessibility.geojson", driver="GeoJSON")

    manifest_path = config.OUTPUTS / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest.update(
        {
            "routed_at_utc": datetime.now(timezone.utc).isoformat(),
            "departure_date": config.DEPARTURE_DATE,
            "departure_start_time": config.DEPARTURE_TIME,
            "departure_window_minutes": config.DEPARTURE_WINDOW_MINUTES,
            "travel_time_percentile": 50,
            "max_travel_minutes": config.MAX_TRAVEL_MINUTES,
            "walk_speed_kmh": config.WALK_SPEED_KMH,
            "job_access_cutoffs_minutes": list(config.ACCESS_CUTOFFS),
            "osm_source_url": config.OSM_SOURCE_URL,
            "gtfs_feed_files_used": [str(Path(path).relative_to(config.ROOT)) for path in feeds],
            "gtfs_service_coverage": feed_summaries,
            "software": {
                "python": platform.python_version(),
                "r5py": version("r5py"),
                "r5_java_heap_limit": config.R5_MAX_MEMORY,
                "dependency_lock": "requirements-lock.txt",
            },
            "routing_input_checksums_sha256": {
                str(path.relative_to(config.ROOT)): sha256_file(path)
                for path in [config.OSM_PBF, *[Path(feed) for feed in feeds]]
            },
        }
    )
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"Wrote results for {len(access)} tract/window rows to {config.OUTPUTS}.")


if __name__ == "__main__":
    main()
