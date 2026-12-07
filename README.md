# Transit to Opportunity

**How many local jobs can East Bay residents reach by BART during the weekday morning commute?**

This project builds an auditable, tract-level view of scheduled transit access to jobs in Alameda and Contra Costa counties. It combines official transit schedules, OpenStreetMap walking networks, U.S. Census workplace employment data, and ACS household vehicle availability. It uses R5 to calculate transit travel times, then measures the number of jobs reachable within 30, 45, and 60 minutes by job wage band.

The analysis is designed to answer an equity question: **do tracts with a larger share of households without a vehicle have access to fewer jobs by transit?** It is a planning analysis, not a claim about an individual resident's commute or a causal estimate of a transit investment's impact.

## What this project demonstrates

- A reproducible data pipeline across GTFS, OSM, LODES, ACS, and TIGER/Line data
- Transit accessibility analysis with R5 and a time-of-day departure window
- Spatial data cleaning and aggregation from Census blocks to block groups and tracts
- Equity analysis using no-vehicle household share, job wage bands, and reachable-job counts
- A Streamlit map for exploring results and a methods-first README
- Data quality checks and a source/vintage manifest written with each run

## Study design

| Choice | Default |
| --- | --- |
| Origins | Alameda and Contra Costa County census tracts |
| Destinations | Census block groups in Alameda and Contra Costa counties |
| Transit network | BART GTFS in this baseline run; AC Transit can be added with an API token |
| Street network | OpenStreetMap PBF covering the study area and a small buffer |
| Jobs | California LODES Workplace Area Characteristics (WAC), 2024 vintage |
| Vehicle access | ACS 2024 five-year estimates, B08201 (households by vehicles available) |
| Travel measure | Scheduled transit, with walking access and egress; median over a 15-minute weekday departure window |
| Job access cutoffs | 30, 45, and 60 minutes |

LODES wage groups are job counts in the source's monthly-earnings categories: `CA01` (≤$1,250), `CA02` ($1,251–$3,333), and `CA03` (>$3,333). The wage band is a characteristic of jobs at the workplace location, not the earnings or identity of residents who can reach them. Confirm the thresholds in the included source-vintage documentation before publishing results.

## Data sources

