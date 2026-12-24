#!/usr/bin/env python3
# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.

"""Static text contrast of an A2UI card, from colors measured on the pinned preview.

Values were measured in light mode on Web SDK 3.34.17-beta.81 by rendering every
color token, Tag theme, Button variant, Icon color, ProgressBar label and Markdown
link once; native clients and dark mode are not measured. Against 556 texts of 30
generated cards, the prediction matched the renderer within 0.15 for 99.3%.
Findings are advice for the author, not protocol errors.

    python3 aicard_contrast.py card.a2ui.json --format json

Uses only the Python standard library and the bundled protocol (through aicard_lint).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

MEASURED_ON = 'Web SDK 3.34.17-beta.81 and 3.34.17-beta.111 (CardHeader), light mode'
DEFAULT_TEXT = (23, 26, 29, 1.0)
LINK = (0, 137, 255, 1.0)
# The native client's plain card background, measured on Mac in light mode. It is darker than the
# preview's white, so common_level2_base_color passes on white (4.6:1) and fails here (4.2:1).
NATIVE_SURFACE = (244, 244, 245, 1.0)
# A Link component draws its text in the brand blue (3.83:1 on white in 30 generated cards).
LINK_COMPONENT = (0, 127, 255, 1.0)
# A primary Button draws blue text on a light gray fill; default and borderless use dark text.
PRIMARY_LABEL, BUTTON_FILL = (0, 95, 255, 1.0), (132, 139, 153, 0.1)
# Rendered value of each color token; tokens the preview does not resolve are absent,
# so the component's literal color applies instead.
TOKENS = {
    'common_level1_base_color': (23, 26, 29, 1.0), 'common_level2_base_color': (23, 26, 29, 0.6),
    'common_level3_base_color': (23, 26, 29, 0.4), 'common_level4_base_color': (23, 26, 29, 0.24),
    'common_stamp_color': (23, 26, 29, 0.03), 'common_link_color': (49, 126, 208, 1.0),
    'common_bg_color': (242, 242, 246, 1.0), 'common_fg_z1_color': (255, 255, 255, 1.0),
    'common_line_light_color': (126, 134, 142, 0.16), 'common_line_hard_color': (126, 134, 142, 0.24),
    'common_red1_color': (255, 82, 25, 1.0), 'common_orange1_color': (255, 146, 0, 1.0),
    'common_green1_color': (0, 176, 66, 1.0), 'common_white1_color': (255, 255, 255, 1.0),
    'common_white2_color': (255, 255, 255, 0.4), 'common_white3_color': (255, 255, 255, 0.28),
    'common_white4_color': (255, 255, 255, 0.16), 'common_white5_color': (255, 255, 255, 0.08),
    'common_black1_color': (0, 0, 0, 1.0), 'common_black2_color': (0, 0, 0, 0.4),
    'common_black3_color': (0, 0, 0, 0.28), 'common_black4_color': (0, 0, 0, 0.18),
    'common_black5_color': (0, 0, 0, 0.08), 'theme_primary3_color': (0, 127, 255, 0.12),
    'theme_primary2_color': (0, 127, 255, 0.48), 'theme_primary_hover_color': (0, 117, 235, 1.0),
    'theme_primary1_color': (0, 127, 255, 1.0), 'theme_primary_press_color': (0, 106, 214, 1.0),
}
# Light-mode extended hues from the SDK token table; all nine 0/1/6 match the Web SDK
# 3.34.17-beta.111 renderer (measured 2026-11-09). 3.34.17-beta.81 and 3.34.18-beta.1 do not
# resolve these tokens and draw the default colors, so counting them flags only real risks.
# Each hue's 6 text fails 4.5:1 on its own 0 tint.
for _hue, _tint, _border, _text in (
        ('blue', (224, 240, 255), (187, 221, 255), (0, 127, 255)),
        ('darkgreen', (224, 242, 242), (187, 227, 227), (0, 149, 149)),
        ('deeppurple', (238, 233, 254), (217, 206, 253), (112, 74, 247)),
        ('green', (224, 244, 230), (187, 231, 200), (0, 165, 50)),
        ('magenta', (253, 229, 236), (250, 196, 212), (233, 35, 93)),
        ('orange', (255, 242, 224), (255, 226, 187), (253, 145, 0)),
        ('purple', (246, 228, 255), (235, 196, 255), (180, 33, 253)),
        ('red', (255, 236, 230), (255, 207, 184), (242, 81, 12)),
        ('yellow', (255, 247, 224), (255, 238, 187), (253, 189, 0))):
    for _step, _rgb in ((0, _tint), (1, _border), (6, _text)):
        TOKENS['extended_%s%d_color' % (_hue, _step)] = _rgb + (1.0,)
# Tag text over its own fill, on a white surface: (theme, variant) -> contrast. Measured again on
# 2026-11-09: Web SDK 3.34.18-beta.1 draws the same; 3.34.17-beta.111 draws black and gray Tags at
# 4.37:1 filled and 4.51:1 hollow, so a fix names the black hollow Tag, readable on all three.
TAGS = {('black', 'filled'): 13.45, ('black', 'hollow'): 17.47, ('gray', 'filled'): 2.41, ('gray', 'hollow'): 2.52,
        ('red', 'filled'): 2.81, ('red', 'hollow'): 3.24, ('orange', 'filled'): 2.03, ('orange', 'hollow'): 2.24,
        ('green', 'filled'): 2.53, ('green', 'hollow'): 2.88, ('blue', 'filled'): 3.29, ('blue', 'hollow'): 3.83}
# Readable light/dark pairs per hue: 4.5:1 or more on white and light tints (measured
# for the light colors); dark colors are computed against #1F1F1F and #2C2C2E only.
# CardHeader title color and header fill per theme, measured on Web SDK 3.34.17-beta.111 in light mode.
# Blue draws an opaque fill; every other theme fills with its title color at 12% opacity.
CARD_HEADERS = {'blue': ((0, 95, 255, 1.0), (230, 239, 255, 1.0))}
for _theme, _rgb in (('red', (242, 81, 12)), ('orange', (253, 145, 0)), ('green', (0, 187, 85)),
                     ('pink', (236, 69, 137)), ('purple', (185, 99, 211)), ('yellow', (244, 200, 0)),
                     ('water', (90, 200, 250)), ('olive', (111, 146, 0))):
    CARD_HEADERS[_theme] = (_rgb + (1.0,), _rgb + (0.12,))
# Legacy cards may send a primary hex; unknown strings fall back to blue.
LEGACY_HEADER_THEMES = {'#0066FF': 'blue', '#00B853': 'green', '#F2510C': 'red', '#FF9200': 'orange'}
READABLE = {'red': '#C62828, #FF8A80', 'orange': '#B25000, #FFB066', 'green': '#0E7A3D, #6FD69A',
            'blue': '#1F5FD1, #8AB4FF', 'neutral': '#5C6066, #A8ADB4'}
HUES = {'red': 'red', 'orange': 'orange', 'yellow': 'orange', 'green': 'green', 'blue': 'blue',
        'primary': 'blue', 'link': 'blue', 'level': 'neutral', 'black': 'neutral', 'gray': 'neutral'}
URL = re.compile(r'https?://|\]\(')
MARKDOWN_CODE = re.compile(r"(?<![`\\])(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)
# Rendered size of each font-size token, for the 3:1 large-text threshold.
SIZE_PIXELS = {'common_tiny_text_style__font_size': 10, 'common_footnote_text_style__font_size': 12,
               'common_body_text_style__font_size': 14, 'common_subhead_text_style__font_size': 15,
               'common_h4_text_style__font_size': 16, 'common_h3_text_style__font_size': 18,
               'common_h2_text_style__font_size': 20, 'common_h1_text_style__font_size': 24,
               'common_largetitle_text_style__font_size': 32, 'common_supertitle_text_style__font_size': 44}


def rgba(value):
    if isinstance(value, tuple):
        return value
    if isinstance(value, dict):
        # A Card's light and dark fill; contrast is measured in light mode.
        value = value.get('light')
    if not isinstance(value, str) or not value.startswith('#'):
        return None
    digits = value[1:]
    if len(digits) not in (3, 4, 6, 8) or not re.fullmatch(r'[0-9a-fA-F]+', digits):
        return None
    if len(digits) in (3, 4):
        digits = ''.join(d * 2 for d in digits)
    if len(digits) == 6:
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4)) + (1.0,)
    if len(digits) == 8:
        # The compiler writes #AARRGGBB for translucent colors.
        return tuple(int(digits[i:i + 2], 16) for i in (2, 4, 6)) + (int(digits[0:2], 16) / 255,)
    return None


def over(top, base):
    return tuple(top[3] * top[i] + (1 - top[3]) * base[i] for i in range(3))


def luminance(rgb):
    channels = [c / 255 for c in rgb]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def ratio(foreground, layers):
    base = (255.0, 255.0, 255.0)
    for layer in layers:
        base = over(layer, base)
    text = over(foreground, base)
    high, low = sorted((luminance(text), luminance(base)), reverse=True)
    return round((high + 0.05) / (low + 0.05), 2)


def paint(component, token_field, literal_field):
    token = component.get(token_field)
    literal = component.get(literal_field)
    if isinstance(literal, dict):
        literal = literal.get('light')
    return (TOKENS.get(token) if isinstance(token, str) else None) or rgba(literal)


def progress_label_visible(component):
    """The public bar label defaults on. Block mode owns its own rendering."""
    if component.get('visible') is False or component.get('showLabel', True) is not True:
        return False
    variant = component.get('variant', 'bar')
    return None if isinstance(variant, dict) else variant == 'bar'


def measurement_gaps(nodes):
    """Identify authored colors whose light-mode paint cannot be predicted."""
    result = []
    for ident, component in nodes.items():
        if component.get('component') == 'CardHeader' and isinstance(component.get('theme'), dict):
            result.append({'id': ident, 'property': 'theme',
                           'reason': 'The CardHeader theme is chosen at runtime; verify the title in the renderer.'})
        if component.get('component') == 'Tag':
            for prop in ('theme', 'variant'):
                if isinstance(component.get(prop), dict):
                    result.append({'id': ident, 'property': prop,
                                   'reason': 'The Tag %s is chosen at runtime; verify contrast in the renderer.' % prop})
        if component.get('component') == 'Button' and isinstance(component.get('variant'), dict):
            result.append({'id': ident, 'property': 'variant',
                           'reason': 'The Button variant is chosen at runtime; verify contrast in the renderer.'})
        pairs = [('backgroundColorToken', 'backgroundColor')]
        if component.get('component') in ('Text', 'Icon'):
            pairs.append(('colorToken', 'customLightColor'))
        for token, literal in pairs:
            if (token in component or literal in component) and paint(component, token, literal) is None:
                result.append({'id': ident, 'property': token if token in component else literal,
                               'reason': 'No measured token or supported light-mode literal; verify this color in the renderer.'})
    return result


def hue(token):
    if not isinstance(token, str):
        return 'neutral'
    return next((v for k, v in HUES.items() if k in token), 'neutral')


def hue_of(component):
    """The hue a component's color belongs to, from its token or its literal color."""
    token = component.get('colorToken')
    if token:
        return hue(token)
    color = rgba(component.get('customLightColor'))
    if not color or max(color[:3]) - min(color[:3]) < 40:
        return 'neutral'
    red, green, blue = color[:3]
    if blue >= red and blue >= green:
        return 'blue'
    if green >= red:
        return 'green'
    return 'orange' if green > 100 else 'red'


