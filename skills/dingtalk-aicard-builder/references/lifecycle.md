# Keyed authoring and existing cards

Use `inventory [Component ...]` to inspect available syntax and the remaining
runtime qualification. Use `route --runtime offline <requirement>...` before
authoring. For example, `component.Loop.syntax` describes its keyed syntax;
`component.Loop.live` is not a qualified client capability. Add
`--allow-native` only when the caller permits direct A2UI fallback.
Use `guide-keyed --request ... --component Text --function formatNumber
--out guide.json` for complete selected contracts. Omit `--component` for all
available components. The JSON guide contains a self-contained schema reference
closure, grammar, color guidance, component/function indexes and exact reference
paths. Use `explain NAME` for human-readable descriptions and examples.

## Trusted authoring context

For a form or other bound content, the host supplies `--host creation.json
--context selection.json` to `guide-keyed`. The creation descriptor is the same
one later passed to `compile-keyed`. It is never copied into the guide. The
selection contains only `bindings`, `actions`, `controls`, `rowControls`,
`resources`, `httpResources`, `hostResultText` and `attachments` lists; omitted lists are empty. Example:

```json
{"bindings":["/form/name"],"actions":[{"key":"submit","component":"Button","propertyPath":["action"],"value":{"event":{"name":"draft.continue","context":{"name":{"path":"/form/name"}}}}}]}
```

The host must already grant that exact action placement in its policy. Native
non-root IDs are allocated from the persistent key; the host can use the bundled
`Identity.allocate` and `action_grant` helpers to create matching grants.
Set `root:true` on a selected placement only when it is the document root.
`controls` entries name `{key,component}` for authorized picker/upload placements.
Resources and attachment filenames must already occur in the host policy.
Grant model reads separately with `modelReadablePaths` on the creation
descriptor. The default is empty. A selection must name an exact allowed
JSON Pointer and a scalar leaf or an array of scalars without separately owned
items. Select object fields individually. Fixed event context in an approved
action recipe is visible to the model, so place only shareable literals in it.
Supply a recipient-safe `dataModel` separately because native creation sends
it to the card runtime.

For typed forms, register fields and submission placements in `policy.form`.
Use `fields` keyed by user-owned binding path and `submissions` keyed by native
Button ID. Each submission contains its exact `action` grant digest and a
`bindings` object mapping event context keys to the submitted paths.
Tree's `prepare-authoring` generates descriptors from scoped trusted grants:
multiple `submissions` with per-action field projections, exact `actions`,
HTTPS `resources`, explicit placement-bound `httpResources`, producer-bound
`hostResultText`, picker/upload `controls`, `attachments`, additional `catalogs`,
and owned `bindings` with explicit initial/read permissions. Each additional
list is limited to 128 entries. An action may use the native Button shape,
`propertyPath:["action"]` with `value:{"functionCall":{...}}`; a literal
`openUrl` destination is also granted as an exact resource. Keep business authority in the grant; declarations
supply only fields and display data. Use `fieldContracts` in the trusted grant to
register fields and constraints independently of the declaration. An older guide-only `fieldSemantics` map
needs a matching `policy.form` for compilation.
The preparation receipt identifies the source of the field contract. When
using the legacy declaration-only workflow, approve its generated field
contract in the host before treating it as trusted.

```json
{"fields":{"/form/quantity":{"type":"integer","label":"Quantity","minimum":1}},"submissions":{"k-<native-button-id>":{"action":"<placement-grant-digest>","bindings":{"quantity":"/form/quantity"}}}}
```

Initial values remain in `dataModel`; do not put `initial` in these definitions.
Select the user-owned binding paths as usual. The guide returns `fieldRecipes`
with native `control` properties and `checks`. Add a persistent key to the Tree control. Attach returned checks to the matching submit control and
retain the exact granted action. Supported field types are string, integer,
date, boolean and choice array. The compiler verifies static controls,
behavioral properties, the exact field projection, and checks on each
registered Button. A guide only emits a submission recipe once the selected
fields cover the placement. The host must authenticate and deduplicate
callbacks, verify instance and actor scope, then use
`form_contract.admit_form_submission` with the current policy and the
submitted field projection before invoking business logic.

For host writeback, grant the full result subtree without exposing it to the model:
`{"path":"/ui/result","owner":"host","readablePaths":["/ui/result/data/text"]}`.
`readablePaths` selects at most 128 distinct leaves or scalar arrays within the owned
binding; `readable:true` selects the binding itself. Keep result consumer grants and
producer action grants exact, and do not expose unrelated result fields.

