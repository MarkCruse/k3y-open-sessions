from datetime import datetime
import streamlit as st
import csv
import io
import hashlib
from k3y_open_time_shifts import (
    load_settings, fetch_k3y_data, schedule_index, find_gaps, format_slot, VALID_TIME_ZONES
)

# Page configuration
st.set_page_config(
    page_title="K3Y Open Session Finder",
    page_icon="📅",
    layout="centered"
)

# Add CSS for tooltip border styling
st.markdown("""
<style>
/* Add white border to tooltips */
div[data-baseweb="tooltip"],
div[role="tooltip"],
.stTooltipIcon + div {
    border: 2px solid white !important;
    box-shadow: 0 0 5px rgba(255, 255, 255, 0.5) !important;
}
</style>
""", unsafe_allow_html=True)

# Initialize settings in session state
def initialize_settings():
    if 'settings' not in st.session_state:
        st.session_state.settings = load_settings()

    # Detect browser timezone if settings are invalid
    if st.session_state.settings.get("TIME_ZONE_ABBR") not in VALID_TIME_ZONES:
        browser_tz = st.session_state.get("browserTimeZone", "UTC")
        tz_match = next((tz for tz in VALID_TIME_ZONES.keys() if tz == browser_tz), "UTC")
        st.session_state.settings["TIME_ZONE_ABBR"] = tz_match

    return st.session_state.settings

# Sidebar settings
def render_settings_sidebar():
    st.sidebar.header("Settings")

    # Time zone selector
    time_zone_options = list(VALID_TIME_ZONES.keys())
    selected_tz = st.sidebar.selectbox(
        "Select Time Zone",
        options=time_zone_options,
        index=time_zone_options.index(st.session_state.settings["TIME_ZONE_ABBR"])
              if st.session_state.settings["TIME_ZONE_ABBR"] in time_zone_options else 0
    )

    # K3Y area selector
    k3y_area_options = [f"K3Y/{i}" for i in range(10)]
    selected_area = st.sidebar.selectbox(
        "K3Y Area",
        options=k3y_area_options,
        index=k3y_area_options.index(st.session_state.settings["K3Y_AREA"])
              if st.session_state.settings["K3Y_AREA"] in k3y_area_options else 0
    )

    # Hours in AM/PM format
    hour_options = [(datetime.strptime(f"{h:02d}:00", "%H:%M").strftime("%I:%M %p")) for h in range(24)]

    default_day_start_str = st.session_state.settings["LOCAL_DAY_START"]
    default_day_end_str = st.session_state.settings["LOCAL_DAY_END"]

    selected_day_start_str = st.sidebar.selectbox(
        "Day Start",
        hour_options,
        index=hour_options.index(default_day_start_str) if default_day_start_str in hour_options else 0,
        help="Select the start time of your operating day"
    )

    selected_day_end_str = st.sidebar.selectbox(
        "Day End",
        hour_options,
        index=hour_options.index(default_day_end_str) if default_day_end_str in hour_options else 12,
        help="Select the end time of your operating day."
    )

    day_start_24hr = datetime.strptime(selected_day_start_str, "%I:%M %p").strftime("%H:%M")
    day_end_24hr = datetime.strptime(selected_day_end_str, "%I:%M %p").strftime("%H:%M")
    return selected_tz, selected_area, day_start_24hr, day_end_24hr

# Render table
def render_results_table(gaps, selected_tz, key):
    local_col = f"Open Slot ({selected_tz})"
    gaps_data = []

    if not gaps:
        st.info("No gaps found for selected time range!")
        return [], [], local_col

    for gap in gaps:
        session_utc, local_str = format_slot(gap, selected_tz)
        gaps_data.append({
            "Select Time Slot": False,
            "Session (UTC)": session_utc,
            local_col: local_str
        })

    if not gaps_data:
        st.info("No available sessions match your time range.")
        return [], [], local_col

    # --- FIX: Remove 'width' from data_editor entirely ---
    edited_df = st.data_editor(
        gaps_data,
        column_config={
            "Select Time Slot": st.column_config.CheckboxColumn(
                "Select",
                width=80
            ),
            "Session (UTC)": st.column_config.TextColumn(
                "Session (UTC)",
                width=200
            ),
            local_col: st.column_config.TextColumn(
                f"Converted UTC to {selected_tz}",
                width=240
            )
        },
        disabled=["Session (UTC)", local_col],
        num_rows="fixed",
        hide_index=True,
        key=key
    )

    return edited_df, gaps_data, local_col


