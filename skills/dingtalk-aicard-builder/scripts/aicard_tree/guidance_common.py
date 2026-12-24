"""Shared authoring rules and self-contained native contract context."""
import json

from .bundle import contract_bundle
from .contracts import COMPONENTS
from .resources import PROTOCOL


COMMON = '''Native ProgressBar.value is a percentage on a 0-100 scale: 70 means 70%, 0.7 means 0.7%. Never guess units.
Preserve every requested entity, value, unit, qualifier and relationship.
Derive conclusions from the user's facts; do not invent outcomes, guarantees or actions.
Use a clear title, concise summary and coherent detail groups. Keep comparable facts
together. Tables represent tabular comparisons: one row per compared record (entity,
version, item) and exactly one column per attribute; state unit conversions and derived
comparisons in text unless a column is requested. Charts retain labels and units; Chart has
no title field, so name each chart with a Text directly before it in the same container.
Progress represents an explicit proportion, not arbitrary workflow position.
At 360px use vertical space for long copy, controls and button labels. An explicit
line limit is not proof of visibility. Keep mandatory content initially accessible;
use disclosures only for optional details and tabs only for independent groups.
Use the exact typed field and submit conventions below. Every field appears once;
the final Button submits the current whole form. Display summaries use display
components, never disabled copies of inputs. Choice, numeric and boolean controls need
adjacent visible labels. Use formatNumber/formatCurrency for numbers, never
formatString(number); project array labels into text instead of array-to-Text.
Retain exact date bindings and verify writeback in your runtime.
Return source only. Never include executable code, unsupported effects, external
assets or invented fields. Use the included self-contained contract bundle for native properties.
Static List accepts literal children only; dynamic List templates are outside this profile.
Preserve explicit Row/Column or HTML flex direction; gap does not imply direction.
Public multiline hints require TextField.variant=longText; preserve line breaks.
Default-value annotations describe initial defaults, not live current values.
If a label claims a current value, bind it to that current value instead of a literal.
When repairing, address every diagnostic while preserving all task facts and
explicit styling. No business-answer feedback is provided by this compiler.'''

SHARED_FIDELITY_RULES = """Do not author native message envelopes, component IDs or model overrides. Preserve host field rules and use separate Text nodes for explanatory annotations.
Literal ProgressBar.value must be finite and within 0–100; 0.7 remains 0.7 percent and is never inferred as 70. Bound values retain the documented renderer range restriction.
formatCurrency needs an explicit currency code, never a currency symbol. Literal lowercase codes normalize to uppercase with a receipt.
Codes must be in the following finite local registry (captured from Node v24.19.0 Intl supported currencies); CNY/USD/EUR/JPY/GBP are supported examples. The registry is a profile boundary, not a complete ISO registry claim.
Use only task/host-authorized codes. Unknown codes and ambiguous symbols fail; the compiler never guesses CNY from a symbol. Dynamic currency expressions require separate runtime validation.
Unknown component properties remain native-lint failures, never silently discarded."""

COMPOSITION_GUIDANCE = """Default ordinary information cards to neutral or host-owned surfaces. Use spacing, headings and dividers before adding filled panels. Comparable panels use the same neutral surface unless color encodes a requested distinction. Reserve tinted backgrounds for intentional emphasis; do not color every section or add a different hue merely because there are multiple columns. Preserve explicit user/reference styling; charts and meaningful states may need multiple colors.
For ordinary text items and procedural steps, use Markdown content with unordered (-) or ordered (1.) list syntax; preserve supplied order, numbering and nesting. If marker contrast is inadequate and numbers matter, write readable Text numbers. Reserve status icons for actual states. Use native List for repeated complex component entries or supported data templates, not to obtain automatic markers: List has no ordered/unordered marker property. Keep dynamic template support within the selected authoring profile. Use explicit numbers when complex component entries need numbering.
Business completion ratios and remaining tasks use ProgressBar plus ordinary lists. block.progress describes Agent/tool execution; use it only for an actual execution stream, not merely because the request contains the word progress."""