The model authors native control properties directly: for example a TextField
uses `value:{"path":"/form/name"}` with a visible label; a Button with key
`submit` carries the exact granted `action` and a nested Text child. There is no
`fieldRef`, fields envelope or eval-only macro. Constraints, initial values and
required checks use native contracts. The compiler independently validates the
result against the trusted host policy, including exact action placements,
binding types and user-owned controls. The guide is not a permission grant.
For additional selections, regenerate the guide from host-owned inputs; never
let model output alter the host policy.

## Editable template rows

Relative writable bindings require a `policy.rowControls` entry with exact native
`id`, absolute `sourcePath`, relative `identityPath` and ordered string
`identities`. Each concrete bound value also needs its own user-owned path;
identity fields remain server-owned. The compiler rechecks identity/order and
ownership for every materialized state. No wildcard or array-wide user grant is
inferred. Reordering, removing or renaming fixed rows requires separate host
migration; an ordinary update cannot reassign unsynchronized row drafts.

Tree `prepare-authoring` accepts `rowControls` placements with
`{key,component,sourcePath,identityPath,identities,valuePath}`. `valuePath` is
relative to an item and cannot overlap its identity. The source array must already
exist in declared `/data` or a trusted initial binding. Preparation verifies the
actual identities, grants only the selected writable leaves and discloses their
initial values and identities explicitly. `guide-keyed` accepts the same selected
placements only with matching grants and model-read permissions. Keep unrelated
row fields private. Typed static `policy.form` submissions retain their separate
contract; arbitrary row callbacks still require their exact action grants and
application-side admission.

An empty array can carry an empty fixed-identity grant. Future populated rows
need a new independently admitted grant; missing identities are not synthesized.
Offline `--trust author` uses each row's existing string `id` and records the same
bounded concrete permissions, without creating delivery authority.

## Keyed source grammar

The separate `aicard-keyed-layout/v1` profile is an object with `schema`
and `document`. Every component has a unique persistent key. Tree places
nested objects directly in native slots:

```json
{"schema":"aicard-keyed-layout/v1","document":{"component":"Column","key":"body","children":[{"component":"Text","key":"status","text":{"path":"/status"}}]}}
```

Use native contract lookup for named slots such as `/tabs/0/child`,
`/overlays/0/child`, and `/children/componentId`. Dynamic children use
`{"componentId": <nested component>, "path": "/rows"}` in Tree. Relative paths and `@index`
resolve within the current template item. No raw native IDs or opaque
wire records are accepted inside a keyed layout. Keys stay attached to
their semantic component; keep them when adding or reordering siblings.
Host-managed creation requires explicit persistent keys on every component.
Host-free drafting can generate keys for unkeyed elements.
Type changes and draft writes follow native behavior and are reported in the
plan impact; see "Client drafts, type changes and re-key reset" below.

Set `ENTRY` to the installed `scripts/tree_aicard.py`, then use the Python environment from the Skill:

```sh
python3 -I "$ENTRY" compile-keyed --input layout.json --host creation.json --out initial
python3 -I "$ENTRY" import --input trusted-import.json --out base
python3 -I "$ENTRY" context --session base/session.json --host policy.json --key status
python3 -I "$ENTRY" export --session base/session.json --key status --out exported
python3 -I "$ENTRY" plan-update --session base/session.json --host policy.json --input edit.json --out planned
python3 -I "$ENTRY" stream --session base/session.json --host policy.json --input frames.json --out progressive
```

The host creates the trusted files and runs these commands. The model only
authors the requested layout or edit. Do not send the session, model,
tenant, target, business ID, or grant file to the model.

- Creation accepts `{sessionRef,target,policy,create,dataModel}` and optional
  `modelReadablePaths`. When the service assigns `bizId` during creation,
  omit it from `target` and keep the same `sessionRef` across retries. The
  compiler writes `pending.create.json`. The host confirms the applied payload,
  target, and allocated `bizId`. An acceptance-only receipt cannot initialize
  a session. Hosts that already know the instance ID receive
  `initial.candidate.json` and must confirm delivery before using it.
