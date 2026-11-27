# Garo Wallbox (EVSE) - HomeAssistant Integration

[![GitHub Release][releases-shield]][releases]
[![License][license-shield]](LICENSE)
[![hacs_badge](https://img.shields.io/badge/HACS-Default-orange.svg?style=for-the-badge)](https://github.com/hacs/integration)
[![Integration Usage](https://img.shields.io/badge/dynamic/json?color=41BDF5&style=for-the-badge&logo=home-assistant&label=usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.garo_wallbox.total)](https://analytics.home-assistant.io/)


This is a custom component to allow control of Garo Wallboxes in [HomeAssistant](https://home-assistant.io).

<p>
    <img src="https://github.com/sockless-coding/garo_wallbox/raw/master/doc/fixed_controls.png" alt="Example controls" style="vertical-align: top;max-width:100%" align="top" />
    <img src="https://github.com/sockless-coding/garo_wallbox/raw/master/doc/fixed_sensors.png" alt="Example sensors" style="vertical-align: top;max-width:100%" align="top" />
    <img src="https://github.com/sockless-coding/garo_wallbox/raw/master/doc/twin_controls.png" alt="Example controls" style="vertical-align: top;max-width:100%" align="top" />
</p>

#### Support Development
- :coffee:&nbsp;&nbsp;[Buy me a coffee](https://www.buymeacoffee.com/sockless)


## Installation

### Install using HACS (recomended)
If you do not have HACS installed yet visit https://hacs.xyz for installation instructions.
In HACS go to the Integrations section hit the big + at the bottom right and search for **Garo Wallbox**.

### Install manually
Clone or copy this repository and copy the folder 'custom_components/garo_wallbox' into '<homeassistant config>/custom_components/garo_wallbox'

## Configuration

Once installed the Garo Wallbox integration can be configured via the Home Assistant integration interface 
where you can enter the IP address of the device.

## Services

### Set the mode of the EVSE
Service: `garo_wallbox.set_mode`
| Parameter | Description | Example |
| - | - | - |
| entity_id | Name of the entity to change | sensor.garage_charger |
| mode | The new mode available modes: `On`, `Off`, `Schema` | On |

### Set the charge limit
Service: `garo_wallbox.set_current_limit`
| Parameter | Description | Example |
| - | - | - |
| entity_id | Name of the entity to change | sensor.garage_charger |
| limit | The new limit in Ampare | 10 |

## Local enhancements (2026.11.0)

The local integration retains existing entity unique IDs, legacy mode/current
actions and the last-successful-status timestamp with charging-power confirmation.

Additional entities:

- Native **Energy Today** and **Energy This Month**, in kWh, read from the wallbox's
  daily history every 5 minutes. The monthly entity includes daily values as
  attributes. Missing history is unavailable, not reconstructed from power.
- **Minimum Current** per supported main/twin outlet. Values are bounded by the
  installation maximum and cannot exceed an enabled reduced-current period.
- **Current Limit Periods**, with each period's ID, times, weekday and amperage.
- **Charging**, **Vehicle Connected**, **Problem**, **API Connected**,
  **Internet Connected** and **Clock Configured** binary sensors. Uncertain
  charging/vehicle states remain unknown; `SEARCH_COMM` matches GARO's own
  "vehicle not connected" display. Clock configured does not prove clock accuracy.
- **Power Mode**, **Charge Status Code**, and read-only **Warning Temperature**
  and **Cutoff Temperature** diagnostics.
- **Restart** button and **Firmware** update entity. Both operations are manual
  and reject charging or uncertain charging states. Firmware checks run every
  12 hours and require the wallbox's vendor service; charging telemetry stays local.
  Firmware entity versions are GARO build numbers; `package_version` is an attribute.

Normal requests have a 10-second total / 5-second connection timeout. The firmware
download acknowledgement has a bounded 60-second timeout and is never retried
automatically. Empty optional responses (including HTTP 204/404/405) do not select
the legacy API or invent zero readings. Only initial configuration discovery can
select port 2222. Configuration/schedule metadata refreshes every five minutes.
An unsupported or absent meter remains unavailable without disabling the charger.

### Vehicle connected when charging is disabled

On the locally tested Garo Wallbox, a direct read-only Serialweb API test gave
the following unplugged → plugged → unplugged sequence with `mode=ALWAYS_OFF`:

| Vehicle | `connector` | `chargeStatus` |
| --- | --- | --- |
| Unplugged | `SEARCH_COMM` | `0x10` (16) |
| Plugged in | `DISABLED` | `0x30` (48) |
| Unplugged again | `SEARCH_COMM` | `0x10` (16) |

The result matched at `status` (including `mainCharger`), `slaves/false` and
`slaveinfo/<id>`. Both states showed 0 W and `pilotLevel=8`. There was no
separate vehicle-present field in these responses.

The existing **Vehicle Connected** binary sensor now treats `DISABLED` as
connected only if the current response explicitly contains `ALWAYS_OFF` and
numeric `chargeStatus=0x30`. Otherwise `DISABLED` remains unknown.
`SEARCH_COMM` still means not connected; raw status and **Charging** are
unchanged. This interpretation was verified on this wallbox, not across firmware
or models.

### Reduced-current period actions

These are separate from the existing weekly charging on/off schedules.

| Action | Target sensor | Fields |
| --- | --- | --- |
| `garo_wallbox.add_current_limit_period` | Current Limit Periods | `start`, `stop`, `charge_limit`; optional `day_of_the_week` |
| `garo_wallbox.set_current_limit_period` | Current Limit Periods | The same fields, plus period `id` |
| `garo_wallbox.remove_current_limit_period` | Current Limit Periods | Period `id` |

Times use local `HH:MM`; stop may be `24:00`. Overnight periods are supported.
Days are `MONDAY` through `SUNDAY`, or `EVERY_DAY` (the default).
Each change re-reads configuration and preserves other periods and settings.

The normal current-limit number/action edits an existing all-day period. It
refuses to silently replace timed or multiple periods. To intentionally replace
them, call `garo_wallbox.set_current_limit` on the legacy wallbox sensor with
`replace_periods: true`. Current limits are validated against the configured
installation maximum, not merely the hardware's factory limit.

Mode/current actions retain their legacy wallbox-sensor target. The original
`add_schedule`, `set_schedule` and `remove_schedule` actions target the **Schedule**
sensor, not the legacy wallbox sensor.

### Validation

Install the test requirements and run `python3 -m pytest -q tests`.
Tests exercise the actual API/models, coordinator stale-power transitions, optional
data, timeout/error handling, period preservation and control safety without
operating a physical charger. Deployment wiring tests also validate this home's
templates/dashboards when the surrounding configuration is available.


[license-shield]: https://img.shields.io/github/license/sockless-coding/garo_wallbox.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/sockless-coding/garo_wallbox.svg?style=for-the-badge
[releases]: https://github.com/sockless-coding/garo_wallbox/releases
