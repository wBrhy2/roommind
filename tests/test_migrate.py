"""Tests for the v3.0 RoomMind -> ThermalAccountant migration layer (migrate.py).

Covers the plan's Phase 5 matrix:
- T1 legacy storage import (copy + key rewrite + history merge, legacy kept)
- T2 entity adoption (ids, platform, entry link, live state, idempotence)
- T3 no legacy leftovers: clean-slate setup is a no-op
- T4 legacy folder present: adoption postponed with a repair issue

Storage tests use the MagicMock ``hass`` with config.path pointed at tmp_path;
registry tests use the ``real_hass`` fixture from conftest.
"""

from __future__ import annotations

import json

import pytest
from homeassistant.config_entries import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.thermalaccountant import migrate
from custom_components.thermalaccountant.const import (
    ACTIVITY_LOG_FILENAME,
    DOMAIN,
    HISTORY_DIR_NAME,
    LEGACY_ACTIVITY_LOG_FILENAME,
    LEGACY_DOMAIN,
    LEGACY_HISTORY_DIR,
)


@pytest.fixture
def tmp_storage(hass, tmp_path, monkeypatch):
    """The mock hass with .storage paths resolving into tmp_path."""
    monkeypatch.setattr(hass.config, "path", lambda *p: str(tmp_path.joinpath(*p)))
    base = tmp_path / ".storage"
    base.mkdir(parents=True, exist_ok=True)
    return base


LEGACY_MAIN = {
    "version": 1,
    "minor_version": 1,
    "key": LEGACY_DOMAIN,
    "data": {"rooms": {"living": {"comfort_temp": 21.5}}, "settings": {"priority": 40}},
}


@pytest.mark.asyncio
async def test_t1_storage_import_copies_and_rewrites_key(hass, tmp_storage):
    (tmp_storage / LEGACY_DOMAIN).write_text(json.dumps(LEGACY_MAIN))
    legacy_hist = tmp_storage / LEGACY_HISTORY_DIR
    legacy_hist.mkdir()
    (legacy_hist / "living_history.csv").write_text("ts,temp\n1,20.0\n2,20.5\n")
    (tmp_storage / LEGACY_ACTIVITY_LOG_FILENAME).write_text('{"entries": [1]}')

    assert await migrate.async_import_legacy_storage(hass) is True

    imported = json.loads((tmp_storage / DOMAIN).read_text())
    assert imported["key"] == DOMAIN
    assert imported["data"] == LEGACY_MAIN["data"]  # payload intact
    # Legacy artifacts survive for a v2 rollback
    assert (tmp_storage / LEGACY_DOMAIN).exists()
    assert (tmp_storage / LEGACY_ACTIVITY_LOG_FILENAME).exists()
    # Copy, not move: legacy history dir still there, new one holds the rows
    assert (tmp_storage / HISTORY_DIR_NAME / "living_history.csv").read_text().count("\n") == 3
    assert (tmp_storage / LEGACY_HISTORY_DIR / "living_history.csv").exists()
    assert (tmp_storage / ACTIVITY_LOG_FILENAME).read_text() == '{"entries": [1]}'


@pytest.mark.asyncio
async def test_t1_second_run_is_a_no_op(hass, tmp_storage):
    (tmp_storage / LEGACY_DOMAIN).write_text(json.dumps(LEGACY_MAIN))
    legacy_hist = tmp_storage / LEGACY_HISTORY_DIR
    legacy_hist.mkdir()
    (legacy_hist / "living_history.csv").write_text("ts,temp\n1,20.0\n")

    assert await migrate.async_import_legacy_storage(hass) is True
    first = (tmp_storage / HISTORY_DIR_NAME / "living_history.csv").read_text()

    # Legacy files persist by design; the new main store marks the import done.
    assert await migrate.async_import_legacy_storage(hass) is False
    assert (tmp_storage / HISTORY_DIR_NAME / "living_history.csv").read_text() == first


@pytest.mark.asyncio
async def test_t1_history_merge_keeps_both_sides(hass, tmp_storage):
    (tmp_storage / LEGACY_DOMAIN).write_text(json.dumps(LEGACY_MAIN))
    legacy_hist = tmp_storage / LEGACY_HISTORY_DIR
    legacy_hist.mkdir()
    (legacy_hist / "living_history.csv").write_text("ts,temp\n1,20.0\n2,20.5\n")
    new_hist = tmp_storage / HISTORY_DIR_NAME
    new_hist.mkdir()
    (new_hist / "living_history.csv").write_text("ts,temp\n9,21.0\n")

    await migrate.async_import_legacy_storage(hass)

    rows = (new_hist / "living_history.csv").read_text().splitlines()
    assert rows == ["ts,temp", "1,20.0", "2,20.5", "9,21.0"]  # old first, header not doubled


@pytest.mark.asyncio
async def test_t1_fresh_install_does_nothing(hass, tmp_storage):
    assert await migrate.async_import_legacy_storage(hass) is False
    assert not (tmp_storage / DOMAIN).exists()


