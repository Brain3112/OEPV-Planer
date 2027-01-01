# SPDX-License-Identifier: EUPL-1.2
"""Home Assistant bridge. No polling, service registration or automatic network setup."""

import asyncio
import logging
import re
from pathlib import Path

import voluptuous as vol
from homeassistant.components import websocket_api as ws
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .model import Usage, local_time
from .service import VERSION, Log, Service

DOMAIN = "oepv_planer"
CARD_PATH = f"/{DOMAIN}/oepv-planer-card.js"
CARD_URL = f"{CARD_PATH}?v={VERSION}"
CARD_FILE = Path(__file__).parent / "www" / "oepv-planer-card.js"

TEXT = vol.All(str, vol.Length(min=1, max=180))
POINT = vol.Schema(
    {vol.Required("label"): TEXT, vol.Required("ref"): TEXT, vol.Required("tag"): TEXT}
)
ROUTE = vol.Schema(
    {
        vol.Required("id"): vol.In(["1", "2", "3", "4"]),
        vol.Required("name"): TEXT,
        vol.Required("a"): vol.Any(None, POINT),
        vol.Required("b"): vol.Any(None, POINT),
        vol.Required("local"): bool,
    }
)
PREFS = vol.Schema(
    {
        vol.Optional("monitor"): vol.All(
            [{vol.Required("label"): TEXT, vol.Required("ref"): TEXT}],
            vol.Any(vol.Length(max=0), vol.Length(min=3, max=3)),
        ),
        vol.Required("routes"): vol.All([ROUTE], vol.Length(min=4, max=4)),
        vol.Required("favorites"): vol.All([POINT], vol.Length(max=5)),
        vol.Required("iris"): bool,
        vol.Optional("positions", default=False): bool,
        vol.Optional("paused", default=False): bool,
        vol.Required("stations"): {
            vol.All(TEXT, vol.Match(r"^[a-zA-Z0-9_:-]+\Z")): vol.All(
                str, vol.Match(r"^[0-9]{7}\Z")
            )
        },
    }
)


def defaults():
    """Start without any stations or routes. A new dashboard must not query a default location."""
    return dict(
        revision=0,
        monitor=[],
        iris=False,
        positions=False,
        paused=False,
        stations={},
        favorites=[],
        routes=[
            dict(
                id=str(n),
                name="Strecke " + str(n) if n < 4 else "Freie Suche",
                a=None,
                b=None,
                local=n < 3,
            )
            for n in range(1, 5)
        ],
    )


def validate(value):
    """Check cross-field constraints after schema validation, including stable slot IDs."""
    new = PREFS(value)
    new.setdefault("monitor", [])
    if new["monitor"] and len({x["ref"] for x in new["monitor"]}) != 3:
        raise ValueError
    if len({r["id"] for r in new["routes"]}) != 4 or len(new["stations"]) > 32:
        raise ValueError
    return new


async def async_setup(hass, config):
    # HTTP routes survive entry reloads. Expose only the public module, once per Core.
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_PATH, str(CARD_FILE), False)]
    )
    ws.async_register_command(hass, command)
    return True