def child_slots(protocol, component):
    """Each child reference field of a component: 'id', 'list' or ('items', key)."""
    slots = {}
    for path, kind in protocol.ref_paths(component):
        if len(path) == 1:
            slots[path[0]] = kind
        elif len(path) == 3 and path[1] == '[]':
            slots[path[0]] = ('items', path[2])
    return slots


def pair(hue_name, dialect):
    light, dark = READABLE[hue_name].split(', ')
    return 'light-dark(%s, %s)' % (light, dark) if dialect == 'html' else 'customLightColor %s with customDarkColor %s' % (light, dark)


def check(nodes, protocol, size_pixels=SIZE_PIXELS, dialect='a2ui', surface=None):
    """Return texts whose predicted contrast is below 4.5:1 (3:1 for large text), with a fix.

    dialect selects how the fix is written: 'a2ui' names component fields, 'html' the
    HTML Skill's source syntax. surface is the color under plain text, white when omitted.
    """
    html = dialect == 'html'
    parent = {}
    for ident, component in nodes.items():
        for field, kind in child_slots(protocol, component['component']).items():
            value = component.get(field)
            refs = value if isinstance(value, list) else [value]
            if isinstance(kind, tuple):
                refs = [item.get(kind[1]) for item in value or [] if isinstance(item, dict)]
            for ref in refs:
                if isinstance(ref, str) and ref in nodes:
                    parent[ref] = ident

    def ancestry(ident):
        # A card under review may contain a reference cycle; preflight reports it, this must still end.
        chain, seen = [], {ident}
        while ident in parent and parent[ident] not in seen:
            ident = parent[ident]
            seen.add(ident)
            chain.append(nodes[ident])
        return chain

    def label(button):
        child = nodes.get(button.get('child'), {})
        return child.get('text') if isinstance(child.get('text'), str) else button['id']

    findings = []
    unknown = {item['id'] for item in measurement_gaps(nodes)}
    for ident, component in nodes.items():
        kind = component['component']
        chain = ancestry(ident)
        if ident in unknown or any(c['id'] in unknown for c in chain):
            continue  # An unknown painted layer cannot establish a contrast ratio.
        if any(c['component'] in ('Button', 'Tag') for c in chain):
            continue  # The parent component styles its label.
        layers = [p for p in (paint(c, 'backgroundColorToken', 'backgroundColor') for c in reversed(chain)) if p]
        value = component.get('text')
        # Bound or computed text is still drawn in the component's color.
        text = value if isinstance(value, str) else ('{%s}' % value['path'] if isinstance(value, dict) and 'path' in value
                                                     else '{expression}' if isinstance(value, dict) else '')
        if kind == 'Tag':
            theme, variant = component.get('theme'), component.get('variant', 'filled')
            measured = TAGS.get((theme, variant)) if isinstance(theme, str) and isinstance(variant, str) else None
            if measured is not None and measured < 4.5:
                findings.append({'id': ident, 'text': text, 'contrast': measured, 'threshold': 4.5,
                                 'fix': 'Tag theme "%s" measures %.2f:1. Use %s, or show the status as %s in a '
                                        'readable color such as %s, optionally after an icon of the same color.'
                                        % (theme, measured, 'theme="black" variant="hollow"' if html else 'theme "black", variant "hollow"',
                                           'bold text' if html else 'a bold Text',
                                           pair(hue(theme), dialect))})
            continue
        if kind == 'Button':
            if component.get('variant') == 'primary':
                measured = ratio(PRIMARY_LABEL, layers + [BUTTON_FILL])
                if measured < 4.5:
                    findings.append({'id': ident, 'text': label(component), 'contrast': measured, 'threshold': 4.5,
                                     'fix': 'A primary Button label measures %.2f:1 on this panel. Place the button on the '
                                            'plain card background, or give the panel a lighter fill.' % measured})
            continue
        if kind == 'Icon':
            icon_token = component.get('colorToken')
            foreground = (TOKENS.get(icon_token) if isinstance(icon_token, str) else None) or rgba(component.get('customLightColor')) or DEFAULT_TEXT
            measured = ratio(foreground, layers)
            if measured < 4.5:
                findings.append({'id': ident, 'text': 'icon %s' % component.get('name'), 'contrast': measured, 'threshold': 4.5,
                                 'fix': 'Give the icon %s, or a readable color such as %s.'
                                        % ('var(--common_level1_base_color)' if html else 'colorToken common_level1_base_color',
                                           pair(hue(icon_token), dialect))})
            continue
        if kind == 'Link':
            measured = ratio(LINK_COMPONENT, layers)
            if measured < 4.5:
                findings.append({'id': ident, 'text': text, 'contrast': measured, 'threshold': 4.5,
                                 'fix': 'A Link renders at %.2f:1. Use %s for a link the reader must see.'
                                        % (measured, 'a standalone <a> (it compiles to a Button) instead of <a2ui-link>' if html
                                           else 'a Button with an openUrl action instead of Link')})
            continue
        if kind == 'ProgressBar' and progress_label_visible(component):
            # The built-in percentage label always uses the default dark text color.
            measured = ratio(DEFAULT_TEXT, layers)
            if measured < 4.5:
                findings.append({'id': ident, 'text': 'progress label', 'contrast': measured, 'threshold': 4.5,
                                 'fix': 'The progress percentage is drawn in dark text (%.2f:1 here). %s and show the '
                                        'percentage as your own text, or place the progress bar on a light background.'
                                        % (measured, 'Add data-a2ui-show-label="false"' if html else 'Set showLabel to false')})
            continue
        if kind == 'Markdown':
            content = component.get('content') if isinstance(component.get('content'), str) else ''
            if URL.search(MARKDOWN_CODE.sub("", content)):
                measured = ratio(LINK, layers)
                if measured < 4.5:
                    findings.append({'id': ident, 'text': content[:60], 'contrast': measured, 'threshold': 4.5,
                                     'fix': 'Links inside Markdown render at %.2f:1. Use %s for a link the reader must see.'
                                            % (measured, 'a standalone <a> (it compiles to a Button)' if html
                                               else 'a Button with an openUrl action')})
            continue
        if kind == 'CardHeader':
            theme = component.get('theme', 'blue')
            if not isinstance(theme, str):
                continue  # A bound theme is chosen at runtime.
            theme = LEGACY_HEADER_THEMES.get(theme.upper(), theme if theme in CARD_HEADERS else 'blue')
            title = component.get('title')
            shown = title if isinstance(title, str) else ('{%s}' % title['path'] if isinstance(title, dict) and 'path' in title
                                                          else '{expression}' if isinstance(title, dict) else '')
            if not shown.strip():
                continue
            foreground, fill = CARD_HEADERS[theme]
            measured = ratio(foreground, ([surface] if surface else []) + layers + [fill])
            if measured < 4.5:
                title_fix = 'a bold %s title' % ('<p>' if html else 'Text')
                findings.append({'id': ident, 'text': shown[:60], 'contrast': measured, 'threshold': 4.5,
                                 'fix': ('No CardHeader theme reaches 4.5:1; the default blue draws its title at %.2f:1. '
                                         'Replace the header with %s, or keep it only when a CardHeader is required '
                                         'and repeat a fact the reader must see in body text.' % (measured, title_fix))
                                 if theme == 'blue' else
                                        ('CardHeader theme "%s" draws its title at %.2f:1. Replace the header with %s, '
                                         'or keep the default blue theme (4.45:1) when a CardHeader is required, and '
                                         'repeat a fact the reader must see in body text.' % (theme, measured, title_fix))})
            continue
        if kind == 'CollapsiblePanel':
            title = component.get('title')
            if isinstance(title, str) and title.strip():
                # The title is drawn in the secondary text color over whatever panel holds it.
                measured = ratio(TOKENS['common_level2_base_color'], layers)
                if measured < 4.5:
                    findings.append({'id': ident, 'text': title[:60], 'contrast': measured, 'threshold': 4.5,
                                     'fix': 'A CollapsiblePanel title uses the secondary text color, %.2f:1 on this '
                                            'panel. Place the collapsible section on the plain card background.' % measured})
            continue
        if kind != 'Text' or not text.strip():
            continue
        token = component.get('colorToken')
        literal = rgba(component.get('customLightColor'))
        foreground = LINK if isinstance(value, str) and URL.search(text) else (TOKENS.get(token) if isinstance(token, str) else None) or literal or DEFAULT_TEXT
        size_token = component.get('sizeToken')
        pixels = size_pixels.get(size_token, 14) if isinstance(size_token, str) else 14
        threshold = 3.0 if pixels >= 24 or pixels >= 18.66 and component.get('bold') is True else 4.5
        # Only text colors were measured on the native surface; controls keep their preview measurement.
        layers = ([surface] if surface else []) + layers
        measured = ratio(foreground, layers)
        if measured >= threshold:
            continue
        if isinstance(value, str) and URL.search(text):
            fix = ('A URL in text renders as a %.2f:1 link. Use %s for it, or show a label instead.'
                   % (measured, 'a standalone <a>' if html else 'a Button with an openUrl action'))
        elif isinstance(token, str) and token in TOKENS and literal and ratio(literal, layers) >= threshold:
            fix = ('Token %s renders at %.2f:1, but its literal fallback reaches %.2f:1. %s'
                   % (token, measured, ratio(literal, layers),
                      'Write the literal instead, as light-dark(%s, <dark color>).' % component['customLightColor'] if html
                      else 'Remove colorToken and keep customLightColor %s, adding a customDarkColor.' % component['customLightColor']))
        else:
            fix = ('Use %s on this background, or a readable color such as %s.'
                   % ('var(--common_level1_base_color)' if html else 'colorToken common_level1_base_color', pair(hue(token), dialect)))
        findings.append({'id': ident, 'text': text[:60], 'contrast': measured, 'threshold': threshold, 'fix': fix})
    return findings