COLOR_GUIDANCE = """Color token roles: choose the painted part first, then the token.
These are authoring rules, not narrower protocol enums. Native lint alone does not check semantic roles.
The Skill compile command rejects common_level1_base_color through common_level4_base_color and the nine extended_HUE6_color text tokens in Row/Column/Card.backgroundColorToken with COLOR_ROLE_MISMATCH. Repair the original source using suggestedTokens; the compiler does not replace colors. Other role guidance still requires author review.
In these authoring routes, Text.colorToken paints foreground text; backgroundColorToken paints a container surface; borderColorToken paints a border or Divider.
Use only properties supported by the actual component. Other colorToken fields are component-specific: ProgressBar.colorToken paints the progress fill, not its label.

| Token or family | Intended role | Authoring field / restriction |
| --- | --- | --- |
| common_level1_base_color | Primary text and icons | Text.colorToken; never backgroundColorToken |
| common_level2_base_color | Optional secondary text and icons | Not required facts: below 4.5:1 on the native gray canvas and light tints; never backgroundColorToken |
| common_level3_base_color | Tertiary text and icons | Text.colorToken; never backgroundColorToken |
| common_level4_base_color | Disabled text and icons | Foreground only; not ordinary body text and not a background |
| common_bg_color | Base content background | backgroundColorToken; not text color |
| common_fg_z1_color | Raised content-area background | backgroundColorToken; fg means a foreground SURFACE, not text |
| common_line_light_color, common_line_hard_color | Divider and border | borderColorToken; not a text or surface substitute |
| extended_HUE0_color | Tinted background | backgroundColorToken; never text color |
| extended_HUE1_color | Tinted border | borderColorToken; not text or background |
| extended_HUE6_color | Large accent text or icon | Text.colorToken for large bold accents only (on white: yellow 1.7:1, orange 2.3:1, blue 3.8:1; only purple and deeppurple reach 4.5:1); never ordinary required text or backgroundColorToken |
| common_link_color | Link text or highlighted border | Text.colorToken or borderColorToken; not a content background |
| common_stamp_color | Watermark foreground | Only watermark content; not ordinary text or a content background |
| common_red1_color, common_orange1_color, common_green1_color | Danger, warning, success emphasis | Use for status emphasis where the component contract and measured contrast support it; for a tinted panel use the matching extended_HUE0/1 roles with common_level1_base_color text |
| theme_primary3_color | Theme surface | backgroundColorToken; not text color |
| theme_primary1_color, theme_primary2_color | Main theme emphasis, light theme decoration | Context-dependent; use the component contract, not as default body text or a generic surface |
| theme_primary_hover_color, theme_primary_press_color | Hover and pressed feedback | State-specific only; choosing the token does not implement hover or press behavior |
| common_white1_color through common_white6_color; common_black1_color through common_black6_color | White/black overlays | Deliberate compositing only; not default text/surface tokens; alpha and resolved color depend on the host |

HUE is exactly one of blue, darkgreen, deeppurple, green, magenta, orange, purple, red, yellow. Each has only suffixes 0, 1, 6. Never invent intermediate tokens.
The 0/1/6 role rule applies only to extended_HUE tokens, not to common_* or theme_* names.
For a normal panel, omit its background token or use common_bg_color/common_fg_z1_color, with common_level1_base_color text.
For a colored panel, pair background extended_blue0_color and border extended_blue1_color (or the same two roles in another hue) with common_level1_base_color text. In light mode, extended_HUE6_color text on its own HUE0 tint measures 1.6:1 (yellow) to 4.4:1 (deeppurple) and common_level2_base_color 4.3:1 to 4.5:1, all below the 4.5:1 text minimum; common_level1_base_color exceeds 14:1 on every tint.
Wrong: Column.backgroundColorToken=common_level1_base_color or extended_blue6_color. Correct: common_fg_z1_color or extended_blue0_color respectively.
Do not use a text token to simulate a dark panel. A deliberately inverted design needs separately specified foreground/background styling and verification in both themes; nested text does not automatically invert.
Use Tag for compact status labels with explicit wording. Tag.theme selects text, fill and border together. Verify semantic themes in the renderer and use measured readable colors for strict quality. Use common_level1_base_color at full opacity for essential text on gray or tinted surfaces; level2 measures 4.42:1 on the native gray canvas.
Verify foreground/background contrast in the renderer in light and dark themes. A valid token, or even a semantic token pair, is not a measured contrast guarantee."""


KEYED_COLOR_GUIDANCE = """Use registered tokens supported by the component. Text.colorToken is foreground. Row/Column/Card/Stack.backgroundColorToken is a surface. ProgressBar.colorToken paints its fill. The compiler reports COLOR_ROLE_MISMATCH for unambiguous text tokens used as container backgrounds.
Use common_level1_base_color at full opacity for required text. common_level2_base_color measures 4.42:1 on the pinned gray canvas. Avoid lower emphasis and decorative text colors for necessary facts.
Omit the container fill where supported, or choose common_bg_color or common_fg_z1_color. For a blue tint, use extended_blue0_color as the fill and optionally extended_blue1_color as the border. For an orange tint, use extended_orange0_color. For other colors, look up an exact name in ColorToken before authoring.
Use Tag for compact status labels, choosing its theme by status meaning. Theme controls text/fill/border; report measured readability defects with renderer/theme evidence rather than banning semantic colors. Theme/overlay/hover/link tokens have specific roles; query references/catalog/tokens.md for these rather than inventing roles. These measurements predict one light renderer only. Preserve explicit styling and verify actual light/dark contrast; normal text needs 4.5:1. Unknown measurements require review, not a false PASS."""


def native_bundle():
    contracts = {}
    for path in sorted(PROTOCOL.glob('catalog-components-*.json')):
        for name, schema in json.loads(path.read_text(encoding='utf-8'))['components'].items():
            if name in COMPONENTS and name != 'Link':
                contracts[name] = schema
    bundle, _ = contract_bundle(contracts, PROTOCOL)
    color = json.loads((PROTOCOL / 'common-types-visual.json').read_text(encoding='utf-8'))['$defs']['ColorToken']
    bundle['referencedDefinitions']['common-types-visual.json#/$defs/ColorToken'] = color
    return bundle
