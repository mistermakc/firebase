"""Config flow: one click, no options."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

DOMAIN = "ring_push_fix"


class RingPushFixConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    single_instance_allowed = True

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Ring Push Fix", data={})
        return self.async_show_form(step_id="user")
