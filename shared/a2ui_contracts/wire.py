"""Explicit adapters for qualified client wire formats, before business effects."""
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import ContractError


def check_datetime_policy(field):
    if not set(field) & {'wireFormat', 'timezone'}:
        return
    if field.get('wireFormat') != 'sdk-wall-minute' or not isinstance(field.get('timezone'), str):
        raise ContractError('Datetime wire adaptation requires sdk-wall-minute and an IANA timezone')
    try:
        ZoneInfo(field['timezone'])
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ContractError('Unknown datetime timezone') from error


def normalize(field, value):
    if field['type'] != 'datetime' or field.get('wireFormat') != 'sdk-wall-minute' or value == '':
        return value
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}', value):
        raise ContractError('Expected the registered SDK datetime wall-minute format')
    try:
        wall = datetime.strptime(value, '%Y-%m-%d %H:%M')
        zone = ZoneInfo(field['timezone'])
        candidates = {wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
                      for fold in (0, 1)
                      if wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == wall}
        if len(candidates) != 1:
            raise ValueError('ambiguous or nonexistent local time')
        return candidates.pop().isoformat().replace('+00:00', 'Z')
    except (ValueError, OverflowError) as error:
        raise ContractError('Invalid, ambiguous or nonexistent wall-clock datetime') from error
