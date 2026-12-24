# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.

"""Render compact Skill catalogs using the caller's protocol and guidance."""
import json
import re

# Fields every component accepts; listed once instead of on each line.
COMMON = ('id', 'component', 'catalogId', 'accessibility', 'metadata', 'weight', 'hover')
# Named shared types; their meaning is given once in the legend.
NAMED = {
    'DynamicString': 'str~', 'DynamicNumber': 'num~', 'DynamicBoolean': 'bool~',
    'DynamicStringList': 'str[]~', 'DynamicValue': 'any~', 'Action': 'Action',
    'CheckRule': 'Check', 'ComponentId': 'id', 'ChildList': 'children', 'Child': 'id',
    'DataBinding': '{path}', 'FunctionCall': 'call', 'ColorToken': 'ColorToken',
    'DynamicColorToken': 'ColorToken~',
    'SizeToken': 'SizeToken', 'IconName': 'IconName', 'AccessibilityAttributes': 'Accessibility',
}
# Runtime meaning a signature cannot show; each entry was measured or stated by the protocol.
FIELD_NOTES = {
    ('ProgressBar', 'value'): '0-100, not a ratio',
    ('Countdown', 'endTime'): 'epoch milliseconds',
    ('ChoicePicker', 'label'): 'a prompt in dropdown only; chips and checkbox do not show it',
}
# Same, for functions, measured on the pinned Web SDK.
FUNCTION_NOTES = {
    'toDouble': 'Takes a number; does not convert text.',
    'toLong': 'Takes a number and truncates it; does not convert text.',
}
# What each suffix of a hue family is for, checked against the protocol's own description.
HUE_ROLES = {'0': 'background', '1': 'border', '6': 'text'}
GROUPS = (
    ('catalog-components-common.json', 'Layout and content'),
    ('catalog-components-composition.json', 'Composition'),
    ('catalog-components-inputs.json', 'Inputs'),
    ('catalog-components-specialized.json', 'Specialized'),
)
FUNCTION_GROUPS = (
    ('catalog-functions-core.json', 'Core'),
    ('catalog-functions-expressions.json', 'Expressions'),
    ('catalog-functions-host-actions.json', 'Host actions'),
)
LEGEND = """Type notation: `str`, `num`, `int`, `bool`; `T[]` is a list; `"a"|"b"` is an enum;
`!` marks a required field. A trailing `~` means the field also accepts logic:
a data binding `{"path": "/x"}` or a function call `{"call": "gt", "args": {...}}`
whose result has that type. `Action` is `{"event": {"name", "context"?}}` or
`{"functionCall": {"call", "args"?}}`; `Check` is `{"condition": bool~, "message": str}`;
`children` is `id[]` or a template `{"componentId": id, "path": "/list"}`."""


class Types:
    """Render JSON Schema as compact type text."""

    def __init__(self, p):
        self.p = p

    def ref_name(self, ref):
        return ref.rsplit('/', 1)[-1]

    def render(self, spec, shard, depth=0):
        if not isinstance(spec, dict):
            return 'any'
        if '$ref' in spec:
            name = self.ref_name(spec['$ref'])
            if name in NAMED:
                return NAMED[name]
            target, target_shard = self.p.deref(spec['$ref'], shard)
            return self.render(target, target_shard, depth) if depth < 3 else name
        if 'const' in spec:
            return json.dumps(spec['const'], ensure_ascii=False)
        if 'enum' in spec:
            return '|'.join(json.dumps(v, ensure_ascii=False) for v in spec['enum'])
        for key in ('oneOf', 'anyOf'):
            if key in spec:
                parts = []
                for option in spec[key]:
                    text = self.render(option, shard, depth + 1)
                    if text not in parts:
                        parts.append(text)
                return '|'.join(parts)
        kind = spec.get('type')
        if kind == 'object' and spec.get('properties') and depth < 2:
            required = set(spec.get('required', []))
            fields = ', '.join(name + ('!' if name in required else '') + ': ' +
                               self.render(value, shard, depth + 1)
                               for name, value in spec['properties'].items())
            return '{' + fields + '}'
        if 'allOf' in spec:
            parts = []
            for part in spec['allOf']:
                if not isinstance(part, dict):
                    continue
                # Skip conditional schema rules (if/then/else) that do not define field types.
                if 'if' in part and not any(k in part for k in ('$ref', 'type', 'properties', 'enum', 'const', 'anyOf', 'oneOf')):
                    continue
                rendered = self.render(part, shard, depth + 1)
                if rendered == 'any' and 'allOf' not in part and '$ref' not in part and 'type' not in part:
                    continue
                if rendered and rendered not in parts:
                    parts.append(rendered)
            if parts:
                return ' & '.join(parts)
        if kind == 'array':
            item = self.render(spec.get('items', {}), shard, depth + 1)
            return ('(%s)[]' % item) if '|' in item else item + '[]'
        return {'string': 'str', 'number': 'num', 'integer': 'int', 'boolean': 'bool',
                'object': 'object', 'null': 'null'}.get(kind if isinstance(kind, str) else '', 'any')


