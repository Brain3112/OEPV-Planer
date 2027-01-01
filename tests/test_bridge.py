# SPDX-License-Identifier: EUPL-1.2
"""Home Assistant contract doubles. No real store, network or installation."""

import asyncio
import importlib.util
import sys
from types import ModuleType
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import voluptuous as vol
from test_core import pkg, s


class Flow:
    def __init_subclass__(cls, **kwargs):
        pass


def bind_schema(fields):
    def register(func):
        func.request_schema = vol.Schema({vol.Required("id"): int, **fields})
        return func

    return register


def load_bridge():
    mods = {
        name: ModuleType(name)
        for name in (
            "homeassistant",
            "homeassistant.components",
            "homeassistant.components.frontend",
            "homeassistant.components.http",
            "homeassistant.helpers",
            "homeassistant.helpers.storage",
            "homeassistant.helpers.aiohttp_client",
            "homeassistant.exceptions",
        )
    }
    mods["homeassistant"].config_entries = NS(ConfigFlow=Flow)
    mods["homeassistant.components"].websocket_api = NS(
        websocket_command=bind_schema, async_response=lambda f: f
    )
    frontend = mods["homeassistant.components.frontend"]
    frontend.add_extra_js_url = lambda h, url: h.urls.append(url)
    frontend.remove_extra_js_url = lambda h, url: h.urls.remove(url)
    mods["homeassistant.components.http"].StaticPathConfig = lambda *args: args
    mods["homeassistant.helpers.storage"].Store = Mock()
    mods["homeassistant.helpers.aiohttp_client"].async_get_clientsession = lambda _: (
        None
    )
    mods["homeassistant.exceptions"].ConfigEntryNotReady = RuntimeError
    with patch.dict(sys.modules, mods):
        spec = importlib.util.spec_from_file_location(
            "bridge", pkg.__path__[0] + "/__init__.py"
        )
        b = importlib.util.module_from_spec(spec)
        sys.modules["bridge"] = b
        spec.loader.exec_module(b)
        from bridge.config_flow import OepvPlanerFlow

        return b, OepvPlanerFlow


b, Config = load_bridge()


def store():
    return NS(
        async_load=AsyncMock(return_value=None),
        async_save=AsyncMock(),
        async_delay_save=Mock(),
    )


