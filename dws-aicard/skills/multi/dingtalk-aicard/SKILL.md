---
name: dingtalk-aicard
description: >
  Create, edit, and validate DingTalk AI Card (A2UI) JSON files with native
  DWS commands. Use for cards built from requirements or images, structural
  protocol errors, named component or function contract lookup, and cloud
  templates created, retrieved, or revised by template ID and version.
  Send a preview card only when the user explicitly requests delivery to their DingTalk account.
metadata:
  cli_version: ">=0.2.14"
  category: product
  requires:
    bins:
      - dws
  cliHelp: "dws aicard --help"
  aicardVersion: "V0.8"
  protocolVersion: "1.0"
  catalogId: https://dingtalk.com/card/a2ui/catalogs/public/catalog.json
---

# DingTalk AI Cards V0.8

Create or edit A2UI from user content or images; query needed contracts. Distinguish local validation, delivery, and rendering. DingTalk V0.8 uses A2UI 1.0: message `version` is `"v1.0"`; send API `protocolVersion` is `"1.0"`.

Follow the requested lookup, file, send, or update; references are not a mandatory sequence. Obey command and protocol requirements. Ask only if missing facts, interaction meaning, or target affect the outcome.

## Route by intent

Read only the relevant references: design defines visual hierarchy, patterns define composition and behavior, and templates provide reusable card frames. Do not preload the full protocol or every pattern.

