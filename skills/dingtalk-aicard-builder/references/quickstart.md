# Tree creation quickstart

Preserve the user's facts, wording, units and requested interactions. Keep complete entity names and table labels verbatim; do not shorten them. Calculate derived quantities from the supplied facts. Use neutral surfaces and visible text for essential information.

When condensing content, keep each retained claim together with the conditions, exceptions and negation that determine its meaning or applicability. A display-only or brevity request changes presentation, not those relationships. Respect explicit exclusions; omit unrelated background. Before compiling, compare the visible content with the request for missing qualifications or changed meaning. Syntax validation does not check factual completeness.

The input is one JSON object with schema `aicard-keyed-layout/v1` and a nested `document`. Give each component a unique persistent `key`. Use `children` for Column and Row and `child` for Button. Use literal strings for Text.text and Markdown.content. For ordinary tables use a Markdown table. Use native Table when explicitly requested, with `data.meta` entries `{colKey,colName,type:"text"}` and `data.data` rows keyed by colKey.

For titles use Text with `bold:true`, as in the example. Text.variant only accepts
`body` or `caption`; `heading`, `title` and `h1` are invalid. Omit variant for ordinary text.

```json
{"schema":"aicard-keyed-layout/v1","document":{"component":"Column","key":"body","children":[{"component":"Text","key":"title","text":"Service update","bold":true},{"component":"Markdown","key":"details","content":"- First detail\n- Second detail"}]}}
```

Compile common display cards directly with literal content. Query the installed public guide or explain for unfamiliar components, functions and nested shapes. Use --data for ordinary text bindings. For requested editable controls or feedback events without a business host, use --trust author with optional --data to draft the card. This grants no execution or storage rights.

For a form with trusted business processing, declare typed fields and presentation copy
`{title?,description?,submitLabel}` from the request. With the trusted host grant,
run `prepare-authoring --starter-layout --presentation copy.json`. The command
writes `layout.json` with native controls, visible labels, bindings, bounds and
the exact granted submit action/checks. Compile this file directly using the
returned `creation.json`; do not rewrite it solely to submit it.

For a custom layout, edit the prepared source or use `--compact-guide` to obtain
control recipes. Keep a persistent Text label for NumberInput, Switch,
ChoicePicker and DateTimeInput. Preserve controls' keys and the exact
granted submit key, action and checks. Query additional
public contracts only for unfamiliar components or functions. A starter supports
one form submission; use a custom layout for multiple submissions or extra
actions. Only claim business execution or storage after confirmation from the responsible host.
