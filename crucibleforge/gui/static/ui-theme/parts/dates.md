# dates

Days, times, months and weeks in fields one can type in, a span of two days, a calendar, and the hours of a week ([dates.week.md](dates.week.md)). Files: `ui-dates.js`, `ui-dates.css`. Needs: core, `ui-layers.js`.

```html
<input class="ui-input" type="date" name="day" min="2026-01-01" data-ui-date>      <!-- date, time, datetime-local, month, week -->
<div data-ui-range data-presets="today last7 month"><input type="date" name="from"><input type="date" name="to"></div>
```

```js
UIComponents.date(input, { off: [6, 7, '2026-12-25'], presets: ['today', 'day+1'], onChange: (value) => save(value) });
UIComponents.dateRange(from, to, { onChange: (first, last) => load(first, last) });
UIComponents.calendar(host, { value: '2026-12-30', mark: (day) => busy[day] && { label: 'Busy', tone: 'warning' }, onPick: open });
```

The browser's field stays in the page and keeps the value in its own form (`2026-12-30`, `14:30`, `2026-12-30T14:30`, `2026-12`, `2026-W53`): read `input.value`, listen for `change`, send the form, use `min`, `max`, `step`, `required`, `disabled`, `readonly` as before. Setting `input.value` from script shows at once. Without script it is the browser's own.

| Option | In HTML | Meaning |
|---|---|---|
| `off` | `data-off="6 7 2026-12-25"` | days not to be had: weekdays (1 is Monday), days, or `(day) => true` |
| `presets` | `data-presets` | buttons for ready-made days or spans: names (below) or `{ label, value }`; `value` a day, `[from, to]` for a span, or a function |
| `mark(day)` | | a dot on a day: `{ label, tone }`, tone `success` `warning` `danger` `info` |
| `weeks` | | the numbers of the weeks beside the calendar (`date`, `calendar`) |
| `clear` | `data-clear` | a cross that empties the field |
| `first` | | the first day of the week; else as the country has it |
| `months` | | how many side by side (`dateRange`: 2 where there is room; `calendar`: 1) |
| `locale` | `data-locale` | another way of writing than the page's |
| `onChange` | | the value, or first and last day |

**Names of presets:** `today`; `day` `week` `month` `year` with `+1`, `-1` … (`month-1` is the last month); `last7`, `next30` with any number. The browser gives the words.

**Typing:** the order and the 12 or 24 hours of the page's language; the country comes from the browser where `lang` has none. `30.12.26`, `30 Dec`, `30122026`, `2026-12-30`, a weekday, "today" and "tomorrow" in that language, `+3` for days from now; `9`, `930`, `9:30 pm`. What is no date is said at the field and holds the form back.

**What a span is called:** the `.ui-label` of its `.ui-field`, or `data-label`; each of the two has its own `aria-label`, else "From" and "To".

**A time** has hours and minutes in steps of five, or of `step`; from 15 minutes on it is one list. Any minute can be typed. `min="22:00" max="06:00"` goes over midnight. The arrows change the hour or minute the cursor is in.

**`calendar(host, options)`** has also `kind` (`date`, `month`, `week`), `min`, `max`, and returns `{ value, node, show(day), update(), focus(), destroy() }`. `update()` asks `mark` and `off` again.

`date` and `dateRange` return `{ value, node, open(), close(), update(), destroy() }`.

**For your own texts:** `UIComponents.date.text('date', '2026-12-30')` as people write it here, `UIComponents.date.read('time', '9:30 pm')` back again (`''`: not understood), `UIComponents.date.span('last7')` gives `{ label, from, to }`.

**Built in, do not write again:** arrows, Home, End, Page up and down (with Shift a year), Down from the field into the calendar, Escape, a swipe for the next month, a press on the month for months and years, on a phone a sheet from below with "Type it" for the keyboard, right to left, digits of other scripts, spoken names.

**Do not** make a `Date` of a day (`new Date('2026-12-30')` is another day in half the world); compare the texts.