async def async_setup_entry(hass, entry):
    """Restore private state before exposing the service. Refuse to overwrite corrupt preferences."""
    prefs = Store(hass, 1, DOMAIN + ".settings", private=True)
    logs = Store(hass, 1, DOMAIN + ".incidents", private=True)
    counts = Store(hass, 1, DOMAIN + ".usage", private=True)
    try:
        config = await prefs.async_load()
        if config is None:
            config = defaults()
        else:
            revision = config["revision"]
            if type(revision) is not int or revision < 0:
                raise ValueError
            config = dict(
                validate({k: v for k, v in config.items() if k != "revision"}),
                revision=revision,
            )
    except Exception:
        raise ConfigEntryNotReady(
            "OEPV-Planer-Einstellungen nicht lesbar. Sicherung prüfen. Keine neuen Vorgaben gespeichert."
        ) from None
    try:
        rows = await logs.async_load() or []
        if not isinstance(rows, list):
            rows = []
    except Exception:
        rows = []

    def snapshot():
        log.trim(persist=False)
        log.dirty = False
        return [r.copy() for r in rows]

    loaded_count = len(rows)
    log = Log(rows, lambda: logs.async_delay_save(snapshot, 15))
    if len(rows) != loaded_count:
        log.changed()
    try:
        saved = await counts.async_load() or {}
        usage = Usage(saved, lambda: counts.async_delay_save(usage.snapshot, 15))
        usage.report()
        if not saved:
            await counts.async_save(usage.snapshot())
    except Exception:
        raise ConfigEntryNotReady("Abrufstatistik nicht lesbar.") from None
    hass.data[DOMAIN] = dict(
        config=config,
        log_store=logs,
        store=prefs,
        log=log,
        service=Service(
            async_get_clientsession(hass), entry.data["contact"], log, usage
        ),
        usage=usage,
        counts=counts,
        lock=asyncio.Lock(),
        hass=hass,
        entry=entry,
    )
    hass.data[DOMAIN]["service"].paused = config["paused"]
    hass.data[DOMAIN]["service"].positions_enabled = config["positions"]
    # The single config entry owns the frontend URL. No dashboard edits needed.
    add_extra_js_url(hass, CARD_URL)
    return True


async def async_unload_entry(hass, entry):
    """Stop in-flight work and flush delayed writes before the entry disappears."""
    state = hass.data.pop(DOMAIN, None)
    if state:
        remove_extra_js_url(hass, CARD_URL)
        await state["service"].close()
        if state["usage"].dirty:
            # Failure of one store must not prevent the other from flushing.
            try:
                await state["counts"].async_save(state["usage"].snapshot())
            except Exception:
                state["usage"].dirty = True
                logging.getLogger(__name__).warning(
                    "Abrufstatistik konnte nicht gespeichert werden."
                )
        log = state["log"]
        if log.dirty:
            try:
                await state["log_store"].async_save([r.copy() for r in log.rows])
                log.dirty = False
            except Exception:
                logging.getLogger(__name__).warning(
                    "Letzte Diagnose konnte nicht gespeichert werden."
                )
    return True


async def async_remove_entry(hass, entry):
    """Delete planner-owned stores only when the user removes the integration."""
    for suffix in (".settings", ".incidents", ".usage"):
        await Store(hass, 1, DOMAIN + suffix, private=True).async_remove()


def access(state, user):
    """Resolve privileges for each request. Legacy user IDs retain edit access until migration."""
    if (
        not user
        or not getattr(user, "is_active", True)
        or getattr(user, "system_generated", False)
    ):
        return "none"
    if user.is_admin:
        return "owner"
    data = state["entry"].data
    value = data.get("roles", {}).get(
        user.id, "edit" if user.id in data.get("users", []) else "none"
    )
    return value if value in ("view", "edit", "admin") else "none"


