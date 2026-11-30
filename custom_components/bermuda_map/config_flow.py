"""UI setup and options."""

import probatio as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import CONF_SOURCE_ENTRY, DOMAIN, SOURCE_DOMAIN


class BermudaMapConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Select an existing Bermuda configuration; no credentials or sensors needed."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        sources = self.hass.config_entries.async_entries(SOURCE_DOMAIN)
        if not sources:
            return self.async_abort(reason="bermuda_required")
        if user_input is not None:
            if user_input.get(CONF_SOURCE_ENTRY) not in {s.entry_id for s in sources}:
                return self.async_abort(reason="bermuda_required")
            return self.async_create_entry(title="Bermuda Map", data=user_input)
        options = [{"value": s.entry_id, "label": s.title} for s in sources]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SOURCE_ENTRY): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=options)
                    )
                }
            ),
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return BermudaMapOptionsFlow()


class BermudaMapOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        from .schema import options

        runtime = getattr(self.config_entry, "runtime_data", None)
        if runtime is None:
            return self.async_abort(reason="not_loaded")
        errors = {}
        if user_input is not None:
            try:
                model = {**runtime.model, "options": options(user_input)}
                await runtime.save(model, runtime.model["revision"])
                return self.async_create_entry(title="", data={})
            except ValueError:
                errors = {"base": "invalid_options"}
        defaults = runtime.model["options"]
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(key, default=value): bool
                    if isinstance(value, bool)
                    else vol.Coerce(float)
                    for key, value in defaults.items()
                }
            ),
        )
