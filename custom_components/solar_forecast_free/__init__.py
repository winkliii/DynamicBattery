"""Solar Forecast Free: PV forecast from free Open-Meteo data."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_BAT_LIMIT_ENTITY, CONF_SHOW_PANEL, DOMAIN, SERVICE_UPDATE
from .coordinator import SolarForecastConfigEntry, SolarForecastCoordinator, entry_settings

PLATFORMS: list[Platform] = [Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration services."""

    async def _update(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            await entry.runtime_data.async_request_api_refresh()

    hass.services.async_register(DOMAIN, SERVICE_UPDATE, _update)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SolarForecastConfigEntry) -> bool:
    """Set up from a config entry."""
    coordinator = SolarForecastCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    settings = entry_settings(entry)
    if settings.get(CONF_BAT_LIMIT_ENTITY):
        from .optimizer import BatteryOptimizer  # noqa: PLC0415

        coordinator.optimizer = BatteryOptimizer(hass, coordinator, settings)

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if coordinator.optimizer is not None:
        await coordinator.optimizer.async_start()

    from .frontend import async_register_panel, async_setup_frontend  # noqa: PLC0415

    await async_setup_frontend(hass)
    if settings.get(CONF_SHOW_PANEL, True):
        await async_register_panel(hass, entry)
    return True


async def _async_reload(hass: HomeAssistant, entry: SolarForecastConfigEntry) -> None:
    """Reload when options or planes change."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SolarForecastConfigEntry) -> bool:
    """Unload a config entry."""
    from .frontend import async_remove_panel  # noqa: PLC0415

    async_remove_panel(hass, entry.entry_id)
    if (opt := entry.runtime_data.optimizer) is not None:
        await opt.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