async def accounts(state, user, msg):
    """Only HA administrators may enumerate accounts or delegate planner roles."""
    async with state["lock"]:
        if access(state, user) != "owner":
            raise PermissionError
        hass = state["hass"]
        entry = state["entry"]
        all_users = list(await hass.auth.async_get_users())
        people = [u for u in all_users if not u.system_generated]
        if hass.data.get(DOMAIN) is not state or access(state, user) != "owner":
            raise PermissionError
        revision = entry.data.get("roles_revision", 0)
        # Keep inactive accounts blocked, but allow revoking a previous grant.
        roles = {uid: "edit" for uid in entry.data.get("users", [])}
        roles.update(entry.data.get("roles", {}))
        known = {u.id for u in all_users}
        if user.id not in known:
            raise PermissionError
        if msg["op"] == "set_roles":
            if msg.get("revision") != revision:
                raise RuntimeError("revision")
            changes = msg.get("changes")
            if not isinstance(changes, dict) or (
                not changes and not (roles.keys() - known)
            ):
                raise ValueError
            editable = {u.id for u in people if u.is_active and not u.is_admin}
            # Migrate only during an authorized write. Opening the list is read-only.
            roles = {uid: role for uid, role in roles.items() if uid in known}
            inactive = {u.id for u in people if not u.is_active and not u.is_admin}
            for uid, value in changes.items():
                if uid in inactive and value == "none":
                    roles.pop(uid, None)
                    continue
                if uid not in editable or value not in (
                    "none",
                    "view",
                    "edit",
                    "admin",
                ):
                    raise PermissionError
                if value == "none":
                    roles.pop(uid, None)
                else:
                    roles[uid] = value
            revision += 1
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    "roles": roles,
                    "users": [],
                    "roles_revision": revision,
                },
            )
        return {
            "revision": revision,
            "orphanCount": len(roles.keys() - known),
            "people": [
                {
                    "id": u.id,
                    "name": u.name or "Ohne Namen",
                    "active": u.is_active,
                    "role": access(state, u),
                    "fixed": u.is_admin or not u.is_active,
                    "revocable": not u.is_active and not u.is_admin and u.id in roles,
                }
                for u in sorted(people, key=lambda u: (u.name or "").casefold())
            ],
        }


def visible_config(cfg, role):
    """Limit the settings payload by role. Route responses still contain the shared itinerary."""
    if role == "admin":
        return {**cfg, "plannerAdmin": True}
    if role == "owner":
        return cfg
    if role == "view":
        return {
            "revision": cfg["revision"],
            "paused": cfg["paused"],
            "readOnly": True,
            "routes": [
                {
                    **r,
                    **{
                        k: {"label": r[k]["label"]} if r[k] else None
                        for k in ("a", "b")
                    },
                }
                for r in cfg["routes"]
            ],
        }
    return {key: cfg[key] for key in ("routes", "favorites", "revision", "paused")}


def request_time(value):
    # Older cards send an empty string for "now".
    """Accept a local time only if it identifies one instant in Europe/Berlin."""
    if value == "":
        return value
    try:
        if isinstance(value, str) and not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value
        ):
            raise ValueError
        stamp = local_time(value)
        if not 0 < stamp < 4102444800:
            raise ValueError
    except (ValueError, TypeError, OverflowError, OSError) as exc:
        raise vol.Invalid("Ungültige oder mehrdeutige Reisezeit") from exc
    return value


def revision_number(value):
    if type(value) is not int or value < 0:
        raise vol.Invalid("Ungültige Revision")
    return value


