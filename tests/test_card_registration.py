"""Dashboard card and sidebar panel registration (#346), asset cache-busting."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.thermalaccountant import (
    CARD_URL,
    PANEL_URL,
    _async_register_card,
    _async_register_panel,
)
from custom_components.thermalaccountant.const import DOMAIN, VERSION

pytestmark = pytest.mark.asyncio

_STAMP_CONTENT = b"asset-bytes"
_STAMP = hashlib.md5(_STAMP_CONTENT).hexdigest()[:8]


def _stamped(url: str) -> str:
    return f"{url}?v={VERSION}-{_STAMP}"


@pytest.fixture
def card_hass(hass):
    hass.data[DOMAIN] = {}
    hass.http.async_register_static_paths = AsyncMock()
    return hass


async def test_the_card_loads_on_every_page_with_a_stamped_version_query(card_hass):
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", return_value=_STAMP_CONTENT),
        patch("custom_components.thermalaccountant.add_extra_js_url") as add_url,
    ):
        await _async_register_card(card_hass)

    card_hass.http.async_register_static_paths.assert_awaited_once()
    (config,) = card_hass.http.async_register_static_paths.await_args.args[0]
    assert config.url_path == CARD_URL
    add_url.assert_called_once_with(card_hass, _stamped(CARD_URL))


async def test_an_unreadable_asset_falls_back_to_the_plain_version(card_hass):
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", side_effect=OSError),
        patch("custom_components.thermalaccountant.add_extra_js_url") as add_url,
    ):
        await _async_register_card(card_hass)

    add_url.assert_called_once_with(card_hass, f"{CARD_URL}?v={VERSION}")


async def test_a_reload_registers_the_card_only_once(card_hass):
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", return_value=_STAMP_CONTENT),
        patch("custom_components.thermalaccountant.add_extra_js_url") as add_url,
    ):
        await _async_register_card(card_hass)
        await _async_register_card(card_hass)

    assert add_url.call_count == 1
    card_hass.http.async_register_static_paths.assert_awaited_once()


async def test_an_already_served_path_still_adds_the_card(card_hass):
    card_hass.http.async_register_static_paths.side_effect = RuntimeError("already registered")
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", return_value=_STAMP_CONTENT),
        patch("custom_components.thermalaccountant.add_extra_js_url") as add_url,
    ):
        await _async_register_card(card_hass)

    add_url.assert_called_once()


async def test_without_a_built_card_nothing_is_registered(card_hass):
    with (
        patch.object(Path, "exists", return_value=False),
        patch("custom_components.thermalaccountant.add_extra_js_url") as add_url,
    ):
        await _async_register_card(card_hass)

    add_url.assert_not_called()
    card_hass.http.async_register_static_paths.assert_not_awaited()
    assert "card_registered" not in card_hass.data[DOMAIN]


async def test_the_panel_js_url_is_stamped_and_updates_on_reload(card_hass):
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", return_value=_STAMP_CONTENT),
        patch("custom_components.thermalaccountant.async_register_built_in_panel") as register,
    ):
        await _async_register_panel(card_hass)

    card_hass.http.async_register_static_paths.assert_awaited_once()
    (config,) = card_hass.http.async_register_static_paths.await_args.args[0]
    assert config.url_path == PANEL_URL
    main = [c for c in register.call_args_list if c.kwargs.get("frontend_url_path") == "thermalaccountant"]
    assert len(main) == 1
    _args, kwargs = main[0]
    assert kwargs["update"] is True, "a reload must rewrite the registered js_url"
    assert kwargs["config"]["_panel_custom"]["js_url"] == _stamped(PANEL_URL)
    # v3.0 rename: a sidebar-less alias keeps old /lovelace/roommind bookmarks
    alias = [c for c in register.call_args_list if c.kwargs.get("frontend_url_path") == "roommind"]
    assert len(alias) == 1
    assert "sidebar_title" not in alias[0].kwargs, "the alias must not add a second sidebar entry"


async def test_a_reload_registers_the_panel_only_once(card_hass):
    register = MagicMock()
    with (
        patch.object(Path, "exists", return_value=True),
        patch.object(Path, "read_bytes", return_value=_STAMP_CONTENT),
        patch("custom_components.thermalaccountant.async_register_built_in_panel", register),
    ):
        await _async_register_panel(card_hass)
        await _async_register_panel(card_hass)

    # One setup registers main + legacy alias; the reload registers neither again.
    assert register.call_count == 2


def _built_card_bundle() -> Path:
    return Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN / "frontend" / f"{DOMAIN}-card.js"


async def test_the_built_card_bundle_still_answers_the_legacy_tag():
    """v3.0 rename smoke test: old `custom:roommind-room-card` YAML keeps rendering."""
    bundle = _built_card_bundle()
    if not bundle.exists():  # frontend not built in this environment (pytest-only CI)
        pytest.skip("card bundle not built")
    source = bundle.read_text()
    assert '"roommind-room-card"' in source or "roommind-room-card" in source
