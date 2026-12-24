"""Build nested Tree guidance from package-local native contracts."""
import json

from . import PROFILE, VERSION
from .contracts import COMPONENTS, INPUTS, LIMIT, LIST, MAX_COMPONENT_DEPTH, SINGLE
from .envelope import MAX_FIELDS, TYPES
from .guidance_common import COMMON, SHARED_FIDELITY_RULES, COLOR_GUIDANCE, native_bundle
from .layout_fidelity import QUALIFIED_CURRENCIES
from .limits import MAX_JSON_DEPTH, MAX_SOURCE_BYTES

TREE = '''Return one JSON object with fields, optional hints and document. document is a nested component object, never a JSON string, HTML, flat array, ID dictionary or native message envelope.
Declare all editable fields from the request with type, label and initial. Types are string, integer, date, boolean and choice[]. Use ISO dates or an empty draft, safe integers, boolean values and array choices. Options are {label,value}. Use choice[] with maxItems:1 for a single selection. Apply required, minimum, maximum, minItems and maxItems only where supported. The trusted host fieldRules are authoritative. Use hints.<field>.multiline:true for multiline text.
Use nested children arrays for Column, Row, List and CollapsiblePanel. Card and Button use a nested child. A nonempty children alias is accepted for these single slots, wrapping multiple children in a Column with a normalization receipt. Tabs uses tabs:[{title,child:<nested component>}]. Nested string leaves become Text. The root must always be a component object.
Use {component:"Field",fieldRef:"name"} for each declared input, exactly once. A text Field may use variant:"longText"; it cannot weaken a multiline hint. Place {component:"Action",actionRef:"reply.continue",label:"Review draft"} exactly once for forms. Action may instead contain a nested child. The macro resolves to the actual host event with its fixed context and current /form/<field> values; do not invent an event, checks or effect. The compiler owns every native ID and child reference.
Use only the components and slots listed in the effective profile below. Field/Action are authoring macros. CardHeader may have a nested trailing component; do not add image URLs. Icon accepts a registered offline name, literal or host-bound. Stack uses a nested base child and optional overlays:[{position,child:<nested component>}]. Stack background tokens follow the same color role check as Row/Column/Card.
Use native properties with their exact types; unsupported properties, malformed values and unknown bindings fail without publishing a card. Static List has literal nested children. ProgressBar.value is a percentage. Preserve explicit Row/Column direction and do not infer direction from gap.
Display-only output has fields:{} and no inputs or actions. For a new display card, read trusted currentValues at /data/<name> with correctly typed display bindings or formatters. Do not import or mutate an existing card. Return the complete envelope without Markdown fences.'''


KEYED_SYNTAX = 'keyed nested object'
KEYED_INSTRUCTIONS = (
    'Tree document must be a nested component object. Dynamic children use {componentId:<nested component>,path:"/rows"}; relative bindings and @index refer to that item.',
    'Use authoringContext.fieldRecipes for explicitly typed fields. Copy control and add a persistent key. Attach recipe checks to the appropriate submit control. Preserve bindings and exact action grants; never infer date or numeric semantics from an empty value.',
)


def keyed_example():
    return {'component': 'Column', 'key': 'body', 'children': [
        {'component': 'Text', 'key': 'title', 'text': 'Service update'}]}


def capabilities():
    return {
        'profile': PROFILE, 'skillVersion': VERSION,
        'nativeComponents': sorted(COMPONENTS),
        'editableNativeComponents': sorted(INPUTS),
        'sourceMacros': {'Field': sorted(TYPES), 'Action': 'reply.continue'},
        'nestedSlots': {**{name: ['children[]'] for name in sorted(LIST)},
                        **{name: ['child'] for name in sorted(SINGLE)},
                        'Tabs': ['tabs[].child'], 'Stack': ['child', 'overlays[].child'],
                        'CardHeader': ['trailing']},
        'limits': {'components': LIMIT, 'componentDepthEdges': MAX_COMPONENT_DEPTH,
                   'jsonDepth': MAX_JSON_DEPTH, 'inputBytes': MAX_SOURCE_BYTES,
                   'nativeBytes': MAX_SOURCE_BYTES, 'editableFields': MAX_FIELDS, 'submitButtons': 1},
        'lifecycle': ['new-card', 'fresh-follow-up'],
        'directA2UI': ['native-template-reuse', 'image-reconstruction', 'existing-card-edit',
                      'delta-update', 'streaming', 'dynamic-children', 'external-media',
                      'bound-markdown', 'navigation', 'text-click-effects', 'multiple-actions',
                      'unregistered-inputs', 'disabled-inputs'],
    }


def guide(host, request):
    return '\n\n'.join((
        TREE, COMMON, SHARED_FIDELITY_RULES, COLOR_GUIDANCE,
        'Effective Tree profile:\n' + json.dumps(capabilities(), ensure_ascii=False),
        'Qualified currency codes: ' + ', '.join(sorted(QUALIFIED_CURRENCIES)),
        'Trusted host:\n' + json.dumps(host, ensure_ascii=False),
        'User request:\n' + request,
        'Display scaffold (replace the sample content):\n'
        '{"fields":{},"document":{"component":"Column","children":[{"component":"Text","text":"Service update"}]}}',
        'Table uses data.meta and data.data. Each meta entry has colKey, colName and a display type (text, tag or string).',
        'Chart data holds type and data, for example {"data":{"type":"histogram","data":[{"x":"Example A","y":12}]}}.',
        'Resolve every $ref against referencedDefinitions in this self-contained native contract bundle.\n'
        + json.dumps(native_bundle(), ensure_ascii=False, separators=(',', ':')),
    )) + '\n'
