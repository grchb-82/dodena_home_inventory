"""Minimal diagnostics by allowlist: no credentials, grants or personal data."""


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = getattr(entry, 'runtime_data', None)
    data = getattr(coordinator, 'data', None) or {}
    return {
        'integration_version': '0.1.13',
        'entry_state': entry.state.value,
        'schema_version': data.get('schema_version'),
        'database_guard': 'passed_at_setup' if entry.state.value == 'loaded' else 'not_confirmed',
    }
