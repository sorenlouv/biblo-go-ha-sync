"""Forward ordered speaker observations to the Biblo GO! app via Supervisor."""

import asyncio
import logging
import time
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)

from .const import APP, DOMAIN, PLAYERS, RECEIVERS, SOURCE

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)


def _biblo(state: State | None) -> bool:
    return state is not None and state.attributes.get("source") == SOURCE


def _state(state: State | None) -> str:
    if (
        state is not None
        and _biblo(state)
        and state.state in ("playing", "paused", "buffering")
    ):
        members = state.attributes.get("group_members") or []
        if not members or list(members) == [state.entity_id]:
            return state.state
    return "away"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Observe selected entities, even with no bookshelf open."""
    players = tuple(entry.data[PLAYERS])
    queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=max(12, 2 * len(players)))

    async def deliver() -> None:
        failed = False
        while True:
            msg = await queue.get()
            # A slow Supervisor must never cause a late resume.
            if time.time() - msg["at"] > 10:
                continue
            try:
                async with asyncio.timeout(5):
                    await hass.services.async_call(
                        "hassio", "app_stdin", {"app": APP, "input": msg}, blocking=True
                    )
            except (HomeAssistantError, TimeoutError):
                if not failed:
                    _LOGGER.warning(
                        "Unable to reach the Biblo GO! app. Check that it is running"
                    )
                failed = True
            else:
                failed = False

    @callback
    def send(player: str, before: str, state: str, at: float) -> None:
        if queue.full():
            # Never turn an overflow into permission to resume.
            while not queue.empty():
                queue.get_nowait()
            for entity in players:
                if not queue.full():
                    queue.put_nowait(
                        {
                            "player": entity,
                            "before": "snapshot",
                            "state": "away",
                            "at": at,
                        }
                    )
            return
        queue.put_nowait({"player": player, "before": before, "state": state, "at": at})

    @callback
    def changed(event: Event) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if not (_biblo(old) or _biblo(new)):
            return
        if (
            old
            and new
            and _biblo(old) == _biblo(new)
            and old.state == new.state
            and (
                old.attributes.get("group_members")
                == new.attributes.get("group_members")
            )
        ):
            return
        when = new.last_updated if new else event.time_fired
        send(event.data["entity_id"], _state(old), _state(new), when.timestamp())

    @callback
    def snapshot(now: datetime) -> None:
        for player in players:
            state = hass.states.get(player)
            if (
                state is not None
                and _biblo(state)
                and (
                    state.state == "playing"
                    or (
                        state.state == "paused"
                        and now - state.last_changed < timedelta(seconds=60)
                    )
                )
            ):
                send(player, "snapshot", _state(state), now.timestamp())

    if entry.data.get(RECEIVERS):
        await hass.config_entries.async_forward_entry_setups(
            entry, [Platform.MEDIA_PLAYER]
        )
    entry.async_create_background_task(hass, deliver(), "Biblo GO! speaker relay")
    entry.async_on_unload(async_track_state_change_event(hass, players, changed))
    entry.async_on_unload(
        async_track_time_interval(hass, snapshot, timedelta(seconds=20))
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """The config entry owns the relay task and both subscriptions."""
    if entry.data.get(RECEIVERS):
        return await hass.config_entries.async_unload_platforms(
            entry, [Platform.MEDIA_PLAYER]
        )
    return True
