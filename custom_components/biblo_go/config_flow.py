"""Select Music Assistant entities and optional Android volume targets."""

from typing import Any

import probatio
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN, PLAYERS, RECEIVERS


def _selector(integration: str) -> EntitySelector:
    return EntitySelector(
        EntitySelectorConfig(
            filter={"domain": "media_player", "integration": integration}, multiple=True
        )
    )


class BibloFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """One local app and one set of permitted speakers."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        self._async_abort_entries_match()
        return await self._select("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._select("reconfigure", user_input)

    async def _select(self, step: str, data: dict[str, Any] | None) -> ConfigFlowResult:
        if not self.hass.services.has_service("hassio", "app_stdin"):
            return self.async_abort(reason="no_supervisor")
        entry = self._get_reconfigure_entry() if step == "reconfigure" else None
        errors = {}
        if data is not None:
            registry = er.async_get(self.hass)
            for key, platform in ((PLAYERS, "music_assistant"), (RECEIVERS, "cast")):
                ids = data.get(key, [])
                if (
                    (key == PLAYERS and not ids)
                    or len(set(ids)) != len(ids)
                    or any(
                        not eid.startswith("media_player.")
                        or (row := registry.async_get(eid)) is None
                        or row.platform != platform
                        or row.disabled
                        for eid in ids
                    )
                ):
                    errors[key] = "invalid_players"
            if not errors:
                selected = {PLAYERS: data[PLAYERS], RECEIVERS: data.get(RECEIVERS, [])}
                if entry:
                    return self.async_update_reload_and_abort(
                        entry, data_updates=selected
                    )
                return self.async_create_entry(title="Biblo GO! Sync", data=selected)
        schema = probatio.Schema(
            {
                probatio.Required(PLAYERS): _selector("music_assistant"),
                probatio.Optional(RECEIVERS): _selector("cast"),
            }
        )
        return self.async_show_form(
            step_id=step,
            data_schema=self.add_suggested_values_to_schema(
                schema, entry.data if entry else None
            ),
            errors=errors,
        )
