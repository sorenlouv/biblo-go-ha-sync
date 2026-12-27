"""Run config flow, state listeners, service calls and volume in disposable Core."""

import hashlib
from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.components.hassio.services import SCHEMA_APP_STDIN
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.biblo_go.const import APP, DOMAIN, SOURCE

PLAYER = "media_player.demo_music"
CAST = "media_player.demo_cast"
PROXY = "media_player.biblo_go"
ATTRS = {"source": SOURCE, "group_members": []}
RECEIVER = {
    "app_name": "Music Assistant",
    "app_id": "C35B0678",
    "media_title": SOURCE,
    "volume_level": 0.1,
    "is_volume_muted": False,
}
VIEW = "view" + "0" * 32


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture
def calls(hass):
    result = []

    async def record(call):
        assert call.data["app"] == APP
        result.append(call.data["input"])

    hass.services.async_register("hassio", "app_stdin", record, SCHEMA_APP_STDIN)
    return result


@pytest.fixture
async def setup(hass, calls):
    entry = MockConfigEntry(
        domain=DOMAIN, data={"players": [PLAYER], "receivers": [CAST]}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def flush(hass):
    # The relay lives in a background task, outside async_block_till_done.
    await hass.async_block_till_done(wait_background_tasks=False)
    await hass.async_block_till_done(wait_background_tasks=False)


def test_target_matches_repository():
    url = b"https://github.com/sorenlouv/biblo-go-ha"
    assert (
        APP
        == hashlib.sha1(url, usedforsecurity=False).hexdigest()[:8] + "_biblo_player"
    )


async def test_requires_supervisor(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["reason"] == "no_supervisor"


async def test_flow_and_reconfigure(hass, calls, entity_registry):
    for platform, entity in (("music_assistant", PLAYER), ("cast", CAST)):
        entity_registry.async_get_or_create(
            "media_player", platform, entity, suggested_object_id=entity.split(".")[1]
        )
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    for ids in ([], [CAST], ["media_player.missing"]):
        result = await flow.async_configure(result["flow_id"], {"players": ids})
        assert result["errors"] == {"players": "invalid_players"}
    result = await flow.async_configure(result["flow_id"], {"players": [PLAYER]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await flush(hass)
    assert hass.states.get(PROXY) is None
    entry = result["result"]
    result = await flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    result = await flow.async_configure(
        result["flow_id"], {"players": [PLAYER], "receivers": [CAST]}
    )
    assert result["reason"] == "reconfigure_successful"
    await flush(hass)
    assert hass.states.is_state(PROXY, "off")


async def test_order_privacy_and_unload(hass, calls, setup):
    hass.states.async_set("media_player.other", "playing", ATTRS)
    hass.states.async_set(PLAYER, "playing", {"source": "other"})
    hass.states.async_set(PLAYER, "playing", ATTRS)
    hass.states.async_set(PLAYER, "playing", {**ATTRS, "media_title": "private"})
    hass.states.async_set(PLAYER, "paused", ATTRS)
    hass.states.async_set(PLAYER, "playing", ATTRS)
    hass.states.async_set(PLAYER, "playing", {**ATTRS, "group_members": [PLAYER, CAST]})
    hass.states.async_set(PLAYER, "playing", ATTRS)
    hass.states.async_remove(PLAYER)
    await flush(hass)
    assert [(x["before"], x["state"]) for x in calls] == [
        ("away", "playing"),
        ("playing", "paused"),
        ("paused", "playing"),
        ("playing", "away"),
        ("away", "playing"),
        ("playing", "away"),
    ]
    assert all(
        set(m) == {"before", "state", "at", "player"} and m["player"] == PLAYER
        for m in calls
    )
    assert await hass.config_entries.async_unload(setup.entry_id)
    hass.states.async_set(PLAYER, "playing", ATTRS)
    await flush(hass)
    assert len(calls) == 6
    assert hass.states.is_state(PROXY, "unavailable")


async def test_heartbeat_and_no_replay_after_failure(hass, setup, freezer, calls):
    async def fail(call):
        raise HomeAssistantError("test")

    hass.services.async_register("hassio", "app_stdin", fail)
    hass.states.async_set(PLAYER, "playing", ATTRS)
    await flush(hass)
    hass.services.async_register(
        "hassio", "app_stdin", lambda c: calls.append(c.data["input"])
    )
    freezer.tick(timedelta(seconds=21))
    async_fire_time_changed(hass, dt_util.utcnow())
    await flush(hass)
    assert [(x["before"], x["state"]) for x in calls] == [("snapshot", "playing")]


async def test_volume_only_for_matching_view_and_user(
    hass, setup, hass_admin_user, hass_owner_user, freezer
):
    user = Context(user_id=hass_admin_user.id)
    other = Context(user_id=hass_owner_user.id)
    requests = []
    hass.bus.async_listen("biblo_volume_request", requests.append)
    hass.states.async_set(CAST, "playing", RECEIVER)

    async def view(speaker=CAST, active=True, context=user):
        hass.bus.async_fire(
            "biblo_volume_view",
            {"view": VIEW, "speaker": speaker, "active": active},
            context=context,
        )
        await flush(hass)

    async def volume(context, change="up", **args):
        await hass.services.async_call(
            "media_player",
            "volume_" + change,
            dict(entity_id=PROXY, **args),
            blocking=True,
            context=context,
        )
        await flush(hass)

    await view(PLAYER)
    assert hass.states.is_state(PROXY, "off")
    await view()
    assert hass.states.is_state(PROXY, "playing")
    await volume(other)
    assert not requests
    await view(active=False, context=other)
    await volume(user)
    await volume(user, "down")
    await volume(user, "set", volume_level=0.25)
    assert [r.data["change"] for r in requests] == ["up", "down", "set"]
    assert requests[-1].data == {"view": VIEW, "change": "set", "level": 0.25}
    assert requests[-1].context.user_id == user.user_id
    hass.states.async_set(
        CAST,
        "paused",
        {**RECEIVER, "media_title": "En bog - Biblo GO!", "media_album_name": SOURCE},
    )
    await flush(hass)
    assert hass.states.is_state(PROXY, "paused")
    await view(active=False)
    assert hass.states.is_state(PROXY, "off")
    await view()
    freezer.tick(11)
    async_fire_time_changed(hass, dt_util.utcnow())
    await flush(hass)
    assert hass.states.is_state(PROXY, "off")
    await volume(user)
    assert len(requests) == 3
    await view()
    hass.states.async_set(CAST, "playing", {**RECEIVER, "app_id": "other"})
    await flush(hass)
    assert hass.states.is_state(PROXY, "off")