async def execute(state, user, msg):
    """Authorize the operation before using saved endpoints or contacting a provider."""
    cfg = state["config"]
    svc = state["service"]
    op = msg["op"]
    role = access(state, user)
    if role == "none":
        raise PermissionError
    if op in ("accounts", "set_roles"):
        return await accounts(state, user, msg)
    if role == "view" and (
        op not in ("load", "departures", "route") or msg.get("alternative")
    ):
        raise PermissionError
    if role not in ("owner", "admin") and op in ("usage", "log"):
        raise PermissionError
    required = {
        "search": ("text",),
        "save": ("revision", "prefs"),
        "route": ("revision", "slot"),
    }
    if any(field not in msg for field in required.get(op, ())):
        raise ValueError("fields")
    if op == "load":
        return visible_config(cfg, role)
    if op == "departures":
        board = (
            dict(paused=True, stations=cfg["monitor"], groups=[[], []], stamp=0)
            if cfg["paused"]
            else await svc.departures(cfg["monitor"])
        )
        return {**board, "canManage": role in ("owner", "admin")}
    if cfg["paused"] and op in {"route", "search"}:
        if op == "search":
            return []
        return dict(options=[], notes=[], error="Live-Abrufe pausiert.")
    if op == "usage":
        return state["usage"].report()
    if op == "log":
        state["log"].trim()
        return [r.copy() for r in state["log"].rows]
    if op == "search":
        return await svc.search(TEXT(msg["text"]))
    if op == "save":
        async with state["lock"]:
            if access(state, user) != role or role not in ("admin", "owner", "edit"):
                raise PermissionError
            # Two clients may edit the same snapshot. Reject the later stale write.
            current = state["config"]
            if current["revision"] != msg["revision"]:
                raise RuntimeError("revision")
            prefs = msg["prefs"]
            if not isinstance(prefs, dict):
                raise ValueError
            if (
                role == "edit"
                and prefs.get("paused", current["paused"]) is not current["paused"]
            ):
                raise PermissionError
            if role == "edit":
                if {"iris", "stations", "monitor", "positions"}.intersection(prefs):
                    raise PermissionError
                prefs = {
                    **prefs,
                    "iris": current["iris"],
                    "stations": current["stations"],
                }
            new = validate(
                {
                    "monitor": current["monitor"],
                    "paused": current["paused"],
                    "positions": current["positions"],
                    **prefs,
                }
            )
            new["revision"] = current["revision"] + 1
            await state["store"].async_save(new)
            state["config"] = new
            svc.paused = new["paused"]
            svc.positions_enabled = new["positions"]
            return visible_config(new, role)
    r = next((r for r in cfg["routes"] if r["id"] == msg["slot"]), None)
    if r is None:
        raise ValueError("slot")
    a, b = (r["b"], r["a"]) if msg.get("reverse") else (r["a"], r["b"])
    if msg.get("revision") != cfg["revision"]:
        raise RuntimeError("revision")
    if not a or not b:
        raise ValueError("incomplete_route")
    when = local_time(msg["when"]) if msg.get("when") else None
    if msg.get("alternative"):
        a = {"ref": TEXT(msg["alternative"])}
    return await svc.route(
        r["id"],
        a["ref"],
        b["ref"],
        r["local"],
        when,
        msg.get("arrive", False),
        role != "view" and msg.get("force", False),
        cfg["stations"] if cfg["iris"] else None,
    )


@ws.websocket_command(
    {
        vol.Required("type"): "oepv_planer/request",
        vol.Required("op"): vol.In(
            [
                "load",
                "log",
                "save",
                "route",
                "search",
                "departures",
                "usage",
                "accounts",
                "set_roles",
            ]
        ),
        vol.Optional("prefs"): dict,
        vol.Optional("changes"): dict,
        vol.Optional("revision"): revision_number,
        vol.Optional("text"): TEXT,
        vol.Optional("slot"): vol.In(["1", "2", "3", "4"]),
        vol.Optional("when"): request_time,
        vol.Optional("reverse"): bool,
        vol.Optional("force"): bool,
        vol.Optional("arrive"): bool,
        vol.Optional("alternative"): TEXT,
    }
)
@ws.async_response
async def command(hass, connection, msg):
    """Map internal errors to safe UI messages and recheck privileges after asynchronous work."""
    state = hass.data.get(DOMAIN)
    user = connection.user
    role = access(state, user) if state else "none"
    if role == "none":
        connection.send_error(
            msg["id"], "unavailable", "Integration oder Berechtigung fehlt."
        )
        return
    try:
        async with asyncio.timeout(45):
            result = await execute(state, user, msg)
    except PermissionError:
        connection.send_error(
            msg["id"], "forbidden", "Keine Berechtigung für diese Aktion."
        )
    except ValueError as exc:
        connection.send_error(
            msg["id"],
            "invalid",
            "Start und Ziel wählen."
            if str(exc) == "incomplete_route"
            else "Eingaben prüfen.",
        )
    except Exception as exc:
        conflict = isinstance(exc, RuntimeError) and str(exc) == "revision"
        connection.send_error(
            msg["id"],
            "conflict" if conflict else "failed",
            "Einstellungen wurden geändert. Neu laden."
            if conflict
            else "Anfrage fehlgeschlagen. Eingaben und Verbindung prüfen.",
        )
    else:
        if hass.data.get(DOMAIN) is state and access(state, user) == role:
            connection.send_result(msg["id"], result)
        else:
            connection.send_error(msg["id"], "unavailable", "Integration neu laden.")
