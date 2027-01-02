# SPDX-License-Identifier: EUPL-1.2
"""On-demand provider access, bounded shared cache and redacted incidents."""

import asyncio
import json
import time
from collections import OrderedDict
from contextvars import ContextVar
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from defusedxml.ElementTree import fromstring

from . import model as m

VERSION = "0.3.1"
MAX_RETRY_SECONDS = 24 * 60 * 60
CLIENT = f"OEPV-Planer/{VERSION}"
TRANSIT = "https://api.transitous.org/api/"
IRIS = "https://iris.noncd.db.de/iris-tts/timetable/"
BAHN = "https://bahn.jetzt/api/"
MAX = 4 * 1024 * 1024
XML_INPUT_BUDGET = 256 * 1024


_stamps = ContextVar("provider_stamps", default=None)


class Payload(bytes):
    """Keep the original receipt time even after cache eviction."""

    def __new__(cls, data):
        obj = super().__new__(cls, data)
        obj.received = int(time.time())
        return obj


class RequestError(Exception):
    """Only numeric transport metadata and a fixed label may enter diagnostics."""

    def __init__(self, label, status, elapsed_ms):
        super().__init__(label)
        self.label = label
        self.status = status
        self.elapsed_ms = elapsed_ms


class InvalidReply(RequestError, ValueError):
    pass


class Busy(Exception):
    """No outgoing attempt, e.g. while observing a server's retry delay."""


class Throttled(RequestError, Busy):
    pass


class Cache:
    """Share in-flight downloads and keep a bounded LRU of raw replies, not mutable itineraries."""

    def __init__(self):
        self.items = OrderedDict()
        self.pending = {}

    async def get(self, key, load, ttl=40, force=False):
        # Even forced refreshes join an existing request. A cancelled caller
        # must not cancel the download another dashboard is waiting for.
        if key in self.pending:
            return await asyncio.shield(self.pending[key])
        if key in self.items and not force:
            stamp, data = self.items[key]
            if time.monotonic() - stamp < ttl:
                self.items.move_to_end(key)
                return data

        async def run():
            try:
                data = await load()
                if len(data) <= MAX // 2:
                    self.items[key] = (time.monotonic(), data)
                    self.items.move_to_end(key)
                    while (
                        len(self.items) > 24
                        or sum(len(x[1]) for x in self.items.values()) > MAX // 2
                    ):
                        self.items.popitem(last=False)
                return data
            finally:
                self.pending.pop(key, None)

        if len(self.pending) >= 24:
            raise Busy
        task = asyncio.create_task(run())
        self.pending[key] = task
        task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        return await asyncio.shield(task)


