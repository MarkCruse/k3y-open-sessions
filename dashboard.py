from datetime import datetime, timezone
import csv
import io
import os

import streamlit as st

from k3y_grid_component import session_grid
from k3y_open_time_shifts import (
    VALID_TIME_ZONES,
    available_hours,
    booking_hours,
    event_bounds,
    fetch_k3y_data,
    find_gaps,
    format_slot,
    hour_number,
    load_settings,
    reconcile_selection,
    schedule_index,
)


UTC = timezone.utc

st.set_page_config(
    page_title="K3Y Open Session Finder",
    page_icon="📅",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .stApp { background: #0e1117; color: #edf2f9; }
    header[data-testid="stHeader"], section[data-testid="stSidebar"] { display: none; }
    .block-container { max-width: 1500px; padding: .8rem 2.5% 2rem; }
    [data-testid="stVerticalBlock"] { gap: .55rem; }
    [data-testid="stHorizontalBlock"] { gap: .55rem; align-items: end; }
    .stApp h1 { margin: 0; font-size: 1.55rem !important; letter-spacing: -.04em; }
    .eyebrow { margin: 0 0 -.25rem; color: #b3c0cf; font-size: .78rem; text-transform: uppercase; letter-spacing: .04em; }
    .eyebrow strong { color: #70e3c5; }
    div[data-baseweb="select"] > div, .stButton button, .stDownloadButton button {
      min-height: 2.25rem; border-color: #3d4a5c; background: #202936; color: white;
    }
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
      min-height: 32px; height: 32px; border-radius: 6px; font-size: 13px;
    }
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div {
      padding-top: 0; padding-bottom: 0; align-items: center;
    }
    [data-testid="stSelectbox"] div[data-baseweb="select"] { font-size: 13px; }
    [data-baseweb="popover"] [role="option"] { font-size: 13px; min-height: 28px; padding-top: 4px; padding-bottom: 4px; }
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div:first-child { display:flex; align-items:center; }
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div:first-child > div:first-child {
      display:flex; align-items:center;
    }
    [data-testid="stSelectbox"] [data-testid="stWidgetLabel"] p {
      font-size: 12px; line-height: 16px; color: #b3c0cf;
    }
    .stButton button, .stDownloadButton button, [data-testid="stPopoverButton"] {
      min-height: 32px; padding: 6px 8px; border-radius: 6px;
      border-color: #3d4a5c; background: #202936; color: white;
    }
    .stButton button p, .stDownloadButton button p, [data-testid="stPopoverButton"] p {
      font-size: 14px; line-height: 18px; margin: 0;
    }
    label, [data-testid="stWidgetLabel"] p { font-size: .82rem; }
    .stDownloadButton button, .stButton button { white-space: nowrap; }
    .event-header { display: flex; align-items: baseline; gap: 1rem; }
    .event-header .eyebrow { margin: 0; flex-shrink: 0; }
    .stApp .schedule-footer { margin: .45rem 0 0 !important; color: #aebdcd; font-size: 12px; line-height: 1.35; }
    @media (max-width: 700px) {
      .block-container { padding: .55rem .55rem 1.5rem; }
      [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
      [data-testid="stHorizontalBlock"]:has([aria-label*="K3Y area"]) > [data-testid="stColumn"] {
        min-width: calc(33.333% - .5rem) !important; flex: 1 1 calc(33.333% - .5rem) !important;
      }
    }
    @media (max-width: 395px) {
      [data-testid="stHorizontalBlock"]:has([aria-label*="K3Y area"]) > [data-testid="stColumn"] {
        min-width: calc(33.333% - .5rem) !important; flex-basis: calc(33.333% - .5rem) !important;
      }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def current_utc():
    """Return real UTC time, with an explicit local-QA override for fixtures."""
    override = os.environ.get("K3Y_TEST_NOW_UTC")
    if override:
        return datetime.fromisoformat(override.replace("Z", "+00:00")).astimezone(UTC)
    return datetime.now(UTC)


def initial_settings():
    if "settings" not in st.session_state:
        st.session_state.settings = load_settings()
    return st.session_state.settings


@st.cache_data(ttl=600, show_spinner="Loading schedule…")
def cached_schedule():
    rows, stamp = fetch_k3y_data()
    return schedule_index(rows), stamp


def load_current_schedule(now):
    """Use only a validated schedule; fall back to this session's last good copy."""
    try:
        index, stamp = cached_schedule()
        # find_gaps performs the event-year safety check before data is trusted.
        find_gaps(index, "K3Y/4", "UTC", "00:00", "23:00", now)
        st.session_state.last_good_schedule = (index, stamp)
        return index, stamp, False, None
    except Exception as exc:
        previous = st.session_state.get("last_good_schedule")
        if previous:
            index, stamp = previous
            try:
                find_gaps(index, "K3Y/4", "UTC", "00:00", "23:00", now)
                return index, stamp, True, str(exc)
            except ValueError:
                pass
        return None, None, False, str(exc)


def component_selections(key):
    return st.session_state.get(f"saved-{key}", {})


def csv_bytes(gaps, zone):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["Session (UTC)", f"Open Slot ({zone})"])
    writer.writeheader()
    for gap in gaps:
        session_utc, local = format_slot(gap, zone)
        writer.writerow({"Session (UTC)": session_utc, f"Open Slot ({zone})": local})
    return output.getvalue().encode("utf-8")


settings = initial_settings()
now = current_utc()

if "last_refresh_utc" not in st.session_state:
    st.session_state.last_refresh_utc = None

index, stamp, is_stale, load_error = load_current_schedule(now)
if index is None:
    st.title("Open Session Finder")
    st.error(f"The schedule could not be loaded safely. {load_error}")
    if st.button("Retry schedule", type="primary"):
        cached_schedule.clear()
        st.session_state.last_refresh_utc = datetime.now(UTC)
        st.rerun()
    st.stop()

event_year, blocked = index
try:
    generated = datetime.strptime(stamp, "%Y-%m-%d @ %H:%M:%SZ")
    schedule_text = f"Schedule generated {generated:%B %d, %Y at %H:%M:%S} UTC"
except (TypeError, ValueError):
    schedule_text = "Schedule generated time unavailable"

st.markdown(
    '<div class="event-header">'
    f'<p class="eyebrow"><strong>K3Y</strong> &nbsp;/&nbsp; JANUARY {event_year}</p>'
    '</div>',
    unsafe_allow_html=True,
)

title_col, refresh_col, help_col = st.columns([8, 1.6, 1], vertical_alignment="center")
with title_col:
    st.title("Open Session Finder")
with refresh_col:
    if st.button("Refresh Data", help="Reload the latest schedule", width="content"):
        cached_schedule.clear()
        st.session_state.last_refresh_utc = datetime.now(UTC)
        st.rerun()
with help_col:
    with st.popover("Help"):
        st.markdown(
            "### Find and request operating sessions\n\n"
            "1. Choose your **K3Y area**, **time zone**, and the hours you want to operate. "
            "Use **Rows** to choose compact or larger grid cells.\n"
            "2. Click an open grid cell or its matching checkbox to select a one-hour session. "
            "Click again to deselect it. Hatched cells are booked; tap or click one for callsign details.\n"
            "3. Click **Copy Selected** to put an email-ready request on your clipboard. "
            "It includes dates and selected times with UTC first, followed by your chosen "
            "zone (UTC is shown only once in UTC mode). This avoids retyping sessions "
            "and helps your coordinator identify the exact hours you are requesting.\n"
            "4. Open your email app, address a message to your **area coordinator**, and "
            "**paste** the copied list into the message (Ctrl+V, Command+V, or Paste on a phone). "
            "Add your K3Y area, callsign and any other details your coordinator needs, then send the request yourself.\n\n"
            "**Copy selected does not send an email or reserve any hours.** "
            "Your area coordinator must confirm availability and the booking. If clipboard access "
            "is unavailable, a text box appears so you can copy the list manually.\n\n"
            "Selections are kept separately for each area during this browser session. "
            "Changing time zones keeps the same UTC hours selected. **Show selected only** "
            "lets you review your choices, including those outside the current hour filter; "
            "**Clear All Selections** removes only the displayed area's choices.\n\n"
            "Use **Refresh Data** before sending your request to check the latest schedule. "
            "Selections that have passed or are now booked are removed."
        )

if is_stale:
    st.warning(f"Showing the last schedule loaded successfully in this browser session. Latest refresh failed: {load_error}")

areas = [f"K3Y/{number}" for number in range(10)]
zones = list(VALID_TIME_ZONES)
hours = list(range(24))


def display_hour(hour):
    if zone == "UTC":
        return f"{hour:02d}:00"
    return datetime.strptime(f"{hour:02d}:00", "%H:%M").strftime("%-I %p")


default_zone = settings.get("TIME_ZONE_ABBR", "EST")
default_area = settings.get("K3Y_AREA", "K3Y/4")
default_start = hour_number(settings.get("LOCAL_DAY_START", "07:00 AM"))
default_end = hour_number(settings.get("LOCAL_DAY_END", "11:00 PM"))

area_col, zone_col, start_col, end_col, rows_col = st.columns(5)
with area_col:
    area = st.selectbox("K3Y area", areas, index=areas.index(default_area) if default_area in areas else 4)
with zone_col:
    zone = st.selectbox("Time zone", zones, index=zones.index(default_zone) if default_zone in zones else 0)
with start_col:
    start_hour = st.selectbox("Day start", hours, index=default_start, format_func=display_hour)
with end_col:
    end_hour = st.selectbox("Day end", hours, index=default_end, format_func=display_hour)
with rows_col:
    row_height = st.selectbox("Rows", [15, 32], format_func=lambda value: "Compact" if value == 15 else "Large")

try:
    gaps = find_gaps(index, area, zone, f"{start_hour:02d}:00", f"{end_hour:02d}:00", now)
except Exception as exc:
    st.error(f"Could not calculate open sessions. {exc}")
    st.stop()

if area not in blocked:
    st.warning(f"No bookings for {area} in the current schedule. Confirm availability with your coordinator.")

valid = available_hours(index, area, now)
component_key = f"grid-{event_year}"
selection_map = component_selections(component_key)
reconciled_map = {}
removed = []
for stored_area, stored in selection_map.items():
    kept, invalid = reconcile_selection(stored, available_hours(index, stored_area, now))
    reconciled_map[stored_area] = kept
    removed.extend(invalid)
selected = reconciled_map.get(area, [])
st.session_state[f"saved-{component_key}"] = reconciled_map
if removed:
    st.warning(
        f"Removed {len(removed)} selected session{'s' if len(removed) != 1 else ''} "
        "because the time passed or the schedule now shows it as booked."
    )

event_start, event_end = event_bounds(event_year)
payload = {
    "eventYear": event_year,
    "nowMs": int(now.timestamp() * 1000),
    "area": area,
    "zone": zone,
    "offset": VALID_TIME_ZONES[zone],
    "startHour": start_hour,
    "endHour": end_hour,
    "rowHeight": row_height,
    "eventStartMs": int(event_start.timestamp() * 1000),
    "eventEndMs": int(event_end.timestamp() * 1000),
    "booked": booking_hours(index, area),
    "available": sorted(valid),
}
session_grid(
    data=payload,
    selections=reconciled_map,
    key=component_key,
)

# CSV export retained for possible re-enabling after review.
if False:
    st.download_button(
        "Download filtered open slots (CSV)",
        data=csv_bytes(gaps, zone),
        file_name=f"k3y-{area.replace('/', '-')}-{event_year}-open-slots.csv",
        mime="text/csv",
        help="Download all open sessions matching the current area, zone, and hour filter.",
        width="content",
    )
st.markdown(f'<p class="schedule-footer">{schedule_text}</p>', unsafe_allow_html=True)
