# Evaluated-v1 compatibility

Use this reference only for the older restricted envelope workflow and its
historical evaluations. For new work, use the [keyed authoring reference](authoring.md).
Do not mix the envelope grammar or legacy host format below with keyed source.

## Contents

- [Entry flow](#entry-flow)
- [Color roles](#color-roles)
- [Envelope and layout](#envelope-and-layout)
- [Trusted forms](#trusted-forms)
- [Fresh follow-ups](#fresh-follow-ups)
- [Limits and receipts](#limits-and-receipts)

## Entry flow

1. Run `capabilities --profile evaluated-v1` for this restricted creation profile.
   Use direct `dingtalk-aicard` for requirements this profile cannot qualify.
2. Obtain the request and, for a form, a separate trusted host file with the
   authorized event and rules. Omit the host only for a local display card.
3. Run `guide` for the nested grammar, route-specific native contracts, semantic
   color guidance and host facts. Use the examples and boundaries below.
4. Write one JSON envelope with `fields`, optional `hints` and a nested component
   object in `document`. Use Field and Action macros for the trusted form.
5. Compile in a fresh output directory. Repair the original source using actual
   diagnostics within the caller's budget. Switch routes if required behavior
   falls outside this profile. A rejection is not a delivered card.
6. Run `lint`, then hand off `card.a2ui.json` and `report.json`. Verify layout and
   interaction with the caller's renderer separately.

Use Python 3.10 or newer with the pinned [validator dependencies](../scripts/requirements.txt).
Replace `SKILL` with the path to this installed directory. No DWS, Node or sibling
Skill is required. Use an existing parent directory and a fresh output name.

```sh
python3 -I "$SKILL/scripts/tree_aicard.py" self-check
python3 -I "$SKILL/scripts/tree_aicard.py" capabilities --profile evaluated-v1
python3 -I "$SKILL/scripts/tree_aicard.py" guide --host host.json --request "Draft the service update" --out prompt.txt
python3 -I "$SKILL/scripts/tree_aicard.py" compile --input source.json --host host.json --out compiled
python3 -I "$SKILL/scripts/tree_aicard.py" lint --file compiled/card.a2ui.json --preflight new-card
python3 -I "$SKILL/scripts/tree_aicard.py" explain Tabs
```

Query [components](catalog/components.md), [functions](catalog/functions.md)
and [tokens](catalog/tokens.md) as needed. These indexes cover native
contracts; this reference defines the legacy authoring subset.
Consume trusted current values for a fresh full follow-up card in this
restricted profile. Existing-card operations use the separate [keyed lifecycle](lifecycle.md);
the trusted host owns delivery.

## Color roles

The compile command rejects `common_level1_base_color` through
`common_level4_base_color` and the nine `extended_HUE6_color` tokens in
Row/Column/Card/Stack `backgroundColorToken`. `COLOR_ROLE_MISMATCH` diagnostics identify
the component, property, location and suggested tokens. Tree locations refer to
the authored document; HTML locations refer to the lowered tree, not HTML lines.
Repair the source and compile again. No card is published and no color is
silently changed. Native `lint` still checks the protocol rather than this
additional authoring policy. Other color roles remain guidance.

Set tokens on their native properties. A foreground token must not be used as
`backgroundColorToken`. In particular, `common_fg_z1_color` is a surface token,
while `common_level1_base_color` is a text/icon token. For a colored panel, keep
required text at `common_level1_base_color`; `extended_HUE6_color` text measures
1.6:1 to 4.4:1 on its own tint (blue 3.3:1, orange 2.1:1):

```json
{"fields":{},"document":{"component":"Column","backgroundColorToken":"extended_blue0_color","borderColorToken":"extended_blue1_color","borderWidth":1,"padding":12,"children":[{"component":"Text","text":"Service update","colorToken":"common_level1_base_color"}]}}
```

Do not put `extended_blue6_color` or `common_level1_base_color` on the Column's
background. See the complete [token roles](catalog/tokens.md#role-to-property-rules).

## Envelope and layout

Write a JSON object with `fields`, optional `hints` and `document`. The root
document is a nested component object; nested text leaves may be strings.

```json
{"fields":{},"document":{"component":"Column","gap":12,"children":[{"component":"Text","text":"Service update","sizeToken":"common_h2_text_style__font_size"},{"component":"Text","text":"Maintenance starts at 18:00."}]}}
```

Run `guide` or `explain` for exact native property names and tokens before adding
properties. Use `children` arrays on Column, Row, List and CollapsiblePanel.
Use `child` on Card and Button. A nonempty `children` alias on a single slot is
normalized to one child, wrapping multiple children in a Column. Never supply
both. Use `tabs:[{"title":"Details","child":{...}}]` on Tabs. The compiler owns
all IDs and references. Static lists have literal children; dynamic templates
and ID dictionaries are not supported.

Run `capabilities --profile evaluated-v1` for the effective component list,
nested slots and limits. Field and Action are source macros. Full native catalog
lookup also documents components that this legacy profile cannot author.

CardHeader accepts an optional nested `trailing` component. Omit its `icon`
and `darkIcon` URL fields. Icon accepts a registered offline `IconName` literal
or a host data binding that resolves to one. Stack takes a nested base `child`
and optional `overlays` with a nested `child` and native `position`. The array
order sets the overlay order.

```json
{"fields":{},"document":{"component":"Column","children":[
  {"component":"CardHeader","title":"Service update","trailing":{"component":"Text","text":"Today"}},
  {"component":"Stack","child":{"component":"Text","text":"Maintenance window"},"overlays":[
    {"position":"topEnd","child":{"component":"Icon","name":"Check_L_outlined"}}
  ]}
]}}
```

Use literal Markdown without navigation. Use direct `dingtalk-aicard` for
Link, external resources, text click effects, bound Markdown, dynamic lists,
native template reuse and actions beyond the host form contract.

## Trusted forms

Keep host authority in a separate caller-owned file:

```json
{"surfaceId":"visit-draft","interactive":true,"eventName":"visit.review","context":{"request":"visit-42"},"fieldRules":{"notes":{"required":true},"guests":{"minimum":1,"maximum":12}}}
```

Write the fields from the request. Host rules cannot be overridden:

```json
{
  "fields": {
    "notes":{"type":"string","label":"Notes","initial":""},
    "guests":{"type":"integer","label":"Guests","initial":2}
  },
  "hints":{"notes":{"multiline":true}},
  "document":{"component":"Column","children":[
    {"component":"Field","fieldRef":"notes"},
    {"component":"Field","fieldRef":"guests"},
    {"component":"Action","actionRef":"reply.continue","label":"Review draft"}
  ]}
}
```

Each field appears once. One Action expands to the host's actual event, fixed
context and all live `/form/<field>` values in top-level context keys. The macro
name is not the emitted event name. Field names cannot replace fixed context.
The optional `formRoot` must be `/form`. The receiving application owns callback
authentication, authorization and submission validation.

Use `string`, `integer`, `date`, `boolean` or `choice[]`; single choices use an
array, options `{label,value}` and `maxItems:1`. Fields need `label` and `initial`.
Numeric initials must be safe integers within bounds. Dates are ISO dates or
empty drafts. Selected values must belong to the options. Empty required drafts
are allowed; declared upper limits and value types still apply. Use a multiline
hint for long text. Preserve exact host required/bounds rules.

## Fresh follow-ups

After verifying the callback, supply a new display-only host:

```json
{"surfaceId":"visit-review","interactive":false,"currentValues":{"guests":4}}
```

Compile a new envelope with empty fields. Bind string values at `/data/<name>`
or format numeric values with a typed function, for example:

```json
{"fields":{},"document":{"component":"Text","text":{"call":"formatNumber","args":{"value":{"path":"/data/guests"}}}}}
```

The compiler emits a full new card; it does not update an existing surface.

## Limits and receipts

Use a maximum of 20 declared fields and 256 native components, including
generated wrappers and labels. Both the 16-edge component depth bound and the
32-level JSON depth bound apply; nested arrays and slot objects consume JSON
levels as well. Source and published native JSON are each at most 1 MiB.
Unsupported properties, duplicate JSON keys, external resources, conflicting
authority, malformed hints and unknown bindings fail with structured diagnostics.
No card is published after a rejection. Repair the original source and use a
fresh output directory. Compilation never deletes an existing output directory.

Successful compilation writes the original `source.json` and `host.json`, the
effective `declared-host.json`, `card.a2ui.json` and `report.json`. The report binds
source/host/package/native hashes, native Schema and new-card preflight, source
pointers and any lossless normalization. A published PASS artifact can be reopened
by the packaged `lint`. Visual quality, SDK behavior, delivery and business
execution require separate validation.

For `prepare-authoring`, use the current [keyed grant contract](authoring.md#prepare-authoring-grant),
not the legacy `interactive` host above. Preparation produces keyed inputs;
it does not extend the evaluated-v1 compiler.
