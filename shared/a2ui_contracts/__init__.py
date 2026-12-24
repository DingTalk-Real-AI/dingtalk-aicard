"""Versioned, repository-owned action contracts; no delivery or model execution."""
import hashlib
import json

VERSION = 'action-contract/v1'


class ContractError(ValueError):
    def __init__(self, message, *, failures=None):
        super().__init__(message)
        self.failures = failures or []


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def read(model, path):
    if not isinstance(path, str) or not path.startswith('/') or path == '/':
        raise ContractError('An absolute non-root binding path is required')
    value = model
    try:
        for raw in path[1:].split('/'):
            key = raw.replace('~1', '/').replace('~0', '~')
            value = value[int(key)] if isinstance(value, list) else value[key]
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ContractError('Missing current value: ' + path) from error
    return value


def write(model, path, value):
    parts = path[1:].split('/'); current = model
    for raw in parts[:-1]:
        key = raw.replace('~1', '/').replace('~0', '~')
        current = current.setdefault(key, {})
        if not isinstance(current, dict):
            raise ContractError('Overlapping field paths')
    current[parts[-1].replace('~1', '/').replace('~0', '~')] = value
