# ThermalAccountant

> ThermalAccountant is the new name (v3.0) of this RoomMind fork. It was published as "RoomMind" up to v2.x; nothing about how it works changed in the rename, and v2 installs migrate automatically. See [NOTICE](NOTICE) and [docs/migration-3.0.md](docs/migration-3.0.md).

[![HACS Default](https://img.shields.io/badge/HACS-Default-orange.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-blue.svg)](https://www.home-assistant.io/)


This fork of RoomMind is now being maintained separately from the original RoomMind project. 

There are now several differences, even in the main philosophy behind how sensors are allowed to report.

My focus is on adding and managing multiple energy sources and energy cost optimization. The fork occured at v2.0. The reason is just that integrating my energy management entities created too many changes in the original program. Without knowing the original creator's plans, I unfortunately can't account for them. The pull to bring my features in was far too sweeping and broke his progress. For that reason, I am maintaining my own version for myself here.

For the Power management, I took a very granular approach that converts everything to $/kwh, regardless of fuel type. I am working from experience with grids that have dynamic pricing, even just a schedule is not enough. Add to that situations like mine, where there are 3 different power sources, and one of them has 2 different schedules with up to 4 blocks per day and well... a simple time of day schedule just doesn't cut it.

As for the sensors, I know that helpers can be used to make multi-source sensors aggregated, and you could write scripts to prioritize, average, drop stale, etc... but it's a whole other DIY step. So I am making multi-source sensors broken down such as for forecast (sun forecast may not be available on the same stream as your weather forecast etc.). I also scrubbed all of the agressive blocking of using the AC unit's thermistor. I get that it's usually considered less accurate, but it is highly reliable. It's usually very high quality and high availbility (if it's down, the whole AC is down). Not everyone has a bunch of extra sensors, and zigbee battery sensors kinda suck overall. Especially for reliability. Multiply that by needing 5-10 of them, and you're always chasing failed sensors. So I am not only allowing multiple sensors, a proirity order, staleness rules, and inter-sensor calibration.

Further below, I kept the details of the original RoomMind, and here is what I have added.

## Features and changes to the multi-energy source and cost focused fork

### Temperature sources

- **Multi-source temperature, no special cases** - Rooms rank temperature sources in trust order (sensors, `input_number` helpers and the devices' own sensors alike); the first that reported within the staleness window is the room's truth. A quiet-but-agreeing higher-priority source stays in charge, because a change-only sensor in a stable room is silent, not dead.
- **Unit sensors are full citizens** - The original project treats an AC's own thermistor as a last-resort reading that must never steer. That premise is stripped: rank a climate device like any sensor. Its `current_temperature` is corrected by the learned head offset (per run mode) and can be the truth; until the offset is learned it still steers comfort - it just doesn't teach the thermal model, and the offset learner never calibrates a unit against itself. A room with no extra hardware is fully controllable.
- **Device-real freshness** - A `last_seen` attribute (Zigbee2MQTT, epoch or ISO) outranks Home Assistant's bus stamps: a retained replay re-dates an old measurement, but it is still the device's clock that decides staleness. Every ranked source shows "reported X ago" in the room's sensor settings.
- **Frozen-source suspension** - opt-in (a global default plus per-room override, window configurable 15-120 minutes). When the controlling source does not move at all through a full window of continuous heating or cooling while sitting measurably off target, it is a replayed or dead reading: the source is suspended, the next ranked view takes over, a notification fires, and the source returns to duty on its own the moment it moves again. Freezing +- *on target* is a room in equilibrium and never suspends - that is what keeps honest steady-state sensors in charge.
- **Inter-sensor calibration** - Manual per-source offsets (a `+`/`-` correction in the room's units), or "calibrate from" a chosen ranked reference: one-shot align to it from the live readings, then the learned offset keeps fine-tuning against that instrument while it reports. Learning progress shows before it applies, so you can watch a correction being built.
- **Migration** - The "AC reading as last resort" switches are gone; a room that had it enabled gets its first AC appended to the ranked backups automatically on load.

### Energy sources and cost

- **Time-of-use tariff awareness** - Reads the current tariff tier from a cost sensor, period sensor, or period flags. Builds a tariff timeline for the next 16 hours.
- **Future tariff planning** - Uses tariff calendars, manual tariff windows, next-change rate sensors, or next-change sensors. Supports a mode with no future view.
- **Tariff price history and dictionary** - Stores observed prices per tier. Shows live and last-known prices. Maps unknown provider period names to tiers.
- **Energy price rules** - Supports per-room tariff rules and a shared rule library. Rules can shift, set, hold, or arrive at comfort, eco, or fixed targets.
- **TOU store layer** - Pre-charges before expensive periods and relaxes targets during expensive periods. Uses the learned decay model, consent band, swing, and price gap.
- **Bounded pre-charge window** - Pre-charge starts only inside the feasible lead window before an expensive period, capped by `tou_coast_max_minutes`. When the learned decay model shows the room cannot coast the whole period, it charges the bounded window instead of holding the swing cap for the entire tier.
- **Pre-heat lead mode** - Choose who times the pre-charge: the Priority slider (classic - weights comfort against efficiency and bounds the lead below its default), or the MPC-derived window - the learned decay model and the tariff pick the start, the comfort weighting freezes at the default, and the slider keeps acting as a hard lead cap on the computed window.
- **TOU replaces the simple price shift** - When Time-of-Use is enabled, the per-room electricity price shift is cleared and no longer applied. Only the TOU store layer moves the target. Without that rule the two mechanisms stack.
- **Sensor-driven energy tiers** - Treats generator, solar production, or export credit sensors as tariff tiers. Includes an energy tier editor in settings.
- **MPC price weighting** - Weights the MPC's energy cost in cost-weighted kWh: every block is priced by its real cost when a forecast or a rate window supplies one, so a price that moves hour to hour inside a single tier moves the plan too, not only tier changes.
- **Missing costs inherit an average** - A tier without an observed price borrows the average of the other electricity tiers; a source without a typed cost borrows the average of all known costs. Until any cost is entered or mapped, the tariff tiers carry the weighting. A typed `0` or a negative feed-in credit is a real price, never a missing one.
- **Free energy stays bounded** - A free or credited source maps to a clamped floor and cap: strongly favored for pre-conditioning, but never a zero cost the optimizer chases without limit, and never a yardstick that makes every paid tier look like an expensive arbitrage run.
- **Tariff sensors and dashboard controls** - Exposes tariff status as sensors. Shows tariff level and price controls in room cards and the dashboard.
- **Weather split sources** - Allows separate weather entities for values missing from the selected forecast.

### Control while learning, overrides and modes

- **Prior MPC while learning** - Rooms with a compressor plan on conservative stand-in values (clamped power, setpoints kept near the target, an assumed heater size when the room sets none) from the first cycle, instead of the on/off fallback other uncalibrated rooms get.
- **Override until the next schedule change** - A temporary temperature (comfort, eco or custom) can hold until the next schedule block instead of a fixed time, from the panel and the dashboard card alike.
- **Parked room modes** - A room can sit in Fan only, Dry or Device auto through ThermalAccountant: the ACs hold that mode, heating and cooling pause, and the mode stays chosen while `Off` parks the same way. `climate.turn_on` or setting a temperature later resumes the mode held before.

## Features from the original RoomMind

**Intelligent room climate control for Home Assistant** - self-learning thermal model, proportional valve control, and a dedicated management panel.

![Dashboard](docs/images/page-dashboard.png)

- **Self-Learning MPC** - Per-room thermal model (Extended Kalman Filter) that learns your home's heating/cooling behavior over time.
- **Model Complexity Levels** - Settings choose how many channels the thermal model learns: Core (losses and heater rates), Standard (plus sun, occupancy, AC air lag), Full (plus ancillary heat). Every level trains on every observation, so switching keeps all learned data and flips back without a relearn. The simplest model that predicts within tolerance of the best fit serves; the settings page shows each room's ladder with structure, one-step error, explained share (R²) and sample counts per level, and rooms can set their own ceiling.
- **Proportional Valve Control** - TRVs receive calculated setpoints instead of simple on/off, producing smoother temperature curves with less overshoot.
- **Multi-Source Temperature** - Rooms rank any number of temperature sources in trust order: dedicated sensors, helpers, and the devices' own sensors alike. The first source that reported within the staleness window is the truth, quiet-but-agreeing sources stay in charge, and instrument bias is corrected by manual calibration, a learned offset and - for units - the per-mode head offset. See the fork features above.
- **Solar Gain Awareness** - Estimates solar irradiance from sun position and weather data. The model learns each room's solar response and reduces unnecessary heating.
- **Multi-Scheduler** - Multiple `schedule.*` entities per room with selector switching via `input_boolean` or `input_number`.
- **Manual Override** - Boost, eco, or custom temperature with configurable duration and instant UI feedback.
- **Changes Made on the Device** - Per room, optional (in the schedule settings). A temperature set on the TRV dial or the AC remote becomes the room target until the next schedule change, instead of being replaced by ThermalAccountant. Needs devices that report their setpoint to Home Assistant; leave it off for devices that run their own schedule or are changed by automations, since ThermalAccountant cannot tell those changes from a hand on the dial.
- **Presence Detection** - Link `person.*`, `device_tracker.*`, `binary_sensor.*`, or `input_boolean.*` entities globally or per room. Eco temperature is used when all assigned persons are away.
- **Ignore Presence per Room** - Rooms can opt out of presence detection to always follow their schedule.
- **Eco When the Room Is Empty** - Per room, optional. Occupancy sensors (motion, presence) always help the thermal model learn how much heat people and devices add. With "Eco when the room is empty" turned on, they also control the room: once every occupancy sensor has reported the room empty for the delay (default 15 minutes), the room drops to its eco temperature, and it returns to its schedule as soon as someone is detected again. An empty room never gets a higher target than its schedule, and "off" stays off. An empty room is kept at eco and only heats to comfort once someone is in it, so a slow heating system may need an eco temperature close to comfort. An unavailable or missing sensor counts as occupied, and after a Home Assistant restart the delay starts over.
- **Manual While Occupied** - Per room, optional, the mirror of the eco mode for rooms whose schedule assumes they are almost never used. While an occupancy sensor reports the room in use, ThermalAccountant sends no comfort commands at all: schedule, price rules and the window wait pause, and a change made on the device or its remote simply stands. Once the room has stayed empty for the resume delay (default 15 minutes), normal control takes the room back. Mold prevention is the one exception - a real risk commands the room even while someone is in it. The two occupancy modes are alternatives; the sensors' thermal-model learning keeps running either way.
- **Vacation Mode** - Global setback temperature with end date for all rooms.
- **Window/Door Pause** - Pauses climate control when windows or doors are open, with configurable open/close delays.
  After a restart, ThermalAccountant waits until the window sensors report a state (at most 5 minutes; a sensor that is still unavailable then counts as closed). A sensor that no longer exists at all (deleted or renamed) counts as closed right away once Home Assistant has finished starting, with a warning in the log. A sensor that drops out briefly keeps its last state.
- **Air Quality (CO₂/VOC)** - Per room, optional. Add a CO₂ and/or VOC sensor in the room's sensor settings. From the threshold on (CO₂: 1000 ppm by default, the level from which the German Environment Agency asks for more fresh air) the room page and its tile on the ThermalAccountant dashboard show a hint and `binary_sensor.thermalaccountant_{area_id}_air_quality` turns on; it turns off again below 80 % of the threshold (800 ppm). VOC sensors report an index, ppb or µg/m³, so the VOC threshold is entered in the sensor's own unit; without one the reading is only shown. Optionally pick a ventilation entity (`fan.*`, `switch.*` or `input_boolean.*`, e.g. an extractor fan or the boost of a ventilation unit): ThermalAccountant switches it on when the air turns bad and off again once it is good, after at least 15 minutes. It only switches off what it switched on itself, leaves a fan alone that someone switched off during a bad spell, switches nothing on while climate control is off and switches its own fan off then. An AC's fan mode only recirculates the air and does not lower the CO₂, so ThermalAccountant does not use it for this.
- **Mold Risk Detection & Prevention** - Surface humidity estimation using the DIN 4108-2 method. Configurable notifications and automatic temperature raise to prevent mold growth.
- **Automatic Blind/Cover Shading** - Smart cover deployment based on predicted solar overheating. Includes night close, manual override detection, cover schedules, and an optional per-room hold that keeps covers up while a window is open (checked every 30 s, a cover already moving is not stopped).
- **Valve Protection** - Periodic cycling of idle TRV valves to prevent seizing and calcification.
- **Time-of-Use** - Optional. Bind your tariff (a cost sensor with thresholds, a period sensor that names the tier, or per-tier flags) and, with a future view, let rooms charge the cheap hours and coast the expensive ones on stored heat: per-room consent band and swing, tariff rules anchored on period boundaries with shared rules across rooms, a `Reach target temperature by time` action that derives the pre-charge from the learned decay model, a `Change mode to` action that parks the room (fan only, dry, device auto or off) through the expensive stretch, and sensor-driven energy tiers that promote a generator, solar production or export credit to a first-class tariff period. The MPC's planning is price-weighted, the dashboard and sensors read the tier back, analytics keeps the price line and the cheap/expensive heating-hours breakdown. Manual overrides, vacation and every safety limit keep priority. See the [Time-of-Use Guide](docs/tou-preconditioning.md).
- **Heat Source Orchestration** - Rooms with both TRVs and ACs automatically route heating demand to the most efficient device based on temperature gap and outdoor conditions.
- **Ancillary Heat Sources** - Per room, optional. Devices that warm a room without being its heating: an oven, a water heater, a dryer. Each source is read from a power sensor, an on/off state, or a kWh counter, as a live duty fraction of its declared wattage. The thermal model learns what a full load adds, and the valve, the pre-heating and the MPC plan subtract that heat while a device runs. Nothing is forecast: an idle source counts for nothing. Rooms with two to four sources train a per-device model alongside the aggregate one, and the better fit controls.
- **Compressor Group Protection** - Define groups of climate devices sharing an outdoor compressor. Enforces minimum run and off times to prevent short-cycling. Until `min_run_minutes` has elapsed, a device keeps its last active setpoint, including a boost setpoint, so the room can overshoot its target further than without protection. A target that changes on purpose in the meantime (override, vacation, schedule off, presence) is passed on to the device right away (a device with a single heat/cool setpoint only when that cannot push the room the wrong way).
- **Fan-only & Setback Idle Modes** - AC and heat pump devices can switch to fan-only or setback mode instead of turning off, keeping air circulation or low-load operation active. Optionally, setback turns the device off after a long pause with no demand ahead.
- **Coil Drying** - After a cooling run the fan keeps blowing so the evaporator dries and does not grow biofilm or a musty smell on the next start. A global setting with per-device overrides; only AC and heat-pump devices offer it, TRVs have no coil to dry.
- **Per-Device Setpoint Mode** - Choose proportional (boost setpoint) or direct (exact target) control per device for optimal results with different hardware. For direct devices whose internal sensor reads differently from your room sensor, a setpoint offset shifts the temperature sent to the device.
- **Direct Valve Control** - TRVs that expose their valve opening as `number` entities (e.g. SONOFF TRVZB) are held at the opening the room needs instead of switching between fully open and closed: fewer valve movements, quieter and steadier heat.
- **Separate Heat/Cool Targets** - Independent comfort and eco temperatures for heating and cooling in auto mode, creating a natural dead-band.
- **Per-Room Climate Toggle** - Disable climate control for individual rooms while keeping other rooms active.
- **Outdoor Areas** - Mark rooms as outdoor (e.g. balcony) to disable climate control while keeping monitoring.
- **Dashboard Card** - A room card for any dashboard with temporary override, mode, climate control switch and comfort/eco temperatures, each part optional. See [Dashboard Card](#dashboard-card).
- **Analytics Dashboard** - Temperature chart with the target range and what set the target (schedule, override, absence, mould protection), humidity chart coloured by comfort level, drag-to-zoom, heating power, solar irradiance, and model predictions over 24h to 90 days, plus time on target, running hours, a daily rhythm view and the learned heat loss.
- **Activity Log** - Optional. The last 24 hours of control decisions on one tab: every mode and target move with its reason, window and presence gates, tariff shifts, compressor, coil-drying and mould holds, and manual override changes, filterable by room and event type. Enable it in `Settings -> Control`.
- **Mobile Ready** - Responsive layout with HA-native toolbar for the companion app.
- **English UI** - the panel and card ship in English; other languages fall back to it.

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Search for "ThermalAccountant" and install
3. Restart Home Assistant
4. Go to **Settings > Devices & Services > Add Integration > ThermalAccountant**



Each part can be hidden in the card editor, e.g. a card for the family that only offers the override. **Compact layout** makes the card smaller: icon-only buttons side by side and a smaller status block; with every part hidden it is a plain status card. Hiding only changes what the card shows: every Home Assistant user can still change these settings in the ThermalAccountant panel. Tap the room name to open the room in the panel. Outdoor areas show their readings only. In YAML:

```yaml
type: custom:thermalaccountant-room-card
area: living_room           # area ID of the room
compact: false
hide_override: false
hide_mode: false
hide_climate_control: false
hide_temperatures: false
```

## Analytics

![Analytics](docs/images/page-analytics.png)

Select a room and time range (24h / 7d / 30d / 90d / custom) to view temperature and humidity history, heating/cooling power, solar irradiance, and model predictions. Export as CSV or diagnostics report.

- **This period**: time on target (within 0.5° of the wanted band, open windows left out), too cold/too warm shares, mean deviation, heating and cooling hours with the number of runs, and window-open hours.
- **Daily rhythm**: an overview of at least 14 days by hour, with the selected range marked. It stays on the latest days, grows with a longer range (up to 31 days) and moves back for an older one. One view shows when the room heats or cools and when windows were open, the other when it missed its target. Hover or tap an hour for its figures, tap a day to show it in the chart above.
- **Heat loss** in the model card: how many degrees per hour the room loses without heating at 10° difference to outside, for comparing rooms or a renovation before and after. Degrees per hour, not watts, because ThermalAccountant does not know the size of the room.

Humidity needs a humidity sensor on the room. Humidity and time on target start with the first readings after the update, older history has neither. Rooms with a CO₂ sensor get a CO₂ plot below the temperature, from the first reading on.

## How It Works

### Target Temperature Priority

```
Manual Override > Vacation > Presence Away > Schedule Block > Comfort / Eco  (+Mold Delta)
```

"Eco when the room is empty" lowers the schedule result to eco while the room is empty; override, vacation and presence away still take priority.

### Full Control vs. Managed Mode

A ranked temperature source is really where ThermalAccountant starts to shine. Any source unlocks it - a dedicated room sensor, or the devices' own sensors, corrected by their learned head offset. Full control needs no hardware you do not already have.

| | Full Control | Managed Mode |
|---|---|---|
| **When** | A ranked temperature source exists (sensor or unit's own) | No source ranked at all |
| **How** | ThermalAccountant decides heating/cooling/idle | Device self-regulates |
| **Setpoints** | Proportional boost (e.g. 28°C to force heating at 80% power) | Exact target sent to device |
| **Thermal model** | EKF learns room behavior, MPC optimizes | No learning, no optimization |

In **Full Control**, ThermalAccountant dynamically calculates device setpoints based on MPC power output. Instead of sending 22°C to a TRV or AC, it might send 28°C to force the device to heat at full capacity. This solves common issues where devices with inaccurate internal sensors or built-in deadbands refuse to turn on. Each room shows its current mode ("Full Control" or "Managed") in the detail view.

### MPC Climate Control

The Extended Kalman Filter observes temperature changes and learns each room's heat loss rate, heating/cooling power, and solar responsiveness. Once calibrated (prediction accuracy < 0.5 C), the MPC optimizer plans ahead and calculates proportional power for smoother control.

Until calibrated (~60 idle + ~20 active samples), ThermalAccountant falls back to simple on/off control with hysteresis.

`Settings -> Control -> Control Mode` decides whether MPC is used at all. **Intelligent (MPC)** is the default. **Simple** keeps every room on the on/off control with hysteresis; the thermal model still learns in the background and feeds the analytics prediction, but it never makes heating or cooling decisions. Automatic blinds then shade from a simpler solar estimate instead of the MPC forecast.

For a more detailed explanation of the `Priority` slider, device types, setpoint modes, idle behavior, and smart source selection, see the [Control and Device Guide](docs/control-and-devices.md).

Time-of-use behavior — tariff sources, storing, tariff rules, and sensor-driven energy tiers — is covered in the [Time-of-Use Guide](docs/tou-preconditioning.md).

## Entities Created

| Entity | Description |
|--------|-------------|
| `climate.thermalaccountant_{area_id}` | The room as one thermostat, see [Room climate entity](#room-climate-entity) |
| `switch.thermalaccountant_vacation` | Global vacation mode toggle |
| `switch.thermalaccountant_climate_control` | Global climate control toggle, the same as `Settings -> General`. Off stops ThermalAccountant controlling all rooms and leaves the devices as they are, e.g. for a summer/winter automation |
| `switch.thermalaccountant_{area_id}_cover_auto` | Per-room automatic cover control toggle |
| `binary_sensor.thermalaccountant_{area_id}_cover_paused` | On when manual cover override is detected |
| `binary_sensor.thermalaccountant_{area_id}_air_quality` | On while the room's CO₂ or VOC is past its threshold (rooms with an air quality sensor); attributes `co2`, `voc`, `reason`, `ventilation_active` |
| `sensor.thermalaccountant_energy_rate` | The current energy cost per kWh as the tariff sources feed it; a source without its own price falls back to the last known rate, flagged stale (added while Time-of-Use is enabled) |
| `sensor.thermalaccountant_energy_period` | The current tariff tier: `peak`, `mid`, `off` or `ultra_low`, or the id of a holding energy tier such as a generator or solar (added while Time-of-Use is enabled) |
| `sensor.thermalaccountant_energy_next_change` | The next tariff change the future view can see (added while Time-of-Use is enabled) |

These can be used in HA automations, dashboards, or other integrations.

### Room climate entity

`climate.thermalaccountant_{area_id}` shows and controls a room the way a thermostat card, an automation or a voice assistant expects:

| Climate feature | In ThermalAccountant |
|---|---|
| Target temperature (range in Auto mode) | The targets currently in force. Changing it sets an override that holds until the next change of the active schedule, like a thermostat's temporary hold. Without a schedule it holds until you pick the preset `none`; if the schedule helper cannot be read at that moment (unavailable, deleted), it holds for 4 hours. Sending the value already in force changes nothing. A single temperature in Auto mode (e.g. from a voice assistant) sets the heating side and keeps the cooling side at least at comfort cooling. |
| Presets Comfort / Eco | Comfort or eco override, also until the next schedule change |
| Preset Manual | Shown while a custom temperature is held (set here, in the panel or on the old override entity); picking it holds the targets in force until the next schedule change |
| Preset Schedule (`none`) | Ends the override and returns to the schedule |
| HVAC mode `heat` / `cool` / `heat_cool` | Climate mode Heat only / Cool only / Auto, and turns control on. `climate.turn_on` turns control on and keeps the climate mode. In Heat only, an AC in a room with thermostats stays off unless Smart source selection is on. |
| HVAC mode `fan_only` / `dry` / `auto` | Climate mode Fan only / Dry / Device Auto: no heating or cooling, the ACs hold that mode (the fan circulates air). Offered when a room AC supports it; a device without the mode falls back to off. Picking one clears a held temperature; setting a temperature later resumes the mode held before. |
| HVAC mode `off` | Switches the room's devices off and stops controlling them. The mode pickers' `Off` choice is the same stop kept as a climate mode, and `climate.turn_on` returns to the mode held before it |
| `hvac_action` | What ThermalAccountant is doing: `heating`, `cooling`, `idle`, `fan`, `drying`, `auto` or `off` |
| Current temperature and humidity | The room's readings |

Attributes: `override_until`, `window_open`, `presence_away`, `occupancy_vacant`, `manual_hold`, `vacation`. An open window shows as `idle` with `window_open: true`.

The entity is placed in the room's area once when it is created, so it shows up on area cards and Assist finds it by the area ("set the temperature in the living room to 22"). An area you change or remove later is kept. For voice control, hide the room's own thermostats and ACs from Assist (Settings → Voice assistants → Expose), otherwise Assist finds several climate entities in the room and cannot pick one.

Like every override, one set here also lifts the outdoor temperature limits for heating and cooling while it lasts.

A wall display or a thermostat ThermalAccountant does not control can be linked with an automation: its setpoint → `climate.set_temperature` on the room entity, and the room entity's target → the display, so the display always shows what applies.

## Troubleshooting

**MPC shows "learning" for a long time** - The model needs ~60 idle and ~20 heating/cooling observations. This can take a few days for rooms that heat rarely. Check progress in the Analytics tab.

**Room not heating/cooling when expected** - Check outdoor gating thresholds in Settings > Control. Default: no cooling below 16 C, no heating above 22 C. An active manual override ignores these limits.

**Override entity switched on without a temperature** - Turning `climate.thermalaccountant_{area_id}_override` on creates an override from the targets currently in force. Because an override ignores the outdoor limits, ThermalAccountant waits 3 seconds for the follow-up temperature before acting on it; a repeated `turn_on` within that time does not shorten the wait. Reloading the integration within those 3 seconds drops the wait, and the seeded targets are then used right away, as for a plain `turn_on` without a follow-up temperature.