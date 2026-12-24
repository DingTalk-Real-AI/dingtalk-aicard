"""Persist authoring keys separately from native component IDs."""
from dataclasses import dataclass, field
import re
from uuid import uuid4

from .core import InputError, digest

KEY = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.:/@~-]{0,127}\Z')


@dataclass
class Identity:
    keys: dict
    seen: set = field(default_factory=set)
    allow_generated: bool = False

    def authoring_key(self, key):
        if key is None and self.allow_generated:
            return 'auto:' + uuid4().hex
        return key

    def allocate(self, key, kind, *, root=False):
        if not isinstance(key, str) or not KEY.fullmatch(key):
            raise InputError('Each lifecycle component requires a valid persistent key')
        if key in self.seen:
            raise InputError(f'Duplicate authoring key: {key}')
        self.seen.add(key)
        previous = self.keys.get(key)
        if previous is not None:
            if root != (previous['id'] == 'root'):
                raise InputError(f'Changing root identity requires a new root key: {key}')
            if previous['component'] == kind:
                return previous['id']
            from .update_validation import WRITABLE_CONTROLS
            if previous['component'] not in WRITABLE_CONTROLS and kind not in WRITABLE_CONTROLS:
                self.keys[key] = {'id': previous['id'], 'component': kind}
                return previous['id']
            if root:
                raise InputError(f'A root type change involving an input control requires a new root key: {key}')
            # The Web SDK keeps unsent drafts per mounted ID, so a same-ID input
            # type change can submit a stale draft; remount under a fresh ID.
            native_id = 'k-' + digest(previous['id'] + '>' + kind)[:24]
            if any(item['id'] == native_id for item in self.keys.values()):
                raise InputError('Component ID collision; use a different persistent key')
            self.keys[key] = {'id': native_id, 'component': kind}
            return native_id
        native_id = 'root' if root else 'k-' + digest(key)[:24]
        if any(item['id'] == native_id for item in self.keys.values()):
            raise InputError('Component ID collision; use a different persistent key')
        self.keys[key] = {'id': native_id, 'component': kind}
        return native_id

    def resolve(self, key):
        if not isinstance(key, str) or key not in self.keys:
            raise InputError('Unknown persistent component key')
        return self.keys[key]['id']
