# Components (48)

Generated from the bundled protocol; do not edit.
This is a native protocol index. Use the [authoring reference](../authoring.md) for the supported Tree route.
Query `explain NAME` for descriptions, defaults and examples.
Every component also accepts `id`, `accessibility`, `metadata`, `weight` and `hover` (`str|{text!: str|{path}}|{content!: id}`).

Type notation: `str`, `num`, `int`, `bool`; `T[]` is a list; `"a"|"b"` is an enum;
`!` marks a required field. A trailing `~` means the field also accepts logic:
a data binding `{"path": "/x"}` or a function call `{"call": "gt", "args": {...}}`
whose result has that type. `Action` is `{"event": {"name", "context"?}}` or
`{"functionCall": {"call", "args"?}}`; `Check` is `{"condition": bool~, "message": str}`;
`children` is `id[]` or a template `{"componentId": id, "path": "/list"}`.

## Layout and content

- **Button**: The public `Button` component<br>
  `checks: Check[]; child!: id; variant: "default"|"primary"|"borderless"|{path}|call; action!: Action; disabled: bool~; fallbackMarkdown: str; visible: bool~`
- **Card**: Single-child card container with padding, background, and rounded corners<br>
  `child!: id; backgroundColorToken: ColorToken~; backgroundColor: str|object|{path}|call; cornerRadius: num~; borderWidth: num~; borderColor: str~; borderColorToken: ColorToken~; padding: num; fallbackMarkdown: str; visible: bool~`
- **Column**: Child nodes are stacked from top to bottom<br>
  `children!: children; justify: "start"|"center"|"end"|"spaceBetween"|"spaceAround"|"spaceEvenly"|"stretch"; align: "center"|"end"|"start"|"stretch"; backgroundColor: str~; cornerRadius: num~; borderWidth: num~; borderColor: str~; borderColorToken: ColorToken~; action: Action; padding: num; gap: num; backgroundColorToken: ColorToken~; fallbackMarkdown: str; visible: bool~`
- **Divider**: Horizontal or vertical separator line<br>
  `axis: "horizontal"|"vertical"; borderWidth: num~; borderColor: str~; borderColorToken: ColorToken~; fallbackMarkdown: str; visible: bool~`
- **Icon**: DingTalk icon set and loading status<br>
  `name!: IconName|{path}|call; colorToken: ColorToken~; customLightColor: str~; customDarkColor: str~; fallbackMarkdown: str; visible: bool~`
- **Image**: Image display with a dark-theme image alternative<br>
  `url!: str~; darkUrl: str~; fit: "contain"|"cover"|"fill"|"none"|"scaleDown"; variant: "icon"|"avatar"|"smallFeature"|"mediumFeature"|"largeFeature"|"header"; cornerRadius: num~; previewEnabled: bool; fallbackMarkdown: str; visible: bool~`
- **Markdown**: Markdown headings, lists, code, and quotes<br>
  `content!: str~; fallbackMarkdown: str; visible: bool~`
- **Row**: Child nodes are arranged from left to right<br>
  `children!: children; justify: "start"|"center"|"end"|"spaceBetween"|"spaceAround"|"spaceEvenly"|"stretch"; align: "start"|"center"|"end"|"stretch"; backgroundColor: str~; cornerRadius: num~; borderWidth: num~; borderColor: str~; borderColorToken: ColorToken~; action: Action; padding: num; gap: num; backgroundColorToken: ColorToken~; fallbackMarkdown: str; visible: bool~`
- **Tag**: Semantic tag whose theme determines text color, background color, border color, and border width together<br>
  `text!: str~; theme: "black"|"gray"|"red"|"orange"|"green"|"blue"|{path}|call; variant: "filled"|"hollow"|{path}|call; maxWidth: num; fallbackMarkdown: str; visible: bool~`
- **Text**: Text, font size, color, and streaming state<br>
  `text!: str~; variant: "caption"|"body"|{path}|call; sizeToken: SizeToken; bold: bool~; italic: bool~; strikeThrough: bool~; colorToken: ColorToken~; customLightColor: str~; customDarkColor: str~; maxLine: int; icon: {name: str~, url: str~, darkUrl: str~}; textEffect: "shimmer"; onLinkClick: Action; fallbackMarkdown: str; visible: bool~`

## Composition

- **ButtonGroup**: A row of buttons arranged side by side, each button comes with its own text and action<br>
  `buttons!: ({label!: str~, variant: "default"|"primary"|"borderless", disabled: bool, action: Action, metadata: any})[]; responsive: bool; gap: num; fallbackMarkdown: str; visible: bool~`
