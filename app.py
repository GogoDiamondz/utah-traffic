"""Interactive Streamlit viewer for saved road-criticality outputs."""
from pathlib import Path
import json
import math
import pandas as pd
import streamlit as st
import yaml
import folium
from streamlit_folium import st_folium
import branca.colormap as bcm

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.yaml"
RESULTS_PATH = ROOT / "data/processed/edge_criticality.csv"
GEOMETRY_PATH = ROOT / "data/processed/edge_geometry.geojson"
AADT_SUMMARY_PATH = ROOT / "data/processed/aadt_validation_summary.json"
SPEED_SUMMARY_PATH = ROOT / "data/processed/speed_sensitivity/summary.json"
GATEWAY_ASSIGNMENT_SUMMARY_PATH = ROOT / "data/processed/gateway_sensitivity/summary.json"
GATEWAY_GROUPING_SUMMARY_PATH = ROOT / "data/processed/gateway_grouping_sensitivity/summary.json"
TIE_SUMMARY_PATH = ROOT / "data/processed/tie_sensitivity/summary.json"
DISCLAIMER = """**Study boundary and its limits.** This analysis models Utah County's road network down to tertiary roads (motorways, trunk, primary, secondary and tertiary roads, plus ramps and links). Residential and other local streets are excluded. Points where major roads cross the county line are treated as *gateway nodes*. Commuters who live or work outside the county are assigned to the gateway nearest their home or job tract's center, measured in a straight line, and trips with both ends outside the county are dropped as through traffic. As a result:

- Roads near gateways may look more critical than they are, because all outside traffic is forced through one point. Results near the county edge should not be over-interpreted.
- Nearest-gateway assignment is an approximation and may not match the route a real commuter would use.
- Because local streets are excluded, some areas may appear cut off by a closure when a back street would in fact provide access. Results are most reliable for the major road system."""
REQUIRED = {"seg_id", "baseline_volume", "added_person_minutes", "stranded_workers"}
METRICS = {
    "Added person-minutes": ("added_person_minutes", "person-minutes per weekday, one way"),
    "Stranded workers": ("stranded_workers", "workers"),
    "Baseline volume": ("baseline_volume", "workers using segment"),
}

st.set_page_config(page_title="Utah County Road Criticality", page_icon="🛣️", layout="wide")
st.title("Utah County Road Criticality")
st.caption("Explore how a single road-segment closure may affect modeled weekday commutes.")

try:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
except Exception as exc:
    st.error(f"Could not read config.yaml: {exc}")
    st.stop()

@st.cache_data(show_spinner="Loading saved road analysis…")
def load_outputs(results_file: str, geometry_file: str):
    table = pd.read_csv(results_file, dtype={"seg_id": str})
    geo = json.loads(Path(geometry_file).read_text(encoding="utf-8"))
    if not REQUIRED.issubset(table.columns):
        raise ValueError(f"Results table is missing fields: {sorted(REQUIRED-set(table.columns))}")
    if "features" not in geo or not isinstance(geo["features"], list):
        raise ValueError("Geometry must be a GeoJSON FeatureCollection")
    ids = [str(f.get("properties", {}).get("seg_id", "")) for f in geo["features"]]
    if len(ids) != len(set(ids)) or table.seg_id.duplicated().any():
        raise ValueError("seg_id must be unique in both results and geometry")
    if set(table.seg_id) != set(ids):
        raise ValueError("Results and geometry seg_id values do not match exactly")
    if not geo["features"]:
        raise ValueError("Geometry contains no road features")
    for col in ("baseline_volume", "added_person_minutes", "stranded_workers"):
        table[col] = pd.to_numeric(table[col], errors="raise")
    for col in ("name", "highway", "avg_delay_min", "near_boundary"):
        if col not in table:
            table[col] = pd.NA
    if "geometry" not in geo["features"][0]:
        raise ValueError("GeoJSON features are missing geometry")
    return table, geo

def unavailable():
    st.warning("Analysis outputs not available. No criticality results are being displayed.")
    st.write("Expected output files:")
    st.code(f"{RESULTS_PATH.relative_to(ROOT)}\n{GEOMETRY_PATH.relative_to(ROOT)}")
    st.info("The UI is ready to read these outputs. Network construction, routing, and closure analysis must generate them before scores and roads can appear.")

if not RESULTS_PATH.exists() or not GEOMETRY_PATH.exists():
    unavailable()
