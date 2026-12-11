"""Interactive Streamlit viewer for saved road-criticality outputs."""
from pathlib import Path
import json
import math
import pandas as pd
import streamlit as st
import yaml
import folium
from streamlit_folium import st_folium
import streamlit.components.v1 as components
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
REQUIRED = {"seg_id", "baseline_volume", "added_person_minutes", "stranded_workers"}
METRICS = {
    "Added commute time": ("added_person_minutes", "person-minutes per weekday, one way"),
    "Unable to reroute": ("stranded_workers", "workers"),
    "Workers using this road": ("baseline_volume", "workers using this road"),
}
MAP_FEATURE_LIMIT = 200

st.set_page_config(page_title="Utah County Road Closure Demo", page_icon="🛣️", layout="wide")
st.title("Utah County Road Closure Demo")
st.caption("See which major roads could add the most commute time if closed.")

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

    st.warning("Demonstration results only. Road travel times assume no traffic delays. The saved road network may combine data from different map servers and needs a clean rebuild. Traffic-count comparisons and assumption checks are available, but do not prove the scores are accurate.")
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

        metric_label = st.selectbox("Color roads by", list(METRICS), key="metric")
        metric, units = METRICS[metric_label]
        st.caption(f"Map units: {units}.")
        class_values = sorted(df.highway.dropna().astype(str).unique())
        selected_classes = st.multiselect(
            "Road type",
            class_values,
            default=class_values,
            key="classes",
        )
        st.caption(
            "Showing types: "
            + (", ".join(selected_classes) if selected_classes else "none")
        )
        include_boundary = st.checkbox(
            "Include roads near county edge",
            value=True,
            help="Keep roads near the county edge in view. Their scores may be affected by how outside trips enter the model.",
            key="boundary",
        )
        with st.form("road_name_search"):
            search_query = st.text_input(
                "Find a road",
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
                new_selection = str(view.iloc[selection[0]].seg_id)
                if new_selection != st.session_state.get("selected_seg"):
                    st.session_state["selected_seg"] = new_selection
                    st.session_state["scroll_to_segment_details"] = True
            elif not selection:
                st.session_state.pop("selected_seg", None)

        if st.session_state.get("selected_seg") not in visible_ids:
            st.session_state.pop("selected_seg", None)
        selected_id = st.session_state.get("selected_seg")
        top = view.iloc[0]
        score_column, usual_route_column = st.columns(2)
        score_column.metric(
            "Most extra commute time",
            f"{top.added_person_minutes:,.1f} person-min",
        )
        top_name = (
            str(top.get("name"))
            if pd.notna(top.get("name")) and top.get("name")
            else "Unnamed segment"
        )
        score_column.caption(f"Highest-scoring road: {top_name}")
        usual_route_help = "Workers whose usual modeled route uses this road before any closure. This is a worker count, not a traffic count."
        if selected_id:
            selected_row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
            usual_route_column.metric(
                "Workers using selected road",
                f"{selected_row.baseline_volume:,.0f}",
                help=usual_route_help,
            )
        else:
            usual_route_column.metric(
                "Workers using selected road",
                "Choose a road",
                help=usual_route_help,
            )
        stranded_column, segments_column = st.columns(2)
        stranded_column.metric(
            "Cannot reroute",
            f"{view.stranded_workers.sum():,.0f}",
        )
        stranded_column.caption(
            "Added across roads shown; one worker may be counted more than once."
        )
        segments_column.metric("Roads in list", f"{len(view):,}")

        with st.spinner("Loading map and updating segment details..."):
            values = map_view[metric].dropna()
            low, high = (float(values.min()), float(values.max())) if not values.empty else (0.0, 0.0)
            if high <= low:
                high = low + 1
            legend_caption = {
                "Added commute time": "Extra commute time (person-minutes)",
                "Unable to reroute": "Cannot reroute (workers)",
                "Workers using this road": "Workers using this road",
            }[metric_label]
            scale = bcm.LinearColormap(
                ["#e8f1f7", "#72a9c6", "#22577a", "#f08a4b"],
                vmin=low,
                vmax=high,
                caption=legend_caption,
            )
            center = [40.20, -111.70]
            fmap = folium.Map(location=center, zoom_start=9, tiles="OpenStreetMap", control_scale=True)
            fmap.get_root().header.add_child(
                folium.Element(
                    "<style>"
                    ".leaflet-tooltip.criticality-hover {"
                    "width:320px !important; min-width:300px !important; "
                    "max-width:330px !important; white-space:nowrap !important;}"
                    ".criticality-hover {width:320px !important; min-width:300px !important; "
                    "max-width:330px !important; white-space:nowrap !important;}"
                    ".leaflet-tooltip.criticality-hover,"
                    ".leaflet-tooltip.criticality-hover * "
                    "{font-size:14px !important; line-height:1.25 !important;}"
                    "</style>"
                )
            )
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
                short_metric = {
                    "Added commute time": "Extra time",
                    "Unable to reroute": "No reroute",
                    "Workers using this road": "Workers",
                }[metric_label]
                short_units = {
                    "Added commute time": "person-min",
                    "Unable to reroute": "workers",
                    "Workers using this road": "workers",
                }[metric_label]
                compact_value = (
                    f"{val:,.1f} {short_units}"
                    if pd.notna(val)
                    else "n/a"
                )
                tooltip = (
                    f"{roadname}<br>{short_metric}: {compact_value}"
                    + (" · EDGE" if is_boundary else "")
                )
                popup_content = (
                    f"{roadname}<br>Road type: {highway}<br>{display}"
                    + ("<br>Near county edge: scores may be less reliable" if is_boundary else "")
                    + f"<br><small>Segment reference: {sid}</small>"
                )
                props["tooltip"] = tooltip
                folium.GeoJson(feature, name=sid, tooltip=folium.GeoJsonTooltip(
                    fields=["tooltip"],
                    aliases=[""],
                    sticky=True,
                    style=(
                        "font-size: 14px; line-height: 1.25; padding: 4px 6px; "
                        "width: 320px; min-width: 300px; max-width: 330px; "
                        "white-space: nowrap; word-break: normal; overflow-wrap: normal;"
                    ),
                    class_name="criticality-hover",
                    max_width=330,
                ),
                    style_function=lambda _f, c=color, b=is_boundary, chosen=(sid == selected_id): {"color": "#111111" if chosen else ("#c33" if b else c), "weight": 6 if chosen else (5 if b else 3), "opacity": 0.95 if chosen or b else 0.82, "dashArray": "6 5" if b else None},
                    highlight_function=lambda _f: {"weight": 7, "color": "#111111"},
                    popup=folium.Popup(popup_content, max_width=320)).add_to(fmap)
            scale.add_to(fmap)
            left, right = st.columns([1.8, 1])
            with left:
                def select_map_segment() -> None:
                    map_event = st.session_state.get("criticality_map", {})
                    clicked_feature = map_event.get("last_active_drawing") or {}
                    clicked_properties = clicked_feature.get("properties") or {}
                    clicked_id = str(clicked_properties.get("seg_id", ""))
                    if clicked_id in map_segment_ids:
                        st.session_state["selected_seg"] = clicked_id
                        return

                    clicked_content = " ".join(
                        value
                        for value in (
                            map_event.get("last_object_clicked_tooltip"),
                            map_event.get("last_object_clicked_popup"),
                        )
                        if isinstance(value, str)
                    )
                    for segment_id in map_segment_ids:
                        if f"Segment reference: {segment_id}" in clicked_content:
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
                        "last_active_drawing",
                    ],
                    on_change=select_map_segment,
                )
                map_caption = (
                    f"Map shows up to {len(map_view):,} highest-impact roads by "
                    f"{metric_label.lower()} from {len(view):,} matches. The list "
                    "retains all matches; search to narrow the map."
                    if len(view) > len(map_view)
                    else f"Map shows all {len(map_view):,} matching roads."
                )
                if selected_id and selected_id not in map_segment_ids:
                    map_caption += (
                        " The selected road is outside this map subset; search its name "
                        "to include it."
                    )
                st.caption(
                    map_caption
                    + " Select a map line or ranked-table row to inspect it. "
                    "Dashed red lines mark roads within 5 km of the county edge."
                )
            with right:
                st.subheader("Segment details", anchor="segment-details")
                if selected_id:
                    row = view.loc[view.seg_id.eq(selected_id)].iloc[0]
                    road_name = row.get("name") if pd.notna(row.get("name")) and row.get("name") else "Unnamed segment"
                    highway = row.get("highway") if pd.notna(row.get("highway")) else "Road type unavailable"
                    st.markdown(f"### {road_name}")
                    st.markdown(f"**Road type:** {highway}")
                    for label, field, suffix in [
                        ("Extra commute time", "added_person_minutes", "person-minutes per weekday"),
                        ("Cannot reroute", "stranded_workers", "workers"),
                        ("Workers whose usual route uses this road", "baseline_volume", "workers per weekday"),
                        ("Average extra time", "avg_delay_min", "minutes per rerouted worker"),
                    ]:
                        value = row.get(field)
                        formatted_value = f"{value:,.2f} {suffix}" if pd.notna(value) else "Not available"
                        st.markdown(f"**{label}:** **{formatted_value}**")
                    boundary_status = (
                        "Yes — treat this score cautiously"
                        if str(row.get("near_boundary", "")).lower() in {"true", "1", "yes"}
                        else "No"
                    )
                    st.info(
                        f"**Near the county edge:** {boundary_status}\n\n"
                        "Some workers may have no modeled alternate route. They are counted here, not given an invented delay."
                    )
                else:
                    st.info("Choose a road on the map or in the list below to see its estimated effects.")
                if st.session_state.pop("scroll_to_segment_details", False):
                    components.html(
                        """<script>
                        window.parent.document.querySelector('h3#segment-details')
                          ?.scrollIntoView({behavior: 'smooth', block: 'start'});
                        </script>""",
                        height=0,
                    )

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
            "highway": st.column_config.TextColumn("Road type", width="small"),
            "added_person_minutes": st.column_config.NumberColumn(
                "Extra time",
                width="small",
                format="localized",
                help="Added commute time across reachable workers, per weekday, one way.",
            ),
            "stranded_workers": st.column_config.NumberColumn(
                "Cannot reroute",
                width="small",
                format="localized",
                help="Workers whose modeled trip has no remaining path after closure.",
            ),
            "baseline_volume": st.column_config.NumberColumn(
                "Usual-route workers",
                width="small",
                format="localized",
                help="Number of modeled workers whose usual route uses this road on a typical weekday.",
            ),
            "near_boundary": st.column_config.Column(
                "Near edge",
                width="small",
                help="Within 5 km of the county line. Gateway assumptions can affect scores here.",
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
            st.caption(f"Roads away from the county edge in the top 20 overall ({len(top20_core)})")
            st.dataframe(
                top20_core[columns],
                use_container_width=True,
                hide_index=True,
                column_config=table_column_config,
            )
        if not top20_boundary.empty:
            st.caption(f"Roads near the county edge in the top 20 overall ({len(top20_boundary)}; use caution)")
            st.dataframe(
                top20_boundary[columns],
                use_container_width=True,
                hide_index=True,
                column_config=table_column_config,
            )
        st.caption(
            "Extra time adds up delays for workers who can still reach work. 'No alternate route' counts workers the model cannot reroute. Usual-route workers counts workers whose normal modeled trip uses that road. Roads near the county edge are flagged because outside trips are simplified."
        )
        st.caption("Select a row for road details. Use the fullscreen control on narrow screens.")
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

st.subheader("How to read these results")
st.markdown("Each score estimates what could happen if one road segment closed. The model uses work trips and assumes roads have no traffic delays. It leaves out traffic signals, road capacity, and neighborhood streets. A high score means the model found few alternate routes; it is not a real-time forecast.")
with st.expander("Word guide"):
    st.markdown(
        "- **Extra commute time:** Minutes added across workers who can still reach work.\n"
        "- **Person-minute:** One person delayed by one minute. For example, 10 people delayed 3 minutes add up to 30 person-minutes.\n"
        "- **Cannot reroute:** Workers whose modeled trip has no alternate path after the road closes. They are counted separately, not assigned an invented delay.\n"
        "- **Workers using this road:** Workers whose usual modeled route uses this road before a closure. This is a worker count, not a traffic count.\n"
        "- **Near the county edge:** Within 5 km of the county line. The model's entry points for outside trips can make these scores less reliable.\n"
        "- **Road type:** The broad OpenStreetMap category, such as motorway, primary, or secondary."
    )
with st.expander("Evidence and checks"):
    if AADT_SUMMARY_PATH.exists():
        try:
            aadt_summary = json.loads(AADT_SUMMARY_PATH.read_text(encoding="utf-8"))
            st.write("**Traffic-count comparison (provisional):**")
            correlations = aadt_summary.get("correlations_by_tolerance_m", {})
            for tolerance in ("15", "30", "50"):
                row = correlations.get(tolerance, {})
                route_use = row.get("spearman_rho")
                criticality = row.get("criticality_vs_aadt", {}).get("added_person_minutes", {}).get("spearman_rho")
                st.write(
                    f"- {tolerance} m map-matching distance: worker-count rank agreement={route_use:.3f}; "
                    f"extra-time rank agreement={criticality:.3f}"
                    if isinstance(route_use, (int, float)) and isinstance(criticality, (int, float))
                    else f"- {tolerance} m: correlation not available"
                )
        except Exception as exc:
            st.warning(f"Could not read AADT summary: {exc}")
    else:
        st.write("Traffic-count comparison not available.")

    sensitivity_summaries = (
        ("Changing assumed road speeds", SPEED_SUMMARY_PATH),
        ("Changing outside-trip entry points", GATEWAY_ASSIGNMENT_SUMMARY_PATH),
        ("Changing how entry points are grouped", GATEWAY_GROUPING_SUMMARY_PATH),
        ("Changing route tie-breaking", TIE_SUMMARY_PATH),
    )
    st.write("**Checks with changed assumptions:**")
    for label, path in sensitivity_summaries:
        st.write(f"- {label}: {'available' if path.exists() else 'not available'}")
    st.caption("These checks compare selected assumptions and rankings. They do not show that the model is accurate.")
with st.expander("Study area and important limits"):
    st.markdown(
        "The model includes major roads through tertiary roads, plus ramps and connecting links. It leaves out neighborhood streets. "
        "Where a major road crosses the county line, the model uses a **gateway**: a map point where outside trips enter or leave. "
        "Outside trips are assigned to the nearest gateway in a straight line; trips that start and end outside Utah County are dropped. "
        "This can make roads near gateways look more important than they are, and the nearest gateway may not match a real driver's route. "
        "Without neighborhood streets, the model may show a place as cut off even when a local road provides another way through. "
        "Results are most useful for comparing the modeled major-road network."
    )
with st.expander("Data and speed details"):
    st.write(f"Commute data: LODES {config.get('lodes_year')}, {config.get('lodes_description')}.")
    st.write(f"Road map date: {config.get('osm_download_date') or 'Not recorded'}. Traffic-count year: {config.get('aadt_year') or 'Not available'}.")
    st.write("Assumed speeds when the map has no speed limit:")
    st.json(config.get("speeds_mph", {}))