def final_components(messages):
    """Component snapshot after every message, in order."""
    nodes = {}
    for message in messages if isinstance(messages, list) else []:
        body = message.get('createSurface') or {}
        for component in body.get('components', []) if isinstance(body, dict) else []:
            nodes[component['id']] = component
        for component in (message.get('updateComponents') or {}).get('components', []):
            nodes[component['id']] = component
    return nodes


def active_components(messages):
    """Resolve final component identities independently for each live surface."""
    surfaces = {}
    for item in messages if isinstance(messages, list) else []:
        if 'deleteSurface' in item:
            surfaces.pop(item['deleteSurface'].get('surfaceId'), None)
        for op in ('createSurface', 'updateComponents'):
            body = item.get(op)
            if isinstance(body, dict):
                surfaces.setdefault(body.get('surfaceId'), []).append({op: body})
    for surface_id, frames in surfaces.items():
        yield surface_id, final_components(frames)


def measure(messages, protocol, surface=None, *, inspect_surface=None):
    findings, unmeasured = [], []
    for surface_id, nodes in active_components(messages):
        if inspect_surface is not None:
            inspect_surface(surface_id, nodes)
        for results, entries in ((findings, check(nodes, protocol, surface=surface)),
                                 (unmeasured, measurement_gaps(nodes))):
            results.extend({**entry, 'surfaceId': surface_id} for entry in entries)
    return findings, unmeasured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('file', help='A2UI JSON message array')
    parser.add_argument('--format', choices=['text', 'json'], default='text')
    args = parser.parse_args(argv)
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    from aicard_lint import PROTOCOL_DIR, Protocol
    with open(args.file, encoding='utf-8') as handle:
        messages = json.load(handle)
    findings, unmeasured = measure(messages, Protocol(PROTOCOL_DIR))
    if args.format == 'json':
        print(json.dumps({'measuredOn': MEASURED_ON, 'findings': findings, 'unmeasured': unmeasured}, ensure_ascii=False, indent=2))
    else:
        for item in findings:
            print('%s (%s): %.2f:1 < %.1f:1. %s' % (item['id'], item['text'], item['contrast'], item['threshold'], item['fix']))
        for item in unmeasured:
            print('%s/%s: %s' % (item['id'], item['property'], item['reason']))
        print('%d contrast finding(s), %d unmeasured color(s); measured on %s.' % (len(findings), len(unmeasured), MEASURED_ON))
    return 1 if findings or unmeasured else 0


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(main())