- Import accepts schema `aicard-session-import/v1`, `sessionRef`, `target`,
  `policy`, and ordered `messages`. Optional `keys` maps known persistent
  keys to native IDs. Declare `history:"journal"` and one-based `frameEnds`
  when the source supplies real observable batch boundaries. Otherwise
  import has snapshot evidence only. To represent an already-created empty
  surface, supply its trusted `hostCreated` descriptor. Do not send an
  additional create.
- The target binds `profile`, `tenant`, `target`, `bizId`, `surfaceId`
  and `runtime`. `protocol-v1` is the offline protocol semantics.
  `DT_A2UI_V1` delivery requires non-null replacements and rejects a planned
  null delta. `web-record-v1` uses non-null replacement. For `remove`, the planner replaces the
  immediate object parent with its remaining fields. The parent must have
  server or user write authority, contain no host-owned paths, and be below the root.
  A runtime profile does not establish delivery or client acceptance.
- Policy schema `aicard-update-policy/v1` declares `paths` (server, user,
  or host ownership), `actions` (exact grants), `resources` (approved
  HTTPS destinations), `catalogs`, and `allowWholeModel`. The host creates
  action grants using the digest of `[nativeId, propertyPathSegments,
  exactAction]`. Host writeback requires a host-owned result path.
  Rendered URL fields and navigation destinations use approved literals or
  server-owned bindings, checked at each frame. `openChat` uses a fixed granted
  conversation ID. Text and Markdown can turn displayed URLs into links.
  Numeric `Text.text` bindings and numeric-returning expressions preserve native
  values; other string properties retain their declared types. Checked
  interpolation admits resolved server strings and finite numbers. Host-owned
  Text results require exact `hostResultText` consumer/path/action grants and a
  declared string result leaf. Finite modal grants exhaust all button IDs plus
  the empty cancellation ID; every rendered resource effect is checked.
  Arbitrary prompt Text is an offline expression, not runtime authorization.
  Creation and update reports expose `runtimeQualification` for host-result
  resource effects, independently recomputed across the base and every frame.
  `verify_plan(..., delivery=True, adapter=...)`, store application and
  `adopt_create(..., adapter=...)` require the independently trusted adapter's
  `authorize_result_text` admission, bound to the exact target, grants and source
  digest with both result admission and link authorization. Receipt fields or
  resealed reports cannot supply this authority. This qualification does not
  prove SDK writeback, rendering or client acceptance. The published Web SDK
  must separately demonstrate resultPath callback writes; successful host invocation
  alone does not prove the bound Text or a subsequent event receives the result.
  HTTP is admitted only by an explicit `{id,propertyPath,url}` grant in
  `httpResources`; author mode never infers one. HTTPS remains the inferred
  default. Credentials, malformed authorities/ports and non-HTTP(S) resources
  remain rejected. Use a trusted binding for other computed content.
  An empty repeated resource slot must have an independently resolved value.
  The legacy import path preserves historical snapshots for export. New
  compilation and every planned observable state use current effect rules.
  Only an explicit host `allowDelete` grant permits a separate deletion plan.
  Use `attachments` for exact host-owned filenames in File components.
  Use `interactiveControls` to authorize exact picker or upload placements
  by native component ID. The application must still enforce real tenant scope.
- Plan schema `aicard-update-plan/v1` requires `sessionRef`,
  `baseRevision`, `baseDigest` and `operationId`. Supply `dataEdits`
  with explicit `set` or `remove`, `propertyEdits` with keyed
  `setProperties` and `unsetProperties`, or `layout` with a complete
  keyed document or `{key,source}` for a subtree. Use `slotEdits` to
  `insert` a keyed source at a named `parent` and `slot`, `move` an
  existing key to such a destination, or `detach` an existing key.
  For a list slot, `index` is optional and defaults to append.
  Setting or unsetting an existing bound property requires an explicit layout
  edit. When a host withdraws grants, use a separate `revokeKeys` request.
  Each listed subtree must be needed to bring the surface into compliance.
  This operation only detaches the selected subtrees in one component frame
  and may discard drafts inside them. The host rejects revoked callbacks
  immediately and checks the current grant again before delivering a plan.
  A no-op keeps the base
  revision and emits no messages. `stream` accepts complete revision-bound
  plans in order; each successive base is the preceding candidate. It
  does not send partially generated JSON or skip visible frames.
  Creation and planning report per-message and aggregate compact UTF-8
  sizes. An oversized component message reports its largest definitions
  and fails before publishing an artifact. Color-role errors block new
  invalid placements. Static contrast receipts show existing and introduced
  findings per update message.