def first_sentence(text):
    text = ' '.join(str(text or '').split()).removeprefix('DingTalk extension function. ')
    for stop in ('. ', '; '):
        if stop in text:
            text = text.split(stop, 1)[0]
    text = text.split('**')[0].strip().rstrip('.')
    if len(text) <= 180:
        return text
    cut = text[:180].rsplit(' ', 1)[0].rstrip(',;:')
    return (cut or text[:180]) + '...'


def component_lines(p, types, shard_name):
    shard = p.docs[shard_name]
    lines = []
    for name in sorted(shard.get('components', {})):
        info = p.component_props(name)
        required = set(info['required'])
        fields = []
        for field, (spec, field_shard) in info['props'].items():
            if field in COMMON:
                continue
            note = FIELD_NOTES.get((name, field))
            fields.append(field + ('!' if field in required else '') + ': ' + types.render(spec, field_shard)
                          + (' (%s)' % note if note else ''))
        purpose = first_sentence(shard['components'][name].get('description', ''))
        lines.append('- **%s**: %s  \n  `%s`' % (name, purpose, '; '.join(fields)))
    return lines


def components_markdown(p, route):
    types = Types(p)
    guidance = (
        'Write components as `<a2ui-kebab-name>`. Use the [A2UI extensions](../authoring/a2ui-in-html.md) for bindings and behavior.'
        if route == 'Builder' else
        f'This is a native protocol index. Use the [authoring reference](../authoring.md) for the supported {route} route.'
    )
    out = ['# Components (%d)' % len(p.components), '',
           'Generated from the bundled protocol; do not edit.',
           guidance,
           'Query `explain NAME` for descriptions, defaults and examples.',
           'Every component also accepts `id`, `accessibility`, `metadata`, `weight` and `hover` (`str|{text!: str|{path}}|{content!: id}`).', '', LEGEND]
    for shard_name, title in GROUPS:
        out += ['', '## ' + title, ''] + component_lines(p, types, shard_name)
    return '\n'.join(out) + '\n'


def functions_markdown(p, route):
    types = Types(p)
    out = ['# Functions (%d)' % len(p.functions), '',
           'Generated from the bundled protocol; do not edit.',
           'Write a call as `{"call": NAME, "args": {...}}`; calls nest wherever an argument',
           'has a `~` type and types must match. Host-effect functions are listed for native lookup.',
           ('Host actions are used in an Action and require task authorization.'
            if route == 'Builder' else f'The evaluated {route} route uses a trusted submit event.'), '', LEGEND]
    for shard_name, title in FUNCTION_GROUPS:
        names = sorted(p.docs.get(shard_name, {}).get('functions', {}))
        if not names:
            continue
        out += ['', '## ' + title, '']
        for name in names:
            spec, shard = p.functions[name]
            args = spec.get('properties', {}).get('args', {})
            required = set(args.get('required', []))
            params = ', '.join(arg + ('!' if arg in required else '') + ': ' + types.render(value, shard)
                               for arg, value in args.get('properties', {}).items())
            returns = spec.get('returnType', 'any')
            # A host action writes this result to its result path; a model reads it from there.
            _, marker, block = spec.get('description', '').partition('\n\nResult schema:\n')
            if marker:
                returns = types.render(json.loads(block.strip().strip('`').removeprefix('json')), shard, -2)
            note = FUNCTION_NOTES.get(name) or first_sentence(spec.get('description', ''))
            out.append('- `%s(%s) -> %s` %s' % (name, params, returns, note))
    system = [n for n in p.functions if not any(n in p.docs.get(s, {}).get('functions', {}) for s, _ in FUNCTION_GROUPS)]
    if system:
        out += ['', '## System', '']
        for name in sorted(system):
            spec, _ = p.functions[name]
            out.append('- `%s() -> %s` %s' % (name, spec.get('returnType', 'any'), first_sentence(spec.get('description', ''))))
    return '\n'.join(out) + '\n'


