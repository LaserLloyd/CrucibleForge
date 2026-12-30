# tables

Tables with search, filters, columns to move, resize and hide, sorting by several, rows to choose, open and edit, groups, totals, and any number of rows. Files: `ui-tables.js`, `ui-tables.css`. Needs: core, `ui-layers.js`, `ui-lists.js`, `ui-menus.js`, `ui-select.js`, `ui-dates.js`. More: [rows from data and a server](tables.data.md), [choosing, opening and editing](tables.edit.md).

**A table that is in the page:**

```html
<table class="ui-table" data-ui-table="models" data-tools>
  <thead><tr><th data-sort>Name</th><th data-sort="number" data-total="sum">Size</th><th data-sort="date">Added</th></tr></thead>
  <tbody><tr><td>Small 9</td><td data-value="5100000000">5.1 GB</td><td>2026-11-02</td></tr></tbody>
</table>
```

**A table from data:**

```js
const table = UIComponents.table(host, {
  name: 'models', rows,
  columns: [{ key: 'name', label: 'Name', always: true }, { key: 'size', label: 'GB', type: 'number', total: 'sum' }, { key: 'added', type: 'date' }],
  onOpen: (row) => show(row)
});
table.rows = await load();       // later: what is chosen, open and scrolled to stays
```

`table()` of the part `lists` sorts, filters and hides columns; this one takes its place where both are loaded, with the same markup.

| Option | On the `<table>` | Meaning | Default |
|---|---|---|---|
| `name` | `data-ui-table` | sorting, filters, columns, widths, groups and height of the rows are remembered under it | not kept |
| `tools` | `data-tools` | the line above: search, filter, count, view; and a menu in each head | on with data |
| `toolbar` | | nodes of your own in that line | |
| `filter` | `data-filter` | your own search field in place of the one above | |
| `sort` | | `'size'`, `{ key, way: 'desc' }` or a list | |
| `group` | `data-group` | a column's key, or `(row) => text` | |
| `sticky` | `data-sticky` | `'head'`, `'both'` (the first column too), `false` | `'head'` |
| `height` | `data-height` | px or a CSS length: it scrolls inside. Without it the page does, and cards always scroll with the page unless there are more than 150 | |
| `density` | `data-density` | `compact` `comfortable` `spacious` | the page's |
| `phone` | `data-phone` | `'cards'`: below 600px a card for each row; `'scroll'`: sideways | `'scroll'` |

| On a `<th>` | In a column | |
|---|---|---|
| `data-sort="number"` | `type` | `text` `number` `date` `choice` `switch`; without `data-sort` a column does not sort (`sort: false`) |
| `data-key` | `key` | its name in what is remembered |
| `data-first="desc"` | `first` | the highest first |
| `data-filter="choice"` | `filter` | another kind of filter, or `off` (`false`) |
| `data-total` | `total` | `sum` `mean` `min` `max` `count`, of the rows that show; or `(rows) => text` |
| `data-always` `data-hidden` | `always` `hidden` | cannot be hidden; hidden at first |
| `data-width` | `width` | px |

A cell's `data-value` is used in place of its text. A row with `data-more` is the detail of the one before it, folded away. After you change rows call `update()`.

**The head stays in sight** in a table with a `height`, and in one that fits its place; there `--ui-tables-top` says how high your own bar is.

**Events**, all bubble: `ui-table` (`detail.shown`), `ui-table-select` (`detail.ids`).

**Built in, do not write again:** Shift and a press on a head for a second sorting; heads dragged by mouse, or Alt and the arrows; widths pulled, with Alt, Shift and the arrows, or fitted by a double click; each of these in the head's menu for fingers; filters as chips that open again; copy and CSV of what shows, or of the chosen rows; no rows, no match, waiting, failed; right to left; spoken changes.
