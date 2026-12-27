"""Companion volume remote. Only a focused, signed-in shelf can act on its events."""

import re
from collections.abc import Callable

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import RECEIVERS, SOURCE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([VolumeRemote(entry)])


class VolumeRemote(MediaPlayerEntity):
    """Expose volume only, with a ten-second lease on the foreground view."""

    _attr_name = SOURCE
    _attr_icon = "mdi:book-music"
    _attr_should_poll = False
    _attr_supported_features = (
        MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.VOLUME_STEP
    )
    _attr_state = MediaPlayerState.OFF

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = entry.entry_id
        self._receivers = tuple(entry.data[RECEIVERS])
        self._lease: tuple[str, str, str] | None = None
        self._cancel: Callable[[], None] | None = None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.hass.bus.async_listen("biblo_volume_view", self._view)
        )
        self.async_on_remove(
            async_track_state_change_event(self.hass, self._receivers, self._refresh)
        )
        self.async_on_remove(self._clear)

    @callback
    def _clear(self) -> None:
        if self._cancel:
            self._cancel()
        self._cancel = self._lease = None

    @callback
    def _expire(self, _now) -> None:
        self._cancel = self._lease = None
        self._refresh()

    @callback
    def _view(self, event: Event) -> None:
        data, user = event.data, event.context.user_id
        speaker = data.get("speaker")
        view = data.get("view")
        if (
            not user
            or not isinstance(view, str)
            or not re.fullmatch(r"view[a-f0-9]{32}", view)
            or speaker not in self._receivers
            or type(data.get("active")) is not bool
        ):
            return
        lease = (user, view, speaker)
        if data["active"]:
            self._clear()
            self._lease = lease
            self._cancel = async_call_later(self.hass, 10, self._expire)
        elif self._lease == lease:
            self._clear()
        else:
            return
        self._refresh()

    @callback
    def _refresh(self, _event=None) -> None:
        self._attr_state = MediaPlayerState.OFF
        self._attr_volume_level = self._attr_media_title = None
        if self._lease and (state := self.hass.states.get(self._lease[2])):
            attrs = state.attributes
            title, level = attrs.get("media_title"), attrs.get("volume_level")
            if (
                state.state in ("playing", "paused")
                and attrs.get("app_name") == "Music Assistant"
                and attrs.get("app_id") == "C35B0678"
                and (
                    title == SOURCE
                    or (
                        isinstance(title, str)
                        and title.endswith(" - " + SOURCE)
                        and attrs.get("media_album_name") == SOURCE
                    )
                )
                and attrs.get("is_volume_muted") is False
                and type(level) in (float, int)
                and 0 <= level <= 1
            ):
                self._attr_state = MediaPlayerState(state.state)
                self._attr_volume_level = level
                self._attr_media_title = title
        self.async_write_ha_state()

    @callback
    def _request(self, change: str, **fields: float) -> None:
        if (
            self._lease
            and self._attr_state != MediaPlayerState.OFF
            and self._context
            and self._context.user_id == self._lease[0]
        ):
            self.hass.bus.async_fire(
                "biblo_volume_request",
                {"view": self._lease[1], "change": change, **fields},
                context=self._context,
            )

    async def async_volume_down(self) -> None:
        self._request("down")

    async def async_volume_up(self) -> None:
        self._request("up")

    async def async_set_volume_level(self, volume: float) -> None:
        self._request("set", level=volume)
