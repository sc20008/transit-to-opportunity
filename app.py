"""Explore transit-access results after running the pipeline."""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / "outputs"

st.set_page_config(page_title="Transit to Opportunity", layout="wide")
st.title("Transit to Opportunity")

geojson_path = OUTPUTS / "tract_accessibility.geojson"
summary_path = OUTPUTS / "no_vehicle_quintiles.csv"
manifest_path = OUTPUTS / "run_manifest.json"
if not geojson_path.exists() or not summary_path.exists() or not manifest_path.exists():
    st.info("Run `python -m src.prepare_data` and `python -m src.run_accessibility` to create the analysis outputs.")
    st.stop()

tracts = gpd.read_file(geojson_path)
summary = pd.read_csv(summary_path)
manifest = json.loads(manifest_path.read_text())
feed_names = manifest.get("transit_feeds", [])
agency_names = {
    "bart_gtfs.zip": "BART",
    "ac_transit_gtfs.zip": "AC Transit",
}
included_agencies = [agency_names.get(name, Path(name).stem) for name in feed_names]
feed_label = ", ".join(included_agencies) if included_agencies else "No GTFS feed listed"
analysis_window = summary["departure_window"].iloc[0] if not summary.empty else "not available"
st.caption(
    f"GTFS feeds included: {feed_label}. Analysis window: {analysis_window} local time. "
    "Other transit agencies and real-time delays are not modeled."
)
cutoffs = [30, 45, 60]
cutoff = st.selectbox("Job access cutoff", cutoffs, index=1)
metric = f"jobs_all_within_{cutoff}min"
tracts[metric] = pd.to_numeric(tracts[metric], errors="coerce").fillna(0)

col1, col2 = st.columns([1.7, 1])
with col1:
    st.subheader(f"Jobs reachable within {cutoff} minutes")
    geojson = tracts.__geo_interface__
    fig = px.choropleth_map(
        tracts,
        geojson=geojson,
        locations="GEOID",
        featureidkey="properties.GEOID",
        color=metric,
        hover_name="NAME",
        hover_data={"no_vehicle_share": ":.1%", metric: ":,.0f", "GEOID": False},
        color_continuous_scale="Viridis",
        map_style="carto-positron",
        zoom=8,
        center={"lat": 37.85, "lon": -121.95},
        opacity=0.72,
    )
    fig.update_layout(margin={"r": 0, "t": 0, "l": 0, "b": 0}, coloraxis_colorbar_title="Jobs")
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.subheader("Access by no-vehicle-household quintile")
    long = summary.melt(
        id_vars=["departure_window", "no_vehicle_quintile", "tract_count"],
        value_vars=[f"jobs_all_within_{t}min" for t in cutoffs],
        var_name="cutoff",
        value_name="median_jobs_reachable",
    )
    long["cutoff"] = long["cutoff"].str.extract(r"within_(\d+)min")[0].astype(int)
    long = long.loc[long["cutoff"] == cutoff]
    chart = px.bar(
        long,
        x="no_vehicle_quintile",
        y="median_jobs_reachable",
        color="no_vehicle_quintile",
        labels={"no_vehicle_quintile": "No-vehicle household share", "median_jobs_reachable": "Median reachable jobs"},
        hover_data={"tract_count": True},
    )
    chart.update_layout(showlegend=False, margin={"r": 5, "t": 5, "l": 5, "b": 5})
    st.plotly_chart(chart, use_container_width=True)

st.caption("These are modeled scheduled travel times and workplace job counts, not observed commutes or causal impacts.")
