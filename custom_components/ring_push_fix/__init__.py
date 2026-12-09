"""Ring Push Fix: makes Ring ding events work again (see patch.py)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from . import patch

_LOGGER = logging.getLogger(__name__)
RING_DOMAIN = "ring"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Apply the patch, then restart Ring so it gets a fresh push client."""
    active = await hass.async_add_executor_job(patch.apply)
    if not active:
        return True
    for ring_entry in hass.config_entries.async_entries(RING_DOMAIN):
        if ring_entry.state is ConfigEntryState.LOADED:
            _LOGGER.info("Reloading Ring entry %s to start a patched client", ring_entry.title)
            hass.async_create_task(
                hass.config_entries.async_reload(ring_entry.entry_id)
            )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """The patch stays active until the next restart."""
    return True
