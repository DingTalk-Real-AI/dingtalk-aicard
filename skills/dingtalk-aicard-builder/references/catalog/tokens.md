# Design Tokens

Generated from the bundled protocol; do not edit.
A Token follows the host theme. Set supported native token fields on nested component objects.
Use text tokens for foregrounds and surface tokens for backgrounds. Verify contrast in the target theme.

## Colors (57)

### Role-to-property rules

Color token roles: choose the painted part first, then the token.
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
Verify foreground/background contrast in the renderer in light and dark themes. A valid token, or even a semantic token pair, is not a measured contrast guarantee.

### Hue families

`extended_HUE0_color` fills an area, `extended_HUE1_color` outlines it and `extended_HUE6_color` emphasizes
text in that color scheme. A same-hue fill and border are a coherent default for one highlighted region; neutral borders are also valid.

Hues: `blue`, `darkgreen`, `deeppurple`, `green`, `magenta`, `orange`, `purple`, `red`, `yellow`.

### Others

| Token | Use |
|---|---|
| `common_level1_base_color` | Primary text and icons: titles, body text, and other main information |
| `common_level2_base_color` | Secondary text and icons: secondary information and auxiliary icons |
| `common_level3_base_color` | Tertiary text and icons: weaker supplementary information |
| `common_level4_base_color` | Text and icon color in a disabled state; only conveys visual state |
| `common_stamp_color` | Watermark color: low-interference watermark content |
| `common_link_color` | Hyperlink text and highlight border color |
| `common_bg_color` | Background color of the area: the background of a page or content area |
| `common_fg_z1_color` | Foreground area background color: content areas on top of the base background |
| `common_line_light_color` | Weak divider: lighter content separation |
| `common_line_hard_color` | Strong divider line: content separation where a clearer boundary is needed |
| `common_red1_color` | Danger state color; used to convey dangerous or erroneous semantics |
| `common_orange1_color` | Warning state color: prompts that require the user's attention |
| `common_green1_color` | Success state color: success or completion feedback |
| `theme_primary3_color` | Theme background color: the background of areas that carry the theme style |
| `theme_primary2_color` | Light theme color: lighter theme color highlights and auxiliary decoration |
| `theme_primary_hover_color` | Theme hover color: the visual feedback of the theme color when the pointer hovers |
| `theme_primary1_color` | Theme primary color: main theme emphasis |
| `theme_primary_press_color` | Theme pressed color: the visual feedback of the theme color when pressed |
| `common_white1_color` to `common_white6_color` | White overlay, from the strongest down to 5%; the host theme sets the transparency |
| `common_black1_color` to `common_black6_color` | Black overlay, from the strongest down to 5%; the host theme sets the transparency |

## Font sizes (12)

| Token | Use |
|---|---|
| `common_largetitle_text_style__font_size` | Main title: the heading for a page or major content section |
| `common_supertitle_text_style__font_size` | Extra-large title: the main title for a page or module |
| `common_h1_text_style__font_size` | Level 1 heading: card or content area titles |
| `common_h2_text_style__font_size` | Level 2 heading: content-group headings |
| `common_h3_text_style__font_size` | Level 3 heading: smaller-level content titles |
| `common_h4_text_style__font_size` | Level 4 heading: subheadings or supplementary information under a heading |
| `common_body_text_style__font_size` | Main text: the primary content |
| `common_action_text_style__font_size` | Action text: buttons, links, and other operational copy |
| `common_description_text_style__font_size` | Auxiliary explanation: secondary information and supplementary notes |
| `common_footnote_text_style__font_size` | Footnotes: sources, notes, image captions, or status tags |
| `common_tiny_text_style__font_size` | Small text prompts: subtle hints in space-constrained scenarios |
| `common_subhead_text_style__font_size` | Subtitle: supplementary information below the title |

## Icons (24)

Use a native icon name only on supported component properties.

`Search_L_outlined` (search. used for searching, searching content, searching files, searching images), `Language_L_outlined` (language-switch icon. used for web search in the design mock), `CodeProgram_L_outlined` (code. used to run commands in a terminal), `Picture_L_outlined` (image. used to generate images), `Folder_L_outlined` (folder. used for reading files), `Edit_L_outlined` (edit or pen icon. used for writing and creating files), `ListView_L_outlined` (list view 1. used to list files), `ManagementBackground_L_outlined` (admin console icon. the design mock uses it for browser access), `Tool_L_outlined` (tools. used to call tools, workspace toolset, mcp toolset, dws toolset, mcp invocation, and gen…), `Delete_L_outlined` (delete. used for file deletion), `SpinLoading_L_outlined` (loading spinner icon. used for skill loading and other loading states; the icon name itself doe…), `UploadOne_L_outlined` (upload. used for file upload), `DownloadAndSave_L_outlined` (download and save. used for file downloads), `Check_L_outlined` (check mark. used to indicate completion or success), `Copy_L_outlined` (copy. used to copy text, content, or results), `Close_L_outlined` (close, cross. used to close pop-ups, panels, or pages), `More_L_outlined` (more, ellipsis, three dots. used to open more action menus), `Error_L_outlined` (warning, error reminder, circle with exclamation mark. used to indicate operation failure or ab…), `InformationThere_L_outlined` (information prompt, circular letter i. used to display instructions or additional information), `Setting_L_outlined` (settings, gear. used to open settings or adjust configurations), `ExpandThere_L_outlined` (expand. used to enlarge the content area or expand the panel), `Collapse_L_outlined` (collapse. used to minimize the content area or collapse the panel), `Link_L_outlined` (link, chain. used to insert a link or open a related address), `Share_L_outlined` (share, forward. used for sharing content, conversations, or results)
