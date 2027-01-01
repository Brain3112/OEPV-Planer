# SPDX-License-Identifier: EUPL-1.2
"""Pure domain functions. Epoch seconds internally, German rail time at boundaries."""

import itertools
import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
LOCAL = "SUBURBAN,REGIONAL_RAIL,REGIONAL_FAST_RAIL,BUS,TRAM,SUBWAY,FERRY"
RAIL = {
    "SUBURBAN",
    "REGIONAL_RAIL",
    "REGIONAL_FAST_RAIL",
    "HIGHSPEED_RAIL",
    "LONG_DISTANCE",
    "NIGHT_RAIL",
    "RAIL",
}


def epoch(value):
    """Require an explicit UTC offset from providers. All internal times are epoch seconds."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timezone")
    return int(dt.timestamp())


def local_time(value):
    """Reject ambiguous and nonexistent wall times during a daylight-saving transition."""
    if type(value) is int and 0 < value < 4102444800:
        return value
    if not isinstance(value, str):
        raise ValueError("time")
    plain = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    dt = plain.replace(tzinfo=BERLIN)
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("DST")
    return int(dt.timestamp())


def stop(p):
    """Keep planned and effective times separate, including the source of each timestamp."""
    data = dict(
        name=p["name"],
        id=p.get("stopId", ""),
        lat=p.get("lat"),
        lon=p.get("lon"),
        track=p.get("track"),
        old=p.get("scheduledTrack"),
        cancelled=p.get("cancelled", False),
    )
    for k, label in (("departure", "dep"), ("arrival", "arr")):
        if p.get(k):
            data[label] = epoch(p[k])
            data[label + "Plan"] = epoch(p.get("scheduled" + k.capitalize()) or p[k])
            data[label + "Kind"] = p.get(k + "TimestampReason", "NO_RT_DATA")
    return data


def segment(l):
    """Normalize a leg. A cancelled boarding or alighting stop blocks this itinerary."""
    a, b = l["from"], l["to"]
    train = bool(l.get("tripId"))
    return dict(
        a=stop(a),
        b=stop(b),
        mode=l["mode"],
        ride=train,
        line=l.get("displayName") or ("Fußweg" if l["mode"] == "WALK" else l["mode"]),
        destination=l.get("headsign", ""),
        number=l.get("tripShortName", ""),
        trip=l.get("tripId"),
        start=epoch(l["startTime"]),
        end=epoch(l["endTime"]),
        planStart=epoch(l.get("scheduledStartTime") or l["startTime"]),
        planEnd=epoch(l.get("scheduledEndTime") or l["endTime"]),
        distance=round(l.get("distance") or 0),
        via=[stop(x) for x in l.get("intermediateStops", [])],
        blocked=bool(
            l.get("cancelled")
            or (
                train
                and (
                    a.get("cancelled")
                    or b.get("cancelled")
                    or a.get("pickupType") == "NOT_ALLOWED"
                    or b.get("dropoffType") == "NOT_ALLOWED"
                )
            )
        ),
        through=l.get("interlineWithPreviousLeg", False),
    )


def transfer(before, after, walk, minimum=None):
    """Compare the actual gap to walking time. Without a minimum, flag less than 3 min spare."""
    gap = after["start"] - before["end"]
    need = max(walk, minimum or 0)
    return dict(
        at=before["b"],
        time=before["end"],
        gap=gap,
        planned=after["planStart"] - before["planEnd"],
        walk=walk,
        missed=gap < need,
        buffer=gap - walk,
        tight=gap <= need or (minimum is None and gap - walk < 180),
    )


def journey(legs):
    """Accumulate walks between rides, skipping changes that stay on the same vehicle."""
    changes = []
    last = None
    for i, leg in enumerate(legs):
        if not leg["ride"]:
            continue
        if last is not None and not leg["through"]:
            walk = sum(x["end"] - x["start"] for x in legs[last + 1 : i])
            changes.append(transfer(legs[last], leg, walk))
        last = i
    return dict(legs=legs, changes=changes, start=legs[0]["start"], end=legs[-1]["end"])


def select(items, when, arrive=False, limit=2):
    """Separate cancellation notices from usable journeys before limiting the results."""
    valid = []
    notices = []
    for j in items:
        bad = [l for l in j["legs"] if l["blocked"]]
        if bad:
            notices.extend(
                l["line"]
                + " · "
                + l["a"]["name"]
                + " → "
                + l["b"]["name"]
                + " entfällt"
                for l in bad
            )
            continue
        if any(c["missed"] for c in j["changes"]):
            notices.append("Anschluss nicht erreichbar")
            continue
        if (arrive and j["end"] > when) or (not arrive and j["start"] < when):
            continue
        valid.append(j)
    valid.sort(
        key=lambda j: (
            -j["start"] if arrive else j["end"],
            not any(l["line"].startswith("ICE") for l in j["legs"]),
            len(j["changes"]),
            -j["start"],
        )
    )
    if limit is None:
        return dict(options=valid, notes=list(dict.fromkeys(notices)))
    chosen = {}
    for j in valid:
        chosen.setdefault(departure_key(j), j)
    return dict(
        options=list(chosen.values())[:limit], notes=list(dict.fromkeys(notices))
    )


def departure_key(j):
    first = next((l for l in j["legs"] if l["ride"]), None)
    return (
        (first["a"]["id"], first["line"], first["planStart"], first["destination"])
        if first
        else ("walk",)
    )


def approach(leg, full):
    """Match the exact boarding event, including loop routes."""
    if full.get("tripId") != leg["trip"]:
        return []
    stops = [stop(x) for x in [full["from"], *full.get("intermediateStops", [])]]
    hits = [
        i
        for i, p in enumerate(stops)
        if p["id"] == leg["a"]["id"] and p.get("depPlan") == leg["planStart"]
    ]
    return stops[max(0, hits[0] - 5) : hits[0]] if len(hits) == 1 else []


def position_key(leg, full, now):
    """Only request a snapshot for a train that could be approaching now."""
    if not leg.get("before") or not 0 <= leg["start"] - now <= 2700:
        return None
    number = re.fullmatch(
        r"(?:ICE|IC|RE|RB|S)?\s*0*(\d{1,7})", str(leg.get("number", ""))
    )
    if not number or not full.get("to") or full.get("cancelled"):
        return None
    first = full["from"]
    start = first.get("scheduledDeparture") or first.get("departure")
    if not start or epoch(start) > now + 120:
        return None
    day = datetime.fromtimestamp(epoch(start), BERLIN).strftime("%Y%m%d")
    return day, int(number[1]), first["name"], full["to"]["name"]


def locate(key, leg, rows, received, info=None):
    """Match one journey, then project its reported point onto the stop diagram."""
    day, number, origin, destination = key
    hits = []
    for row in rows:
        try:
            data = row["details"]
            if (
                row["journeyId"].startswith(day + "-")
                and int(data["transportAtStart"]["journeyNumber"]) == number
                and data["origin"]["name"] == origin
                and data["destination"]["name"] == destination
            ):
                hits.append(row)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if info is not None:
        info["reason"] = (
            "Kein passender Zug"
            if not hits
            else "Zug nicht eindeutig"
            if len(hits) > 1
            else "Keine passende Position im Zulauf"
        )
    if len(hits) != 1:
        return None
    point = hits[0].get("position")
    if not isinstance(point, list) or len(point) != 2:
        return None
    lon, lat = point
    if not all(isinstance(v, (int, float)) for v in point) or not (
        5 < lon < 16 and 45 < lat < 56
    ):
        return None
    stops = [*leg["before"], leg["a"]]
    coords = []
    for stop in stops:
        if stop.get("cancelled") or not all(
            isinstance(stop.get(k), (int, float)) for k in ("lon", "lat")
        ):
            return None
        coords.append(
            (
                (stop["lon"] - lon) * 111320 * math.cos(math.radians(lat)),
                (stop["lat"] - lat) * 111320,
            )
        )
    # Approximate the track by straight segments for the schematic only.
    # Prefer a single nearby stop over interpolation on an adjacent segment.
    nearby = [i for i, xy in enumerate(coords) if math.hypot(*xy) <= 180]
    if len(nearby) == 1:
        return {"index": nearby[0], "fraction": 0, "received": received}
    segments = []
    for i, ((x, y), (a, b)) in enumerate(itertools.pairwise(coords)):
        dx, dy = a - x, b - y
        size = dx * dx + dy * dy
        if not 0 < size < 15000**2:
            continue
        f = -(x * dx + y * dy) / size
        if 0 < f < 1 and math.hypot(x + f * dx, y + f * dy) <= 450:
            segments.append({"index": i, "fraction": f, "received": received})
    return segments[0] if len(segments) == 1 else None


def board_notes(rows, legs):
    """Match line or ICE family plus station and destination. Never mark a different trip cancelled."""

    def line(value):
        return "ICE" if value and re.fullmatch(r"ICE\s*\d+", value) else value

    targets = {
        (l["a"]["id"], line(l["line"]), l["destination"])
        for l in legs
        if l["destination"]
    }
    notes = []
    for r in rows:
        p = r["place"]
        key = (p["stopId"], r.get("displayName"), r.get("headsign"))
        if (
            (key[0], line(key[1]), key[2]) in targets
            and r.get("cancelled")
            and p.get("scheduledDeparture")
        ):
            time = datetime.fromtimestamp(
                epoch(p["scheduledDeparture"]), BERLIN
            ).strftime("%H:%M")
            notes.append(
                f"{key[1]} {time} Richtung {key[2]} · "
                + ("Zug entfällt" if r.get("tripCancelled") else "Abfahrt entfällt")
            )
    return list(dict.fromkeys(notes))


# Conservative wording for codes with differing translations.
CODES = {
    "28": "Gegenstände auf der Strecke",
    "31": "Bauarbeiten",
    "37": "Fahrzeugproblem",
    "38": "Streckenproblem",
    "43": "Vorausfahrender Zug verspätet",
    "45": "Überholung",
    "47": "Verspätete Bereitstellung",
    "48": "Verspätung aus vorheriger Fahrt",
}


def iris(plan, changes, leg):
    """Strict departure match. Never equate operator-specific trip IDs."""
    number = re.fullmatch(r"(?:ICE|IC|RE|RB|S)?\s*0*(\d+)", leg["number"])
    if not number:
        return None
    t = datetime.fromtimestamp(leg["planStart"], BERLIN).strftime("%y%m%d%H%M")
    hits = []
    for s in plan.findall("s"):
        label = s.find("tl")
        dep = s.find("dp")
        if label is None or dep is None or dep.get("pt") != t:
            continue
        if label.get("n", "").lstrip("0") != number[1]:
            continue
        category = label.get("c", "")
        path = dep.get("ppth", "").split("|")
        target = leg["b"]["name"]
        if not target or target not in path:
            continue
        category_matches = category and re.match(
            re.escape(category) + r"(?=\s|\d|$)", leg["line"]
        )
        destination = leg["destination"]
        if not category_matches or destination in ("Hauptbahnhof", "Hbf"):
            # Some feeds give an operator code instead of a service category.
            # Only trust an explicit line ID and a matching sequence up to alighting.
            line = re.fullmatch(r"(RE|RB|S)\s*(\d+)(?:\s*\(0*(\d+)\))?", leg["line"])
            if (
                plan.get("station") != leg["a"]["name"]
                or not category
                or not line
                or (line[3] and line[3] != number[1])
                or re.sub(r"\s+", "", dep.get("l", "")) != line[1] + line[2]
                or path.count(target) != 1
                or not destination
            ):
                continue
            via = [stop["name"] for stop in leg.get("via", [])]
            if path[: path.index(target)] != via:
                continue
            # A generic headsign is too weak without a corroborating intermediate stop.
            if destination in ("Hauptbahnhof", "Hbf"):
                if not via or not path[-1].endswith((" Hbf", " Hauptbahnhof")):
                    continue
            elif destination != path[-1]:
                continue
        elif destination and destination != path[-1]:
            continue
        hits.append(s.get("id"))
    if len(hits) != 1 or not hits[0]:
        return None
    matches = [s for s in changes.findall("s") if s.get("id") == hits[0]]
    if len(matches) > 1:
        return None
    dep = matches[0].find("dp") if matches else None
    if dep is None:
        return {"cancelled": False, "reasons": []}
    reasons = []
    for msg in dep.findall("m"):
        c = msg.get("c", "")
        if msg.get("t") == "d" and c.isdigit():
            reasons.append(CODES.get(c, "DB-Code " + c))
    result = {
        "cancelled": dep.get("cs") == "c",
        "reasons": list(dict.fromkeys(reasons)),
    }
    changed = dep.get("cpth")
    if changed and leg["b"]["name"] not in changed.split("|"):
        result["path_warning"] = True
    return result


# Station board and local API counters
APIS = {
    "geo": "Transitous · Suche",
    "plan": "Transitous · Verbindungen",
    "trip": "Transitous · Zuglauf",
    "board": "Transitous · Abfahrtstafel",
    "station": "DB IRIS · Bahnhof",
    "iris_plan": "DB IRIS · Sollplan",
    "iris": "DB IRIS · Änderungen",
    "positions": "bahn.jetzt · Positionen",
}


def today():
    return datetime.now(BERLIN).date()


class Usage:
    """Count outbound attempts by local calendar day. No queries or user IDs are stored here."""

    def __init__(self, data, save):
        self.days = data.get("days", {})
        self.since = data.get("since") or today().isoformat()
        self.save = save
        self.dirty = False

    def snapshot(self):
        self.dirty = False
        return {
            "since": self.since,
            "days": {d: v.copy() for d, v in self.days.items()},
        }

    def count(self, key):
        d = today()
        if d.isoformat() not in self.days:
            cutoff = date(d.year - 1, 1, 1).isoformat()
            self.days = {k: v for k, v in self.days.items() if k >= cutoff}
        bucket = self.days.setdefault(d.isoformat(), {})
        bucket[key] = bucket.get(key, 0) + 1
        if not self.dirty:
            self.dirty = True
            self.save()

    def report(self):
        """Use half-open ranges internally. The UI displays inclusive end dates."""
        d = today()
        end = d + timedelta(days=1)
        week = d - timedelta(days=d.weekday())
        month = d.replace(day=1)
        year = month.replace(month=1)
        ranges = [
            ("Heute", d, end),
            ("Gestern", d - timedelta(days=1), d),
            ("Diese Woche", week, end),
            ("Letzte Woche", week - timedelta(days=7), week),
            ("Dieser Monat", month, end),
            ("Letzter Monat", (month - timedelta(days=1)).replace(day=1), month),
            ("Dieses Jahr", year, end),
            ("Letztes Jahr", year.replace(year=d.year - 1), year),
        ]
        periods = []
        for label, a, b in ranges:
            values = [
                v for k, v in self.days.items() if a.isoformat() <= k < b.isoformat()
            ]
            counts = [sum(v.get(api, 0) for v in values) for api in APIS]
            periods.append(
                dict(
                    label=label,
                    start=a.isoformat(),
                    end=(b - timedelta(days=1)).isoformat(),
                    counts=counts if b.isoformat() > self.since else None,
                )
            )
        return dict(since=self.since, apis=list(APIS.values()), periods=periods)


def station_id(doc, name):
    """Reject ambiguous matches and never guess from partial words."""
    if doc.tag != "stations":
        return None
    ids = {
        x.get("eva", "")
        for x in doc.findall("station")
        if x.get("name", "").casefold() == name.casefold() and x.get("db") != "false"
    }
    if len(ids) == 1:
        value = ids.pop()
        if re.fullmatch(r"[0-9]{7}", value):
            return value
    return None


def departures(rows, stations, at):
    """Classify by the first matching downstream stop, even when the train continues beyond it."""
    ids = [s["ref"] for s in stations]
    groups = [[], []]
    seen = set()
    for r in rows:
        p = r["place"]
        if p.get("stopId") != ids[0] or not p.get("departure"):
            continue
        planned = epoch(p.get("scheduledDeparture") or p["departure"])
        actual = epoch(p["departure"])
        cancelled = bool(
            p.get("cancelled") or r.get("cancelled") or r.get("tripCancelled")
        )
        if (planned if cancelled else actual) < at:
            continue
        # The destination summary can repeat a stop that the detailed feed
        # explicitly cancelled. Never restore that stop via the fallback.
        stops = r.get("nextStops") or []
        terminal = r.get("tripTo") or {}
        seq = [x.get("stopId") for x in stops if cancelled or not x.get("cancelled")]
        if cancelled or (
            not terminal.get("cancelled")
            and not any(x.get("stopId") == terminal.get("stopId") for x in stops)
        ):
            seq.append(terminal.get("stopId"))
        target = next((x for x in seq if x in ids[1:]), None)
        key = (r.get("tripId") or r.get("displayName"), planned, target)
        if not target or key in seen:
            continue
        seen.add(key)
        groups[ids.index(target) - 1].append(
            dict(
                line=r.get("displayName") or r["mode"],
                dest=(r.get("tripTo") or {}).get("name") or r.get("headsign"),
                planned=planned,
                actual=planned if cancelled else actual,
                cancelled=cancelled,
                track=p.get("track") or p.get("scheduledTrack"),
                old=p.get("scheduledTrack"),
                hasPlan=bool(p.get("scheduledDeparture")),
                kind=p.get("departureTimestampReason", "NO_RT_DATA"),
            )
        )
    return [sorted(g, key=lambda x: x["actual"])[:5] for g in groups]