def purpose(description):
    """The use the protocol states for a Token, as one short phrase."""
    return ' '.join(str(description or '').split()).rstrip('.').replace('; used for ', ': ').replace(', used as ', ': ').replace(', used for ', ': ')


def token_rows(items):
    """Rows of Token and use, folding the families whose members differ by one suffix."""
    hues, masks, rows = {}, {}, []
    for item in items:
        name, text = item['name'], item['description'].lower()
        family = re.fullmatch(r'extended_([a-z]+)([016])_color', name)
        mask = re.fullmatch(r'common_(white|black)([1-6])_color', name)
        if family:
            # A new family member or a changed meaning must be restated here, not silently folded.
            if HUE_ROLES[family[2]] not in text:
                raise ValueError('%s no longer describes %s' % (name, HUE_ROLES[family[2]]))
            hues.setdefault(family[1], []).append(family[2])
        elif mask:
            if 'mask' not in text:
                raise ValueError('%s is no longer a mask' % name)
            masks.setdefault(mask[1], []).append(mask[2])
        else:
            rows.append('| `%s` | %s |' % (name, purpose(item['description'])))
    if any(members != ['0', '1', '6'] for members in hues.values()):
        raise ValueError('A hue family changed: %s' % hues)
    for hue, members in masks.items():
        rows.append('| `common_%s1_color` to `common_%s%s_color` | %s overlay, from the strongest down to 5%%; the host theme sets the transparency |'
                    % (hue, hue, members[-1], hue.capitalize()))
    return sorted(hues), rows


def tokens_markdown(p, route, explain, color_guidance):
    colors, sizes, icons = (explain(p, kind)['items'] for kind in ('ColorToken', 'SizeToken', 'IconName'))
    hues, rows = token_rows(colors)
    guidance = [
        'Use CSS variables for theme tokens, such as `color: var(--common_level1_base_color)`.',
        'See [readable text colors](../authoring/a2ui-in-html.md#readable-text-colors) for contrast guidance.',
    ] if route == 'Builder' else [
        ('A Token follows the host theme. Set supported native token fields on nested component objects.'
         if route == 'Tree' else 'A Token follows the host theme. Set supported native token fields in `data-props`.'),
        'Use text tokens for foregrounds and surface tokens for backgrounds. Verify contrast in the target theme.',
    ]
    role_rules = [
        '| CSS | Native field |', '|---|---|',
        '| `color: var(--TOKEN)` | `colorToken` |',
        '| `background: var(--TOKEN)` | `backgroundColorToken` |',
        '| `border: 0.5px solid var(--TOKEN)` | `borderColorToken` |',
        '| `font-size: var(--TOKEN)` | `sizeToken` |',
    ] if route == 'Builder' else [color_guidance]
    out = ['# Design Tokens', '',
           'Generated from the bundled protocol; do not edit.',
           *guidance,
           '', '## Colors (%d)' % len(colors), '',
           '### Role-to-property rules', '', *role_rules, '',
           '### Hue families', '',
           '`extended_HUE0_color` fills an area, `extended_HUE1_color` outlines it and `extended_HUE6_color` emphasizes',
           'text in that color scheme. A same-hue fill and border are a coherent default for one highlighted region; neutral borders are also valid.', '',
           'Hues: %s.' % ', '.join('`%s`' % hue for hue in hues), '',
           '### Others', '', '| Token | Use |', '|---|---|'] + rows
    out += ['', '## Font sizes (%d)' % len(sizes), '', '| Token | Use |', '|---|---|']
    out += ['| `%s` | %s |' % (item['name'], purpose(item['description'])) for item in sizes]
    out += ['', '## Icons (%d)' % len(icons), '',
            'Use a native icon name only on supported component properties.', '',
            ', '.join('`%s` (%s)' % (item['name'], purpose(item['description']).lower()) for item in icons)]
    return '\n'.join(out) + '\n'


def build(p, route, *, explain, color_guidance):
    if route not in ('Tree', 'HTML', 'Builder'):
        raise ValueError('Unknown catalog route: ' + route)
    components = components_markdown(p, route)
    if route != 'HTML':
        components = components.replace('  \n', '<br>\n')
    return {'components.md': components, 'functions.md': functions_markdown(p, route),
            'tokens.md': tokens_markdown(p, route, explain, color_guidance)}