- [BART GTFS schedules](https://www.bart.gov/schedules/developers/gtfs) — public static schedule feed; the script downloads the official permalink.
- [AC Transit GTFS API](https://api.actransit.org/transit/Help) — optional second feed. A free API token is required; set `AC_TRANSIT_API_TOKEN` to include it. If omitted, the analysis uses BART schedules only and must be described as BART-only.
- [Census LEHD LODES](https://lehd.ces.census.gov/data/) — 2024 WAC job counts by work Census Block. The data are downloaded from the Census Bureau's LODES 8.5 file tree.
- [ACS 2024 five-year summary file](https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b08201.dat) — table B08201 estimates for total households and households with no vehicles. The pipeline uses the official flat file, so it does not require a Census API key.
- [LODES 8.5 technical documentation](https://lehd.ces.census.gov/data/lodes/LODES8/LODESTechDoc8.5.pdf) — WAC definitions and file structure.
- [TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) — 2024 tract and block-group boundaries.
- [OpenStreetMap](https://www.openstreetmap.org/copyright) — street network required for walk-to-transit and walk-from-transit legs. The current run uses the [Geofabrik Northern California PBF extract](https://download.geofabrik.de/north-america/us/california/norcal.html). OSM data are © OpenStreetMap contributors and distributed under the ODbL.
- [R5py documentation](https://r5py.readthedocs.io/latest/) — schedule-based routing engine interface used by the pipeline.

Dataset vintages are pinned in `config.py`. Re-download sources before rerunning or publishing; the manifest records the download date, GTFS service coverage, selected date, and input checksums. `requirements-lock.txt` pins the Python packages used for this baseline.

## Quick start

### 1. Install

R5py depends on a Java Development Kit 21 or later and geospatial libraries. The [R5py installation guide](https://r5py.readthedocs.io/stable/user-guide/installation/installation.html) recommends conda or mamba for a turnkey install; its pip setup requires Java to be installed separately.

Install a JDK 21 or later and make sure `JAVA_HOME` points to that JDK. On macOS with JDK 21 installed:

```bash
export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
```

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-lock.txt
```

### 2. Add an OpenStreetMap extract

Download an `.osm.pbf` extract covering Alameda and Contra Costa counties plus enough buffer for walking routes near county edges. [BBBike](https://extract.bbbike.org/) supports custom extracts; [GeoFabrik](https://download.geofabrik.de/) provides larger regional extracts. Save it as:

```text
data/raw/east_bay.osm.pbf
```

The extract must cover every tract origin, every job destination, and nearby transit stops. This file can be large, so it is intentionally not committed to Git.

### 3. Download and prepare public data

```bash
python -m src.prepare_data
```

To include AC Transit in addition to BART, set a token first:

```bash
export AC_TRANSIT_API_TOKEN="your-token"
python -m src.prepare_data
```

The token is read from the environment and is never saved to the repository. BART-only results should be labeled as such.

Downloaded source files are cached in `data/raw`. Set `REFRESH_PUBLIC_DATA=1` before rerunning preparation to replace cached public data and refresh the schedule feed.

### 4. Calculate accessibility

```bash
python -m src.run_accessibility
python -m src.make_figure
```

By default, the routing window begins at 7:00 a.m. local time on a weekday date covered by the GTFS feeds and samples departures for 15 minutes. Change settings in `src/config.py` to check another service date or departure period. The feed must contain service on the selected date.

### 5. Explore results

```bash
streamlit run app.py
```

The app reads `outputs/tract_accessibility.geojson` and `outputs/no_vehicle_quintiles.csv`, which are included with this baseline run and regenerated by the pipeline.

## Output files

- `outputs/accessibility_by_tract.csv` — tract-by-departure-window job access metrics.
- `outputs/tract_accessibility.geojson` — tract boundaries and selected map metrics.
- `outputs/no_vehicle_quintiles.csv` — median reachable jobs by no-vehicle-share quintile.
- `outputs/jobs_access_by_vehicle_quintile.png` — static portfolio figure.
- `outputs/run_manifest.json` — source URLs, source vintages, settings, and run timestamp.

## Baseline results

The included outputs are a BART-only baseline for Tuesday, August 18, 2026, 7:00–7:15 a.m., inside the downloaded feed's stated validity range. R5 reports the median scheduled travel time across departures in that 15-minute window. Across 617 Alameda and Contra Costa origin tracts, the median tract could reach **7,656 jobs within 45 minutes**. The median was **2,320 jobs** for the lowest no-vehicle-household-share quintile and **36,230.5 jobs** for the highest quintile.

| Transit time cutoff | Lowest no-vehicle-share quintile | All tracts | Highest no-vehicle-share quintile |
| --- | ---: | ---: | ---: |
| 30 minutes | 704 | 2,927 | 10,813.5 |
| 45 minutes | 2,320 | 7,656 | 36,230.5 |
| 60 minutes | 4,982 | 15,433 | 129,203.5 |

This is a descriptive tract-level association. It does not show that no-vehicle households themselves can access those jobs, that BART service caused the pattern, or that the pattern holds after controlling for job density, residential density, and other factors. The baseline omits local bus connections, so describe it as **BART-only**.

![Median reachable jobs by no-vehicle household quintile](outputs/jobs_access_by_vehicle_quintile.png)

## Method

1. Download the LODES WAC file and keep work blocks in Alameda and Contra Costa counties. Sum total jobs and each wage band to Census block group using the first 12 digits of the 15-digit work-block GEOID.
2. Join those block-group totals to TIGER/Line block-group polygons and place a destination point inside each polygon.
3. Download ACS tract estimates and TIGER/Line tract polygons for the two origin counties. Compute each tract's no-vehicle-household share as `B08201_002E / B08201_001E`.
4. Build an R5 network from the OSM extract and the available GTFS feeds. Use transit with walking access and egress, a 15-minute weekday departure window, a 60-minute maximum journey time, and the median travel-time percentile.
5. Join travel times to workplace job counts. For each origin and each cutoff (30/45/60 minutes), sum reachable jobs overall and in each LODES wage band.
6. Rank origin tracts by no-vehicle-household share and summarize median job access by quintile. This describes an association across places; it does not imply that vehicle access causes the observed transit-access level.

## Evaluation and robustness checks

Before using results in a resume or presentation:

- Inspect GTFS feed dates and service calendars; rerun for a second weekday and a second departure window.
- Compare 30-, 45-, and 60-minute cutoffs, and report whether the equity pattern changes.
- Check totals before and after spatial joins; confirm every included work block is assigned to exactly one block group.
- Inspect unmatched GEOIDs, empty travel-time results, and points that fail to snap to the street network.
- Run a sensitivity analysis at a slower walking speed and with BART-only versus BART + AC Transit if both feeds are available.
- Compare a sample of calculated itineraries with the agencies' published trip planners. This is a validation sample, not a complete accuracy guarantee.
- Keep the denominator and geography consistent. Report both the reachable job count and the no-vehicle household share; do not call an access score an outcome or a causal effect.

## Limitations

- GTFS represents scheduled service. It does not measure real-time delays, canceled trips, crowding, fare affordability, or whether a rider can physically use a vehicle or stop.
- A current feed may not represent service on every date; the selected date is recorded in the run manifest.
- BART-only results omit local bus service. For a more complete East Bay analysis, include AC Transit and consider adding other relevant agencies with valid feeds.
- Tract representative points and block-group representative points simplify where people and jobs are located. They are not front doors or individual workplaces.
- LODES is modeled administrative employment data with coverage and classification limits; ACS estimates have sampling error. Neither dataset identifies individual residents or their actual commutes.
- Tracts without a valid positive ACS household denominator are excluded from routing and the no-vehicle-share comparison; this affects only the equity origin sample, not the published ACS table.
- A 15-minute departure window and median routing result capture only part of the schedule variability; they do not model all possible travel experiences. Check a longer window as a robustness test if compute resources permit.
- The analysis does not estimate the effect of a proposed service change. A causal or policy-impact claim would require an explicit intervention design and additional validation.

## Resume wording

This wording describes the included BART-only baseline; make sure you understand and can explain the method before using it:

> Built a Python transit-accessibility pipeline for 617 East Bay census tracts, combining BART GTFS, OpenStreetMap, 2024 LODES, ACS, and TIGER/Line data; used R5 to estimate 30/45/60-minute job access and built a Streamlit map. Median 45-minute BART access was 2.3K jobs in the lowest no-vehicle-household-share quintile versus 36.2K in the highest (descriptive tract-level comparison).

For a stronger final resume entry, add your own robustness check and explain why the high no-vehicle-share tracts also have higher modeled access in this BART-only analysis.

## License and attribution

Source data remain under their respective terms. Attribute OpenStreetMap as above and follow BART and AC Transit data terms. This project code is released under the MIT License; see `LICENSE`.
