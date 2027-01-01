# SPDX-License-Identifier: EUPL-1.2
import re

import voluptuous as vol
from homeassistant import config_entries

from . import DOMAIN


class OepvPlanerFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one shared planner. Reconfiguration changes only the Transitous contact."""
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.form(user_input)

    async def async_step_reconfigure(self, user_input=None):
        return self.form(user_input, self._get_reconfigure_entry())

    def form(self, user_input, entry=None):
        errors = {}
        values = entry.data if entry else {}
        if user_input is not None:
            contact = user_input["contact"].strip()
            if re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", contact):
                if entry:
                    return self.async_update_reload_and_abort(
                        entry, data_updates=dict(contact=contact)
                    )
                return self.async_create_entry(
                    title="OEPV-Planer", data=dict(contact=contact, users=[])
                )
            errors["base"] = "invalid"
        return self.async_show_form(
            step_id="reconfigure" if entry else "user",
            data_schema=vol.Schema(
                {
                    vol.Required("contact", default=values.get("contact", "")): str,
                }
            ),
            errors=errors,
        )
