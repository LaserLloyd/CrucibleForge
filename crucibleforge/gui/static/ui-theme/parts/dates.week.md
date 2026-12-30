# dates: the hours of a week

Part of [dates](dates.md).

```html
<input type="hidden" name="hours" data-ui-week value='{"mon":[["09:00","17:00"]]}'>
```

```js
const hours = UIComponents.week(element, { value: settings.hours, step: 15, onChange: (value) => save(value) });
UIComponents.week.now(settings.hours);        // true: it is within them now; a second value is another Date
UIComponents.week.text(settings.hours);       // "Mon – Fri 09:00 – 17:00; Sat 22:00 – 06:00"
```

**The value** is plain JSON, a list of ranges for each of `mon` `tue` `wed` `thu` `fri` `sat` `sun`, in order and without overlap; `24:00` is the end of a day. A range you give that ends before it begins (`["22:00", "06:00"]`) goes on into the next day; you get it back as two, `["22:00", "24:00"]` and `["00:00", "06:00"]` on the day after.

| Option | In HTML | Meaning | Default |
|---|---|---|---|
| `value` | `value` | the hours | none |
| `step` | `data-step` | minutes the mouse and the keys go by | 30 |
| `from` `to` | `data-from` `data-to` | the hours that are drawn; others stay in the value | the whole day |
| `quick` | `data-quick="false"` | the line above: one range for every day, weekdays, the weekend; undo; clear | on |
| `readOnly` | `data-readonly` | only to look at | off |
| `first` | | the first day; else as the country has it | |
| `label` | `data-label` | what it is called | "Hours of the week" |
| `onChange(value)` | | after each change; also the event `ui-week`, and `change` on the input | |

Returns `{ value, text, node, undo(), redo(), destroy() }`; `value` can be set.

**By mouse:** drag over what is free, across several days too; drag a range to move it, its ends to make it longer; a press adds an hour or opens the exact times, to the minute, with "also every day". **By finger:** the same after a short rest; without the rest the page scrolls. **By keyboard:** the names of the days add; on a range the arrows move it, with Shift its end, with Alt its beginning, Enter opens the times, Delete removes, Ctrl+Z and Ctrl+Y go back and forth.

Ranges that touch become one. The size of an hour is `--ui-hour` (24px).
