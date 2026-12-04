"""Validated inventory preferences. No credentials or database configuration."""
DEFAULTS = {'forecast_days': 30, 'minimum_days': 7, 'expiry_days': 30,
            'default_unit': 'pcs', 'default_location_id': None, 'dm_store_id': '',
            'default_shop': '', 'display_locale': 'auto', 'date_format': 'auto'}
UNITS = ('pcs', 'g', 'kg', 'ml', 'l', 'm', 'm2')


def validate_settings(data):
    if not isinstance(data, dict) or set(data) - set(DEFAULTS):
        raise ValueError('Unbekannte Einstellung.')
    value = {**DEFAULTS, **data}
    for key, lower, upper in [('forecast_days', 7, 90), ('minimum_days', 7, 90), ('expiry_days', 1, 365)]:
        if type(value[key]) is not int or not lower <= value[key] <= upper:
            raise ValueError('Ungültiger Zeitraum.')
    if value['minimum_days'] > value['forecast_days']:
        raise ValueError('Mindestbeobachtung darf nicht länger als Prognosezeitraum sein.')
    if value['default_unit'] not in UNITS:
        raise ValueError('Ungültige Mengeneinheit.')
    loc = value['default_location_id']
    if loc is not None and (type(loc) is not int or loc < 1):
        raise ValueError('Ungültiger Lagerort.')
    import re
    if value['display_locale'] not in ('auto','de-DE','en-GB','en-US') or value['date_format'] not in ('auto','dmy','ymd','mdy'):
        raise ValueError('Ungültiges Anzeigeformat.')
    shop=value['default_shop']
    if not isinstance(shop,str) or (shop not in ('','amazon','kaufland','dm') and not re.fullmatch(r'email:[1-9][0-9]{0,18}',shop)):
        raise ValueError('Ungültiger Standardhändler.')
    if not isinstance(value['dm_store_id'], str) or not re.fullmatch(r'[A-Za-z0-9]{0,20}', value['dm_store_id']):
        raise ValueError('Ungültige Filialkennung.')
    return value