else:
    try:
        df, all_geo = load_outputs(str(RESULTS_PATH), str(GEOMETRY_PATH))
    except Exception as exc:
        st.error(f"Analysis output validation failed: {exc}")
        st.stop()

    st.warning("Demonstration results: free-flow travel times and modeled gateways. The OSM cache may have reused data across Overpass endpoints. Isolate the endpoint and rebuild before treating scores as validated findings. A provisional AADT screening comparison and sensitivity analyses are available, but neither is independent validation.")
    with st.sidebar:
        st.header("Explore")
        metric_label = st.selectbox("Map color by", list(METRICS))
        metric, units = METRICS[metric_label]
        class_values = sorted(df.highway.dropna().astype(str).unique())
        selected_classes = st.multiselect("Road class", class_values, default=class_values)
        include_boundary = st.checkbox("Include boundary roads", value=True, help="Boundary roads remain in the results and are flagged because gateway assumptions can affect their scores.")
        search = st.text_input("Search road name")
        if st.button("Reset filters", use_container_width=True):
            for key in ("metric", "classes", "boundary", "search", "selected_seg"):
                st.session_state.pop(key, None)
            st.rerun()

    mask = df.highway.astype(str).isin(selected_classes) if class_values else pd.Series(True, index=df.index)
    boundary = df.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
    if not include_boundary:
        mask &= ~boundary
    if search:
        mask &= df.name.fillna("").astype(str).str.contains(search, case=False, regex=False)
    view = df.loc[mask].sort_values("added_person_minutes", ascending=False, na_position="last").copy()
    visible_ids = set(view.seg_id)
    features = [f for f in all_geo["features"] if str(f["properties"]["seg_id"]) in visible_ids]
    if view.empty:
        st.info("No segments match these filters. Adjust the filters or reset them.")
    else:
        if st.session_state.get("selected_seg") not in visible_ids:
            st.session_state.pop("selected_seg", None)
        selected_id = st.session_state.get("selected_seg")
        top = view.iloc[0]
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Highest displayed score", f"{top.added_person_minutes:,.1f} person-min", str(top.get("name")) if pd.notna(top.get("name")) and top.get("name") else "Unnamed segment")
        col2.metric("Stranded workers", f"{view.stranded_workers.sum():,.0f}", "Sum across displayed segments; workers can use multiple segments")
        col3.metric("Segments displayed", f"{len(view):,}")
        if selected_id:
            selected_row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
            col4.metric("Selected baseline volume", f"{selected_row.baseline_volume:,.0f} workers")
        else:
            col4.metric("Selected baseline volume", "Select a road or row")

        values = view[metric].dropna()
        low, high = (float(values.min()), float(values.max())) if not values.empty else (0.0, 0.0)
        if high <= low:
            high = low + 1
        scale = bcm.LinearColormap(["#e8f1f7", "#72a9c6", "#22577a", "#f08a4b"], vmin=low, vmax=high, caption=f"{metric_label} ({units}) · quantile-friendly sequential scale")
        center = [40.20, -111.70]
        fmap = folium.Map(location=center, zoom_start=9, tiles="OpenStreetMap", control_scale=True)
        id_to_row = view.set_index("seg_id", drop=False)
        for feature in features:
            sid = str(feature["properties"]["seg_id"])
            row = id_to_row.loc[sid]
            val = row[metric]
            color = scale(float(val)) if pd.notna(val) else "#777777"
            is_boundary = str(row.get("near_boundary", "")).lower() in {"true", "1", "yes"}
            props = feature.setdefault("properties", {})
            roadname = str(row.get("name")) if pd.notna(row.get("name")) and row.get("name") else "Unnamed segment"
            highway = str(row.highway) if pd.notna(row.highway) else "Not available"
            display = f"{metric_label}: {val:,.2f} {units}" if pd.notna(val) else f"{metric_label}: Not available"
            props["tooltip"] = f"{roadname} · {highway} · {display}" + (" · Boundary effect zone" if is_boundary else "")
            folium.GeoJson(feature, name=sid, tooltip=folium.GeoJsonTooltip(fields=["tooltip"], aliases=[""]),
                style_function=lambda _f, c=color, b=is_boundary, chosen=(sid == selected_id): {"color": "#111111" if chosen else ("#c33" if b else c), "weight": 6 if chosen else (5 if b else 3), "opacity": 0.95 if chosen or b else 0.82, "dashArray": "6 5" if b else None},
                highlight_function=lambda _f: {"weight": 7, "color": "#111111"},
                popup=folium.Popup(f"{roadname}<br>{highway}<br>{display}<br>Segment ID: {sid}", max_width=320)).add_to(fmap)
        scale.add_to(fmap)
        left, right = st.columns([1.8, 1])
        with left:
            map_event = st_folium(fmap, height=560, use_container_width=True, returned_objects=["last_object_clicked_tooltip"])
            st.caption("Dashed red lines mark the 5 km boundary effect zone. Map line selection is also available through the ranked table.")
        with right:
            st.subheader("Segment details")
            if selected_id:
                row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
                st.markdown(f"**{row.get('name') if pd.notna(row.get('name')) and row.get('name') else 'Unnamed segment'}** · {row.get('highway') if pd.notna(row.get('highway')) else 'Class unavailable'}")
                for label, field, suffix in [("Added commute time", "added_person_minutes", "person-minutes per weekday, one way"), ("Stranded workers", "stranded_workers", "workers"), ("Baseline volume", "baseline_volume", "workers"), ("Average delay", "avg_delay_min", "minutes per affected reachable worker")]:
                    value = row.get(field)
                    st.write(f"**{label}:** {f'{value:,.2f} {suffix}' if pd.notna(value) else 'Not available'}")
                st.write("**Boundary effect zone:** " + ("Yes — interpret cautiously" if str(row.get("near_boundary", "")).lower() in {"true", "1", "yes"} else "No"))
                st.caption("Stranded workers are counted separately and receive no artificial delay penalty.")
            else:
                st.info("Select a segment from the ranked table below to inspect its modeled effects.")

        st.subheader("Ranked segments")
        view.insert(0, "rank", range(1, len(view)+1))
        columns = [c for c in ["rank", "seg_id", "name", "highway", "added_person_minutes", "stranded_workers", "baseline_volume", "near_boundary"] if c in view]
        top20 = view.head(20)
        top20_core = top20.loc[
            ~top20.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
        ]
        top20_boundary = top20.loc[
            top20.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
        ]
        if not top20_core.empty:
            st.caption("Top 20 — core segments")
            st.dataframe(top20_core[columns], use_container_width=True, hide_index=True)
        if not top20_boundary.empty:
            st.caption("Top 20 — boundary-effect segments shown separately")
            st.dataframe(top20_boundary[columns], use_container_width=True, hide_index=True)
        st.dataframe(view[columns], use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key="segments_table")
        selection = st.session_state.get("segments_table", {}).get("selection", {}).get("rows", [])
        if selection:
            row = view.iloc[selection[0]]
            if st.session_state.get("selected_seg") != row.seg_id:
                st.session_state["selected_seg"] = row.seg_id
                st.rerun()
        st.download_button("Download displayed rows as CSV", view[columns].to_csv(index=False), "displayed_segments.csv", "text/csv")