- **CardHeader**: Unified card header with a theme, dynamic title, dark-theme icon, and trailing content<br>
  `title!: str~; theme: "blue"|"red"|"orange"|"green"|"pink"|"purple"|"yellow"|"water"|"olive"|{path}|call; icon: str~; darkIcon: str~; trailing: id; fallbackMarkdown: str; visible: bool~`
- **CollapsiblePanel**: Unified collapsible panel, collapsed by default<br>
  `title!: str; textEffect: "shimmer"; icon: str; darkIcon: str; variant: "indented"|"reasoning"|{path}|call; defaultExpanded: bool; maxHeight: num; children!: children; colorToken: ColorToken~; customLightColor: str~; customDarkColor: str~; fallbackMarkdown: str; visible: bool~`
- **ColumnLayout**: Responsive columns from one to six<br>
  `children!: children; columns: int; gap: num; columnWidths: (num|"auto")[]; contentAlignment: "topStart"|"topCenter"|"topEnd"|"centerStart"|"center"|"centerEnd"|"bottomStart"|"bottomCenter"|"bottomEnd"; responsive: bool; responsiveColumns: int; fallbackMarkdown: str; visible: bool~`
- **GridLayout**: Grid layout supporting static children and data templates<br>
  `children!: children; columns: num~; columnGap: num~; rowGap: num~; itemHeight: num; fallbackMarkdown: str; visible: bool~`
- **Link**: Clickable link text and navigation<br>
  `text!: str~; maxLine: int; action: Action; fallbackMarkdown: str; visible: bool~`
- **List**: The public `List` component<br>
  `children!: children; direction: "vertical"|"horizontal"; align: "start"|"center"|"end"|"stretch"; wrap: bool; fallbackMarkdown: str; visible: bool~`
- **Loop**: Data-driven repeated-rendering container<br>
  `children!: children & {componentId!: id, path!: str}; fallbackMarkdown: str; visible: bool~`
- **Modal**: Native overlay modal container that opens `content` in a modal when the user taps `trigger`<br>
  `trigger!: id; content!: id; title: str~; fallbackMarkdown: str; visible: bool~`
- **ScrollView**: A horizontal or vertical scroll container<br>
  `direction: "horizontal"|"vertical"; autoScrollOnUpdate: bool; maxHeight: num; children: children; action: Action; fallbackMarkdown: str; visible: bool~`
- **Stack**: Z-axis stacking container: A<br>
  `child!: id; overlays: ({child!: id, position!: "topStart"|"topCenter"|"topEnd"|"centerStart"|"center"|"centerEnd"|"bottomStart"|"bottomCenter"|"bottomEnd"})[]; backgroundColorToken: ColorToken~; backgroundColor: str~; cornerRadius: num~; borderWidth: num~; borderColor: str~; borderColorToken: ColorToken~; padding: num; action: Action; fallbackMarkdown: str; visible: bool~`
- **Tabs**: Tab header and content panel<br>
  `tabs!: {title!: str~, child!: id, action: Action, metadata: any}[]; fallbackMarkdown: str; visible: bool~`

## Inputs

- **CheckBox**: Boolean selection<br>
  `checks: Check[]; label!: str~; value!: bool~; action: Action; fallbackMarkdown: str; visible: bool~`
- **CheckableImageList**: Selectable layout for one to nine images, cropped to 4:3 with row and column gaps of 12<br>
  `images!: (str|object)[]; value!: {path}; previewEnabled: bool; columns: int; fallbackMarkdown: str; visible: bool~`
- **CheckboxListMulti**: Multi-select list and local state<br>
  `children!: children & {componentId!: id, path!: str}; selectedIndexes: int[]; size: "small"|"middle"|"large"; disabled: bool~; contentCheckable: bool; action: Action; value: {path}; fallbackMarkdown: str; visible: bool~`
- **ChoicePicker**: The public `ChoicePicker` component<br>
  `checks: Check[]; label: str~ (a prompt in dropdown only; chips and checkbox do not show it); variant: "multipleSelection"|"mutuallyExclusive"; options!: {label!: str~, value!: str}[]; value!: str[]~; displayStyle: "checkbox"|"chips"|"dropdown"; action: Action; disabled: bool~; fallbackMarkdown: str; visible: bool~`
- **ConversationPicker**: Call the DingTalk conversation selector<br>
  `placeholder: str; title: str; multiple: bool; maxSelections: num; value!: {path}; disabled: bool~; action: Action; fallbackMarkdown: str; visible: bool~`
- **DateTimeInput**: Date and time picker entry<br>
  `checks: Check[]; value!: str~; enableDate: bool; enableTime: bool; min: str~; max: str~; label: str~; action: Action; fallbackMarkdown: str; visible: bool~`
- **ImageUpload**: Call DingTalk image upload, fill the upload result back into the `value` binding path, and list the uploaded files line by line under the button (deletable)<br>
  `label: str; value!: {path}; disabled: bool~; requiresAuth: bool; maxFiles: num; action: Action; fallbackMarkdown: str; visible: bool~`
