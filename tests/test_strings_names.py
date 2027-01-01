"""String sensor names of different inverter integrations."""

from __future__ import annotations

import pytest

from custom_components.solar_forecast_free.strings import _match


@pytest.mark.parametrize(
    ("oid", "want"),
    [
        ("inverter_pv_1_voltage", (1, "voltage")),  # Huawei
        ("solis_pv_voltage_2", (2, "voltage")),  # Solis Modbus
        ("solis_dc_current_3", (3, "current")),  # Solis string inverters
        ("deye_pv1_power", (1, "power")),  # Solarman / Sunsynk / FoxESS
        ("goodwe_pv2_current", (2, "current")),
        ("mppt1_voltage", (1, "voltage")),  # Sungrow
        ("growatt_input_1_voltage", (1, "voltage")),  # Growatt
        ("battery_voltage", None),
        ("grid_l1_voltage", None),
        ("pv_total_power", None),
    ],
)
def test_string_names(oid, want) -> None:
    assert _match(oid) == want
