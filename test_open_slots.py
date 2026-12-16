import unittest
from datetime import datetime, timezone
from k3y_open_time_shifts import find_gaps, schedule_index, format_slot

class Availability(unittest.TestCase):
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

if __name__ == "__main__":
    unittest.main()
