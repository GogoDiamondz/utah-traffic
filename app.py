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
MAP_FEATURE_LIMIT = 200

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
        if st.button("Reset filters", use_container_width=True):
            for key in (
                "metric",
                "classes",
                "boundary",
                "search_query",
                "applied_search",
                "selected_seg",
                "criticality_map",
            ):
                st.session_state.pop(key, None)
            st.rerun()

        metric_label = st.selectbox("Map color by", list(METRICS), key="metric")
        metric, units = METRICS[metric_label]
        st.caption(f"Map units: {units}.")
        class_values = sorted(df.highway.dropna().astype(str).unique())
        selected_classes = st.multiselect(
            "Road class",
            class_values,
            default=class_values,
            key="classes",
        )
        st.caption(
            "Active road classes: "
            + (", ".join(selected_classes) if selected_classes else "none")
        )
        include_boundary = st.checkbox(
            "Include boundary roads",
            value=True,
            help="Boundary roads remain in the results and are flagged because gateway assumptions can affect their scores.",
            key="boundary",
        )
        with st.form("road_name_search"):
            search_query = st.text_input(
                "Search road name",
                help="Enter all or part of a road name, then submit to apply the search.",
                key="search_query",
            )
            search_submitted = st.form_submit_button("Search", use_container_width=True)
        if search_submitted:
            st.session_state["applied_search"] = search_query.strip()
        search = st.session_state.get("applied_search", "")

    mask = df.highway.astype(str).isin(selected_classes) if class_values else pd.Series(True, index=df.index)
    boundary = df.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
    if not include_boundary:
        mask &= ~boundary
    if search:
        mask &= df.name.fillna("").astype(str).str.contains(search, case=False, regex=False)
    view = df.loc[mask].sort_values("added_person_minutes", ascending=False, na_position="last").copy()
    visible_ids = set(view.seg_id)
    map_view = view.sort_values(metric, ascending=False, na_position="last").head(
        MAP_FEATURE_LIMIT
    )
    map_segment_ids = set(map_view.seg_id)
    features = [
        f for f in all_geo["features"]
        if str(f["properties"]["seg_id"]) in map_segment_ids
    ]
    if view.empty:
        st.info("No segments match these filters. Adjust the filters or reset them.")
    else:
        def select_table_segment() -> None:
            selection = (
                st.session_state.get("segments_table", {})
                .get("selection", {})
                .get("rows", [])
            )
            if selection and 0 <= selection[0] < len(view):
                st.session_state["selected_seg"] = str(
                    view.iloc[selection[0]].seg_id
                )

        if st.session_state.get("selected_seg") not in visible_ids:
            st.session_state.pop("selected_seg", None)
        selected_id = st.session_state.get("selected_seg")
        top = view.iloc[0]
        score_column, baseline_column = st.columns(2)
        score_column.metric(
            "Highest score (person-minutes)",
            f"{top.added_person_minutes:,.1f}",
        )
        top_name = (
            str(top.get("name"))
            if pd.notna(top.get("name")) and top.get("name")
            else "Unnamed segment"
        )
        score_column.caption(f"Highest-scoring road: {top_name}")
        baseline_help = (
            "Modeled workers whose baseline route uses this segment on a typical weekday. "
            "This is not AADT or vehicles per day."
        )
        if selected_id:
            selected_row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
            baseline_column.metric(
                "Baseline volume",
                f"{selected_row.baseline_volume:,.0f} workers",
                help=baseline_help,
            )
        else:
            baseline_column.metric(
                "Baseline volume",
                "Choose a segment",
                help=baseline_help,
            )
        stranded_column, segments_column = st.columns(2)
        stranded_column.metric(
            "Stranded workers",
            f"{view.stranded_workers.sum():,.0f}",
        )
        stranded_column.caption(
            "Workers can use multiple displayed segments; this is not a unique-worker total."
        )
        segments_column.metric("Segments displayed", f"{len(view):,}")

        with st.spinner("Loading map and updating segment details..."):
            values = map_view[metric].dropna()
            low, high = (float(values.min()), float(values.max())) if not values.empty else (0.0, 0.0)
            if high <= low:
                high = low + 1
            legend_caption = {
                "Added person-minutes": "Added person-minutes (weekday, one way)",
                "Stranded workers": "Stranded workers",
                "Baseline volume": "Baseline workers",
            }[metric_label]
            scale = bcm.LinearColormap(
                ["#e8f1f7", "#72a9c6", "#22577a", "#f08a4b"],
                vmin=low,
                vmax=high,
                caption=legend_caption,
            )
            center = [40.20, -111.70]
            fmap = folium.Map(location=center, zoom_start=9, tiles="OpenStreetMap", control_scale=True)
            id_to_row = map_view.set_index("seg_id", drop=False)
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
                baseline_display = (
                    f"{row.baseline_volume:,.0f} modeled workers on a typical weekday"
                    if pd.notna(row.baseline_volume)
                    else "Not available"
                )
                tooltip = (
                    f"{roadname} · {highway} · {display}"
                    + (" · Boundary effect zone" if is_boundary else "")
                    + f" · Segment ID: {sid}"
                )
                popup_content = (
                    f"{roadname}<br>{highway}<br>{display}"
                    f"<br>Baseline volume: {baseline_display}<br>Segment ID: {sid}"
                )
                props["tooltip"] = tooltip
                folium.GeoJson(feature, name=sid, tooltip=folium.GeoJsonTooltip(fields=["tooltip"], aliases=[""]),
                    style_function=lambda _f, c=color, b=is_boundary, chosen=(sid == selected_id): {"color": "#111111" if chosen else ("#c33" if b else c), "weight": 6 if chosen else (5 if b else 3), "opacity": 0.95 if chosen or b else 0.82, "dashArray": "6 5" if b else None},
                    highlight_function=lambda _f: {"weight": 7, "color": "#111111"},
                    popup=folium.Popup(popup_content, max_width=320)).add_to(fmap)
            scale.add_to(fmap)
            left, right = st.columns([1.8, 1])
            with left:
                def select_map_segment() -> None:
                    map_event = st.session_state.get("criticality_map", {})
                    clicked_content = " ".join(
                        value
                        for value in (
                            map_event.get("last_object_clicked_tooltip"),
                            map_event.get("last_object_clicked_popup"),
                        )
                        if isinstance(value, str)
                    )
                    for segment_id in map_segment_ids:
                        if segment_id in clicked_content:
                            st.session_state["selected_seg"] = segment_id
                            break

                st_folium(
                    fmap,
                    height=560,
                    use_container_width=True,
                    key="criticality_map",
                    returned_objects=[
                        "last_object_clicked_tooltip",
                        "last_object_clicked_popup",
                    ],
                    on_change=select_map_segment,
                )
                map_caption = (
                    f"Map shows the {len(map_view):,} highest-ranked segments by "
                    f"{metric_label.lower()} from {len(view):,} matching rows. The ranked table "
                    "retains all matches; search to narrow the map."
                    if len(view) > len(map_view)
                    else f"Map shows all {len(map_view):,} matching segments."
                )
                if selected_id and selected_id not in map_segment_ids:
                    map_caption += (
                        " The selected segment is outside this map subset; search its road "
                        "name to include it."
                    )
                st.caption(
                    map_caption
                    + " Select a map line or ranked-table row to inspect it. "
                    "Dashed red lines mark the 5 km boundary effect zone."
                )
            with right:
                st.subheader("Segment details")
                if selected_id:
                    row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
                    road_name = row.get("name") if pd.notna(row.get("name")) and row.get("name") else "Unnamed segment"
                    highway = row.get("highway") if pd.notna(row.get("highway")) else "Class unavailable"
                    st.markdown(f"### {road_name}")
                    st.markdown(f"**Road class:** {highway}")
                    st.caption("Segment ID")
                    st.code(str(row.seg_id), language=None, wrap_lines=True)
                    for label, field, suffix in [
                        ("Added commute time", "added_person_minutes", "person-minutes per weekday, one way"),
                        ("Stranded workers", "stranded_workers", "workers"),
                        ("Baseline volume", "baseline_volume", "workers"),
                        ("Average delay", "avg_delay_min", "minutes per affected reachable worker"),
                    ]:
                        value = row.get(field)
                        formatted_value = f"{value:,.2f} {suffix}" if pd.notna(value) else "Not available"
                        st.markdown(f"**{label}:** **{formatted_value}**")
                    boundary_status = (
                        "Yes — interpret cautiously"
                        if str(row.get("near_boundary", "")).lower() in {"true", "1", "yes"}
                        else "No"
                    )
                    st.info(
                        f"**Boundary effect zone:** {boundary_status}\n\n"
                        "Stranded workers are counted separately and receive no artificial delay penalty."
                    )
                else:
                    st.info("Select a segment from the ranked table below to inspect its modeled effects.")

        st.subheader("Ranked segments")
        view.insert(0, "rank", range(1, len(view)+1))
        columns = [
            c
            for c in [
                "rank",
                "name",
                "highway",
                "added_person_minutes",
                "stranded_workers",
                "baseline_volume",
                "near_boundary",
            ]
            if c in view
        ]
        download_columns = [
            c
            for c in [
                "rank",
                "seg_id",
                "name",
                "highway",
                "added_person_minutes",
                "stranded_workers",
                "baseline_volume",
                "near_boundary",
            ]
            if c in view
        ]
        table_column_config = {
            "rank": st.column_config.NumberColumn("Rank", width="small", format="%d"),
            "name": st.column_config.TextColumn("Road name", width="medium"),
            "highway": st.column_config.TextColumn("Class", width="small"),
            "added_person_minutes": st.column_config.NumberColumn(
                "Impact",
                width="small",
                format="localized",
                help="Added commute time across reachable workers, per weekday, one way.",
            ),
            "stranded_workers": st.column_config.NumberColumn(
                "Stranded",
                width="small",
                format="localized",
                help="Workers whose modeled trip has no remaining path after closure.",
            ),
            "baseline_volume": st.column_config.NumberColumn(
                "Baseline",
                width="small",
                format="localized",
                help="Modeled workers whose baseline route uses this segment on a typical weekday.",
            ),
            "near_boundary": st.column_config.Column(
                "Edge zone",
                width="small",
                help="Whether this segment is in the 5 km boundary effect zone.",
            ),
        }
        top20 = view.head(20)
        top20_core = top20.loc[
            ~top20.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
        ]
        top20_boundary = top20.loc[
            top20.near_boundary.fillna(False).astype(str).str.lower().isin(["true", "1", "yes"])
        ]
        if not top20_core.empty:
            st.caption("Top 20 — core segments")
            st.dataframe(
                top20_core[columns],
                use_container_width=True,
                hide_index=True,
                column_config=table_column_config,
            )
        if not top20_boundary.empty:
            st.caption("Top 20 — boundary-effect segments shown separately")
            st.dataframe(
                top20_boundary[columns],
                use_container_width=True,
                hide_index=True,
                column_config=table_column_config,
            )
        st.caption(
            "Impact is added person-minutes per weekday, one way. Baseline is modeled workers "
            "using the segment on their baseline route. Stranded counts workers with no remaining "
            "path after closure. Edge zone marks the 5 km boundary area."
        )
        st.caption("Select a row to view its full details and segment ID. Use the table's fullscreen control on narrow screens.")
        st.dataframe(
            view[columns],
            use_container_width=True,
            hide_index=True,
            column_config=table_column_config,
            on_select=select_table_segment,
            selection_mode="single-row",
            key="segments_table",
        )
        st.download_button("Download displayed rows as CSV", view[download_columns].to_csv(index=False), "displayed_segments.csv", "text/csv")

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