class Log:
    """Group repeated failures by slot, source and step without recording URLs or payloads."""

    MAX_ROWS = 5000
    MAX_AGE = 30 * 86400

    def __init__(self, rows, save):
        self.rows = rows
        self.save = save
        self.dirty = False
        self.next_trim = 0

        self.open = {}
        self.trim(persist=False)

    def changed(self):
        if not self.dirty:
            self.save()
            self.dirty = True

    def trim(self, *, persist=True):
        # Older stores have no HTTP fields. Keep these rows readable without guessing measurements.
        cutoff = time.time() - self.MAX_AGE
        previous = len(self.rows)
        valid = [
            r
            for r in self.rows
            if isinstance(r, dict)
            and type(r.get("last")) is int
            and r["last"] >= cutoff
            and isinstance(r.get("key"), str)
            and isinstance(r.get("error"), str)
            and type(r.get("start")) is int
            and type(r.get("count")) is int
            and "end" in r
            and (r["end"] is None or type(r["end"]) is int)
        ]
        # A long-running failure may have started before many resolved ones.
        if len(valid) > self.MAX_ROWS:
            valid.sort(key=lambda row: row["last"])
        self.rows[:] = valid[-self.MAX_ROWS :]
        self.open = {r["key"]: r for r in self.rows if r["end"] is None}
        self.next_trim = time.time() + 60
        if persist and len(self.rows) != previous:
            self.changed()

    def failure(self, slot, source, step, exc):
        if isinstance(exc, RequestError):
            self.record(
                slot,
                source,
                step,
                exc.label,
                status=exc.status,
                elapsed_ms=exc.elapsed_ms,
            )
        elif not isinstance(exc, Busy):
            self.record(slot, source, step, "Abruf fehlgeschlagen")
        # A locally blocked retry must not overwrite the actual HTTP failure.

    def record(self, slot, source, step, error=None, *, status=None, elapsed_ms=None):
        try:
            now = int(time.time())
            if now >= self.next_trim:
                self.trim()
            key = f"{slot}/{source}/{step}"
            hit = self.open.get(key)
            if hit and (hit["error"] != error or hit.get("httpStatus") != status):
                hit["end"] = now
                del self.open[key]
            if error:
                if not hit or hit["end"] is not None:
                    hit = dict(key=key, start=now, end=None, error=error, count=0)
                    self.rows.append(hit)
                    self.open[key] = hit
                hit.update(last=now, count=hit["count"] + 1)
                if type(status) is int:
                    hit["httpStatus"] = status
                if type(elapsed_ms) is int:
                    hit["durationMs"] = elapsed_ms
                else:
                    hit.pop("durationMs", None)
            if error or hit:
                if len(self.rows) > self.MAX_ROWS:
                    self.trim()
                self.changed()
        except Exception:
            # Diagnostics must not block route planning.
            return


def unpack(kind, data):
    """Decode an untrusted provider response outside the HA event loop."""
    if kind == "xml":
        return fromstring(data, forbid_dtd=True)
    obj = json.loads(data)
    if kind in ("board", "departures") and (
        not isinstance(obj, dict) or not isinstance(obj.get("stopTimes"), list)
    ):
        raise ValueError
    if kind == "trip" and (
        not isinstance(obj, dict)
        or not isinstance(obj.get("legs"), list)
        or not obj["legs"]
        or not isinstance(obj["legs"][0], dict)
    ):
        raise ValueError
    if kind in ("positions", "geo") and not isinstance(obj, list):
        raise ValueError
    if kind == "plan":
        return [
            m.journey([m.segment(l) for l in j["legs"]])
            for j in obj["itineraries"]
            if j["legs"]
        ]
    if kind == "geo":
        out = []
        for x in obj[:12]:
            station = x["type"] == "STOP"
            tag = (
                "Haltestelle"
                if station
                else ("Adresse" if x.get("houseNumber") else "Ort")
            )
            label = x["name"]
            if x.get("houseNumber") and x["houseNumber"] not in label:
                label += " " + x["houseNumber"]
            area = next(
                (a["name"] for a in x.get("areas", []) if a.get("adminLevel") == 8), ""
            )
            if area and area not in label:
                label += ", " + area
            out.append(
                dict(
                    label=label,
                    tag=tag,
                    ref=x["id"] if station else f"{x['lat']},{x['lon']}",
                )
            )
        return out
    return obj


