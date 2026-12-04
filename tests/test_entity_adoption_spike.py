"""Phase 0 spike: entity-registry adoption mechanics for the ThermalAccountant rename.

Runs against a *real* Home Assistant core instance (the project's default ``hass``
fixture is a MagicMock, which cannot exercise the entity-registry migration API).
Kept as a regression harness for the Phase 2 ``async_adopt_legacy_entities``
implementation.

Validates the properties the v3.0 migration depends on:

- A1: an orphaned ``roommind`` entity can be re-homed to the ``thermalaccountant``
  platform, config entry and unique id with ``async_update_entity_platform``, then
  renamed to the final entity id.
- A2: after adoption, the entity class the new integration adds with the migrated
  unique id claims the SAME registry entry - no duplicates are born.
- A3: adoption refuses a live entity (state not unknown) - so the production code
  must clear any restored/unavailable state before the move, and must run while
  the legacy integration is NOT loaded (legacy folder removed).
- A4: user-disabled orphans keep their disabled_by after adoption.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import patch

import pytest
import pytest_asyncio
from homeassistant import config_entries
from homeassistant.const import EVENT_HOMEASSISTANT_START
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import RegistryEntryDisabler


@pytest_asyncio.fixture
async def real_hass(tmp_path) -> AsyncIterator[HomeAssistant]:
    """A real HomeAssistant with a working config-entry manager and state machine."""
    hass = HomeAssistant(tmp_path)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    with patch("homeassistant.helpers.storage.Store.async_load", return_value=None):
        registry = er.async_get(hass)
        await registry.async_load()
    yield hass
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_stop()
    await hass.async_block_till_done()


def _legacy_pair(hass: HomeAssistant):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    legacy_entry = MockConfigEntry(domain="roommind", unique_id="roommind", title="RoomMind")
    legacy_entry.add_to_hass(hass)
    new_entry = MockConfigEntry(
        domain="thermalaccountant", unique_id="thermalaccountant", title="ThermalAccountant"
    )
    new_entry.add_to_hass(hass)

    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        "roommind",
        "roommind_living_room_temperature",
        suggested_object_id="roommind_living_room_temperature",
        config_entry=legacy_entry,
    )
    return legacy_entry, new_entry, registry


OLD = "sensor.roommind_living_room_temperature"
NEW = "sensor.thermalaccountant_living_room_temperature"


@pytest.mark.asyncio
async def test_a1_orphan_can_be_adopted_and_renamed(real_hass):
    """A1: platform+entry+unique_id move in one call, entity_id rename in the next."""
    _, new_entry, registry = _legacy_pair(real_hass)

    assert registry.async_get(OLD) is not None

    registry.async_update_entity_platform(
        OLD,
        "thermalaccountant",
        new_config_entry_id=new_entry.entry_id,
        new_unique_id="thermalaccountant_living_room_temperature",
    )
    registry.async_update_entity(OLD, new_entity_id=NEW)

    adopted = registry.async_get(NEW)
    assert adopted is not None
    assert adopted.platform == "thermalaccountant"
    assert adopted.config_entry_id == new_entry.entry_id
    assert adopted.unique_id == "thermalaccountant_living_room_temperature"
    assert registry.async_get(OLD) is None  # old id freed, not aliased


@pytest.mark.asyncio
async def test_a2_new_platform_claims_adopted_entry_without_duplicating(real_hass):
    """A2: async_get_or_create with the migrated unique id returns the adopted entry."""
    _, new_entry, registry = _legacy_pair(real_hass)
    registry.async_update_entity_platform(
        OLD,
        "thermalaccountant",
        new_config_entry_id=new_entry.entry_id,
        new_unique_id="thermalaccountant_living_room_temperature",
    )
    registry.async_update_entity(OLD, new_entity_id=NEW)
    adopted_id = registry.async_get(NEW).id

    reclaimed = registry.async_get_or_create(
        "sensor",
        "thermalaccountant",
        "thermalaccountant_living_room_temperature",
        suggested_object_id="thermalaccountant_living_room_temperature",
        config_entry=new_entry,
    )
    assert reclaimed.entity_id == NEW
    assert reclaimed.id == adopted_id  # same row, not a new one
    matches = [e for e in registry.entities.values() if e.unique_id == "thermalaccountant_living_room_temperature"]
    assert len(matches) == 1


@pytest.mark.asyncio
async def test_a3_live_entity_refuses_until_state_cleared(real_hass):
    """A3: HA refuses to migrate a live entity; clearing the state (as production does) unblocks it."""
    _, new_entry, registry = _legacy_pair(real_hass)

    real_hass.states.async_set(OLD, "21.0")
    with pytest.raises(ValueError, match="haven't been loaded"):
        registry.async_update_entity_platform(
            OLD, "thermalaccountant", new_config_entry_id=new_entry.entry_id,
            new_unique_id="thermalaccountant_living_room_temperature",
        )

    # The production adoption clears any restored/unavailable state first.
    real_hass.states.async_remove(OLD)
    registry.async_update_entity_platform(
        OLD, "thermalaccountant", new_config_entry_id=new_entry.entry_id,
        new_unique_id="thermalaccountant_living_room_temperature",
    )
    assert registry.async_get(OLD).platform == "thermalaccountant"


@pytest.mark.asyncio
async def test_a4_disabled_orphans_survive_adoption_unchanged(real_hass):
    """A4: a user-disabled entity stays disabled through adoption."""
    _, new_entry, registry = _legacy_pair(real_hass)
    registry.async_update_entity(OLD, disabled_by=RegistryEntryDisabler.USER)

    registry.async_update_entity_platform(
        OLD, "thermalaccountant", new_config_entry_id=new_entry.entry_id,
        new_unique_id="thermalaccountant_living_room_temperature",
    )
    adopted = registry.async_get(OLD)
    assert adopted.disabled_by == RegistryEntryDisabler.USER
    assert adopted.platform == "thermalaccountant"