- **InputList**: Input list whose rows can be added and removed<br>
  `label: str~; value!: str[]~; placeholder: str~; addLabel: str~; variant: "shortText"|"longText"; disabled: bool~; action: Action; fallbackMarkdown: str; visible: bool~`
- **NumberInput**: Numeric input entry that opens an input panel and displays the result<br>
  `value!: num~; label: str~; min: num; max: num; precision: int; placeholder: str~; disabled: bool~; action: Action; fallbackMarkdown: str; visible: bool~`
- **Rating**: Star rating<br>
  `value!: num~; onTap: Action; fallbackMarkdown: str; visible: bool~`
- **Slider**: Numeric slider<br>
  `checks: Check[]; label: str~; min: num; max!: num; value!: num~; action: Action; fallbackMarkdown: str; visible: bool~`
- **Switch**: Switch state and size<br>
  `value: bool~; disabled: bool~; size: "small"|"normal"|"large"; action: Action; fallbackMarkdown: str; visible: bool~`
- **TextField**: The public `TextField` component<br>
  `label!: str~; value: str~; placeholder: str~; variant: "shortText"|"longText"; disabled: bool~; fallbackMarkdown: str; visible: bool~`
- **UserPicker**: Opens the DingTalk contact picker to select users<br>
  `placeholder: str; title: str; maxSelections: num; value!: {path}; disabled: bool~; action: Action; fallbackMarkdown: str; visible: bool~`

## Specialized

- **AudioPlayer**: Audio cover, title, and playback progress<br>
  `url!: str~; coverUrl: str~; description: str~; artist: str~; fallbackMarkdown: str; visible: bool~`
- **Avatar**: Avatar image<br>
  `imageUrl: str~; sizeType: "Standard"|"Custom"; size: "extraSmall"|"small"|"middle"; customSize: num~; fallbackMarkdown: str; visible: bool~`
- **AvatarGroup**: Avatar stacking and overflow count<br>
  `items!: {imageUrl: str, name: str}[]; maxVisible: int; fallbackMarkdown: str; visible: bool~`
- **Chart**: Unified public charts: standard data, template rendering, and responsive sizing<br>
  `data!: {path}|{type!: str, data!: object[], config: object}|{series!: object[]}; aspectRatio: "1:1"|"2:1"|"4:3"|"16:9"; height: num; fallbackMarkdown: str; visible: bool~`
- **Countdown**: Countdown and end event<br>
  `endTime!: num~ (epoch milliseconds); prefix: str~; suffix: str~; gravity: "left"|"center"|"right"; textStyleType: str; textStyle: str; onComplete: Action; onTap: Action; fallbackMarkdown: str; visible: bool~`
- **ElapsedTime**: Elapsed-time counter<br>
  `startTime: num; prefix: str~; suffix: str~; gravity: "left"|"center"|"right"; textStyleType: str; textStyle: str; fallbackMarkdown: str; visible: bool~`
- **File**: File artifact<br>
  `fileName!: str~; url!: str~; mimeType: str~; size: num~; description: str~; previewUrl: str~; onPreview: Action; fallbackMarkdown: str; visible: bool~`
- **ImageCarousel**: DingTalk image carousel component<br>
  `items!: {url!: str, linkUrl: str, title: str, description: str}[]; cornerRadius: num~; autoplayIntervalMs: int; previewEnabled: bool; fit: "contain"|"cover"|"fill"|"none"|"scaleDown"; fallbackMarkdown: str; visible: bool~`
- **ImageList**: Multiple image thumbnails and quantity aggregation<br>
  `images!: str[]; previewEnabled: bool; fit: "contain"|"cover"|"fill"|"none"|"scaleDown"; cornerRadius: num~; fallbackMarkdown: str; visible: bool~`
- **ProgressBar**: The public progress component<br>
  `variant: "bar"|"block"|{path}|call; value!: num~ (0-100, not a ratio); showLabel: bool; labelPosition: "start"|"inside"|"end"; colorToken: ColorToken~; customLightColor: str~; customDarkColor: str~; rounded: bool; size: "medium"|"small"; fallbackMarkdown: str; visible: bool~`
- **Table**: Table headers, zebra stripes, and paginated data<br>
  `data!: {path}|{meta!: object[], data!: object[]}; cellPadding: num~; imageSize: num~; pageSize: int; maxLine: int; zebra: bool; pagination: bool; pageIndex: int; scrollAreaWidth: num; fallbackMarkdown: str; visible: bool~`
- **Video**: Cover, inline playback, and control bar<br>
  `url!: str~; posterUrl: str~; fallbackMarkdown: str; visible: bool~`
