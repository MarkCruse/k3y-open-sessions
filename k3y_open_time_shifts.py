import requests
from datetime import datetime, timedelta, timezone
import json
import logging
import argparse
from pathlib import Path

# USING argparse
# options:
#   -h, --help            show this help message and exit
#   --time-zone TIME_ZONE
#                         Time zone abbreviation (e.g., 'EST').
#   --area AREA           K3Y area code (e.g., 'K3Y/0').
#   --start START         Start time of the local day (e.g., '08:00').
#   --end END             End time of the local day (e.g., '22:00').
# example: python k3y_open_time_shifts.py --time-zone CST --area K3Y/0 --start 08:00 --end 22:00

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        #logging.FileHandler("k3y_slots.log"), #uncomment to write to file
        logging.StreamHandler()
    ]
)

# Valid U.S. time zone abbreviations and their UTC offsets
VALID_TIME_ZONES = {
    "EST": -5, "CST": -6, "MST": -7, "PST": -8, "AKST": -9, 
    "HAST": -10, "SST": -11, "CHST": 10
}

# Command-line argument parsing
def parse_args():
    parser = argparse.ArgumentParser(description="Fetch K3Y data and find available time slots.")
    
    # Optional arguments (defaults will be loaded from settings)
    parser.add_argument("--time-zone", type=str, default=None, help="Time zone abbreviation (e.g., 'EST').")
    parser.add_argument("--area", type=str, default=None, help="K3Y area code (e.g., 'K3Y/0').")
    parser.add_argument("--start", type=str, default=None, help="Start time of the local day (e.g., '08:00').")
    parser.add_argument("--end", type=str, default=None, help="End time of the local day (e.g., '22:00').")
    
    return parser.parse_args()

# Update settings based on command-line args
def update_settings_from_args(settings, args):
    if args.time_zone:
        settings["TIME_ZONE_ABBR"] = args.time_zone
    if args.area:
        settings["K3Y_AREA"] = args.area
    if args.start:
        settings["LOCAL_DAY_START"] = args.start
    if args.end:
        settings["LOCAL_DAY_END"] = args.end
    
    logging.info(f"Updated settings: {settings}")
    return settings

# Load settings from settings.json
def load_settings():
    try:
        with Path(__file__).with_name("settings.json").open(encoding="utf-8") as f:
            settings = json.load(f)
    except FileNotFoundError:
        logging.info("Loading default settings - JSON file missing")
        settings = {
            'TIME_ZONE_ABBR': "EST",
            'K3Y_AREA': "K3Y/4",
            'LOCAL_DAY_START': "07:00 AM",
            'LOCAL_DAY_END': "11:00 PM"
        }
    
    logging.info("Settings loaded")
    return settings

URL = "https://raw.githubusercontent.com/MarkCruse/k3y-schedule-updater/main/data/schedule-cache.json"
HOUR = timedelta(hours=1)
UTC = timezone.utc


def fetch_k3y_data(area=None):
    # Download the entire schedule once so area changes can reuse it.
    response = requests.get(URL, timeout=20)
    response.raise_for_status()
    payload = response.json()
    rows = [(r["session_date"], r["utc_start"], r["utc_end"], r["k3y_area"])
            for r in payload["records"]]
    return rows, payload["generated_utc"]


def hour_number(value):
    for fmt in ("%H:%M", "%I:%M %p"):
        try:
            result = datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
        if not result.minute:
            return result.hour
    raise ValueError("Choose a whole hour, for example 07:00 or 07:00 AM.")


def schedule_index(rows):
    """Index all UTC hours intersected by [booking start, booking end)."""
    blocked = {}
    years = set()
    for day, start, end, region in rows:
        if not isinstance(region, str) or not region.strip():
            raise ValueError("Missing K3Y area in schedule")
        begin = datetime.strptime(f"{day} {start}", "%m/%d/%y %H:%M").replace(tzinfo=UTC)
        finish = datetime.strptime(f"{day} {end}", "%m/%d/%y %H:%M").replace(tzinfo=UTC)
        if begin.month != 1 or begin == finish:
            raise ValueError(f"Unexpected booking on {day}: {start} to {end}")
        years.add(begin.year)
        if finish < begin:
            finish += timedelta(days=1)
        occupied = blocked.setdefault(region.strip().upper(), set())
        cursor = begin.replace(minute=0)
        while cursor < finish:
            occupied.add(cursor)
            cursor += HOUR
    if len(years) != 1:
        raise ValueError("Expected one January schedule. Check the GitHub cache.")
    return years.pop(), blocked


def find_gaps(index, area, zone, start, end, now=None):
    year, blocked = index
    now = datetime.now(UTC) if now is None else now.astimezone(UTC)
    if (now.month == 12 and year != now.year + 1) or (now.month == 1 and year != now.year):
        raise ValueError(f"Cache contains January {year}. Waiting for the current event schedule.")
    first, last = hour_number(start), hour_number(end)
    if first == last:
        raise ValueError("Please select different start and end hours.")
    offset = timezone(timedelta(hours=VALID_TIME_ZONES[zone]))
    busy = blocked.get(area.strip().upper(), set())
    cursor = datetime(year, 1, 2, tzinfo=UTC)
    stop = datetime(year, 2, 1, tzinfo=UTC)
    gaps = []
    while cursor < stop:
        local = cursor.astimezone(offset)
        if (cursor >= now and cursor not in busy
                and (local.hour - first) % 24 < (last - first) % 24):
            gaps.append({
                "Date": cursor.strftime("%m/%d/%y"),
                "Open Slot (UTC)": f"{cursor:%H:%M} - {cursor + HOUR:%H:%M} UTC",
                f"Open Slot ({zone})": f"{local:%I:%M %p} - {local + HOUR:%I:%M %p}",
            })
        cursor += HOUR
    return gaps


def get_open_slots(area, time_zone_abbr, local_day_start, local_day_end):
    rows, stamp = fetch_k3y_data(area)
    return find_gaps(schedule_index(rows), area, time_zone_abbr,
                     local_day_start, local_day_end), stamp


def format_slot(gap, zone):
    start = datetime.strptime(gap["Date"] + " " + gap["Open Slot (UTC)"][:5],
                              "%m/%d/%y %H:%M").replace(tzinfo=UTC)
    local = start.astimezone(timezone(timedelta(hours=VALID_TIME_ZONES[zone])))
    return (f"{start:%a %b %d}, {gap['Open Slot (UTC)']}",
            f"{local:%a %b %d}, {gap[f'Open Slot ({zone})']} {zone}")


if __name__ == "__main__":
    settings = update_settings_from_args(load_settings(), parse_args())
    zone = settings["TIME_ZONE_ABBR"]
    area = settings["K3Y_AREA"]
    gaps, stamp = get_open_slots(area, zone, settings["LOCAL_DAY_START"], settings["LOCAL_DAY_END"])
    print(f"{area} | GitHub cache generated {stamp} | {len(gaps)} available hours")
    for gap in gaps:
        print(*format_slot(gap, zone), sep="  |  ")
