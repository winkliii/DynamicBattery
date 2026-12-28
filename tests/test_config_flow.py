"""Config, options and plane flows."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solar_forecast_free.const import (
    CONF_CALIBRATION_SENSOR,
    CONF_ENSEMBLE_MODELS,
    CONF_INVERTER_KW,
    CONF_MAX_AC_KW,
    DOMAIN,
    MAX_PLANES,
    SUBENTRY_TYPE_PLANE,
)

from .conftest import LAT, LON, entry_kwargs


async def test_user_flow_creates_entry_with_plane(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "title": "Home PV",
            "location": {"latitude": LAT, "longitude": LON},
            CONF_INVERTER_KW: 8.8,
            CONF_MAX_AC_KW: 7.2,
            "losses": 10,
            "name": "South",
            "azimuth": 180,
            "tilt": 30,
            "kwp": 6.5,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.title == "Home PV"
    assert entry.data == {
        "latitude": LAT,
        "longitude": LON,
        "losses": 10.0,
        CONF_INVERTER_KW: 8.8,
        CONF_MAX_AC_KW: 7.2,
    }
    planes = entry.get_subentries_of_type(SUBENTRY_TYPE_PLANE)
    assert len(planes) == 1
    assert planes[0].data["kwp"] == 6.5
    assert planes[0].title == "South (6.5 kWp, 180° / 30°)"
    assert entry.runtime_data.limit == 7.2


async def test_options_flow_can_remove_a_limit(hass: HomeAssistant, mock_api) -> None:
    entry = MockConfigEntry(**entry_kwargs(max_ac_kw=7.2))
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.limit == 7.2

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "forecast"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "location": {"latitude": LAT, "longitude": LON},
            CONF_INVERTER_KW: 8.8,
            "losses": 12,
            "temp_coeff": -0.3,
            "albedo": 0.25,
            CONF_ENSEMBLE_MODELS: ["icon_seamless"],
            CONF_CALIBRATION_SENSOR: "sensor.pv_energy",
            "update_minutes": 30,
            "forecast_days": 7,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord.limit == 8.8  # max AC removed
    assert coord.params.losses_pct == 12
    assert coord.models == ["icon_seamless"]
    assert coord.calibration_sensor == "sensor.pv_energy"


async def test_add_and_edit_plane(hass: HomeAssistant, mock_api) -> None:
    entry = MockConfigEntry(**entry_kwargs())
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_TYPE_PLANE), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "East", "azimuth": 90, "tilt": 15, "kwp": 3}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(entry.get_subentries_of_type(SUBENTRY_TYPE_PLANE)) == 3
    assert entry.runtime_data.total_kwp == 13

    east = next(s for s in entry.subentries.values() if s.data["name"] == "East")
    result = await entry.start_subentry_reconfigure_flow(hass, east.subentry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "East", "azimuth": 95, "tilt": 15, "kwp": 3.5}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.runtime_data.total_kwp == 13.5


async def test_max_planes(hass: HomeAssistant, mock_api) -> None:
    kwargs = entry_kwargs()
    kwargs["subentries_data"] = kwargs["subentries_data"][:1] * MAX_PLANES
    entry = MockConfigEntry(**kwargs)
    entry.add_to_hass(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_TYPE_PLANE), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "max_planes"
