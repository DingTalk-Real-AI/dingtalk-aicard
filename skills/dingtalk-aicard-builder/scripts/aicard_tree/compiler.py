"""Lower a nested Tree with trusted Field and Action macros."""
import copy

from .core import InputError, canonical, digest_bytes, loads
from .contracts import field_recipe, action_recipe
from .lowering import lower_tree


def source_text(document):
    if not isinstance(document, dict) or not isinstance(document.get('component'), str):
        raise InputError('document must be a nested Tree component object')
    return canonical(document)


def expand(value, changes, host):
    node = copy.deepcopy(value)
    kind = node.get('component')
    if kind == 'Field':
        if set(node) - {'component', 'fieldRef', 'variant'}:
            raise InputError('Field accepts fieldRef and an optional text variant only')
        recipe = field_recipe(host, node.get('fieldRef'))
        if 'variant' in node:
            if recipe['component'] != 'TextField' or node['variant'] not in ('shortText', 'longText'):
                raise InputError('Only text fields accept a text variant')
            if recipe.get('variant') == 'longText' and node['variant'] != 'longText':
                raise InputError('A Field cannot weaken its multiline hint')
            recipe['variant'] = node['variant']
        changes.append({'kind': 'registered-field', 'fieldRef': node['fieldRef']})
    elif kind == 'Action':
        if set(node) - {'component', 'actionRef', 'child', 'label'} or 'child' in node and 'label' in node:
            raise InputError('Action accepts actionRef and either child or label')
        recipe = {'component': 'Button', **action_recipe(host, node.get('actionRef', 'reply.continue'))}
        recipe['child'] = node.get('child', {'component': 'Text', 'text': node.get('label', 'Continue')})
        changes.append({'kind': 'registered-action', 'actionRef': node.get('actionRef', 'reply.continue')})
    else:
        return node
    return recipe


def compile_source(source, host):
    tree = loads(source)
    if not isinstance(tree, dict) or not isinstance(tree.get('component'), str):
        raise InputError('Expected a nested Tree component object')
    changes, source_map = [], {}
    # The closure keeps per-compilation host authority out of global state.
    def expand_node(value, changes):
        return expand(value, changes, host)
    messages, receipt = lower_tree(tree, host, changes, source_map, expand_node)
    receipt.update(route='tree', sourceSha256=digest_bytes(source.encode()),
                   sourceMapSpace='authored-tree')
    return messages, receipt