| Intent | Start with | Optional follow-up |
|---|---|---|
| Set up lookup and validation | [Execution environment](#execution-environment) | Installed command help |
| Reuse a bundled template | Its [reuse boundary](references/templates/README.md) and selected JSON | Components outside the data model; pattern for changed behavior |
| Create or redesign from requirements | [Visual focus and layout](references/design.md) | One [pattern](#composition-patterns); a template only if compatible |
| Reconstruct an image | [Image reconstruction](references/design.md#image-reconstruction) | Selected component contracts |
| Query a known name | [Query a named contract](#query-a-named-contract) | The result's source pointer |
| Find an unknown name | [Component](references/index/components.md), [function](references/index/functions.md), or [Token](references/index/tokens.md) index | Query only the selected names |
| Construct or repair a card, or prepare an update | Current messages and [Construct and validate](#construct-and-validate) | Affected guidance, diagnostic pointer, and named contract |
| Create a new single-chart card | [Chart data and authoring](references/chart.md) | Named Chart contract and selected data family |
| Send, preview, or deliver an update | [Delivery boundary](#delivery-boundary) | Installed command help |

Use patterns for composition guidance and linked JSON for message shapes. Read a named capability example directly; use the [example index](references/protocol/examples/README.md) only to choose one. Template reuse must match structure, collection sizes, and interactions.

## Composition patterns

| Content | Reference |
|---|---|
| Notifications and reminders | [Short notifications](references/patterns/detail.md#short-notifications) |
| Object facts and decisions | [Detail](references/patterns/detail.md) |
| Illustrated content and attachments | [Content](references/patterns/content.md) |
| Metrics and reports | [Report](references/patterns/report.md) |
| Editable inputs and submission | [Form](references/patterns/form.md) |
| Generation and execution updates | [Progress](references/patterns/progress.md) |

For editable inputs, also consult the form pattern for bindings and submission,
even when another pattern describes the card.
When replaying an execution example, read [Examples and replay](references/patterns/progress.md#examples-and-replay) for its batch boundaries, even if the JSON was selected directly.

## Execution environment

Check `dws aicard --help`. Lookup and lint are offline. If commands are missing, return a draft only. Check exit status and `ok`, `outcome`, `data` and `error.details`.

### Cloud templates

| Intent | Command |
|---|---|
| Save a validated card | `dws aicard template create --file <file>` |
| Read a known ID and version | `dws aicard template get --template-id <id> --version <version> --out <new-file>` |
| Revise a template | `dws aicard template update --template-id <id> --file <file>` |

Use the intended Profile, organization and environment. Supply `--mcp-id` or `DWS_AICARD_TEMPLATE_MCP_ID`. Verify the approved digest because a missing version may return the latest. Create a new ID for a derivative or update to append a version. Report ID and version. Never retry an uncertain write. Use approved bindings and paths only. Activation and rollback belong to business configuration. Delivery preserves template assets.

## Query a named contract

```bash
dws aicard explain Tabs --format json
dws aicard explain Text Row Column --compact --format json
```

Query only needed names. Compact `$contractRef` and `definitions` are lookup metadata, not A2UI fields. Query without `--compact` for expanded fields; `source` locates omitted details.

## Construct and validate

Use `references/protocol/` as the contract. Write an ordered JSON message array.
Within one card, keep the same `surfaceId`; choose an ID suitable for that card
when creating it. A complete new card requires Surface creation, root data
initialization (even `{}` for static content), and a component with ID `root`.
The recommended explicit form is:

```json
[
  {"version":"v1.0","createSurface":{"surfaceId":"example-surface","catalogId":"https://dingtalk.com/card/a2ui/catalogs/public/catalog.json"}},
  {"version":"v1.0","updateDataModel":{"surfaceId":"example-surface","path":"/","value":{}}},
  {"version":"v1.0","updateComponents":{"surfaceId":"example-surface","components":[{"id":"root","component":"Text","text":"Example"}]}}
]
```

This is a structural example, not a business card to send. Protocol-valid inline
initialization in `createSurface.dataModel` and `createSurface.components` is also
accepted; three separate messages are not the only valid representation.

| Scenario | Messages and checks |
|---|---|
| Complete new card | Create and initialize as above; use `--preflight new-card` |
| Host-created empty Surface | Initialize its existing ID without `createSurface`; use Schema and resource checks |
| Existing card update | Keep IDs and send only intentional changes; use Schema and resource checks, then check against known current state |

Removing `createSurface` from a complete file does not make it a safe delta.
Do not replay form defaults or unrelated initial data: that can overwrite user
input. Resource checks alone cannot prove an update preserves state or references.

Preserve unrelated structure, template frames/insets and explicit surface designs.
For ordinary new cards, prefer a root `Column` without background fields.
Prefer registered color Tokens in supported fields for new styling. Preserve
requested colors and existing styles when supported by the component contract.
See [root guidance](references/design.md#root-surface).

Prefer `Markdown` for rich text and ordinary static tables, and `Text` for short titles or labels. Use native `Table` for explicit native-table requests, row bindings or pagination. See [table selection](references/patterns/report.md). Omit root `padding` for ordinary new cards to use the default insets. Preserve requested headers and check [insets](references/design.md#headers-and-card-insets).

Preserve supplied facts and requested interactions; label demo data. Replace `REPLACE_*` before delivery. See [text colors](references/design.md#readable-text-colors) for measured contrast risks. Report the evidence for resources, actions and business results.

Choose literals or bindings as the field contract permits. Initialize bound data with the required types and update it through `updateDataModel`; change component literals and layout through `updateComponents`. `sendDataModel` controls whether A2A messages include the full data model, not whether bindings work. Query the exact contract before using overlays (`Modal`, desktop `hover`), `showToast` (`catalogId: "urn:dingtalk:a2ui:host:v1"`), `CheckableImageList.columns`, `createSurface.metadata.extensions.com_dingtalk_maxWidth`, dynamic `disabled`, or local `setData` (`action.functionCall` or `metadata.extensions.setData.<slot>`) with reactive visual bindings.

```bash
dws aicard lint --file a2ui.json --format json
```

Check exit status, `data.valid` and any `data.preflight.valid`. Repair reported paths and rerun. Use `--emit` for message strings only, never with `--fragment`. Run `dws aicard lint --self-check --format json` for package integrity.

## Validation scope

Lint checks syntax and Schema. New-card preflight checks initialization, root, IDs, final-snapshot static references, cycles, and ownership. Multiple parents, repeated child slots, shared template sources, and static/template overlap fail even with empty arrays; unreachable nodes warn. Use distinct IDs per placement. Complete-card Chart JSON Pointer bindings and known series shapes are checked; legacy Chart options remain explicitly unverified. Other bindings, dynamic expansion, intermediate frames, and rendering remain unverified. Resource preflight rejects literal `data:` resource fields (`resource.inline_data_unsupported`); Markdown/`fallbackMarkdown` markers, even code/comments, only warn (`resource.markdown_data_unverified`) for review. This does not parse Markdown/HTML, evaluate bindings, or fetch resources; a clean report proves neither absence of inline media nor loading. Prefer HTTPS [assets](references/design.md#media-resources). `--fragment` never bypasses initialization. Do not silently remove requested data, components, or interactions.

Use self-check for package integrity, not named lookup. Review facts, actions, visual completeness, and first-frame values. When visual or interaction acceptance is requested, verify the relevant behavior in the target environment. Report which static checks, previews, client checks, and delivery steps actually ran.

## Natural-language chart requests

Follow the [chart guide](references/chart.md), then lint the full array with `--preflight new-card`. Preview and template save treat Chart issues as warnings.

Use ordinary construction and updates for existing cards, templates, and mixed reports. Preserve their layout, interactions, IDs, and bindings.

## Delivery boundary

Follow dingtalk-chat A2UI guidance and check leaf help. Send only on request with available commands. Resolve one `--conversation-id` or `--open-dingtalk-id` under the sending Profile. For `dws chat message send-a2ui-card`, JSON-encode `data.a2uiMessages` as one `--content` argument. Include a readable `--summary` and policy-based `--support-forward=true|false` (default false). Only update authorized data paths.

For local checks use `dws aicard preview --file a2ui.json --dry-run`. It does not render or send. For a local visual preview request, explain the limitation and return JSON. Never substitute a send.

Only with explicit permission to send to the signed-in user, run `dws aicard preview --file a2ui.json`. This sends a real card in PROCESSING. Finish a static preview with `dws chat message update-a2ui-card --flow-status FINISH`, the server-issued `data.bizId` (never request-side `bizCardId`), and `--a2ui-annotations` marking its main content component as `artifact`; otherwise the conversation summary becomes the server default. If it is absent, inspect `updateWarning` and the receipt; do not recreate automatically. `openTaskId` cannot be used with `query-send-status`.

Verify the exact instance or message ID under the same Profile and target. Text and time alone are insufficient. Report acceptance, readback, summary, rendering and interaction separately. Mark missing evidence unverified.

Report the file, checks actually run, and delivery result when requested. Local validation and request acceptance do not prove client rendering.
