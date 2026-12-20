import unittest
from datetime import datetime, timezone
from k3y_open_time_shifts import (
    available_hours,
    booking_hours,
    find_gaps,
    format_slot,
    format_request,
    matching_booking_hours,
    parse_schedule_payload,
    reconcile_selection,
    schedule_index,
    selection_key,
)

class Availability(unittest.TestCase):
    def test_request_matches_utc_first_email_format(self):
        self.assertEqual(format_request(["2027-01-06T02:00:00Z", "2027-01-05T03:00:00Z"], "EST"),
            "I would like to request the following K3Y operating times:\n\n"
            "Tue Jan 05, 03:00 - 04:00 UTC\t |  Mon Jan 04, 10:00 PM - 11:00 PM EST\n"
            "Wed Jan 06, 02:00 - 03:00 UTC\t |  Tue Jan 05, 09:00 PM - 10:00 PM EST")

    def test_request_utc_does_not_duplicate_times(self):
        text = format_request(["2027-01-05T23:00:00Z"], "UTC")
        self.assertTrue(text.endswith("Tue Jan 05, 23:00 - 00:00 UTC"))
        self.assertNotIn(" | ", text)

    def slots(self, extra=(), start="07:00 AM", end="11:00 PM", now=None, zone="EST"):
        rows = [("01/02/27", "00:00", "01:00", "K3Y/40"), *extra]
        return find_gaps(schedule_index(rows), "K3Y/4", zone, start, end,
                         now or datetime(2026, 12, 16, tzinfo=timezone.utc))

    def test_empty_area(self):
        slots = self.slots()
        self.assertEqual(len(slots), 30 * 16)
        self.assertEqual(len({s["Date"] for s in slots}), 30)
        self.assertEqual(slots[-1]["Open Slot (UTC)"], "23:00 - 00:00 UTC")
        self.assertEqual(slots[-1]["Open Slot (EST)"], "06:00 PM - 07:00 PM")
        self.assertIn("Fri Jan 01, 07:00 PM", format_slot(slots[0], "EST")[1])

    def test_duplicate_partial_midnight(self):
        booking = ("01/05/27", "23:30", "00:15", "K3Y/4")
        self.assertEqual(len(self.slots([booking, booking])), 478)

    def test_boundary(self):
        booking = ("01/31/27", "23:00", "23:59", "K3Y/4")
        self.assertEqual(len(self.slots([booking])), 479)

    def test_overnight(self):
        self.assertEqual(len(self.slots(start="22:00", end="03:00")), 150)

    def test_in_progress(self):
        now = datetime(2027, 1, 31, 22, 1, tzinfo=timezone.utc)
        self.assertEqual(len(self.slots(now=now)), 1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            schedule_index([])
        with self.assertRaises(ValueError):
            self.slots([("01/02/28","12:00","13:00","K3Y/4")])
        with self.assertRaises(ValueError):
            self.slots(now=datetime(2027,12,15,tzinfo=timezone.utc))

    def test_rollover(self):
        idx = schedule_index([("01/02/28","12:00","13:00","K3Y/4")])
        result = find_gaps(idx, "K3Y/4", "EST", "07:00", "23:00",
                           datetime(2027,12,15,tzinfo=timezone.utc))
        self.assertEqual(len(result),479)
        self.assertEqual(result[0]["Date"], "01/02/28")

    def test_utc_keeps_24_hour_values(self):
        slots = self.slots(zone="UTC", start="22:00", end="01:00")
        evening = next(slot for slot in slots if slot["Open Slot (UTC)"].startswith("23:00"))
        self.assertEqual(evening["Open Slot (UTC)"], "23:00 - 00:00 UTC")
        utc, local = format_slot(evening, "UTC")
        self.assertEqual(utc, local)
        self.assertNotIn("PM", utc)

    def test_zone_changes_preserve_utc_identity(self):
        index = schedule_index([("01/02/27", "09:00", "10:00", "K3Y/4", "N8KR")])
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        chosen = ["2027-01-02T00:00:00Z"]
        for zone in ("EST", "UTC", "CHST", "HAST"):
            find_gaps(index, "K3Y/4", zone, "22:00", "03:00", now)
            self.assertEqual(reconcile_selection(chosen, available_hours(index, "K3Y/4", now)), (chosen, []))

    def test_callsigns_include_all_overlapping_bookings(self):
        rows = [
            ("01/05/27", "10:15", "11:15", "K3Y/4", "n8kr"),
            ("01/05/27", "10:45", "10:50", "K3Y/4", "W1DV"),
        ]
        mapped = booking_hours(schedule_index(rows), "K3Y/4")
        self.assertEqual(mapped["2027-01-05T10:00:00Z"], ["N8KR", "W1DV"])
        self.assertEqual(mapped["2027-01-05T11:00:00Z"], ["N8KR"])

    def test_matching_booking_hours_uses_full_callsigns(self):
        booked = {
            "2027-01-05T10:00:00Z": ["N8KR", "KC4NO"],
            "2027-01-05T11:00:00Z": ["N8KR"],
            "2027-01-05T12:00:00Z": ["KC4NOL"],
        }
        self.assertEqual(matching_booking_hours(booked, "  kc4no "), {"2027-01-05T10:00:00Z"})
        self.assertEqual(matching_booking_hours(booked, "KC4N"), set())
        self.assertEqual(matching_booking_hours(booked, " "), set())

    def test_area_selection_keys_are_isolated(self):
        self.assertNotEqual(selection_key(2027, "K3Y/4"), selection_key(2027, "K3Y/5"))
        self.assertNotEqual(selection_key(2027, "K3Y/4"), selection_key(2028, "K3Y/4"))

    def test_refresh_reconciles_expired_or_booked_choices(self):
        index = schedule_index([
            ("01/02/27", "09:00", "10:00", "K3Y/4", "N8KR"),
        ])
        now = datetime(2027, 1, 2, 8, 30, tzinfo=timezone.utc)
        valid = available_hours(index, "K3Y/4", now)
        selected = [
            "2027-01-02T08:00:00Z",
            "2027-01-02T09:00:00Z",
            "2027-01-02T10:00:00Z",
        ]
        kept, removed = reconcile_selection(selected, valid)
        self.assertEqual(kept, ["2027-01-02T10:00:00Z"])
        self.assertEqual(removed, selected[:2])

    def test_feed_validation_does_not_turn_bad_data_into_open_hours(self):
        for payload in ({}, {"generated_utc": "x", "records": []}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_schedule_payload(payload)
        with self.assertRaises(ValueError):
            parse_schedule_payload({
                "generated_utc": "2026-12-17 @ 20:00:00Z",
                "records": [{
                    "session_date": "01/02/27", "utc_start": "00:00",
                    "utc_end": "01:00", "k3y_area": "K3Y/4",
                }],
            })

if __name__ == "__main__":
    unittest.main()
