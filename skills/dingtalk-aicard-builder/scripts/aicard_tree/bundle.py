"""Self-contained prompt schema constraints without verbose documentation prose."""
import json
from pathlib import Path

from .core import digest

ANNOTATIONS = {'description', 'examples', '$comment', 'title'}
SCHEMA_MAPS = {'properties', '$defs', 'definitions', 'patternProperties', 'dependentSchemas'}


def local_references(bundle):
    """Shorten reference identifiers without changing any schema constraints."""
    definitions = bundle['referencedDefinitions']
    leaves = [uri.rsplit('/', 1)[-1] for uri in definitions]
    aliases = {}
    for uri in sorted(definitions):
        leaf = uri.rsplit('/', 1)[-1]
        name = leaf if leaves.count(leaf) == 1 else uri.split('#', 1)[0].removesuffix('.json') + '_' + leaf
        if name in aliases.values():
            raise ValueError('Ambiguous local contract reference: ' + name)
        aliases[uri] = name

    def rewrite(value):
        if isinstance(value, list):
            return [rewrite(item) for item in value]
        if not isinstance(value, dict):
            return value
        return {key: ('#/referencedDefinitions/' + aliases[child].replace('~', '~0').replace('/', '~1')
                      if key == '$ref' else rewrite(child)) for key, child in value.items()}

    return {'components': rewrite(bundle['components']),
            'referencedDefinitions': {aliases[uri]: rewrite(value) for uri, value in definitions.items()}}


def contract_bundle(contracts, root, *, local=False):
    root = Path(root).resolve()
    documents, origins = {}, {}
    for path in sorted(root.glob('catalog-components-*.json')):
        documents[path.name] = json.loads(path.read_text(encoding='utf-8'))
        origins.update({name: path.name for name in documents[path.name].get('components', {})})
    pending, definitions = [], {}

    def compact(value, origin, mapping=False):
        if isinstance(value, list):
            return [compact(item, origin) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, child in value.items():
            if not mapping and key in ANNOTATIONS:
                continue
            if key == '$ref':
                file, sep, pointer = child.partition('#')
                path = (root / (file or origin)).resolve()
                if path.parent != root or not sep or not pointer.startswith('/'):
                    raise ValueError('Unsupported contract reference: ' + child)
                uri = path.name + '#' + pointer
                pending.append(uri)
                result[key] = uri
            else:
                result[key] = compact(child, origin, key in SCHEMA_MAPS)
        # Only bare string constants are compacted. Repeated oneOf constants
        # are deliberately excluded because duplicate branches change validity.
        for keyword in ('anyOf', 'oneOf'):
            branches = result.get(keyword)
            if not (isinstance(branches, list) and branches and
                    all(isinstance(branch, dict) and set(branch) == {'const'}
                        and isinstance(branch['const'], str) for branch in branches)):
                continue
            values = [branch['const'] for branch in branches]
            if keyword == 'oneOf' and len(set(values)) != len(values):
                continue
            if 'enum' in result and (not all(isinstance(v, str) for v in result['enum'])
                                     or set(result['enum']) != set(values)):
                continue
            result['enum'] = list(dict.fromkeys(values))
            del result[keyword]
        return result

    components = {name: compact(schema, origins[name]) for name, schema in contracts.items()}
    while pending:
        uri = pending.pop()
        if uri in definitions:
            continue
        name, pointer = uri.split('#', 1)
        if name not in documents:
            documents[name] = json.loads((root / name).read_text(encoding='utf-8'))
        node = documents[name]
        for part in pointer[1:].split('/'):
            node = node[part.replace('~1', '/').replace('~0', '~')]
        definitions[uri] = compact(node, name)
    result = {'components': components, 'referencedDefinitions': definitions}
    if local:
        result = local_references(result)
    return result, digest(result)
