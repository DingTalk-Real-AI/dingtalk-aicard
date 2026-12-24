# Functions (42)

Generated from the bundled protocol; do not edit.
Write a call as `{"call": NAME, "args": {...}}`; calls nest wherever an argument
has a `~` type and types must match. Host-effect functions are listed for native lookup.
The evaluated Tree route uses a trusted submit event.

Type notation: `str`, `num`, `int`, `bool`; `T[]` is a list; `"a"|"b"` is an enum;
`!` marks a required field. A trailing `~` means the field also accepts logic:
a data binding `{"path": "/x"}` or a function call `{"call": "gt", "args": {...}}`
whose result has that type. `Action` is `{"event": {"name", "context"?}}` or
`{"functionCall": {"call", "args"?}}`; `Check` is `{"condition": bool~, "message": str}`;
`children` is `id[]` or a template `{"componentId": id, "path": "/list"}`.

## Core

- `and(values!: bool~[]) -> boolean` Performs logical AND on a list of boolean values
- `email(value!: str~) -> boolean` Checks that the value is a valid email address
- `formatCurrency(value!: num~, currency!: str~, decimals: num~, grouping: bool~) -> string` Formats a number as a currency string
- `formatDate(value!: any~, format!: str~) -> string` Formats a timestamp into a string using Unicode TR35 date pattern
- `formatNumber(value!: num~, decimals: num~, grouping: bool~) -> string` Formats a number with grouping and decimal precision
- `formatString(value!: str~) -> string` Uses `${/path}` for data-path interpolation
- `length(value!: str~, min: int, max: int) -> boolean` Checks string length constraints
- `not(value!: bool~) -> boolean` Performs logical NOT on a boolean value
- `numeric(value!: num~, min: num, max: num) -> boolean` Checks numeric range constraints
- `openUrl(url!: str~) -> void` Opens the specified URL in a browser or handler
- `or(values!: bool~[]) -> boolean` Performs logical OR on a list of boolean values
- `pluralize(value!: num~, zero: str~, one: str~, two: str~, few: str~, many: str~, other!: str~) -> string` Returns a localized string based on CLDR plural category of the count
- `regex(value!: str~, pattern!: str) -> boolean` Checks that the value matches a regular expression string
- `required(value!: any) -> boolean` Checks that the value is not null, undefined, or empty
- `setData() -> void` Updates 1 to 32 local data model paths immediately on the client and triggers reactive re-projection for dependent properties

## Expressions

- `add(a!: num~, b!: num~) -> number` Represents adding two numbers together
- `arrayFind(value!: any~, target!: any~) -> any` Finds a matching item in an array
- `arrayGet(value!: any~, index!: num~) -> any` Retrieves an item from an array
- `cond(if!: bool~, then!: any~, else!: any~) -> any` Conditional operator (ternary operator)
- `div(a!: num~, b!: num~) -> number` Divides one number by another
- `eq(a!: any~, b!: any~) -> boolean` Tests whether two values are equal
- `getLength(value!: any~) -> number` Returns the length of an array
- `gt(a!: num~, b!: num~) -> boolean` Determines whether number A is greater than number B
- `gte(a!: num~, b!: num~) -> boolean` Determines whether number A is greater than or equal to number B
- `lt(a!: num~, b!: num~) -> boolean` Determines whether number A is less than number B
- `lte(a!: num~, b!: num~) -> boolean` Determines whether number A is less than or equal to number B
- `mod(a!: num~, b!: num~) -> number` Computes the remainder of a numeric division
- `mul(a!: num~, b!: num~) -> number` Multiplies two numbers
- `ne(a!: any~, b!: any~) -> boolean` Tests whether two values are unequal
- `objectGet(value!: any~, key!: str~) -> any` Reads an object property by `key`
- `sub(a!: num~, b!: num~) -> number` Represents subtracting two numbers
- `toDouble(value!: any~) -> number` Takes a number; does not convert text.
- `toLong(value!: any~) -> number` Takes a number and truncates it; does not convert text.

## Host actions

- `copyText(text!: str|{path}|call) -> {status!: "success", data!: object}|{status!: "failed"}` Copies text
- `openChat(openConversationId!: str|{path}|call) -> {status!: "success", data!: object}|{status!: "failed"}` Opens a conversation
- `previewImages(current: str|{path}|call, urls!: (str|{path}|call)[]|{path}|call) -> {status!: "success", data!: object}|{status!: "failed"}` Previews 1–100 images
- `previewVideo(posterUrl: str|{path}|call, url!: str|{path}|call) -> {status!: "success", data!: object}|{status!: "failed"}` Previews a video
- `promptText(initialValue: str|{path}|call, message: str|{path}|call, title: str|{path}|call) -> {status!: "success", data!: {text!: str}}|{status!: "failed"}` Opens a single-line input panel
- `showConfirm(cancelText: str|{path}|call, confirmText: str|{path}|call, message!: str|{path}|call, title: str|{path}|call) -> {status!: "success", data!: {confirmed!: bool}}|{status!: "failed"}` Shows a confirmation dialog
- `showModal(buttons!: (object|{path}|call)[]|{path}|call, message!: str|{path}|call, title: str|{path}|call) -> {status!: "success", data!: {selectedId!: str}}|{status!: "failed"}` Shows a dialog with custom buttons
- `showToast(content!: str|{path}|call, type: "success"|"info"|"error") -> {status!: "success", data!: object}|{status!: "failed"}` Display a rich-text toast notification on DingTalk clients

## System

- `@index() -> number` Returns the 0-based index of the current item when rendering a dynamic list from a template