# Handle copy/download
def handle_data_actions(edited_df, gaps_data, local_col):
    selected_rows = [row for row in edited_df if row["Select Time Slot"]]
    if st.button("📋 Copy Selected Rows", help="Generate text for email requests"):
        if selected_rows:
            email_body = "I would like to request the following K3Y operating times:\n"
            formatted_rows = [f"{row['Session (UTC)']}\t {row[local_col]}" for row in selected_rows]
            full_text = "\n".join([email_body, *formatted_rows])
            st.code(full_text, language="text")
            st.success(f"{len(selected_rows)} slot(s) selected. Copy the message above and paste it into your email when requesting operating times.")
        else:
            st.warning("No rows selected!")

    def convert_to_csv(data):
        output = io.StringIO()
        if data:
            fieldnames = [key for key in data[0].keys() if key != "Select Time Slot"]
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            for row in data:
                writer.writerow({k: v for k, v in row.items() if k != "Select Time Slot"})
        return output.getvalue().encode("utf-8")

    csv_data = convert_to_csv(gaps_data)
    st.download_button(
        label="📥 Download table to CSV file",
        data=csv_data,
        file_name="k3y_open_slots.csv",
        mime="text/csv",
        help="Download all open sessions for the selected settings to a CSV file."
    )

# Cache the source, never time-dependent availability or failed responses.
@st.cache_data(ttl=600)
def cached_schedule():
    rows, stamp = fetch_k3y_data()
    return schedule_index(rows), stamp


initialize_settings()
selected_tz, selected_area, day_start, day_end = render_settings_sidebar()
st.title("K3Y Open Session Finder")
if st.button("🔄 Refresh Data", help="Reload the latest schedule"):
    cached_schedule.clear()

try:
    index, stamp = cached_schedule()
    gaps = find_gaps(index, selected_area, selected_tz, day_start, day_end)
except Exception as exc:
    st.error(f"Could not list open sessions. {exc}")
    st.stop()

try:
    updated = datetime.strptime(stamp, "%Y-%m-%d @ %H:%M:%SZ")
    update_text = f"Schedule last updated {updated:%B %d, %Y at %H:%M} UTC"
except (ValueError, TypeError):
    update_text = "Schedule update time unavailable"

st.caption(f"**January {index[0]} · {update_text}**")
st.caption(
    "Schedule checked hourly December 15–31 and every 15 minutes in January. "
    "Availability is subject to confirmation by your area coordinator."
)
if selected_area not in index[1]:
    st.warning(f"No bookings for {selected_area} in the current schedule. Confirm availability with your coordinator.")

# Keep checkbox selections tied to the same area and rows.
identity = (selected_area, selected_tz, day_start, day_end, gaps)
key = hashlib.sha256(repr(identity).encode()).hexdigest()
edited_df, gaps_data, local_col = render_results_table(gaps, selected_tz, key)
if gaps_data:
    handle_data_actions(edited_df, gaps_data, local_col)

# Sidebar footer
st.sidebar.markdown("---")
st.sidebar.markdown("### About")
st.sidebar.markdown("""
This tool helps you identify available time slots for K3Y operations. Simply choose your time zone, K3Y call area, and preferred operating hours to view open times. You can also select specific session times, copy them to your clipboard, and paste them into an email to your area coordinator or scheduler to request those dates and times.
""")
st.sidebar.markdown(
    "Made for the SKCC community. View the source on [GitHub](https://github.com/MarkCruse/k3y-open-sessions)."
)