def _seed_legacy_registry(hass, legacy_entry, new_entry, rows):
    registry = er.async_get(hass)
    for suffix in rows:
        registry.async_get_or_create(
            "sensor",
            LEGACY_DOMAIN,
            f"{LEGACY_DOMAIN}_{suffix}",
            suggested_object_id=f"{LEGACY_DOMAIN}_{suffix}",
            config_entry=legacy_entry,
        )
    return registry


@pytest.mark.asyncio
async def test_t2_adopts_renames_and_rehomes(real_hass):
    legacy = MockConfigEntry(domain=LEGACY_DOMAIN, unique_id=LEGACY_DOMAIN)
    legacy.add_to_hass(real_hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    registry = _seed_legacy_registry(real_hass, legacy, new, ["living_room_temperature", "vacation"])
    # A restored unavailable state must not block adoption.
    real_hass.states.async_set("sensor.roommind_living_room_temperature", "unavailable")

    moved = migrate.async_adopt_legacy_entities(real_hass, new)

    assert sorted(moved) == [
        ("sensor.roommind_living_room_temperature", "sensor.thermalaccountant_living_room_temperature"),
        ("sensor.roommind_vacation", "sensor.thermalaccountant_vacation"),
    ]
    adopted = registry.async_get("sensor.thermalaccountant_living_room_temperature")
    assert adopted is not None
    assert adopted.platform == DOMAIN
    assert adopted.unique_id == "thermalaccountant_living_room_temperature"
    assert adopted.config_entry_id == new.entry_id
    assert registry.async_get("sensor.roommind_living_room_temperature") is None


@pytest.mark.asyncio
async def test_t2_adoption_is_idempotent(real_hass):
    legacy = MockConfigEntry(domain=LEGACY_DOMAIN, unique_id=LEGACY_DOMAIN)
    legacy.add_to_hass(real_hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    _seed_legacy_registry(real_hass, legacy, new, ["living_room_temperature"])

    assert len(migrate.async_adopt_legacy_entities(real_hass, new)) == 1
    assert migrate.async_adopt_legacy_entities(real_hass, new) == []


@pytest.mark.asyncio
async def test_t2_config_entry_disabled_rows_re_enable(real_hass):
    legacy = MockConfigEntry(domain=LEGACY_DOMAIN, unique_id=LEGACY_DOMAIN)
    legacy.add_to_hass(real_hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    registry = _seed_legacy_registry(real_hass, legacy, new, ["vacation"])
    registry.async_update_entity(
        "sensor.roommind_vacation", disabled_by=RegistryEntryDisabler.CONFIG_ENTRY
    )

    migrate.async_adopt_legacy_entities(real_hass, new)

    adopted = registry.async_get("sensor.thermalaccountant_vacation")
    assert adopted.disabled_by is None
    assert adopted.platform == DOMAIN


@pytest.mark.asyncio
async def test_t4_legacy_folder_blocks_setup(real_hass, tmp_path):
    legacy = MockConfigEntry(domain=LEGACY_DOMAIN, unique_id=LEGACY_DOMAIN)
    legacy.add_to_hass(real_hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    _seed_legacy_registry(real_hass, legacy, new, ["vacation"])
    # The old integration folder is still installed next to the new one.
    (tmp_path / "custom_components" / LEGACY_DOMAIN).mkdir(parents=True)
    issues = ir.async_get(real_hass)

    with pytest.raises(ConfigEntryNotReady):
        await migrate.async_migrate_from_legacy(real_hass, new)

    assert issues.async_get_issue(DOMAIN, "legacy_folder_present") is not None
    registry = er.async_get(real_hass)
    assert registry.async_get("sensor.roommind_vacation").platform == LEGACY_DOMAIN  # untouched
    assert len(real_hass.config_entries.async_entries(LEGACY_DOMAIN)) == 1  # old entry kept


@pytest.mark.asyncio
async def test_t3_full_path_adopts_reports_and_retires(real_hass, tmp_path):
    legacy = MockConfigEntry(domain=LEGACY_DOMAIN, unique_id=LEGACY_DOMAIN)
    legacy.add_to_hass(real_hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    _seed_legacy_registry(real_hass, legacy, new, ["vacation"])
    issues = ir.async_get(real_hass)

    await migrate.async_migrate_from_legacy(real_hass, new)

    registry = er.async_get(real_hass)
    assert registry.async_get("sensor.thermalaccountant_vacation").platform == DOMAIN
    assert issues.async_get_issue(DOMAIN, "renamed_entities") is not None
    assert issues.async_get_issue(DOMAIN, "legacy_folder_present") is None
    # The orphaned entry is deleted, its entities already re-homed to `new`.
    assert real_hass.config_entries.async_entries(LEGACY_DOMAIN) == []
    assert registry.async_get("sensor.thermalaccountant_vacation").config_entry_id == new.entry_id


@pytest.mark.asyncio
async def test_t3_clean_slate_changes_nothing(real_hass):
    new = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    new.add_to_hass(real_hass)
    issues = ir.async_get(real_hass)

    await migrate.async_migrate_from_legacy(real_hass, new)

    assert list(issues.issues.get(DOMAIN, {}).values()) == []
