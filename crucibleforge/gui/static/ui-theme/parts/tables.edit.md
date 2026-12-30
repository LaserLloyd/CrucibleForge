# tables: choosing, opening and editing

Part of [tables](tables.md).

```js
UIComponents.table(host, {
  columns: [{ key: 'name', edit: true }, { key: 'size', type: 'number', edit: { min: 0 } }, { key: 'state', type: 'choice', choices: ['new', 'done'], edit: true }, { key: 'on', type: 'switch', edit: true }],
  rows, select: true,
  actions: [{ label: 'Delete', icon: 'trash', danger: true, run: (rows, table) => remove(rows) }],
  expand: (row) => details(row),
  onEdit: (row, key, value) => save(row.id, key, value)
});
```

| Option | Meaning |
|---|---|
| `select` (`data-select`) | a tick for each row and one for all; `'one'`: only one at a time |
| `actions` | buttons in a bar while rows are chosen: `{ label, icon, danger, disabled, run(rows, table) }`, or a function of the chosen rows that gives them |
| `onSelect(rows)` | after each change; `table.selected` gives the rows and takes ids or rows |
| `expand(row)` | what opens under a row: a text, an element, or a promise of one |
| `onOpen(row, event)` | a press on a row beside its buttons and links, or Enter |
| `onEdit(row, key, value)` | see below |

**Editing.** `edit: true` on a column, or attributes for its field: `{ min, max, step, maxlength, pattern, placeholder }`; `blank: true` lets a choice be empty. The kind of field follows `type`; a `switch` is a switch in the cell. `onEdit` decides:

- nothing or `true`, also from a promise: saved. The table writes `row[key]` itself, or calls the column's `set(row, value)`.
- `false`, a text, or an error: not saved. The words are shown at the cell, and the field stays open with what was typed.

While a promise runs the cell is dimmed. The row stays in its place; the next sorting moves it.

**By keyboard** (a table with a column to edit): the arrows go from cell to cell, Home and End along the row, with Ctrl to the first and last row, Page up and down. Enter, F2 or simply typing begins; Enter saves and goes down, Tab saves and goes on to the next cell to edit, with Shift back, Escape leaves it as it was. Leaving the field saves too. By mouse a double click begins, by finger a second tap.

**In a table without editing**, but with `select` or `onOpen`: up and down go from row to row, Space chooses, Enter opens. Shift and a tick choose all in between.

**In a table that is in the page** `data-edit` on the `<th>` does the same; pass `onEdit` in the script. It gets the `<tr>` as its row.

**Do not** draw the table anew after an edit: it shows the new value already. `update(id)` is for what else changed in the row.
