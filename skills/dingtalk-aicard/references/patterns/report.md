# Report: metrics, records, and conclusions

Use for a data summary, analytical report, monitoring, or execution result. Select combinations for the content; a text-only report does not need a chart.

| Needed presentation | Optional components | When to choose them |
|---|---|---|
| Conclusion and analysis | `Markdown` | Continuous explanation, paragraphs, and inline emphasis |
| A few adjacent metrics | `Row > Column(Text, Text, Text)` | Label, value, and change in each group; an optional Card can provide a local background |
| Metrics at wide and narrow widths | `ColumnLayout > metric groups` | Query and enable `responsive` when narrow layouts must become vertical; this is not an automatic wrapping grid |
| Status or exception list | `Column/List > Row(Icon/Tag, Text)` | Status and separate explanation per item; choose a registered icon |
| Static tabular records | `Markdown` with table syntax | Preserve requested columns and values; use native Table for binding, pagination, or an explicit native-table requirement |
| Trend or distribution | `Chart` | Data suited to a graphic; query its contract, and add a table separately when useful |
| Method and full report | `CollapsiblePanel`, `File`, or `Link` | Supplemental details, an attachment, or a real detail destination |

See [information roles](../design.md#2-information-roles-and-blocks) for the underlying layout notation.

Use a Markdown table for static tabular data. Use native `Table` when the request names it or requires row binding or local pagination. Preserve all requested columns and values and query the selected component contract. `Table.data` is structured data and its pagination runs locally. `Chart.data` holds chart type and data, not component IDs. `ColumnLayout.columns` does not automatically wrap any number of items into groups; build actual columns according to its responsive contract.

Preserve numeric units, time ranges, and comparison baselines. Do not represent missing data as zero. Use [layout guidance](../design.md#3-host-behavior-and-layout), [text hierarchy](../design.md#5-hierarchy-and-density), and [color guidance](../design.md#4-color-discipline) rather than copying cramped, truncated, or gradient-heavy sample cards.

The [data report example](../protocol/examples/data-report.json) illustrates protocol capabilities and field shapes; it illustrates native Table and does not impose that representation when the request permits a Markdown table.

In that example, the full table dataset is supplied once for local pagination. Loop bindings are relative to each row. The Stack includes both its base child and a referenced corner label.
