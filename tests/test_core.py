# SPDX-License-Identifier: EUPL-1.2
"""Synthetic fixtures only. Does not connect to Home Assistant or providers."""

import asyncio
import sys
import types
import unittest
from pathlib import Path

from defusedxml.ElementTree import fromstring

pkg = types.ModuleType("oepv_planer_test")
pkg.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components" / "oepv_planer")
]
sys.modules["oepv_planer_test"] = pkg
from oepv_planer_test import model as m
from oepv_planer_test import service as s


def ride(start=100, end=200, trip="a"):
    return dict(
        a=dict(id="X", name="X"),
        b=dict(name="Y"),
        line="S1",
        destination="Y",
        number="001",
        start=start,
        end=end,
        planStart=start,
        planEnd=end,
        ride=True,
        through=False,
        trip=trip,
        blocked=False,
    )


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_calendar(self):
        from unittest.mock import patch

        with patch.object(m, "today", return_value=m.date(2027, 1, 1)):
            u = m.Usage(
                dict(
                    since="2026-01-01",
                    days={
                        d: {"plan": v}
                        for d, v in [
                            ("2026-01-01", 8),
                            ("2026-12-25", 4),
                            ("2026-12-31", 2),
                        ]
                    },
                ),
                lambda: None,
            )
            u.count("plan")
            self.assertEqual(
                [sum(p["counts"]) for p in u.report()["periods"]],
                [1, 2, 3, 4, 1, 6, 1, 14],
            )
            self.assertEqual(m.Usage(u.snapshot(), lambda: None).report(), u.report())
            self.assertIsNone(
                m.Usage({}, lambda: None).report()["periods"][1]["counts"]
            )

    def test_station(self):
        row = '<station name="Test" eva="8000001"/>'

        def doc(r):
            return fromstring("<stations>" + r + "</stations>")

        self.assertEqual(m.station_id(doc(row), "Test"), "8000001")
        self.assertIsNone(m.station_id(doc(row), "Te"))
        self.assertIsNone(
            m.station_id(doc(row + row.replace("8000001", "8000002")), "Test")
        )

    def test_board(self):
        stations = [dict(ref=x, label=x) for x in "ABC"]
        a, b, c = stations
        rows = [
            dict(
                place=dict(stopId=a["ref"], departure=f"2026-12-31T10:{i:02}:00Z"),
                tripId=str(i),
                mode="SUBURBAN",
                nextStops=[dict(stopId=(b if i % 2 else c)["ref"])],
                tripTo=dict(name="Weiter"),
            )
            for i in reversed(range(14))
        ]
        groups = m.departures(rows + rows, stations, m.epoch("2026-12-31T10:01:00Z"))
        self.assertEqual(list(map(len, groups)), [5, 5])
        self.assertEqual(groups[0][0]["actual"], m.epoch("2026-12-31T10:01:00Z"))
        self.assertEqual(groups[1][0]["actual"], m.epoch("2026-12-31T10:02:00Z"))

    def test_cancelled_direction(self):
        stations = [dict(ref=x, label=x) for x in "ABC"]
        row = dict(
            place=dict(stopId="A", departure="2026-12-31T10:00:00Z"),
            mode="RAIL",
            nextStops=[dict(stopId="B", cancelled=True)],
            tripTo=dict(stopId="B"),
        )

        def board(**changes):
            return m.departures([dict(row, **changes)], stations, 1)

        self.assertEqual(board(), [[], []])
        self.assertEqual(
            board(nextStops=[], tripTo=dict(stopId="B", cancelled=True)), [[], []]
        )
        self.assertTrue(board(tripCancelled=True)[0][0]["cancelled"])
        self.assertFalse(board(nextStops=[])[0][0]["hasPlan"])
        self.assertTrue(board(tripTo=dict(stopId="C"))[1])

    def test_positions(self):
        begin = m.local_time("2026-12-31T06:45")
        leg = dict(
            number="012345",
            start=begin + 1600,
            a=dict(lat=52.0, lon=12.0),
            before=[dict(lat=52.0, lon=12.05)],
        )
        full = {
            "from": dict(name="Startbahnhof", departure="2026-12-31T05:45:00Z"),
            "to": dict(name="Endbahnhof"),
        }
        key = m.position_key(leg, full, begin)
        self.assertEqual(key, ("20261231", 12345, "Startbahnhof", "Endbahnhof"))
        self.assertIsNone(m.position_key(leg, full, begin - 3600))
        row = dict(
            journeyId="20261231-id",
            position=[12.025, 52.0],
            details=dict(
                origin=full["from"],
                destination=full["to"],
                transportAtStart=dict(journeyNumber=12345),
            ),
        )

        def find(*rows):
            return m.locate(key, leg, rows, begin)

        self.assertAlmostEqual(find(row)["fraction"], 0.5)
        self.assertEqual(find(dict(row, position=[12.0, 52.0]))["index"], 1)
        info = {}
        for rows, reason in [
            ([], "Kein passender Zug"),
            ([row, row], "Zug nicht eindeutig"),
            ([dict(row, position=None)], "Keine passende Position im Zulauf"),
        ]:
            self.assertIsNone(m.locate(key, leg, rows, begin, info))
            self.assertEqual(info["reason"], reason)
        self.assertIsNone(find(row, row))
        self.assertIsNone(find(dict(row, journeyId="20261230-id")))
        self.assertIsNone(find(dict(row, position=[13.0, 53.0])))
        self.assertIsNone(find(dict(row, position=None)))
        self.assertIsNone(
            find(
                dict(row, details=dict(row["details"], destination=dict(name="Andere")))
            )
        )
        leg["a"]["cancelled"] = True
        self.assertIsNone(find(row))

    def test_operator_category_requires_matching_route(self):
        leg = dict(
            number="012345",
            line="RE 7 (12345)",
            destination="Hauptbahnhof",
            planStart=m.local_time("2026-01-15T12:00"),
            a=dict(name="Start"),
            via=[dict(name="Zwischenhalt")],
            b=dict(name="Ausstieg"),
        )
        xml = (
            '<timetable station="Start"><s id="1"><tl c="TEST" n="12345"/>'
            '<dp pt="2601151200" l="RE7" ppth="Zwischenhalt|Ausstieg|Ende Hbf"/></s></timetable>'
        )

        def match(doc, **updates):
            return m.iris(
                fromstring(doc), fromstring("<timetable/>"), {**leg, **updates}
            )

        self.assertEqual(match(xml), dict(cancelled=False, reasons=[]))
        for field in (
            "RE7",
            "12345",
            "Start",
            "Hbf",
            "Zwischenhalt",
            "Ausstieg",
            "1200",
        ):
            self.assertIsNone(match(xml.replace(field, "other")), field)
        self.assertIsNone(match(xml.replace("Start", "Andere Station")))
        self.assertIsNone(match(xml, via=[dict(name="Anderer Halt")]))
        self.assertIsNone(match(xml, line="RE 7 (888)"))
        self.assertIsNone(match(xml, destination="Anderes Ziel"))
        self.assertIsNone(match(xml, destination=""))
        self.assertIsNone(match(xml.replace("Zwischenhalt|", ""), via=[]))
        self.assertIsNone(match(xml.replace("Ausstieg", "Ausstieg|Ausstieg")))
        self.assertIsNotNone(match(xml, destination="Ende Hbf"))
        self.assertIsNotNone(match(xml.replace("RE7", "RB8"), line="RB 8"))
        self.assertIsNone(match(xml.replace("RE7", "RB8"), line="RE 8"))

    async def test_shared_positions(self):
        calls = []

        class Reply:
            status = 200

            async def __aenter__(self):
                self.content = self
                return self

            async def __aexit__(self, *args):
                pass

            async def iter_chunked(self, n):
                yield b"[]"

            def get(self, url, **kwargs):
                calls.append((url, kwargs))
                return self

        svc = s.Service(Reply(), "test@example.invalid", None)

        async def fetch():
            return await svc.fetch("journeys", {}, "positions", ttl=60)

        with self.assertRaises(s.Busy):
            await fetch()
        self.assertFalse(calls)
        svc.positions_enabled = True
        await asyncio.gather(fetch(), fetch())
        await fetch()
        self.assertEqual(len(calls), 1)
        url, kwargs = calls[0]
        self.assertEqual(url, "https://bahn.jetzt/api/journeys")
        self.assertEqual(kwargs["params"], {})
        self.assertNotIn("@", kwargs["headers"]["User-Agent"])
        await svc.close()

    def test_warning(self):
        for gap, expected in [(179, True), (180, False)]:
            self.assertEqual(m.transfer(ride(), ride(200 + gap), 0)["tight"], expected)
        self.assertTrue(m.transfer(ride(), ride(400), 0, 240)["missed"])
        self.assertFalse(m.transfer(ride(), ride(400), 200)["missed"])
        self.assertTrue(m.transfer(ride(), ride(400), 200)["tight"])

    def test_walk_buffer(self):
        for gap, expected in [(185, True), (359, True), (360, False)]:
            c = m.transfer(ride(), ride(200 + gap), 180)
            self.assertEqual(c["tight"], expected)
            self.assertEqual(c["buffer"], gap - 180)
            self.assertFalse(c["missed"])

    async def test_route_positions_opt_in(self):
        from unittest.mock import patch

        svc = s.Service(None, "test@example.org", s.Log([], lambda: None))
        calls = []

        async def fetch(path, params, kind, *args, **kwargs):
            calls.append(kind)
            if kind == "plan":
                return [m.journey([dict(ride(100, 200, "1"), mode="SUBURBAN")])], 100
            if kind == "trip":
                return {"legs": [{"tripId": "other"}]}
            if kind == "positions":
                return [], 101
            return {"stopTimes": []}

        svc.fetch = fetch
        with patch.object(m, "position_key", return_value=("day", 1, "A", "B")):
            for enabled in (False, True, False):
                calls.clear()
                svc.positions_enabled = enabled
                result = await svc.route("1", "x", "y", True, 50, False, False, None)
                self.assertEqual("positions" in calls, enabled)
                self.assertGreater(result["serverTime"], 100)
                leg = result["options"][0]["legs"][0]
                self.assertEqual(
                    leg.get("positionInfo"), "Kein passender Zug" if enabled else None
                )
        await svc.close()

    async def test_cancel_iris_wait(self):
        svc = s.Service(None, "test@example.org", s.Log([], lambda: None))
        started, stopped = asyncio.Event(), asyncio.Event()

        async def fetch(*args, **kwargs):
            return [m.journey([dict(ride(100, 200, "1"), mode="SUBURBAN")])], 100

        async def check(*args):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        svc.fetch = fetch
        svc.supplement = check
        task = asyncio.create_task(
            svc.route("1", "x", "y", True, 50, False, False, {"X": "1234567"})
        )
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(stopped.is_set())
        await svc.close()

    async def test_replacement(self):
        svc = s.Service(None, "test@example.org", s.Log([], lambda: None))
        candidates = [
            m.journey([dict(ride(i, i + 100, str(i)), mode="SUBURBAN")])
            for i in [100, 200, 300, 400]
        ]
        checked = []

        async def fetch(path, params, kind, *a, **kw):
            if kind == "plan":
                return candidates, 100
            if kind == "trip":
                return {"legs": [{"tripId": "other"}]}
            return {"stopTimes": []}

        async def supplement(leg, *a):
            checked.append(leg["start"])
            return dict(cancelled=leg["start"] == 100, reasons=[])

        svc.fetch = fetch
        svc.supplement = supplement
        result = await svc.route(
            "1", "x", "y", True, 50, False, False, {"X": "1234567"}
        )
        self.assertEqual([v["start"] for v in result["options"]], [200, 300])
        self.assertEqual(sorted(checked), [100, 200, 300])
        self.assertTrue(result["notes"])

    async def test_same_departure_later_cancellation(self):
        svc = s.Service(None, "test@example.org", s.Log([], lambda: None))

        def pair(t, u):
            return m.journey(
                [
                    dict(ride(t, t + 100, "feed"), mode="BUS"),
                    dict(ride(u, u + 100, str(u)), mode="RAIL"),
                ]
            )

        candidates = [pair(100, 500), pair(100, 600), pair(200, 700)]

        async def fetch(path, params, kind, *a, **kw):
            if kind == "plan":
                return candidates, 100
            if kind == "trip":
                return {"legs": [{"tripId": "other"}]}
            return {"stopTimes": []}

        async def supplement(leg, *a):
            return dict(cancelled=leg["start"] == 500, reasons=[])

        svc.fetch = fetch
        svc.supplement = supplement
        result = await svc.route(
            "1", "x", "y", False, 50, False, False, {"X": "1234567"}
        )
        self.assertEqual([v["end"] for v in result["options"]], [700, 800])

    async def test_stamp_isolation(self):
        from bench import Mock

        api = Mock(1)
        api.body = b'{"itineraries":[]}'
        svc = s.Service(api, "test@example.org", s.Log([], lambda: None))

        async def run(slot):
            return await svc.route(slot, "x", "y", False, None, False, False, {})

        a, b = await asyncio.gather(run("1"), run("2"))
        self.assertEqual(a["stamps"], dict(plan=b["stamp"]))
        self.assertEqual(api.calls, 1)
        self.assertIsNone(s._stamps.get())

    def test_sort(self):
        items = [
            m.journey([ride(100, 300)]),
            m.journey([ride(100, 280)]),
            m.journey([ride(120, 290)]),
        ]
        self.assertEqual([x["end"] for x in m.select(items, 50)["options"]], [280, 290])
        self.assertEqual(m.select(items, 290, True)["options"][0]["start"], 120)
        items[1]["legs"][0]["blocked"] = True
        self.assertEqual(m.select(items, 50)["options"][0]["end"], 290)

    def test_dst(self):
        for t in ("2026-03-29T02:30", "2026-10-25T02:30"):
            with self.assertRaises(ValueError):
                m.local_time(t)

    def test_status(self):
        row = {
            "place": {"stopId": "X", "scheduledDeparture": "2026-01-01T10:00:00Z"},
            "displayName": "S1",
            "headsign": "Y",
            "cancelled": True,
            "tripCancelled": False,
        }
        self.assertIn("Abfahrt entfällt", m.board_notes([row], [ride()])[0])
        row["headsign"] = "Z"
        self.assertFalse(m.board_notes([row], [ride()]))

    def test_iris(self):
        l = ride(m.local_time("2026-01-01T11:00"))
        item = '<s id="1"><tl c="S" n="1"/><dp pt="2601011100" ppth="Y"/></s>'
        changes = fromstring(
            '<timetable><s id="1"><dp cs="c"><m t="d" c="37"/></dp></s></timetable>'
        )
        plan = lambda n: fromstring("<timetable>" + item * n + "</timetable>")
        self.assertTrue(m.iris(plan(1), changes, l)["cancelled"])
        self.assertIsNone(m.iris(plan(2), changes, l))
        l["destination"] = "Z"
        self.assertIsNone(m.iris(plan(1), changes, l))

    def test_changed_path(self):
        l = ride(m.local_time("2026-01-01T11:00"))
        plan = fromstring(
            '<timetable><s id="1"><tl c="S" n="1"/><dp pt="2601011100" ppth="Y"/></s></timetable>'
        )
        changes = fromstring('<timetable><s id="1"><dp cpth="Z"/></s></timetable>')
        v = m.iris(plan, changes, l)
        self.assertTrue(v["path_warning"])
        self.assertFalse(v["cancelled"])

    def test_log_limit(self):
        rows = []
        log = s.Log(rows, lambda: None)
        for i in range(5020):
            log.record(i, "test", "test", "error")
        self.assertEqual(len(rows), 5000)
        self.assertTrue(rows[0]["key"].startswith("20/"))

    def test_log_window_and_recent_repeat(self):
        from unittest.mock import patch

        log = s.Log([], lambda: None)
        at = 1800000000
        with patch.object(s.time, "time", return_value=at) as clock:
            log.record(1, "Transitous", "Suche", "Fehler")
            log.record(2, "IRIS", "Bahnhof", "Fehler")
            clock.return_value = at + 86400
            log.record(1, "Transitous", "Suche", "Fehler")
            clock.return_value = at + 30 * 86400
            log.trim()
            self.assertEqual(len(log.rows), 2)
            clock.return_value += 1
            log.trim()
            self.assertEqual(len(log.rows), 1)
            self.assertEqual(log.rows[0]["count"], 2)
            clock.return_value += 86400
            log.trim()
            self.assertEqual(log.rows, [])
            self.assertFalse(log.open)

    async def test_http_incidents_and_recovery(self):
        from unittest.mock import patch

        from bench import Mock

        api = Mock(1)
        api.status = 503
        api.headers = {"Retry-After": "60"}
        log = s.Log([], lambda: None)
        svc = s.Service(api, "private@example.org", log)
        stations = [dict(ref=x) for x in ["sensitive", "A", "B"]]
        for _ in range(2):
            with self.assertRaises(s.Busy):
                await svc.departures(stations)
        self.assertEqual(api.calls, 1)
        self.assertEqual(len(log.rows), 1)
        row = log.rows[0]
        self.assertEqual(row["httpStatus"], 503)
        self.assertGreaterEqual(row["durationMs"], 0)
        self.assertEqual(row["count"], 1)
        self.assertIsNone(row["end"])
        self.assertNotIn("sensitive", str(row))
        svc.backoff.clear()
        api.status = 200
        api.body = b'{"stopTimes":[]}'
        await svc.departures(stations)
        self.assertIsNotNone(row["end"])
        api.status = 404
        for _ in range(2):
            with self.assertRaises(s.RequestError):
                await svc.search("sensitive")
        self.assertEqual(log.rows[-1]["count"], 2)
        self.assertEqual(log.rows[-1]["httpStatus"], 404)
        with patch.object(api, "get", side_effect=TimeoutError("private")):
            with self.assertRaises(s.RequestError):
                await svc.search("sensitive")
        self.assertNotIn("httpStatus", log.rows[-1])
        self.assertIn("durationMs", log.rows[-1])
        self.assertEqual(log.rows[-1]["error"], "Zeitüberschreitung")
        self.assertNotIn("private", str(log.rows))
        self.assertNotIn("sensitive", str(log.rows))
        await svc.close()

    async def test_latest_failed_download_duration(self):
        from unittest.mock import patch

        from bench import Mock

        api = Mock(1)
        api.status = 502
        svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
        for duration in (125, 375):
            with patch.object(
                s.time, "perf_counter", side_effect=[100, 100 + duration / 1000]
            ):
                with self.assertRaises(s.RequestError):
                    await svc.search("example")
            self.assertEqual(svc.log.rows[0]["durationMs"], duration)
        self.assertEqual(len(svc.log.rows), 1)
        self.assertEqual(svc.log.rows[0]["count"], 2)
        await svc.close()

    async def test_diagnostics_by_source(self):
        from bench import Mock

        api = Mock(1)
        svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
        svc.positions_enabled = True
        api.status = 500
        await svc.route("1", "a", "b", True, None, False, False, None)
        self.assertEqual(svc.log.rows[-1]["httpStatus"], 500)
        api.status = 429
        api.headers = {}
        await svc.extra("1", "IRIS", "Bahnhof", svc.fetch("station/x", {}, "xml"))
        self.assertEqual(svc.log.rows[-1]["httpStatus"], 429)
        api.status = 200
        api.body = b"private"
        await svc.extra(
            "1", "bahn.jetzt", "Position", svc.fetch("journeys", {}, "positions")
        )
        self.assertEqual(svc.log.rows[-1]["httpStatus"], 200)
        self.assertEqual(svc.log.rows[-1]["error"], "Ungültige Antwort")
        self.assertNotIn("private", str(svc.log.rows))
        self.assertEqual(
            [x["key"].split("/")[1] for x in svc.log.rows],
            ["Transitous", "IRIS", "bahn.jetzt"],
        )
        await svc.close()

    async def test_bad_reply_does_not_poison_cache(self):
        from bench import Mock

        api = Mock(1)
        svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
        for path, kind, bad, good in [
            ("station/Test", "xml", b"<html/>", b"<stations/>"),
            ("plan/1", "xml", b"<broken", b"<timetable/>"),
            ("fchg/1", "xml", b"<stations/>", b"<timetable/>"),
            ("v6/trip", "trip", b'{"legs":[]}', b'{"legs":[{"tripId":"A"}]}'),
            ("v1/geocode", "geo", b"[", b"[]"),
            ("v6/stoptimes", "departures", b"{}", b'{"stopTimes":[]}'),
        ]:
            with self.subTest(path=path):
                before = api.calls
                api.body = bad
                with self.assertRaises(s.InvalidReply) as error:
                    await svc.fetch(path, {}, kind, ttl=86400)
                self.assertEqual(error.exception.status, 200)
                api.body = good
                await svc.fetch(path, {}, kind, ttl=86400)
                await svc.fetch(path, {}, kind, ttl=86400)
                self.assertEqual(api.calls, before + 2)
        await svc.close()

    async def test_late_parser_keeps_newer_reply(self):
        from bench import Mock

        api = Mock(1)
        svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
        parse = svc.parse
        started, resume = asyncio.Event(), asyncio.Event()

        async def delayed(kind, raw):
            if raw == b"bad":
                started.set()
                await resume.wait()
            return await parse(kind, raw)

        svc.parse = delayed
        api.body = b"bad"
        first = asyncio.create_task(svc.fetch("x", {}, "geo"))
        await asyncio.wait_for(started.wait(), 2)
        api.body = b"[]"
        await svc.fetch("x", {}, "geo", force=True)
        resume.set()
        with self.assertRaises(s.InvalidReply):
            await first
        self.assertEqual(await svc.fetch("x", {}, "geo"), [])
        self.assertEqual(api.calls, 2)
        await svc.close()

    async def test_retry_after_cap_and_diagnosis(self):
        from bench import Mock

        for status, delay in [
            (429, "99999999"),
            (503, "Sun, 01 Jan 2090 00:00:00 GMT"),
        ]:
            api = Mock(1)
            api.status = status
            api.headers = {"Retry-After": delay}
            svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
            with self.assertRaises(s.Throttled):
                await svc.search("Test")
            self.assertAlmostEqual(
                svc.backoff[s.TRANSIT] - s.time.monotonic(), 86400, delta=2
            )
            with self.assertRaises(s.Busy):
                await svc.search("Test")
            self.assertEqual(api.calls, 1)
            self.assertIn("24 Stunden", svc.log.rows[-1]["error"])
            self.assertEqual(svc.log.rows[-1]["httpStatus"], status)
            await svc.close()

    async def test_board_clock_keeps_cached_stamp(self):
        from unittest.mock import patch

        from bench import Mock

        api = Mock(1)
        api.body = b'{"stopTimes":[]}'
        svc = s.Service(api, "demo@example.org", s.Log([], lambda: None))
        stations = [dict(label=x, ref=x) for x in "ABC"]
        with patch.object(s.time, "time", return_value=1000):
            first = await svc.departures(stations)
        with patch.object(s.time, "time", return_value=1015):
            second = await svc.departures(stations)
        self.assertEqual(first["stamp"], second["stamp"])
        self.assertEqual(second["serverTime"], 1015)
        self.assertEqual(api.calls, 1)
        await svc.close()

    async def test_http_limits(self):
        from bench import Mock

        api = Mock(1)
        api.body = b"x" * (s.MAX + 1)
        svc = s.Service(api, "test@example.org", s.Log([], lambda: None))
        with self.assertRaises(ValueError):
            await svc.fetch("x", {}, "xml")
        api.status = 429
        api.headers = {"Retry-After": "86400"}
        for _ in range(2):
            with self.assertRaises(s.Busy):
                await svc.fetch("x", {}, "xml")
        self.assertEqual(api.calls, 2)
        self.assertGreater(svc.backoff[s.IRIS], s.time.monotonic() + 86395)
        from defusedxml.common import DTDForbidden

        with self.assertRaises(DTDForbidden):
            s.unpack("xml", b"<!DOCTYPE timetable><timetable/>")

    async def test_parallel_plans(self):
        from bench import Mock

        api = Mock(1)
        api.body = b'{"itineraries":[]}'
        svc = s.Service(api, "test@example.org", s.Log([], lambda: None))
        a, b = await asyncio.gather(*(svc.fetch("p", {}, "plan") for _ in range(2)))
        a[0].append("private")
        self.assertEqual(b[0], [])
        self.assertEqual(api.calls, 1)
        self.assertEqual(a[1], b[1])

    async def test_xml_alternating(self):
        from unittest.mock import patch

        from bench import Mock

        api = Mock(1)
        svc = s.Service(api, "test@example.org", s.Log([], lambda: None))

        async def fetch(name, n, force=False):
            api.body = Mock(n).body
            return await svc.fetch(name, {}, "xml", force)

        with patch.object(s, "unpack", wraps=s.unpack) as spy:
            for _ in range(3):
                await fetch("plan", 1200)
                await fetch("changes", 7000)
            self.assertEqual(api.calls, 2)
            self.assertEqual(spy.call_count, 2)
            self.assertEqual(len(await fetch("changes", 6500, True)), 6500)
            self.assertEqual(spy.call_count, 3)
            await fetch("big", 11000)
            await fetch("big", 11000)
            self.assertEqual(spy.call_count, 5)
            await fetch("another", 8000)
            self.assertEqual(len(svc.recent_xml), 1)
            await fetch("tiny", 5)
            await fetch("smaller", 6)
            self.assertEqual(len(svc.recent_xml), 2)
            self.assertLessEqual(sum(map(len, svc.recent_xml)), 256 * 1024)
            await svc.close()
            self.assertFalse(svc.recent_xml)

    def test_log(self):
        log = s.Log([], lambda: None)
        for _ in range(3):
            log.record(2, "Transitous", "Bus", "fehlt")
        self.assertEqual(log.rows[0]["count"], 3)
        log.record(2, "Transitous", "Bahn")
        self.assertIsNone(log.rows[0]["end"])
        log.record(2, "Transitous", "Bus")
        self.assertTrue(log.rows[0]["end"])
        log.rows[0]["last"] = 0
        log.trim()
        self.assertFalse(log.rows)

    async def test_cache(self):
        c = s.Cache()
        calls = []

        async def load():
            calls.append(1)
            await asyncio.sleep(0)
            return b"x" * 80000

        await asyncio.gather(c.get(1, load), c.get(1, load))
        await c.get(1, load)
        self.assertEqual(len(calls), 1)
        await c.get(1, load, force=True)
        self.assertEqual(len(calls), 2)
        for k in range(40):
            await c.get(k, load)
        self.assertLessEqual(len(c.items), 32)
        self.assertLessEqual(sum(len(x[1]) for x in c.items.values()), s.MAX // 2)

    async def test_error(self):
        svc = s.Service(None, "test@example.org", s.Log([], lambda: None))

        async def fail(*a, **kw):
            raise OSError("private")

        svc.fetch = fail
        result = await svc.route("2", "x", "y", False, None, False, False, {})
        self.assertIn("error", result)
        self.assertNotIn("private", str(svc.log.rows))
        self.assertFalse(result["options"])


if __name__ == "__main__":
    unittest.main()
