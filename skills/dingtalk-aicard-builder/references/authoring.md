# Author keyed Tree cards

Use `aicard-keyed-layout/v1` for new work. The older `fields`/`hints` envelope,
Field/Action macros and `interactive` host belong only to
[evaluated-v1 compatibility](legacy-authoring.md). Native syntax coverage is not
permission to execute an action or evidence of client support.

## Contents

- [Entry flow and source](#entry-flow-and-source)
- [Choose creation trust](#choose-creation-trust)
- [Offline author drafts](#offline-author-drafts)
- [Trusted host authoring](#trusted-host-authoring)
- [Prepare authoring grant](#prepare-authoring-grant)
- [Typed data and rendered text](#typed-data-and-rendered-text)
- [Payload size](#payload-size)
- [Color roles and quality](#color-roles-and-quality)
- [Lookup and lint scope](#lookup-and-lint-scope)
- [Existing cards and remaining boundaries](#existing-cards-and-remaining-boundaries)

## Entry flow and source

Use Python 3.10+ with the pinned [validator dependencies](../scripts/requirements.txt).
SKILL is the loaded directory. Report missing dependencies and stop affected steps. Only when the user explicitly requests Python validation dependencies, run `"$PY" -IB "$SKILL/scripts/setup_env.py"` in a writable task directory. Confirm ready=true and reuse the returned pythonExecutable.

Offline compilation does
not require DWS, Node or a sibling Skill.

For image reconstruction, first read [Image reconstruction](design.md#image-reconstruction).
Identify interface regions versus assets, retain readable facts and known
interactions, and compare with the reference before handoff. A pictured button
is not an event grant. Do not flatten an interface into a screenshot or invent
missing business behavior.

Request one `guide-keyed --format compact` for the components and functions you
plan to use. The compact guide defaults to Column, Row, Text and Markdown. Use
`discover` if you need another component name and `explain` for a particular
property or function. Use `--format full` with explicit selections when you
need the complete schemas and their dependencies.

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" guide-keyed --request "Draft the service update" --format compact --component Column --component Text
python3 -I "$SKILL/scripts/tree_aicard.py" compile-keyed --input layout.json --out compiled --strict-quality
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file compiled/card.a2ui.json --preflight new-card
```

Write one nested document with persistent semantic keys:

```json
{
  "schema": "aicard-keyed-layout/v1",
  "document": {
    "component": "Column",
    "key": "body",
    "gap": 12,
    "children": [
      {"component": "Text", "key": "title", "text": "Service update", "bold": true, "colorToken": "common_level1_base_color"},
      {"component": "Text", "key": "window", "text": "Maintenance starts at 18:00.", "colorToken": "common_level1_base_color"}
    ]
  }
}
```

Use native slot names: `children` on containers, `child` on Card/Button,
`tabs[].child` on Tabs, `trailing` on CardHeader, and `child`/`overlays[].child`
on Stack. Dynamic children use `{"componentId": <nested component>, "path": "/rows"}`
at a supported slot. Relative paths and `@index` refer to its template item.
Query the selected contract for exact shapes. Do not embed raw native IDs or
wire records in the keyed source. Keep keys when siblings move or reorder;
host-managed creation requires a key on every component.

## Choose creation trust

| Mode | Inputs | Authority and output |
|---|---|---|
| Restricted offline draft, default | `--input`, optional `--data` | Host-free display data; no inferred action/resource/control grants. Writes card, source and report; no delivery session |
| Explicit offline author draft | `--input --trust author`, optional `--data` | Infers a local policy from authored placements and initial data. Also writes `author-policy.json`; never establishes trusted delivery |
| Host-managed candidate | `--input --host creation.json` | Independently supplied ownership, exact grants, target and session. Writes an unacknowledged candidate or pending creation; host confirms application |

`--trust author` and `--host` are mutually exclusive. `--data data.json` is an
initial data-model object for either offline mode, not a host descriptor. With
`--host`, put initial values in its `dataModel`; do not combine it with `--data`.
The default restricted mode remains unchanged: editable/host controls, media,
resource fields and computed Markdown require the explicit author mode or an
appropriate trusted host. Do not silently switch trust modes after a rejection.

Use --create with a new offline surfaceId to preserve an explicit document identity.
For desktop overlays, nest the keyed panel inside hover.content. A tooltip may
instead use hover.text. Component IDs belong to the compiled representation.
Use an independent panel per placement. Never reuse an owned child or create a cycle.

## Offline author drafts

Use explicit author trust when the task calls for a standalone draft with
dynamic Markdown, template exercises, controls, known actions or exact HTTPS resources without a creation host:

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" compile-keyed --input layout.json --data data.json --trust author --out author-draft --strict-quality
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file author-draft/card.a2ui.json --preflight new-card
```

Place native controls and known action values directly in the keyed document.
Provide valid typed initial bindings in `data.json`. Author inference records
exact action-placement hashes, exact HTTPS resources, user-owned writeback
paths, authorized host-control placements and host-owned `resultPath` values.
It does not invent tenant, target, business identity or a real session. Resource
grants are exact URLs, not an origin or prefix allow-list; `http:` and `data:`
are not granted.

Inspect `author-policy.json` alongside `card.a2ui.json`, `source.json` and
`report.json`. The report identifies `mode: offline-draft`, `trust: author`,
`acknowledged: false` and `clientVerified: false`. Compilation PASS means the
local checks accepted a draft, not that a business application approved its
policy. Do not import this inferred policy as delivery authority or claim a
callback, resource fetch or host action ran.

Author mode infers relative writable controls only for concrete template rows
with unique, nonempty string `id` values. It records fixed row order and exact
user-owned value paths. Missing or duplicate identities fail; row reordering
cannot transfer a draft to another item.

Author mode retains effect checks and infers exact host-result Text grants from
mounted approved producers. Finite modal IDs include the empty cancellation
result and are checked exhaustively. Arbitrary prompt Text is an offline expression
with unqualified link effects, not delivery authority. Other resource bindings
remain server-owned; `openChat` requires a fixed granted destination. HTTP is never
inferred, and embedded dynamic containers are not a workaround.
Changing the initial model or authored actions/resources requires recompilation;
real delivery needs independently approved host inputs and separate acceptance.

## Trusted host authoring

For host-managed bindings or effects, obtain `creation.json` and an explicit
`selection.json` from the trusted application. Pass both to the guide, but only
the creation descriptor to compilation:

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" guide-keyed --request "Collect notes" --component Column --component TextField --component Button --component Text --host creation.json --context selection.json
python3 -I "$SKILL/scripts/tree_aicard.py" compile-keyed --input layout.json --host creation.json --out candidate --strict-quality
```

The descriptor contains `sessionRef`, `target`, `policy`, `create`, `dataModel`
and optional `modelReadablePaths`/`fieldSemantics`. Policy grants ownership,
exact action placements, resources and control/result paths. The selection
contains only `bindings`, `actions`, `controls`, `rowControls`, `resources` and `attachments`;
its entries must already be authorized. The guide exposes selected shareable
facts and recipes, not the full target, identity or session. Keep host files and
full session/model state outside model authoring context.

Use `authoringContext.fieldRecipes` for typed native controls and
`authoringContext.actionRecipes` for exact granted Buttons. Preserve the
placement key and action. A trusted caller may pass `--apply-submit-checks`
with `--host` and omit the `checks` property. The compiler derives checks for
the exact registered Button and records the change in `appliedSubmitChecks`.
The session stores the resulting layout, and `source.json` keeps the authored
input. Other callers copy the exact checks as JSON values, including their
regular expression escaping. The host must still authenticate the actor,
instance and callback, deduplicate submissions, and validate current form policy
before business execution. The guide itself grants nothing. See the
[trusted authoring context contract](lifecycle.md#trusted-authoring-context)
for richer manual descriptors and callback admission.

## Prepare authoring grant

`prepare-authoring` transforms an author declaration and application-issued
scoped grants into `creation.json` and `selection.json`. It supports up to 20
fields of types `string`, `integer`, `date`, `boolean` and `choice[]`, multiple
submissions, exact actions/resources, picker/upload placements and host-owned
result bindings. Permissions come only from the trusted grant, not the author
declaration. Author mode is an alternative for standalone drafts, not a solution
for missing trusted grants.

For a local mock application, the trusted grant can look like this:

```json
{
  "schema": "aicard-authoring-grant/v1",
  "sessionRef": "example-session",
  "target": {
    "profile": "DT_A2UI_V1",
    "tenant": "example-tenant",
    "target": "example-card",
    "bizId": "example-biz",
    "surfaceId": "example-surface",
    "runtime": "web-record-v1"
  },
  "create": {
    "surfaceId": "example-surface",
    "catalogId": "https://dingtalk.com/card/a2ui/catalogs/public/catalog.json"
  },
  "submit": {
    "key": "submit",
    "eventName": "draft.submit",
    "context": {"draftId": "example-draft"}
  }
}
```

The declaration supplies field names, types, labels and initial values:

```json
{
  "schema": "aicard-authoring-declaration/v1",
  "fields": {"notes": {"type": "string", "label": "Notes", "initial": "", "required": true}}
}
```

Save these as `grant.json` and `declaration.json`, then derive the two inputs:

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" prepare-authoring --declaration declaration.json --grant grant.json --out prepared
python3 -I "$SKILL/scripts/tree_aicard.py" guide-keyed --request "Collect notes" --format compact --component Column --component TextField --component Button --component Text --host prepared/creation.json --context prepared/selection.json
python3 -I "$SKILL/scripts/tree_aicard.py" compile-keyed --input layout.json --host prepared/creation.json --out candidate --strict-quality
```

With `--compact-guide`, the prepare command also writes `prepared/guide.json`.
Set `--component` or `--function` on that command when the card needs specific
contracts. The guide includes the controls derived from the declared fields
and the selected authorized actions.

`create.surfaceId` and `target.surfaceId` must match. Omit `submit` for a
display-only declaration with empty `fields`. Fields bind to `/form/NAME` and
optional declaration `data` to `/data`. Preserve explicit valid initials,
including `0`, `false`, `""` and `[]`; field names cannot replace fixed submit
context. Constraints are `required`, `minimum`, `maximum`, `minItems`, `maxItems`
and choice `options`. Single-choice selections still use arrays.

To register trusted field definitions independently of author inference, add
`fieldContracts` to the grant, keyed by field name, without `initial`:

```json
{"notes": {"type": "string", "label": "Notes", "required": true}}
```

Each declared field must match that registry; its declaration supplies `initial`.
The receipt identifies `fieldContractSource` as `trusted-grant` or
`author-declaration`. For declaration-only preparation, the application must
approve the generated field contract before treating it as trusted.

For multiple Buttons, replace `submit` with `submissions`, a list of
`{key,eventName,context?,fields?}`. `fields` names the declared fields projected
by that action; omitted means all fields, and `[]` is a non-submitting action
such as Cancel. Every declared field must be covered by at least one submission.
Checks and callback admission use only each submission's registered fields.
Do not combine `submit` and `submissions`.

Additional trusted lists are bounded to 128 entries each:

- `actions`: exact `{key,component,propertyPath,value,root?}` placements. Use
  `['action']` for an event. For a Button host function, either copy the native
  action shape, `propertyPath:['action']` with `value:{"functionCall":{...}}`,
  or use `['action','functionCall']` with the call object; both produce the same
  grant. Keys, arguments and placement hashes remain enforced at compilation.
  An `openUrl` grant with a literal URL also grants that exact URL as a
  resource, so it needs no separate `resources` entry; it must still be a
  credential-free HTTPS URL.
  Example:
  `{"key":"open","component":"Button","propertyPath":["action"],"value":{"functionCall":{"call":"openUrl","args":{"url":"https://example.com/report"}}}}`.
- `controls`: `{key,component,root?}` for UserPicker, ConversationPicker or
  ImageUpload. These do not infer their value bindings or business callbacks.
- `resources`: exact credential-free HTTPS URLs; `attachments`: exact literal
  filenames; `catalogs`: additional native catalog identifiers.
- `bindings`: `{path,owner,initial?,readable?,readablePaths?}`. Owners are `server`,
  `user` or `host`; non-host bindings require explicit initial values. Paths cannot
  overlap declaration data, fields, one another or `/card/flowStatus`. Initial
  values require object parents and literal, prototype-safe data. `readable:true`
  selects the binding itself; `readablePaths` selects at most 128 distinct scalar
  leaves or scalar arrays within its owned subtree. For a host result, grant
  ownership of the full writeback path and expose only the required leaf, for example
  `{"path":"/ui/result","owner":"host","readablePaths":["/ui/result/data/text"]}`.
  Missing host results are permitted without an initial value.

- `httpResources`: exact `{key,component,propertyPath,url,root?}` exceptions for
  credential-free HTTP URLs. Their policy form uses `id` instead of key/component.
  Literals, resolved bindings, Markdown/Text links and action destinations must
  match the exact component and property path. An HTTP `openUrl` action needs its
  own exception at `['action','functionCall','args','url']`.
- `hostResultText`: `{key,component:'Text',path,action,values?,root?}`, where `action`
  is the approved producer's exact SHA-256 placement digest. Select the host-owned
  result leaf with `readable:true`, and mount the producer's native
  `metadata.extensions.dt_actionBindingsV1` result path. Whole objects and undeclared
  fields fail. Finite modal values must include all approved IDs and `''` for cancel;
  status values must cover every declared status. Arbitrary prompt values stay
  runtime-unqualified and need an independently trusted, source-bound adapter's
  result admission and link authorization before delivery.

Result display grants preserve host ownership; they do not change user drafts or
execute callbacks. The guide exposes only selected facts, and compilation rechecks
policy without inventing identity, application permissions or client acceptance.

## Typed data and rendered text

`Text.text` accepts finite numeric bindings, including row-relative bindings,
and numeric-returning expressions. Numeric literals remain Schema-invalid;
booleans, containers and nonfinite bound numbers are not numeric Text. Preserve
the binding and data types rather than coercing the model:

```json
{"component":"Text","key":"count","text":{"path":"/data/count"},"colorToken":"common_level1_base_color"}
```

Other string-valued properties require strings; use `formatNumber` when needed.
Numeric controls still require numbers, not formatted strings. ChoicePicker selections use arrays,
even for single selection; use `[]`, not `""`, for an empty draft. Type diagnostics
identify the expected and actual JSON types. Do not infer date/number semantics
from an initial value alone.

Text may auto-link displayed strings. Strict effect validation checks
`formatCurrency.currency`, `formatDate.format`, and every `pluralize` output
branch as possible rendered text, not all computation inputs as text. For
`objectGet`/`arrayGet` with a bound container and literal key/index, it checks the
selected member; otherwise it conservatively scans the possible output
container. Output-bearing bound strings must be server-owned unless a matching
host-result Text grant preserves host ownership. Every finite possible rendered
URL needs an exact HTTPS resource grant or scoped HTTP exception. Date formats must be literal or resolved
bound strings; formats that can construct links from quoted fragments are rejected
rather than treating the format pattern as the final URL. Literal containers are
scanned; containers containing embedded dynamic expressions are rejected. These checks
do not execute functions or prove their target-client formatting.

## Payload size

- Keep the Tree and its data model as small as the requested layout and behavior
  allow. Remove redundant wrappers, decorative repeats, unused data, and
  properties that merely repeat documented defaults. Check the effect of
  explicit values such as `padding: 0` before removing them.
- Use one [dynamic child template](#entry-flow-and-source) for a repeated layout
  when the slot and target support it. Keep persistent keys on distinct
  placements and preserve data used by bindings and actions. Use approved HTTPS
  assets for media.
- For large collections, use an approved summary with a real details entry or
  load more on demand when the host supports it. Collapsed sections and local
  pagination still carry embedded data. Keep required facts and interactions
  accessible. For edits, use the [keyed lifecycle](lifecycle.md) to emit the
  smallest valid data and component changes under the host's write policy.
- Measure UTF-8 bytes on the compiled `card.a2ui.json` with `wc -c`, and measure
  the actual serialized request when the transport adds an encoding layer.
  Compare revisions using the same data and serialization. Remove unexplained
  growth and check the largest realistic case against known host limits. Record
  the case and byte count. Keep the compiled message array valid.

## Color roles and quality

For new Tree cards and explicit style changes, choose registered text color and
font-size Tokens according to what the text does and how much emphasis it needs
relative to adjacent content. Use `Text.colorToken` for color and `Text.sizeToken`
for explicit size, such as `common_h2_text_style__font_size` for a section
heading and `common_body_text_style__font_size` for body text. Get the full IDs
from the [Token index](index/tokens.md). When several Tokens fit the role, use the
reference design and measurements on the target clients to choose among them.
A Token can resolve to different sizes across clients.

Check the component contract for the property you intend to style. When a
component owns its typography, use its supported options and report any
remaining difference from the requested design. Avoid custom hex text colors,
fixed font sizes, invented IDs, and markup or CSS that overrides font color or
size. Check the resolved hierarchy, wrapping, and contrast in the target themes
and clients.

Set tokens on their native properties. `common_level1_base_color` through
`common_level4_base_color` and `extended_HUE6_color` are foreground roles,
not Row/Column/Card/Stack `backgroundColorToken` values. Compilation reports
`COLOR_ROLE_MISMATCH` with source locations and suggestions; repair the source.
No color is silently changed. `common_fg_z1_color` is a surface token.
See [token roles](catalog/tokens.md#role-to-property-rules).

For a tinted panel, pair `extended_HUE0_color` background with the matching
`extended_HUE1_color` border, and use `common_level1_base_color` for required
text. Prefer neutral surfaces and layout grouping for ordinary information.
Preserve an explicitly requested design rather than recoloring to hide a finding.

Compilation reports measured contrast and `unmeasured` colors in `report.json`.
Tree predicts unpainted text on white, the same default as the native contrast
CLI, so their counts are directly comparable. The client canvas is gray
`#F4F4F5`, where `common_level2_base_color` measures below 4.5:1; keep required
text at level1. Tree respects explicit container paint and uses
pinned SDK control measurements; none is a live-client or dark-mode certificate.

Use `--strict-quality` to reject findings or unresolved colors before output
publication. Plain compilation permits an advisory draft. `lint` reports quality
separately and bases its exit code on native validity/preflight, not contrast.
`contrast --file compiled/card.a2ui.json` exits 1 for findings or unresolved
colors. Use these findings to choose a readable registered Token, adjust the
surface, or present status in neutral primary text with an optional semantic
icon. Apply this Tree typography rule to contrast suggestions and shared design
examples. Verify visual fidelity and actual interactions in the target renderer.

## Lookup and lint scope

Use `explain NAME` for one missing contract or semantic example. Use
`lint --explain-many NAME [NAME ...]` to batch newly needed names without changing
the single-name command. Do not combine batch lookup with `--file`, `--preflight`
or `--fragment`. Use `inventory`/`capabilities` for syntax and runtime
qualification, not a promise of full native workflow replacement.

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" lint --explain-many Text formatNumber
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file compiled/card.a2ui.json --preflight new-card
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file delta.a2ui.json --preflight resources
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file component.json --fragment
```

Default `--preflight new-card` checks a complete new card. `resources` adds
resource preflight without asserting new-surface initialization. `none` checks
native structure only; `--fragment` is its fragment-wrapping alias. A partial
component or delta can be structurally legal without being a complete new card.
Do not pass `--fragment` merely to bypass initialization errors in a delivery
candidate. Lint does not establish trusted policy, client execution or safe
application of an existing-card delta; use the lifecycle planner for that.

## Existing cards and remaining boundaries

Use trusted `import`, scoped `context`, `export`, `plan-update` and `stream` as
specified in the [keyed lifecycle](lifecycle.md). Import requires an independent
host policy and authoritative identity/history; an offline author draft is not
an acknowledged session. Retain persistent keys. Plans report data writes that
an unsent client draft would mask; re-key controls to reset a form. Host
acceptance, applied readback and client verification are separate states.

Logical array-index set/remove/append operations replace the nearest outer
array property; missing object parents replace the first missing subtree.
A desired object snapshot at `/` becomes changed server-owned non-root writes,
never a root replacement or a replay of unchanged protected drafts. The entire
emitted replacement must be server-owned. Canonical indexes, existing bounds,
128-operation/write limits and non-overlapping logical/emitted paths apply;
stage overlapping replacements in successive revision-bound plans. Native protocol history may traverse existing object parents and bounded canonical
array indexes. The Web record assembler and newly emitted writes retain object-only
parents. Use export --host with the current policy to check edit eligibility.
A projection without policy is unchecked. Import preserves the native record even
when strict policy qualification fails. Always revalidate before updating.

Fixed ordered row identities and exact per-row ownership admit relative writable
controls. Explicit draft resets and same-ID type migrations require exact
base/operation-bound host grants described in the lifecycle reference. They are
not draft-flush evidence: the pinned Web SDK preserves a local TextField draft
against remote reset values. Real transition delivery remains blocked.
Parent/snapshot requests cannot bypass protected user/host ownership, including
`/card/flowStatus`. Do not recreate a surface to disguise an unsupported update.

Keep the authoritative native history or snapshot with the session. A projected
Tree layout covers the mounted subtree. Export the original history or native
snapshot when detached component definitions and untouched business data must
remain available. Apply the delta to the same card and reconcile against
trusted readback before adopting the candidate as the next base.

## Prepared form layout

For one declared form submission, add `--starter-layout --presentation copy.json`
to `prepare-authoring`. The presentation file has a required nonempty
`submitLabel`, and optional `title` and `description` strings (4096 characters
maximum per value). The command writes a validated `layout.json` alongside
`creation.json` and `selection.json`. It derives controls, bindings, constraints,
checks and persistent labels for NumberInput, Switch, ChoicePicker and
DateTimeInput from the same selected host recipes.
The title is bold Text. Keys are stable across field reordering. Preparation
retains false, zero and empty initial values and never grants additional actions.

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" prepare-authoring --declaration fields.json --grant grant.json --starter-layout --presentation copy.json --out prepared
python3 -I "$SKILL/scripts/tree_aicard.py" compile-keyed --input prepared/layout.json --host prepared/creation.json --out compiled --strict-quality
```

The preparation receipt hashes both presentation bytes and generated layout
content. Save the original declaration, presentation and receipt. A caller may
compile the saved source directly without requesting that the model retransmit
it; bind this operation to the current preparation and preserve the source hash.
Use `--compact-guide` as well when additional contracts are needed. For multiple
submissions, extra actions or bespoke content, author a custom keyed layout.
This feature belongs to the standalone Python package, not the native DWS CLI.
