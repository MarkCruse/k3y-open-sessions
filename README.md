# K3Y Open Session Finder

[Open the finder](https://k3y-open-sessions.streamlit.app/) to find unbooked one-hour K3Y operating sessions. Your area coordinator confirms all bookings.

## Use the finder

1. Choose a K3Y area, time zone, local start and end hours, and compact or large rows.
2. Select open cells in the hourly grid or use the matching checkboxes in the session list. Selections stay separate for each event year and area in the current browser session.
3. Choose **Copy Selected** above the session list to copy email-ready UTC and local times. Paste the request into an email to your area coordinator. If browser clipboard access is unavailable, the same text appears in a selectable field.

The CSV export code remains available but its button is hidden during layout review.

The grid covers January 2 at 00:00 UTC through February 1 at 00:00 UTC, end-exclusive. An hour is unavailable when any part of a booking overlaps it. Callsigns appear in booked-cell details, not on the cell face. The app removes a chosen hour if it passes or becomes booked after a refresh.

## Schedule safety

The finder reads the existing `schedule-cache.json` feed through Python and caches successful downloads for up to ten minutes. **Refresh Data** requests the feed again. The schedule-generated time at the bottom is distinct from the time a user requests a refresh.

The app validates the feed structure and expected January event year before showing availability. A bad or unavailable feed never produces an all-open grid. If this browser session already loaded a valid schedule, the app clearly labels that last good copy as stale; otherwise it shows an error and a retry control.

## Run locally

Use Python 3.12 or newer from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v test_open_slots
python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8518
```

Open <http://127.0.0.1:8518>. Stop the server with `Ctrl+C`. Restart it with:

```bash
source .venv/bin/activate
python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8518
```

Streamlit 1.52.2 is pinned because the grid uses its supported bidirectional v2 component API. No additional JavaScript package manager or frontend dependency is required. The entry point remains `dashboard.py`, and the implementation remains compatible with Streamlit Community Cloud.

For terminal output, run:

```bash
python k3y_open_time_shifts.py --time-zone EST --area K3Y/4 --start 07:00 --end 23:00
```

## Deterministic local QA

The tracked fixture is outside the production data path. To preview the January 2027 interface when the live feed is unavailable or still contains another event year, serve the fixture in a second terminal:

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory tests/fixtures
```

Then launch the app with explicit test-only overrides:

```bash
K3Y_SCHEDULE_URL=http://127.0.0.1:8765/schedule-2027.json \
K3Y_TEST_NOW_UTC=2026-12-17T20:00:00Z \
python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8518
```

Do not set those environment variables in production.

## Test and review

Run the complete suite and repository checks:

```bash
source .venv/bin/activate
python -m unittest -v test_open_slots
python -m py_compile dashboard.py k3y_open_time_shifts.py k3y_grid_component.py
git diff --check
git status --short --branch
```

Browser review should cover desktop, tablet, 390-pixel and 360-pixel widths; both row sizes; keyboard and touch selection; area and zone changes; overnight filters; clipboard fallback; CSV download; schedule refresh; sticky headings and dates; and the local-midnight transition.

## Safe rollback during review

All grid work lives on the local `interactive-grid` branch. To return to the previous version without deleting this work, stop Streamlit and switch back to `main`:

```bash
git status --short
git switch main
```

If `git status` shows uncommitted work, commit it on `interactive-grid` or create a named stash before switching; do not reset or clean the checkout. Return to the review version with `git switch interactive-grid`.

## December maintainer checklist

- Confirm the schedule feed contains dates for the following January. The event year is derived from the feed; there is no annual year constant to edit.
- If the year warning appears, inspect the upstream schedule first. In December the finder expects the following January; in January it expects the current year.
- Run the unit tests, then exercise area, zone, UTC-date rollover, copy, refresh, and CSV behavior locally.
- Stop after local review unless publication has been separately approved.
