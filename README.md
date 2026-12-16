# K3Y Open Session Finder

[Open the finder](https://k3y-open-sessions.streamlit.app/) to look for available one-hour K3Y operating sessions. Your area coordinator confirms bookings.

## Request a session

1. Choose your time zone, K3Y area and preferred local hours in the sidebar.
2. Compare the UTC and local dates. For example, January 2 at 00:00 UTC is January 1 at 7 PM EST.
3. Check the slots you want and click **Copy Selected Rows**. Copy the generated message into an email to your coordinator.
4. To save all matching slots, click **Download table to CSV file**. The CSV includes unchecked rows.

The finder considers full hours from January 2 at 00:00 UTC through January 31 at 23:00 UTC, including that final hour. It skips hours that have already started and any hour overlapping a booking. If your area has no bookings in the snapshot, confirm availability with your coordinator.

## Where the schedule comes from

The finder reads the [GitHub schedule snapshot](https://raw.githubusercontent.com/MarkCruse/k3y-schedule-updater/main/data/schedule-cache.json). The separate [schedule updater](https://github.com/MarkCruse/k3y-schedule-updater) checks hourly December 15–31 and every 15 minutes in January, Eastern time. It publishes changes only. The timestamp shows when the snapshot was generated, so it can stay unchanged across several checks.

Streamlit caches the download for up to ten minutes. **Refresh Data** requests the GitHub snapshot again. It does not trigger the schedule updater.

## Run locally

Use Python 3.12 from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v test_open_slots
python -m streamlit run dashboard.py
```

For terminal output, run the following command.

```bash
python k3y_open_time_shifts.py --time-zone EST --area K3Y/4 --start 07:00 --end 23:00
```

The defaults in `settings.json` apply when the app starts. Sidebar selections apply to the current session. The finder needs internet access to retrieve the schedule.

## December checklist for maintainers

- Starting December 15, confirm the GitHub snapshot contains dates for the following January. The finder derives the event year from those dates. No annual year edit is needed while the event dates and data format stay the same.
- If the year warning appears, inspect the upstream schedule dates first. In December the finder expects next January. In January it expects the current year.
- Confirm the event boundaries in `k3y_open_time_shifts.py` still match the published event. Run the unit tests above.
- Run the app locally. Switch areas and time zones, check a UTC midnight conversion, generate a request and download the CSV.
- After deploying, repeat those checks on Streamlit Community Cloud. The entry point is `dashboard.py` on branch `main` of `MarkCruse/k3y-open-sessions`.