class Service:
    """One instance per HA entry, shared by every dashboard and browser."""

    def __init__(self, session, contact, log, usage=None):
        self.usage = usage
        self.session = session
        self.ua = f"{CLIENT} ({contact})"
        self.log = log
        self.cache = Cache()
        self.limit = asyncio.Semaphore(3)
        self.backoff = {}
        self.last = OrderedDict()
        self.parsing = {}
        self.recent_xml = OrderedDict()
        self.closed = False
        self.paused = False
        self.positions_enabled = False

    async def close(self):
        self.closed = True
        self.recent_xml.clear()
        tasks = [*self.cache.pending.values(), *self.parsing.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def parse(self, kind, raw):
        # Only reuse a read-only tree for identical content. The HTTP cache
        # still decides freshness and supplies the actual receipt time.
        cacheable = kind == "xml" and len(raw) <= XML_INPUT_BUDGET
        if cacheable and raw in self.recent_xml:
            self.recent_xml.move_to_end(raw)
            return self.recent_xml[raw]
        key = (kind, id(raw))
        task = self.parsing.get(key)
        if task is None:

            async def decode():
                try:
                    value = await asyncio.to_thread(unpack, kind, raw)
                    if cacheable and not self.closed:
                        self.recent_xml[raw] = value
                        self.recent_xml.move_to_end(raw)
                        while (
                            len(self.recent_xml) > 2
                            or sum(map(len, self.recent_xml)) > XML_INPUT_BUDGET
                        ):
                            self.recent_xml.popitem(last=False)
                    return value
                finally:
                    self.parsing.pop(key, None)

            task = asyncio.create_task(decode())
            self.parsing[key] = task
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        result = await asyncio.shield(task)
        # Each route mutates its own legs when adding supplementary data.
        if kind == "plan":
            # Only top-level leg annotations change. Stops and changes stay read-only.
            return [dict(j, legs=[l.copy() for l in j["legs"]]) for j in result]
        return result

    async def fetch(self, path, params, kind, force=False, ttl=40):
        """Route a request to a fixed host, apply per-provider backoff and preserve receipt time."""
        if (
            self.closed
            or self.paused
            or (kind == "positions" and not self.positions_enabled)
        ):
            raise Busy
        root = {"xml": IRIS, "positions": BAHN}.get(kind, TRANSIT)
        api = (
            {"station": "station", "plan": "iris_plan", "fchg": "iris"}.get(
                path.split("/")[0], "iris"
            )
            if kind == "xml"
            else ("board" if kind == "departures" else kind)
        )

        async def load():
            async with self.limit:
                if (
                    self.closed
                    or self.paused
                    or (kind == "positions" and not self.positions_enabled)
                ):
                    raise Busy
                if self.backoff.get(root, 0) > time.monotonic():
                    raise Busy
                # Exclude queueing, cache hits and parsing from network time.
                started = time.perf_counter()
                resp = None
                label = "Wartefrist"
                try:
                    async with asyncio.timeout(4 if root == BAHN else 12):
                        # Count once per actual attempt, including failed HTTP responses.
                        if self.usage:
                            self.usage.count(api)
                        async with self.session.get(
                            root + path,
                            params=params,
                            headers={
                                "User-Agent": self.ua
                                if root == TRANSIT
                                else f"{CLIENT} (private home dashboard)"
                            },
                            allow_redirects=False,
                        ) as resp:
                            if resp.status in (429, 503):
                                delay = resp.headers.get("Retry-After", "60")
                                try:
                                    duration = (
                                        float(int(delay))
                                        if delay.isdigit()
                                        else parsedate_to_datetime(delay).timestamp()
                                        - time.time()
                                    )
                                except (ValueError, TypeError, OverflowError):
                                    duration = 60
                                # Parallel failures must never shorten an existing delay.
                                wait = min(MAX_RETRY_SECONDS, max(5, duration))
                                self.backoff[root] = max(
                                    self.backoff.get(root, 0), time.monotonic() + wait
                                )
                                label = (
                                    "Wartefrist auf 24 Stunden begrenzt"
                                    if duration > MAX_RETRY_SECONDS
                                    else "Wartefrist"
                                )
                                raise Busy(label)
                            if resp.status != 200:
                                raise OSError
                            buf = bytearray()
                            async for part in resp.content.iter_chunked(65536):
                                buf.extend(part)
                                if len(buf) > (MAX // 2 if root == BAHN else MAX):
                                    raise ValueError
                            reply = Payload(buf)
                except Exception as exc:
                    elapsed = round((time.perf_counter() - started) * 1000)
                    status = resp.status if resp is not None else None
                    if isinstance(exc, Busy):
                        raise Throttled(label, status, elapsed) from exc
                    if isinstance(exc, ValueError):
                        raise InvalidReply(
                            "Ungültige Antwort", status, elapsed
                        ) from exc
                    label = (
                        "Zeitüberschreitung"
                        if isinstance(exc, TimeoutError)
                        else "Abruf fehlgeschlagen"
                    )
                    raise RequestError(label, status, elapsed) from exc
                reply.elapsed_ms = round((time.perf_counter() - started) * 1000)
                return reply

        key = (root, path, tuple(sorted(params.items())))
        raw = await self.cache.get(key, load, ttl, force)
        try:
            parsed = await self.parse(kind, raw)
            if kind == "xml":
                expected = "stations" if api == "station" else "timetable"
                if parsed.tag != expected:
                    self.recent_xml.pop(raw, None)
                    raise ValueError
        except Exception as exc:
            # A late parser must not evict a newer response to a forced refresh.
            cached = self.cache.items.get(key)
            if cached is not None and cached[1] is raw:
                del self.cache.items[key]
            raise InvalidReply("Ungültige Antwort", 200, raw.elapsed_ms) from exc
        stamp = raw.received
        stamps = _stamps.get()
        if stamps is not None and api != "station":
            name = (
                ("iris_plan" if path.startswith("plan/") else "iris")
                if kind == "xml"
                else kind
            )
            stamps[name] = min(stamps.get(name, stamp), stamp)
        return (
            (parsed, stamp) if kind in ("plan", "positions", "departures") else parsed
        )

    async def departures(self, stations):
        """Request one shared board. Both directions are selected locally from its next stops."""
        # Empty is a valid first-run state. Never request data for a placeholder.
        if not stations:
            return dict(stations=[], groups=[[], []], stamp=0)
        params = dict(
            stopId=stations[0]["ref"],
            n="36",
            fetchStops="true",
            language="de",
            withAlerts="false",
            mode=",".join(sorted(m.RAIL)),
        )
        try:
            data, stamp = await self.fetch("v6/stoptimes", params, "departures", ttl=30)
            result = dict(
                stations=stations,
                stamp=stamp,
                groups=m.departures(data["stopTimes"], stations, int(time.time())),
            )
        except Exception as exc:
            self.log.failure("Monitor", "Transitous", "Abfahrten", exc)
            raise
        self.log.record("Monitor", "Transitous", "Abfahrten")
        # Always send the current clock separately from the cached receipt time.
        result["serverTime"] = time.time()
        return result

    async def resolve(self, stop):
        """Look up a station by name and accept only an unambiguous EVA identifier."""
        name = stop["name"].strip()
        if (
            not name
            or len(name) > 100
            or name in (".", "..")
            or any(c in name for c in "*/?\\|")
        ):
            return None
        doc = await self.fetch("station/" + quote(name, safe=""), {}, "xml", ttl=86400)
        return m.station_id(doc, name)

    async def search(self, text):
        try:
            result = await self.fetch(
                "v1/geocode", dict(text=text, language="de"), "geo", ttl=600
            )
        except Exception as exc:
            self.log.failure("Suche", "Transitous", "Ortssuche", exc)
            raise
        self.log.record("Suche", "Transitous", "Ortssuche")
        return result

    async def extra(self, slot, source, step, op):
        """Isolate optional provider errors so a missing supplement cannot erase a valid route."""
        try:
            result = await op
        except Exception as exc:
            self.log.failure(slot, source, step, exc)
            return None
        self.log.record(
            slot, source, step, None if result is not None else "Zuordnung offen"
        )
        return result

    async def supplement(self, leg, eva, force):
        hour = datetime.fromtimestamp(leg["planStart"], m.BERLIN).strftime("%y%m%d/%H")
        plan = await self.fetch(f"plan/{eva}/{hour}", {}, "xml", ttl=3600)
        changes = await self.fetch(f"fchg/{eva}", {}, "xml", force)
        if (
            plan.tag != "timetable"
            or changes.tag != "timetable"
            or changes.get("station") != plan.get("station")
        ):
            raise ValueError
        return await asyncio.to_thread(m.iris, plan, changes, leg)

    async def route(self, slot, a, b, local, when, arrive, force, stations):
        """Keep source timestamps scoped to this request even when multiple slots load together."""
        stamps = {}
        token = _stamps.set(stamps)
        try:
            result = await self._route(
                slot, a, b, local, when, arrive, force, stations, stamps
            )
            # Keep cached receipt times intact when the browser clock differs.
            result["serverTime"] = time.time()
            return result
        finally:
            _stamps.reset(token)

    async def _route(self, slot, a, b, local, when, arrive, force, stations, stamps):
        now = int(time.time())
        positions_enabled = self.positions_enabled
        t = when or now
        key = (
            slot,
            a,
            b,
            local,
            when,
            arrive,
            positions_enabled,
            None if stations is None else tuple(sorted(stations.items())),
        )
        q = dict(
            fromPlace=a,
            toPlace=b,
            language="de",
            arriveBy=str(arrive).lower(),
            useRoutedTransfers="true",
            numItineraries="6",
        )
        if when:
            q["time"] = datetime.fromtimestamp(t, UTC).isoformat()
        if local:
            q["transitModes"] = m.LOCAL
        try:
            journeys, stamp = await self.fetch("v6/plan", q, "plan", force)
            result = m.select(journeys, t, arrive, limit=None)
        except Exception as exc:
            self.log.failure(slot, "Transitous", "Suche", exc)
            # Keep the original timestamp and mark the fallback as stale.
            previous = self.last.get(key)
            return {
                **(
                    json.loads(previous)
                    if previous
                    else dict(options=[], notes=[], stamp=0)
                ),
                "error": "Abruf fehlgeschlagen",
            }
        self.log.record(slot, "Transitous", "Suche")
        first = []
        issues = set()
        # Check only enough candidates to fill two places. Reuse an IRIS
        # response for repeated legs even during a manual refresh.
        checked = {}

        async def verify(idx, j):
            async def one(n, l, eva):
                if not eva:
                    eva = await self.extra(
                        slot, "IRIS", f"Bahnhof {idx + 1}.{n + 1}", self.resolve(l["a"])
                    )
                    if not eva:
                        issues.add("IRIS · Bahnhof " + l["a"]["name"])
                        return False
                key = (eva, l["trip"], l["planStart"], l["b"]["name"])
                if key not in checked:
                    checked[key] = asyncio.create_task(
                        self.extra(
                            slot,
                            "IRIS",
                            f"Fahrt {idx + 1}.{n + 1}",
                            self.supplement(l, eva, force),
                        )
                    )
                data = await checked[key]
                if data is None:
                    issues.add("IRIS")
                    return False
                l["reasons"] = data["reasons"]
                if data.get("path_warning"):
                    result["notes"].append(
                        l["line"] + " · Geänderter Laufweg, Zielhalt prüfen"
                    )
                    l["reasons"] = [*l["reasons"], "Zielhalt prüfen"]
                if data["cancelled"]:
                    result["notes"].append(
                        l["line"] + " · IRIS meldet Abfahrtsausfall – ausgeschlossen"
                    )
                return data["cancelled"]

            checks = [
                one(n, l, stations.get(l["a"]["id"]))
                for n, l in enumerate(j["legs"])
                if l["ride"] and l["mode"] in m.RAIL and stations is not None
            ]
            return not any(await asyncio.gather(*checks))

        # Keep equal departures until the subsequent legs have been checked.
        candidates = result["options"][:6]
        accepted = {}
        pos = 0
        while len(accepted) < 2 and pos < len(candidates):
            batch = {}
            while pos < len(candidates) and len(batch) < 2 - len(accepted):
                j = candidates[pos]
                dep = m.departure_key(j)
                if dep in batch:
                    break
                if dep not in accepted:
                    batch[dep] = (pos, j)
                pos += 1
            ok = await asyncio.gather(*(verify(idx, j) for idx, j in batch.values()))
            for (dep, (_, j)), valid in zip(batch.items(), ok, strict=True):
                if valid:
                    accepted[dep] = j
        result["options"] = list(accepted.values())
        candidates = []
        jobs = []
        for idx, j in enumerate(result["options"]):
            for segment_index, part in enumerate(j["legs"]):
                if not part["ride"] or not 0 <= part["start"] - now <= 3600:
                    continue
                kinds = {part["a"].get("depKind"), part["b"].get("arrKind")}
                missing = bool(kinds & {None, "NO_RT_DATA", "INCONSISTENT_RT"})
                self.log.record(
                    slot,
                    "Transitous",
                    f"{part['mode']} {idx + 1}.{segment_index + 1}",
                    "Echtzeit unvollständig" if missing else None,
                )
            rail = [l for l in j["legs"] if l["ride"] and l["mode"] in m.RAIL]
            if rail:
                first.extend(rail[:2])
                jobs.append(
                    (
                        rail[0],
                        "trip",
                        f"Zulauf {idx + 1}",
                        self.fetch(
                            "v6/trip",
                            dict(tripId=rail[0]["trip"], language="de"),
                            "trip",
                            force,
                        ),
                    )
                )
        for stopid in dict.fromkeys(l["a"]["id"] for l in first if l["a"]["id"]):
            relevant = [l for l in first if l["a"]["id"] == stopid]
            anchor = min(l["planStart"] for l in relevant)
            board = dict(
                stopId=stopid,
                n="24",
                realtimeMode="REALTIME_ANNOTATION_ONLY",
                language="de",
                mode=",".join(sorted({l["mode"] for l in relevant})),
            )
            if when or anchor > now + 1800:
                board["time"] = datetime.fromtimestamp(
                    max(t if not arrive else 0, anchor - 1800), UTC
                ).isoformat()
            jobs.append(
                (
                    None,
                    "board",
                    "Tafel",
                    self.fetch("v6/stoptimes", board, "board", force),
                )
            )

        async def process(l, kind, step, op):
            source = "Transitous"

            async def enrich():
                data = await op
                if kind == "trip":
                    l["before"] = m.approach(l, data["legs"][0])
                    candidate = positions_enabled and m.position_key(
                        l, data["legs"][0], now
                    )
                    if candidate:
                        candidates.append((candidate, l))
                elif kind == "board":
                    result["notes"].extend(m.board_notes(data["stopTimes"], first))
                return data

            if await self.extra(slot, source, step, enrich()) is None:
                issues.add("Zulauf" if kind == "trip" else "Abfahrtstafel")

        await asyncio.gather(*(process(*job) for job in jobs))
        if candidates and positions_enabled and self.positions_enabled:

            async def positions():
                rows, received = await self.fetch("journeys", {}, "positions", ttl=60)
                for identity, leg in candidates:
                    info = {}
                    point = await asyncio.to_thread(
                        m.locate, identity, leg, rows, received, info
                    )
                    if point:
                        leg["position"] = point
                    else:
                        leg["positionInfo"] = info["reason"]
                return True

            if await self.extra(slot, "bahn.jetzt", "Position", positions()) is None:
                issues.add("bahn.jetzt")
        result["notes"] = list(dict.fromkeys(result["notes"]))
        result["stamps"] = dict(stamps, plan=stamp)
        result.update(stamp=stamp, missing=sorted(issues))
        self.last[key] = json.dumps(result, ensure_ascii=False).encode()
        self.last.move_to_end(key)
        while len(self.last) > 8 or sum(map(len, self.last.values())) > MAX // 2:
            self.last.popitem(last=False)
        return result
