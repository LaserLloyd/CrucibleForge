# tables: rows from data and from a server

Part of [tables](tables.md).

| In a column | |
|---|---|
| `key` `label` `type` | the property of the row; the words of the head; `text` `number` `date` `choice` `switch` |
| `value(row)` | the value, where it is not `row[key]`: what sorts, filters and adds up |
| `show(row, value)` | what stands in the cell: a text or an element, a new one each time |
| `format` | options of `Intl.NumberFormat` or `Intl.DateTimeFormat` |
| `choices` | for `choice`: `['a', 'b']` or `[{ value, label, icon, hint }]` |
| `text(row)` | what goes into the CSV |
| `align` `className` `hint` | `'end'` or `'start'`; a class on the cells; a hint on the head |

| Option | |
|---|---|
| `rows` | a list, a promise of one, or a function that gives either: it is asked again by Retry and `reload()` |
| `id` | the property that tells rows apart, or a function. Default `id`; without one, the place in the list |
| `rowClass(row)` | a class for its row |
| `empty` | a text, `{ icon, title, text, action }`, or an element for when there is nothing |
| `onState(state)` | after a change of the view, to keep it on your server |

**Any number of rows.** From 150 on only those in sight are in the page, tens of thousands scroll as well as ten. The browser's own search cannot see the others, so Ctrl+F inside such a table goes to the table's search first; pressed there once more it is the browser's. Screen readers are told how many rows there are and which one this is.

**From a server, page by page:**

```js
UIComponents.table(host, {
  columns,
  source: async ({ offset, limit, sort, filters, search, signal }) => {
    const answer = await fetch('/api/runs', { method: 'POST', signal, body: JSON.stringify({ offset, limit, sort, filters, search }) });
    return answer.json();          // { rows: [...], total: 48210, totals: { size: 912 } }
  }
});
```

Sorting, filtering and searching are then the server's: `sort` is `[{ key, way: 'asc' | 'desc' }]`, `filters` has for each column `{ text }`, `{ min, max }`, `{ from, to }` or `{ in: [...] }`. A plain list instead of `{ rows, total }` works too: it goes on for as long as pages come back full. Groups are not offered. Give `choices` for a `choice` column.

**What it returns**

| | |
|---|---|
| `rows` | get or set; `shown`: those that show, in order |
| `update()` `update(id)` | after you changed rows: all, or one |
| `sort(key, 'asc' or 'desc')` `filter(key, filter)` `group(key)` `show(key, on)` | as if by hand; `filter(key, null)` takes it away |
| `state` | get or set: sort, filters, order, hidden, widths, group, density |
| `loading()` `fail(error)` | say so in its place; `fail({ title, text, details, retry })` too |
| `reload()` `reset()` | the rows again; the first view again |
| `csv()` `copy()` `export('file.csv')` | promises |
| `columns()` | which show, as items for `menu()` |
| `selected` `expand(id, on)` `edit(id, key)` | see [tables.edit.md](tables.edit.md) |
| `node` `destroy()` | |

`UIComponents.table.of(element)` finds the one that is there.