Keep acknowledged state and client drafts separate. Explicit data edits may
write server- and user-owned paths, as a native `updateDataModel` can; they
cannot write a host path or any ancestor that contains it. The transport owns
`/card/flowStatus`. Logical array-index set/remove/append operations replace the
nearest outer array property; missing object parents replace the first missing
subtree. The entire emitted subtree must be server- or user-owned. Numeric segments under
an object remain object keys; array indexes must be canonical, cannot skip
positions and permit append only at the current length. Scalar/null parents
cannot be traversed.

A `set` at `/` accepts a desired object snapshot and emits only changed
server-owned non-root subtrees. It requires all user and host values to remain
present and unchanged, including host transport state, but never retransmits
those values. It does not grant reset, migration or whole-model authority.
Direct null sets and root deletion remain unsupported. A null property inside
an entirely server-owned object replacement is literal data, not a deletion.
Root snapshot deletion still follows the selected runtime's removal rules.

At most 128 logical edits and 128 emitted writes are permitted. Overlapping
logical or emitted paths require separate revision-bound plans, including two
Web removals whose parent replacements overlap. Unchanged logical requests
still participate in overlap checks. Raw replay requires existing object
parents and never relies on implicit creation or array-index writes. Layout
plans preserve unchanged definitions and retain detached definitions, with
storage limits. Row-relative controls require the fixed identity contracts above;
row identity fields stay server-owned.

### Client drafts, type changes and re-key reset

The Web SDK keeps an unsent draft in the mounted control, keyed by native
component ID. A remote `updateDataModel` changes the model but not that draft;
a newly mounted ID shows the model value. Plans follow native behavior and
report these effects instead of rejecting them:

- `impact.retainedDraftPaths` lists written paths bound to writable controls
  that stay mounted. The model changes, but a user who already typed keeps
  seeing and submitting the draft.
- `impact.discardedDraftIds` lists writable controls that the plan detaches.
  Their unsent drafts are lost.

To deliberately reset a control, supply an explicit re-key reset intent:

```json
{"resetControls":[{"key":"note","newKey":"note-2","path":"/form/note","value":""}]}
```

Each entry must name an active non-root writable control, its exact absolute
`value` binding, an existing concrete object property, and a previously unused
persistent `newKey`. The planner projects the existing control, replaces its key
at the same parent slot and index, and emits the exact authorized write, even
when the acknowledged value is unchanged. Other keys and detached definitions
remain retained. Empty `resetControls` is a no-op. These requests may include
disjoint `dataEdits`, but not other structural edits, `draftResets` or host
transitions. Ownership, protected descendants and `/card/flowStatus` still apply.
This deliberately discards the old mounted draft; it never flushes a draft by
remote write. Typed forms must still satisfy the host contract.

Alternatively, in one layout plan give each control a new persistent key
(for example `note` becomes `note-2`) and set its bound path with a data edit. The new key gets a new native ID, so
the client mounts a fresh control that shows the written value. The old ID
appears in `discardedDraftIds`. A `{key,source}` subtree replacement may name
the new key directly; the planner repoints the subtree's one active parent
reference to the new ID. The new key must not already be attached, and the
root cannot be remounted this way.

Changing a read-only component's type (for example Text to Markdown) keeps its
key and native ID. Changing a type to or from a writable control keeps the key
but remounts it under a new derived native ID, because a same-ID input swap can
submit a stale draft. The previous ID is recorded in the session's `retired`
map and cannot be reused. A root key cannot change to or from a writable
control. Editing a mounted writable control's properties or placement in place
is still rejected; detach it or give it a new key.

Bindings are type-checked in every observable frame. Native lint does not check
that a bound value matches its control, so a NumberInput bound to a string can
pass native lint while Tree rejects it. When a retype also changes the bound
value's type, for example TextField to NumberInput on the same path, no single
order is valid. The default `plan-update` remains a single-plan operation and
rejects this case. Explicitly opt into automatic staging:

```sh
python3 -I "$ENTRY" plan-update --staging auto --session base/session.json --host policy.json --input edit.json --out staged
```

The planner first attempts the ordinary request unchanged. Only a validated
same-path leaf retype with no valid observable ordering is expanded into
`detach`, `write`, and `attach` plans. Supply `layout` plus `dataEdits`; automatic
staging currently supports one control, one non-template parent and no unrelated
component or key changes. The replacement keeps the original parent slot/index,
gets the existing lowering rule's fresh writable ID, and retires the old ID.
Other keys, source mappings and retained definitions are preserved. A request
that already works, including a no-op, remains one ordinary plan with its
original operation ID and no extra identity changes. Malformed requests, stale
bases, protected writes and invalid binding types never trigger a fallback.