class Bridge(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.prefs, self.logs, self.counts = store(), store(), store()
        self.h = NS(data={}, urls=[], http=NS(async_register_static_paths=AsyncMock()))
        self.entry = NS(data=dict(contact="demo@example.org", users=["a" * 32]))
        self.user = NS(is_admin=False, id="a" * 32)
        self.conn = NS(user=self.user, send_error=Mock(), send_result=Mock())

    async def setup(self):
        with patch.object(b, "Store", side_effect=[self.prefs, self.logs, self.counts]):
            await b.async_setup_entry(self.h, self.entry)
        return self.h.data[b.DOMAIN]

    async def test_bundled_card_on_upgrade_from_025(self):
        # The old dashboard resource belongs to the user. No Lovelace edits here.
        with patch.object(b.ws, "async_register_command", create=True):
            self.assertTrue(await b.async_setup(self.h, {}))
        self.h.http.async_register_static_paths.assert_awaited_once_with(
            [("/oepv_planer/oepv-planer-card.js", str(b.CARD_FILE), False)]
        )
        self.assertTrue(b.CARD_FILE.is_file())
        saved = dict(b.defaults(), paused=True, positions=True, revision=12)
        saved["monitor"] = [dict(label=x, ref=x) for x in "ABC"]
        self.prefs.async_load.return_value = saved
        self.entry.data.update(roles={"b" * 32: "view"})
        for _ in range(2):
            state = await self.setup()
            self.assertEqual(self.h.urls, [f"{b.CARD_PATH}?v={s.VERSION}"])
            self.assertEqual(state["config"], saved)
            self.assertEqual(state["entry"].data["roles"], {"b" * 32: "view"})
            await b.async_unload_entry(self.h, self.entry)
            self.assertEqual(self.h.urls, [])
        self.prefs.async_save.assert_not_awaited()
        self.h.http.async_register_static_paths.assert_awaited_once()

    async def test_no_card_after_failed_entry_setup(self):
        self.prefs.async_load.side_effect = OSError()
        with self.assertRaises(RuntimeError):
            await self.setup()
        self.assertEqual(self.h.urls, [])

    async def test_oepv_identity_and_empty_start(self):
        import json
        from pathlib import Path

        folder = Path(pkg.__path__[0])
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(folder.name, "oepv_planer")
        self.assertEqual(b.DOMAIN, folder.name)
        self.assertEqual(manifest["domain"], b.DOMAIN)

        self.assertEqual(s.CLIENT, "OEPV-Planer/" + manifest["version"])
        self.assertEqual(manifest["name"], "OEPV-Planer")
        for lang in ("de", "en"):
            path = folder / "translations" / f"{lang}.json"
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8"))["title"], manifest["name"]
            )
        cfg = b.defaults()
        self.assertFalse(cfg["iris"])
        self.assertEqual(cfg["favorites"], [])
        self.assertEqual(len(cfg["routes"]), 4)
        for route in cfg["routes"]:
            self.assertIsNone(route["a"])
            self.assertIsNone(route["b"])

    async def test_oepv_removal(self):
        stores = [NS(async_remove=AsyncMock()) for _ in range(3)]
        with patch.object(b, "Store", side_effect=stores) as factory:
            await b.async_remove_entry(self.h, self.entry)
        self.assertEqual(
            [call.args[2] for call in factory.call_args_list],
            ["oepv_planer.settings", "oepv_planer.incidents", "oepv_planer.usage"],
        )
        for item in stores:
            item.async_remove.assert_awaited_once_with()

    def test_request_schema(self):
        validate = b.command.request_schema
        req = dict(type="oepv_planer/request", op="route", slot="1", revision=0, id=1)
        self.assertNotIn("when", validate(req))
        for value in ("", "2026-10-25T03:30", 1792888200, 1792891800):
            self.assertEqual(validate(dict(req, when=value))["when"], value)
        for value in (
            "abc",
            "2026-10-25T02:30",
            "2026-03-29T02:30",
            "2026-02-31T12:15",
            "2026-1-2T3:04",
            False,
            True,
            0,
            4102444800,
            None,
            1.5,
        ):
            with self.subTest(value=value), self.assertRaises(vol.Invalid):
                validate(dict(req, when=value))
        for args in (
            dict(revision=True),
            dict(revision=-1),
            dict(slot="5"),
            dict(wrong=True),
        ):
            with self.assertRaises(vol.Invalid):
                validate(dict(req, **args))

    async def test_private_settings(self):
        st = await self.setup()
        private = dict(iris=True, positions=True, stations={"station": "1234567"})
        st["config"].update(private)
        await b.command(self.h, self.conn, dict(op="load", id=3))
        visible = self.conn.send_result.call_args.args[1]
        self.assertEqual(set(visible), {"revision", "routes", "favorites", "paused"})
        prefs = {k: v for k, v in visible.items() if k != "revision"}
        prefs["favorites"] = [dict(label="A", ref="x", tag="Ort")]
        result = await b.execute(
            st, self.user, dict(op="save", prefs=prefs, revision=0)
        )
        self.assertEqual(set(result), set(visible))
        self.assertEqual(result["favorites"], prefs["favorites"])
        for k, v in private.items():
            self.assertEqual(self.prefs.async_save.await_args.args[0][k], v)
            with self.assertRaises(PermissionError):
                await b.execute(
                    st,
                    self.user,
                    dict(op="save", prefs=dict(prefs, **{k: v}), revision=1),
                )
        self.prefs.async_save.assert_awaited_once()
        admin = NS(is_admin=True)
        self.assertEqual(
            (await b.execute(st, admin, dict(op="load")))["stations"],
            private["stations"],
        )
        self.assertFalse(
            (
                await b.execute(
                    st,
                    admin,
                    dict(
                        op="save",
                        revision=1,
                        prefs=dict(prefs, iris=False, stations={}),
                    ),
                )
            )["iris"]
        )

    async def test_store_errors(self):
        for value in ({}, {"revision": 0}, ["bad"], None):
            self.prefs.async_load.return_value = value
            self.prefs.async_load.side_effect = OSError() if value is None else None
            with self.assertRaises(b.ConfigEntryNotReady):
                await self.setup()
        self.prefs.async_save.assert_not_called()
        self.assertNotIn(b.DOMAIN, self.h.data)

    async def test_old_incidents_and_retention(self):
        now = int(s.time.time())
        row = dict(
            key="1/Transitous/Suche",
            start=now - 800000,
            last=now - 800000,
            end=None,
            error="offline",
            count=2,
        )
        self.logs.async_load.return_value = [row.copy(), dict(row, last=0), None]
        state = await self.setup()
        self.logs.async_delay_save.assert_called_once()
        saved = self.logs.async_delay_save.call_args.args[0]()
        self.assertEqual(saved, [row])
        admin = NS(is_admin=True)
        snapshot = await b.execute(state, admin, dict(op="log"))
        self.assertEqual(snapshot, [row])
        state["log"].record(1, "Transitous", "Suche")
        self.assertIsNone(snapshot[0]["end"])
        self.assertIsNotNone(state["log"].rows[0]["end"])
        with self.assertRaises(PermissionError):
            await b.execute(state, self.user, dict(op="log"))

    async def test_restore_and_flush(self):
        cfg = b.defaults()
        cfg["revision"] = 4
        self.prefs.async_load.return_value = cfg
        st = await self.setup()
        self.assertEqual(st["config"], cfg)
        for _ in range(12):
            st["log"].record(1, "DB", "Test", "offline")
        self.logs.async_delay_save.assert_called_once()
        await b.async_unload_entry(self.h, self.entry)
        self.assertEqual(self.logs.async_save.await_args.args[0][0]["count"], 12)
        self.assertNotIn(b.DOMAIN, self.h.data)

    async def test_reconfigure(self):
        f = Config()
        f._get_reconfigure_entry = lambda: self.entry
        f.async_update_reload_and_abort = Mock()
        await f.async_step_reconfigure(dict(contact="new@example.org", users="b" * 32))
        f.async_update_reload_and_abort.assert_called_once_with(
            self.entry, data_updates={"contact": "new@example.org"}
        )
        self.prefs.async_save.assert_not_called()

    async def test_roles(self):
        await self.setup()
        await b.command(self.h, self.conn, dict(op="log", id=3))
        self.assertEqual(self.conn.send_error.call_args.args[1], "forbidden")
        self.user.is_admin = True
        await b.command(self.h, self.conn, dict(op="log", id=4))
        self.conn.send_result.assert_called_once_with(4, [])
        self.user.is_admin = False
        self.entry.data["users"] = []
        await b.command(self.h, self.conn, dict(op="load", id=5))
        self.assertEqual(self.conn.send_error.call_args.args[1], "unavailable")

    async def test_validation(self):
        state = await self.setup()

        def person(uid, role=False, active=True, system=False):
            return NS(
                id=uid * 32,
                name=uid,
                is_admin=role,
                is_active=active,
                system_generated=system,
            )

        owner, editor, reader, inactive, technical = (
            person("b", True),
            person("a"),
            person("c"),
            person("d", active=False),
            person("e", system=True),
        )
        self.h.auth = NS(
            async_get_users=AsyncMock(
                return_value=[owner, editor, reader, inactive, technical]
            )
        )
        self.h.config_entries = NS(
            async_update_entry=Mock(
                side_effect=lambda entry, data: setattr(entry, "data", data)
            )
        )

        async def change(changes, revision=0):
            return await b.execute(
                state, owner, dict(op="set_roles", changes=changes, revision=revision)
            )

        accounts = await b.execute(state, owner, dict(op="accounts"))
        self.assertEqual(len(accounts["people"]), 4)
        self.assertEqual(b.access(state, editor), "edit")
        for u in (reader, editor, inactive, technical):
            with self.assertRaises(PermissionError):
                await b.execute(state, u, dict(op="accounts"))
        for uid, role in [
            (owner.id, "none"),
            (technical.id, "edit"),
            (inactive.id, "admin"),
            (reader.id, "owner"),
            ("unknown", "edit"),
        ]:
            with self.assertRaises(PermissionError):
                await change({uid: role})
        await change({reader.id: "view"})
        with self.assertRaises(RuntimeError):
            await change({reader.id: "admin"})
        self.assertEqual(b.access(state, editor), "edit")
        view = await b.execute(state, reader, dict(op="load"))
        self.assertTrue(view["readOnly"])
        self.assertNotIn("stations", view)
        for op in ("log", "save", "search", "usage", "set_roles", "accounts"):
            with self.assertRaises(PermissionError):
                await b.execute(state, reader, dict(op=op))
        await change({editor.id: "admin"}, 1)
        self.assertTrue(
            (await b.execute(state, editor, dict(op="load")))["plannerAdmin"]
        )
        self.assertIn("periods", await b.execute(state, editor, dict(op="usage")))
        with self.assertRaises(PermissionError):
            await b.execute(state, editor, dict(op="accounts"))

        self.assertTrue(
            (await b.execute(state, editor, dict(op="departures")))["canManage"]
        )
        self.assertFalse(
            (await b.execute(state, reader, dict(op="departures")))["canManage"]
        )
        point = dict(label="A", ref="a", tag="Ort")
        state["config"]["routes"][0].update(a=point, b=dict(point, ref="b"))
        state["service"].route = AsyncMock(return_value={})
        await b.execute(
            state, reader, dict(op="route", slot="1", revision=0, force=True)
        )
        self.assertFalse(state["service"].route.await_args.args[6])

        async def revoke(*args):
            await change({reader.id: "none"}, 2)
            return {"private": "hidden"}

        state["service"].departures = revoke
        self.conn.user = reader
        await b.command(self.h, self.conn, dict(op="departures", id=4))
        self.conn.send_result.assert_not_called()
        self.assertEqual(b.access(state, reader), "none")
        self.assertEqual(self.entry.data["contact"], "demo@example.org")
        self.assertEqual(b.access(state, owner), "owner")
        self.entry.data["roles"].update({inactive.id: "edit", "z" * 32: "view"})
        listing = await b.execute(state, owner, dict(op="accounts"))
        self.assertEqual(listing["orphanCount"], 1)
        self.assertTrue(
            next(u for u in listing["people"] if u["id"] == inactive.id)["revocable"]
        )
        self.assertIn("z" * 32, self.entry.data["roles"])
        await change({inactive.id: "none"}, listing["revision"])
        self.assertNotIn("z" * 32, self.entry.data["roles"])
        inactive.is_active = True
        self.assertEqual(b.access(state, inactive), "none")

    async def test_empty_monitor_and_first_save(self):
        state = await self.setup()
        admin = NS(is_admin=True)
        service = state["service"]
        service.fetch = AsyncMock(
            side_effect=AssertionError("unexpected external request")
        )
        self.assertEqual(state["config"]["monitor"], [])
        result = await b.execute(state, admin, dict(op="departures"))
        self.assertEqual(
            result, dict(stations=[], groups=[[], []], stamp=0, canManage=True)
        )
        service.fetch.assert_not_awaited()
        prefs = b.defaults()
        prefs.pop("revision")
        stations = [dict(label=x, ref=x) for x in "ABC"]
        for invalid in (
            stations[:1],
            stations[:2],
            stations + stations,
            [stations[0]] * 3,
        ):
            with self.assertRaises((vol.Invalid, ValueError)):
                await b.execute(
                    state,
                    admin,
                    dict(op="save", revision=0, prefs=dict(prefs, monitor=invalid)),
                )
        self.prefs.async_save.assert_not_awaited()
        cfg = await b.execute(
            state,
            admin,
            dict(op="save", revision=0, prefs=dict(prefs, monitor=stations)),
        )
        self.assertEqual(cfg["monitor"], stations)
        self.prefs.async_save.assert_awaited_once()
        service.fetch.assert_not_awaited()

    async def test_upgrade_from_022_and_reload(self):
        # Synthetic pre-switch configuration, including a non-default route.
        saved = b.defaults()
        saved.pop("positions")
        a, bpoint = [dict(label=x, ref=x, tag="Ort") for x in "AB"]
        saved["routes"][0].update(name="Test", a=a, b=bpoint, local=False)
        saved.update(
            monitor=[dict(label=x, ref=x) for x in "ABC"],
            revision=7,
            iris=True,
            stations={"A": "1234567"},
            paused=True,
            favorites=[a],
        )
        entry = dict(self.entry.data, roles={"c" * 32: "view"})
        self.entry.data = entry.copy()
        self.prefs.async_load.return_value = saved
        state = await self.setup()
        self.assertEqual(state["config"], dict(saved, positions=False))
        self.assertFalse(state["service"].positions_enabled)
        self.prefs.async_save.assert_not_awaited()
        prefs = {k: v for k, v in saved.items() if k != "revision"}
        admin = NS(is_admin=True)
        for i in range(2):
            # A browser with an older card must not reset the switch.
            await b.execute(
                state,
                admin,
                dict(
                    op="save",
                    revision=7 + i,
                    prefs=dict(prefs, positions=True) if not i else prefs,
                ),
            )
            self.assertTrue(state["service"].positions_enabled)
        await b.async_unload_entry(self.h, self.entry)
        self.prefs.async_load.return_value = self.prefs.async_save.await_args.args[0]
        state = await self.setup()
        self.assertEqual(state["config"], dict(saved, positions=True, revision=9))
        self.assertEqual(self.entry.data, entry)
        self.assertTrue(state["service"].paused)
        self.assertTrue(state["service"].positions_enabled)

    async def test_flush_independent(self):
        state = await self.setup()
        state["usage"].count("plan")
        state["log"].record(1, "DB", "Test", "offline")
        self.counts.async_save.side_effect = OSError()
        with self.assertLogs(level="WARNING"):
            self.assertTrue(await b.async_unload_entry(self.h, self.entry))
        self.assertTrue(state["usage"].dirty)
        self.logs.async_save.assert_awaited_once()

    async def test_restore_monitor_or_legacy_empty(self):
        saved = b.defaults()
        saved.update(
            monitor=[dict(label=x, ref=x) for x in "ABC"], revision=8, paused=True
        )
        self.prefs.async_load.return_value = saved
        state = await self.setup()
        self.assertEqual(state["config"], saved)
        self.assertTrue(state["service"].paused)
        self.prefs.async_save.assert_not_awaited()
        saved.pop("monitor")
        self.assertEqual((await self.setup())["config"]["monitor"], [])

    async def test_pause_rights(self):
        state = await self.setup()
        prefs = b.defaults()
        prefs.pop("revision")
        prefs["paused"] = True
        await b.execute(
            state, NS(is_admin=True), dict(op="save", prefs=prefs, revision=0)
        )
        self.assertTrue(state["service"].paused)
        self.assertTrue(
            (await b.execute(state, self.user, dict(op="departures")))["paused"]
        )
        self.assertEqual(
            await b.execute(state, self.user, dict(op="search", text="Test")), []
        )
        with self.assertRaises(PermissionError):
            await b.execute(
                state, self.user, dict(op="save", prefs=dict(paused=False), revision=1)
            )

    async def test_usage_access(self):
        st = await self.setup()
        with self.assertRaises(PermissionError):
            await b.execute(st, self.user, dict(op="usage"))
        stats = await b.execute(st, NS(is_admin=True), dict(op="usage"))
        self.assertEqual(len(stats["periods"]), 8)

    async def test_concurrent_save(self):
        st = await self.setup()
        prefs = b.defaults()
        prefs.pop("revision")
        msg = dict(op="save", prefs=prefs, revision=0)
        prefs["iris"] = True
        with self.assertRaises(PermissionError):
            await b.execute(st, self.user, msg)
        prefs["iris"] = False
        prefs["stations"] = {"bad key": "1234567"}
        with self.assertRaises(vol.Invalid):
            await b.execute(st, NS(is_admin=True), msg)
        prefs.pop("stations")
        prefs.pop("iris")
        with self.assertRaises(PermissionError):
            await b.execute(st, self.user, msg)
        prefs.pop("monitor")
        prefs.pop("positions")
        result = await asyncio.gather(
            *(b.execute(st, self.user, msg) for _ in range(2)), return_exceptions=True
        )
        self.assertEqual(sum(isinstance(x, RuntimeError) for x in result), 1)
        self.prefs.async_save.assert_awaited_once()

    async def test_fields(self):
        st = await self.setup()
        for data in ({}, {"slot": "1", "revision": 0}):
            with self.assertRaises(ValueError):
                await b.execute(st, self.user, dict(op="route", **data))

    async def test_epoch(self):
        st = await self.setup()
        route = st["config"]["routes"][0]
        route["a"] = route["b"] = {"ref": "X"}
        st["service"].route = AsyncMock()
        for epoch in [1792888200, 1792891800]:
            await b.execute(
                st,
                self.user,
                dict(op="route", slot="1", revision=0, alternative="Y", when=epoch),
            )
            self.assertEqual(st["service"].route.await_args.args[4], epoch)
