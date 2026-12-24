"""Assemble an editable keyed form from validated host recipes and author copy."""
from copy import deepcopy

from .core import InputError, digest
from .identity import Identity
from .keyed_layout import LAYOUT


def starter_layout(context, descriptor, presentation):
    if (not isinstance(presentation, dict)
            or set(presentation) - {'title', 'description', 'submitLabel'}
            or not isinstance(presentation.get('submitLabel'), str)
            or not presentation['submitLabel'].strip()
            or any(not isinstance(v, str) or len(v) > 4096 for v in presentation.values())):
        raise InputError('Starter presentation requires submitLabel and optional title/description strings, at most 4096 characters each')
    form = descriptor['policy'].get('form', {})
    if len(form.get('submissions', {})) != 1 or not context['fieldRecipes']:
        raise InputError('Starter layout requires declared fields and exactly one granted form submission; use custom keyed layout otherwise')
    actions = [r['control'] for r in context['actionRecipes']
               if Identity({}).allocate(r['control']['key'], 'Button') in form['submissions']]
    if len(actions) != 1:
        raise InputError('Starter layout requires one selected form submission recipe')
    button = deepcopy(actions[0])
    button['child']['text'] = presentation['submitLabel']
    used = {button['key'], button['child']['key']}

    def key(role):
        candidate = 'starter-' + role
        while candidate in used:
            candidate = 'starter-' + digest(candidate)[:24]
        used.add(candidate)
        return candidate

    children = []
    for name in ('title', 'description'):
        if presentation.get(name):
            children.append({'component': 'Text', 'key': key(name), 'text': presentation[name],
                             **({'bold': True} if name == 'title' else {})})
    for recipe in context['fieldRecipes']:
        control = deepcopy(recipe['control'])
        stable = digest(recipe['path'])[:24]
        control['key'] = key('field-' + stable)
        if control['component'] in {'NumberInput', 'Switch', 'ChoicePicker', 'DateTimeInput'}:
            children.append({'component': 'Column', 'key': key('group-' + stable), 'gap': 6,
                             'children': [{'component': 'Text', 'key': key('label-' + stable),
                                           'text': recipe['semantics']['label']}, control]})
        else:
            children.append(control)
    children.append(button)
    return {'schema': LAYOUT, 'document': {'component': 'Column', 'key': key('body'),
                                           'gap': 12, 'children': children}}
