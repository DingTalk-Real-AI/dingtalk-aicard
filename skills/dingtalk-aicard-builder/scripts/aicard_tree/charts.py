"""Preserve chart data while lowering explicit translator aliases."""
import copy

from .core import InputError

CHART_TYPES = {'line': 'lineChart', 'bar': 'histogram', 'pie': 'pieChart'}


def normalize_charts(messages):
    """Only inline Chart data; never rewrite a shared model or a dynamic binding."""
    result = copy.deepcopy(messages)
    changes = []
    for mi, message in enumerate(result):
        operation = 'createSurface' if 'createSurface' in message else 'updateComponents'
        for ci, component in enumerate(message.get(operation, {}).get('components', [])):
            if component.get('component') != 'Chart':
                continue
            ratio = component.get('aspectRatio')
            height = component.get('height', 0)
            if ratio is not None and ratio not in ('1:1', '2:1', '4:3', '16:9'):
                raise InputError('Chart.aspectRatio is outside the qualified translator contract')
            if type(height) not in (int, float) or not 0 <= height < float('inf'):
                raise InputError('Chart.height must be a finite non-negative number')
            if height > 0 and ratio is not None:
                raise InputError('Chart.height and aspectRatio conflict; choose one explicitly')
            data = component.get('data')
            if not isinstance(data, dict):
                raise InputError('Chart.data must be an object or a data binding')
            if 'path' in data or 'call' in data:
                if 'type' in data:
                    raise InputError('Chart data binding conflicts with an inline type')
                # Runtime data ownership stays with the host; do not evaluate bindings.
                continue
            # Native series are validated by the protocol validator, outside the alias dialect.
            if 'series' in data and 'type' not in data:
                continue
            kind = data.get('type')
            # Preserve the native legacy dialect, including client-registered
            # names. Schema validation owns its payload and preflight reports
            # unverified series. Only translate explicitly documented aliases.
            if not isinstance(kind, str) or not kind.strip():
                raise InputError('Chart.data requires a native series or explicit nonempty type')
            if kind in CHART_TYPES:
                data['type'] = CHART_TYPES[kind]
                changes.append({'kind': 'explicit-chart-type-alias', 'componentId': component.get('id'),
                                'pointer': f'/{mi}/{operation}/components/{ci}/data/type',
                                'before': kind, 'after': data['type']})
    return result, changes
