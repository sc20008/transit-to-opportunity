"""Project settings and paths."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"

STATE_FIPS = "06"
COUNTIES = {"001": "Alameda", "013": "Contra Costa"}
COUNTY_FIPS = tuple(COUNTIES)
LODES_YEAR = 2024
TIGER_YEAR = 2024
ACS_YEAR = 2024

BART_GTFS_URL = "https://www.bart.gov/dev/schedules/google_transit.zip"
AC_TRANSIT_GTFS_URL = "https://api.actransit.org/transit/gtfs/current"
LODES_URL = (
    "https://lehd.ces.census.gov/data/lodes/LODES8/ca/wac/"
    f"ca_wac_S000_JT00_{LODES_YEAR}.csv.gz"
)
TRACT_URL = (
    f"https://www2.census.gov/geo/tiger/TIGER{TIGER_YEAR}/TRACT/"
    f"tl_{TIGER_YEAR}_{STATE_FIPS}_tract.zip"
)
BLOCK_GROUP_URL = (
    f"https://www2.census.gov/geo/tiger/TIGER{TIGER_YEAR}/BG/"
    f"tl_{TIGER_YEAR}_{STATE_FIPS}_bg.zip"
)
ACS_URL = (
    "https://www2.census.gov/programs-surveys/acs/summary_file/"
    f"{ACS_YEAR}/table-based-SF/data/5YRData/acsdt5y{ACS_YEAR}-b08201.dat"
)

OSM_PBF = RAW / "east_bay.osm.pbf"
OSM_SOURCE_URL = "https://download.geofabrik.de/north-america/us/california/norcal-latest.osm.pbf"
BART_GTFS = RAW / "bart_gtfs.zip"
AC_TRANSIT_GTFS = RAW / "ac_transit_gtfs.zip"
LODES_FILE = RAW / f"ca_wac_S000_JT00_{LODES_YEAR}.csv.gz"
TRACT_FILE = RAW / f"tl_{TIGER_YEAR}_{STATE_FIPS}_tract.zip"
BLOCK_GROUP_FILE = RAW / f"tl_{TIGER_YEAR}_{STATE_FIPS}_bg.zip"
ACS_FILE = PROCESSED / f"acs_{ACS_YEAR}_tracts.csv"
ACS_TABLE_FILE = RAW / f"acsdt5y{ACS_YEAR}-b08201.dat"
JOBS_FILE = PROCESSED / f"east_bay_jobs_by_block_group_{LODES_YEAR}.csv"
ORIGINS_FILE = PROCESSED / "origin_tracts.geojson"
DESTINATIONS_FILE = PROCESSED / "job_destinations.geojson"

DEPARTURE_DATE = "2026-08-18"  # Tuesday; inside this BART feed's stated validity range.
DEPARTURE_TIME = "07:00"
DEPARTURE_WINDOW_MINUTES = 15
MAX_TRAVEL_MINUTES = 60
ACCESS_CUTOFFS = (30, 45, 60)
WALK_SPEED_KMH = 3.6
R5_MAX_MEMORY = "5G"

LODES_JOB_COLUMNS = {
    "C000": "jobs_all",
    "CA01": "jobs_low_wage",
    "CA02": "jobs_mid_wage",
    "CA03": "jobs_high_wage",
}