`staged.json` contains immutable original `intent`, its digest, the parent base
and operation, deterministic bounded `frameIds`, exact frame `requests`, and
existing verified `plans`. `plans.json` exposes the same plan sequence. Each
frame's base is the preceding candidate, not the original base. Before delivery,
the host must call `verify_staged(session, staged, original_request, policy,
lower, approvals=...)` with its independently retained original request and
current source-bound package. Verification reproduces the exact source-bound
frames and independently replays them with `verify_plan`; resealing hashes is
not authorization. The CLI only
plans and validates offline; it has no sender.

Staging never broadens ownership, resources, actions, controls or other effect
grants, and never rebinds the parent's reset/migration transitions. If a typed
form cannot detach, planning returns structured `authorization-required`, not
success and not a form-validation bypass. The report names the next exact
frame/base/request digest when computable; later bases depend on the preceding
approved policy and candidate. Complex typed form/transition sequences that
cannot be safely computed remain explicit authorization or unsupported results;
use manually approved revision-bound `stream` frames instead.

A host can supply `--stage-approvals approvals.json` only with `--staging auto`.
Schema `aicard-staged-approvals/v1` requires the original `sessionRef`,
`baseRevision`, `baseDigest`, `operationId`, `intentSha256`, and three ordered
`frames`. Each frame contains exact `phase`, derived `operationId`, actual
`baseRevision`, actual `baseDigest`, `requestSha256`, and trusted `policy`.
Every policy preserves the original non-form/non-transition scope. Optional
form transitions must bind to the actual frame and consume exact old/new
contract hashes; reset or migration grants cannot be moved into the chain.
The final form must equal the original intended host form. These are separately
trusted host inputs, never author-supplied fields in the update request. Forged,
unused, stale or mismatched approvals fail closed.

For more complex changes, explicitly stage revision-bound frames with `stream`:
detach the control, write the new value, then insert the replacement.

### Exact host transitions

Hosts that need stronger guarantees than native behavior may add the optional
trusted policy `transitions` with exact `sessionRef`,
`baseRevision`, `baseDigest`, `operationId`, `resets` and `migrations`. These
one-operation grants never come from an author declaration or inferred author
policy. They cannot be combined with deletion or revocation.

Each reset grant is `{path,expectedValueSha256,desiredValueSha256}`. The request
supplies `draftResets:[{path,value}]` and must consume every grant exactly once.
Only existing concrete object properties with user ownership are admitted:
no array traversal, root replacement, protected descendants, host ancestor,
`/card/flowStatus`, null desired value or overlap with ordinary writes.
The expected digest identifies acknowledged state, not the unsent client value.
Even an acknowledged no-op emits the exact overwrite. This is intentional draft
replacement, never evidence of draft flushing or preservation.

Each migration grant is `{key,fromComponent,toComponent,beforeNodeSha256,
afterNodeSha256}` and requires an explicit keyed `layout`. The exact active
native ID and persistent key are retained. Only granted definitions may change
type; existing writable controls must retain their exact placement. Every
observable intermediate state still passes native, binding, ownership, action,
resource, contrast and wire checks. A type/value change without a valid visible
ordering requires separately staged plans; grants do not bypass that check.

If the typed form changes, include exact
`form:{beforeContractSha256,afterContractSha256}` hashes. The acknowledged base
uses its old form contract under current effect grants; emitted states must
satisfy the new contract. Unused or mismatched grants fail. Planning reports
`intentionalResetPaths`, `migratedKeys` and an unqualified `transitionRuntime`;
real same-instance SDK behavior, host admission and applied receipts remain
separate evidence gates. The pinned Web SDK preserves its local TextField draft
instead of applying the remote reset value, so granted reset delivery is blocked;
use a re-key reset for a visible reset.

The host adapter uses the original target and the exact plan delta.
It must persist delivery intent before sending and reconcile an uncertain
outcome with authoritative readback. FINISH is a transport operation after
content acceptance; `deleteSurface` is a distinct native operation.
The standalone CLI never sends. For DWS, use the native transport and
inspect its receipts; generated Skill documentation does not install an
executor or qualify an existing-card adapter.