st.subheader("What this does / does not mean")
st.markdown("Scores represent modeled, one-way weekday commute effects for a single segment closure. Travel times are free-flow estimates; they do not model congestion, signals, or capacity. Results reflect modeled work trips and the modeled major-road network, not every trip or local street. A high score indicates limited modeled alternatives under these assumptions; it is not a real-time safety or closure prediction.")
with st.expander("Evidence and sensitivity status"):
    if AADT_SUMMARY_PATH.exists():
        try:
            aadt_summary = json.loads(AADT_SUMMARY_PATH.read_text(encoding="utf-8"))
            st.write("**AADT screening (provisional):**")
            correlations = aadt_summary.get("correlations_by_tolerance_m", {})
            for tolerance in ("15", "30", "50"):
                row = correlations.get(tolerance, {})
                baseline = row.get("spearman_rho")
                criticality = row.get("criticality_vs_aadt", {}).get("added_person_minutes", {}).get("spearman_rho")
                st.write(
                    f"- {tolerance} m: baseline volume rho={baseline:.3f}; "
                    f"added-person-minute rho={criticality:.3f}"
                    if isinstance(baseline, (int, float)) and isinstance(criticality, (int, float))
                    else f"- {tolerance} m: correlation not available"
                )
        except Exception as exc:
            st.warning(f"Could not read AADT summary: {exc}")
    else:
        st.write("AADT summary not available.")

    sensitivity_summaries = (
        ("Speed sensitivity", SPEED_SUMMARY_PATH),
        ("Gateway assignment", GATEWAY_ASSIGNMENT_SUMMARY_PATH),
        ("Gateway grouping radius", GATEWAY_GROUPING_SUMMARY_PATH),
        ("Tie perturbation", TIE_SUMMARY_PATH),
    )
    st.write("**Sensitivity analyses:**")
    for label, path in sensitivity_summaries:
        st.write(f"- {label}: {'available' if path.exists() else 'not available'}")
    st.caption("These are assumption stress tests and rank comparisons, not evidence that the model is accurate.")
with st.expander("Model assumptions"):
    st.write(f"LODES year: {config.get('lodes_year')} · job part: {config.get('lodes_part')} ({config.get('lodes_description')})")
    st.write(f"OSM download date: {config.get('osm_download_date') or 'Not recorded'} · AADT year: {config.get('aadt_year') or 'Not available'}")
    st.json(config.get("speeds_mph", {}))
st.markdown(DISCLAIMER)
