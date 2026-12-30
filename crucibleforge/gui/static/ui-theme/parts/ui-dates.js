/* GENERATED part ui-dates.js: ThemeForge 2.6.0, drop-in bundle (ui-theme/).
   https://github.com/LaserLloyd/ThemeForge . Do not edit this copy: update the whole
   folder (python ui-theme/update.py) and keep app styles in the app.
   body sha256: f6c68d5d198ed35c */
/* ui-dates.js: days, times, months, weeks, a span of two days, and the hours of a week (optional part of
   ThemeForge; needs ui-components.js and ui-layers.js). Directions: docs/parts/dates.md, dates.week.md

     <input class="ui-input" type="date" name="day" data-ui-date>
     <div data-ui-range><input type="date" name="from"><input type="date" name="to"></div>
     <input type="hidden" name="hours" data-ui-week value='{"mon":[["09:00","17:00"]]}'>
*/
(function (global) {
  'use strict';
  const UI = global.UIComponents;
  if (!UI || !UI.standIn) { global.console.error('ui-dates.js needs ui-components.js and ui-layers.js of the same release before it'); return; }
  if (UI.date) return;
  const doc = global.document;
  const { node, t } = UI;
  const fields = new WeakMap();

  /* ---- Days as text ------------------------------------------------------------
     A day is '2026-12-30', a time '14:30': the way the browser's fields write them. They compare as they
     read, and no time zone can move them. Weekdays are 1 (Monday) to 7. */

  const two = (n, width = 2) => String(n).padStart(width, '0');
  const whole = (n, by) => ((n % by) + by) % by;
  const utc = (day) => { const [y, m, d] = day.split('-').map(Number), x = new Date(0); x.setUTCFullYear(y, m - 1, d || 1); return x; };
  const iso = (x) => two(x.getUTCFullYear(), 4) + '-' + two(x.getUTCMonth() + 1) + '-' + two(x.getUTCDate());
  const plus = (day, n) => { const x = utc(day); x.setUTCDate(x.getUTCDate() + n); return iso(x); };
  const lastOf = (day) => { const x = utc(day.slice(0, 7) + '-01'); x.setUTCMonth(x.getUTCMonth() + 1, 0); return iso(x); };
  // The 31st and a month on is the last of that month.
  const plusMonths = (day, n) => { const x = utc(day.slice(0, 7) + '-01'); x.setUTCMonth(x.getUTCMonth() + n); const first = iso(x), last = lastOf(first), same = first.slice(0, 8) + day.slice(8, 10); return same > last ? last : same; };
  const today = () => { const n = new Date(); return two(n.getFullYear(), 4) + '-' + two(n.getMonth() + 1) + '-' + two(n.getDate()); };
  const weekday = (day) => utc(day).getUTCDay() || 7;
  const weekStart = (day, first) => plus(day, -whole(weekday(day) - first, 7));
  const weekOf = (day) => { const thursday = plus(day, 4 - weekday(day)), year = thursday.slice(0, 4); return year + '-W' + two(Math.floor((utc(thursday) - utc(year + '-01-01')) / 6048e5) + 1); };
  const dayOfWeek = (week) => { const [y, n] = week.split('-W'); return plus(weekStart(y + '-01-04', 1), (n - 1) * 7); };
  const isDay = (y, m, d) => { const day = two(y, 4) + '-' + two(m) + '-' + two(d); return y > 0 && m >= 1 && m <= 12 && d >= 1 && day <= lastOf(day.slice(0, 7) + '-01') ? day : ''; };
  const minutes = (time) => { const [h, m] = time.split(':').map(Number); return h * 60 + (m || 0); };
  const clockText = (n) => two(Math.floor(n / 60)) + ':' + two(n % 60);

  /* ---- How a place writes them --------------------------------------------------- */

  const SUNDAY = 'AG AS AU BD BR BS BT BW BZ CA CO DM DO ET GT GU HK HN ID IL IN JM JP KE KH KR LA MH MM MO MT MX MZ NI NP PA PE PH PK PR PY SA SG SV TH TT TW UM US VE VI WS YE ZA ZW'.split(' ');
  const SATURDAY = 'AE AF BH DJ DZ EG IQ IR JO KW LY OM QA SD SY'.split(' ');
  const known = new Map();
  const fold = (s) => String(s).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const capital = (s) => s.slice(0, 1).toLocaleUpperCase() + s.slice(1);
  // Digits of any script as 0 to 9; the ten of a script stand in a row.
  const latin = (s) => String(s).normalize('NFKC').replace(/[\u200e\u200f\u061c]/g, '').replace(/\p{Nd}/gu, (c) => { let at = c.codePointAt(0), n = 0; while (n < 9 && /\p{Nd}/u.test(String.fromCodePoint(at - 1))) { at--; n++; } return n; });

  // The page says the language; which country's way of writing it, where the page does not say, the browser knows.
  function placeOf(given) {
    const page = given || UI.locale();
    if (/-[a-z]{2}$|-\d{3}$/i.test(page)) return page;
    return (global.navigator.languages || []).find((l) => l.toLowerCase().startsWith(page.toLowerCase() + '-')) || page;
  }
  function local(given) {
    const place = placeOf(given);
    if (known.has(place)) return known.get(place);
    const format = (o) => new Intl.DateTimeFormat(place, Object.assign({ calendar: 'gregory', timeZone: 'UTC' }, o));
    const day = format({ year: 'numeric', month: '2-digit', day: '2-digit' }), hour12 = !!format({ hour: 'numeric' }).resolvedOptions().hour12;
    const time = { hour: hour12 ? 'numeric' : '2-digit', minute: '2-digit', hour12 }, short = format(time), long = format(Object.assign({ second: '2-digit' }, time));
    const month = format({ month: 'long', year: 'numeric' }), full = format({ dateStyle: 'full' }), number = new Intl.NumberFormat(place, { useGrouping: false });
    const names = (style) => Array.from({ length: 12 }, (_, i) => format({ month: style }).format(utc('2026-' + two(i + 1) + '-01')));
    const days = (style) => Array.from({ length: 7 }, (_, i) => format({ weekday: style }).format(utc('2026-06-0' + (i + 1))));          // 1 June 2026 is a Monday
    const parts = day.formatToParts(utc('2026-12-30')), words = new Intl.DisplayNames(place, { type: 'dateTimeField' });
    let week = null, region = '';
    try { const l = new Intl.Locale(place); week = l.getWeekInfo ? l.getWeekInfo() : l.weekInfo; region = l.maximize().region; } catch (e) { /* the lists below */ }
    const at = (h, m = 0, s = 0) => new Date(Date.UTC(2026, 0, 1, h, m, s));
    const period = (h) => (format({ hour: 'numeric', hour12: true }).formatToParts(at(h)).find((p) => p.type === 'dayPeriod') || { value: h < 12 ? 'AM' : 'PM' }).value;
    const me = {
      place, hour12, months: names('long'), short: names('short'), days: days('long'), dayShort: days('short'), dayTiny: days('narrow'),
      first: week ? week.firstDay : SUNDAY.includes(region) ? 7 : SATURDAY.includes(region) ? 6 : 1,
      weekend: week ? week.weekend : [6, 7],
      order: parts.map((p) => p.type).filter((x) => /^(year|month|day)$/.test(x)),
      hint: parts.map((p) => (p.type === 'literal' ? p.value : words.of(p.type))).join('').trim(),
      noTime: short.formatToParts(at(0)).map((p) => (p.type === 'literal' ? p.value : '--')).join(''),
      near: new Intl.RelativeTimeFormat(place, { numeric: 'auto' }), am: period(9), pm: period(15),
      n: (x) => number.format(x), day: (x) => day.format(utc(x)), full: (x) => full.format(utc(x)), month: (x) => month.format(utc(x)),
      time: (x) => { const [h, m, s] = x.split(':').map(Number); return (s ? long : short).format(at(h, m, s || 0)); },
      // The half of the day by itself, to be left out where there is no room.
      timeParts: (x) => { const [h, m] = x.split(':').map(Number); return node('span', {}, short.formatToParts(at(h, m)).map((p) => (p.type === 'dayPeriod' ? node('span', { class: 'ui-week__half', text: p.value }) : p.value))); },
      hour: (h) => format({ hour: 'numeric', hour12 }).format(at(h))
    };
    known.set(place, me);
    return me;
  }

  /* ---- Reading what was typed; '' is not understood --------------------------------- */

  function readDay(text, L) {
    const s = fold(latin(text)).trim();
    let m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
    if (m) return isDay(+m[1], +m[2], +m[3]);
    if (/^[+-]\d{1,5}$/.test(s)) return plus(today(), Number(s));
    for (let n = -2; n <= 2; n++) if (fold(L.near.format(n, 'day')) === s) return plus(today(), n);
    const nums = (s.match(/\d+/g) || []).map(Number), raw = s.match(/\d+/g) || [];
    const wd = L.days.findIndex((x, i) => [x, L.dayShort[i]].some((y) => fold(y).replace(/\.$/, '') === s));
    if (wd >= 0) return plus(today(), whole(wd + 1 - weekday(today()), 7));                                                      // that weekday, from today on
    // A month by its name, the longest that fits; a name with a digit in it (12月) is read as a number.
    const named = L.months.concat(L.short).map((x, i) => [fold(x).replace(/\.$/, ''), i % 12 + 1]).filter((x) => !/\d/.test(x[0]) && s.includes(x[0])).sort((a, b) => b[0].length - a[0].length)[0];
    let order = L.order.filter((x) => !(named && x === 'month'));
    if (raw.length === 1 && !named) {
      const one = raw[0];
      if (one.length === 8 || one.length === 6) { let at = 0; raw.length = 0; order.forEach((x) => { const w = x === 'year' ? one.length - 4 : 2; raw.push(one.slice(at, at + w)); at += w; }); nums.splice(0, 1, ...raw.map(Number)); }
      else if (one.length <= 2) return isDay(+today().slice(0, 4), +today().slice(5, 7), nums[0]);
      else return '';
    }
    if (!nums.length) return '';
    if (nums.length < order.length) order = order.filter((x) => x !== 'year');
    if (nums.length !== order.length) return '';
    // Four digits are the year, wherever they stand.
    const long = raw.findIndex((x) => x.length === 4);
    if (long >= 0 && order[long] !== 'year' && order.includes('year')) { order = order.filter((x) => x !== 'year'); order.splice(long, 0, 'year'); }
    const got = { year: +today().slice(0, 4), month: named ? named[1] : 0 };
    order.forEach((x, i) => { got[x] = nums[i]; });
    if (got.year < 100) { got.year += 2000; if (got.year > +today().slice(0, 4) + 50) got.year -= 100; }
    return isDay(got.year, got.month, got.day);
  }

  // The time in a text and what is left of the text. `alone`: nothing but a time is there, so "9" and "1430" are one too.
  function readTime(text, L, alone = true) {
    let s = fold(latin(text)).trim(), half = '';
    const bare = (x) => fold(x).replace(/[\s.]/g, ''), marks = [[bare(L.am), 'am'], [bare(L.pm), 'pm'], ['am', 'am'], ['pm', 'pm']];
    // "p. m.", "PM", "午後": before the time or after it.
    s = s.replace(/([^\d:,/-]+)/g, (word) => { const hit = marks.find((x) => bare(word) === x[0]); if (!hit) return word; half = hit[1]; return ' '; });
    if (alone && !half) { const m = /\d\s*([ap])$/.exec(s); if (m) { half = m[1] + 'm'; s = s.slice(0, -1); } }
    const m = (alone ? /^\D*(\d{1,2})\s*(?:[:.h時点]\s*(\d{1,2})?(?:\s*[:.m分]\s*(\d{1,2}))?)?\D*$/ : half ? /(\d{1,2})(?::(\d{2})(?::(\d{2}))?)?\s*$/ : /(\d{1,2})[:h時](\d{2})(?::(\d{2}))?/).exec(s)
      || (alone && /^\s*(\d{1,2})(\d{2})(\d{2})?\s*$/.exec(s));
    if (!m) return { time: '', rest: text };
    let h = Number(m[1]);
    if (half === 'pm' && h < 12) h += 12;
    if (half === 'am' && h === 12) h = 0;
    if (h === 24) h = 0;
    const min = Number(m[2] || 0), sec = Number(m[3] || 0), good = h < 24 && min < 60 && sec < 60;
    return { time: good ? two(h) + ':' + two(min) + (sec ? ':' + two(sec) : '') : '', rest: s.replace(m[0], ' ').replace(/[\s,]+$/, '').trim() };
  }

  const read = {
    date: readDay,
    time: (text, L) => readTime(text, L).time,
    moment(text, L) {
      const got = readTime(text, L, false), day = got.time && !got.rest ? today() : readDay(got.rest, L);
      return day ? day + 'T' + (got.time || '00:00') : '';
    },
    month(text, L) {
      const s = fold(latin(text)).trim(), nums = s.match(/\d+/g) || [];
      const at = L.months.concat(L.short).map((x, i) => [fold(x).replace(/\.$/, ''), i % 12 + 1]).filter((x) => !/\d/.test(x[0]) && s.includes(x[0])).sort((a, b) => b[0].length - a[0].length)[0];
      const year = nums.find((x) => x.length === 4) || today().slice(0, 4), month = at ? at[1] : Number(nums.find((x) => x.length < 3));
      return month >= 1 && month <= 12 ? year + '-' + two(month) : '';
    },
    week(text) {
      const nums = latin(text).match(/\d+/g) || [], year = nums.find((x) => x.length === 4) || weekOf(today()).slice(0, 4), n = Number(nums.find((x) => x.length < 3));
      const week = year + '-W' + two(n || 0);
      return n >= 1 && weekOf(dayOfWeek(week)) === week ? week : '';
    }
  };
  const write = {
    date: (v, L) => L.day(v), time: (v, L) => L.time(v),
    moment: (v, L) => L.day(v.slice(0, 10)) + ' ' + L.time(v.slice(11)),
    month: (v, L) => L.month(v + '-01'),
    week: (v, L, at) => t('dateWeek', at, { n: L.n(Number(v.slice(6))), year: L.n(Number(v.slice(0, 4))) })
  };
  const KINDS = { date: 'date', time: 'time', 'datetime-local': 'moment', month: 'month', week: 'week' };

  /* ---- Ready-made spans: 'today', 'day+1', 'week', 'month-1', 'year', 'last7', 'next30' ---- */

  function span(name, L) {
    const now = today(), m = /^(day|week|month|year)([+-]\d+)?$/.exec(name === 'today' ? 'day' : name), near = /^(last|next)(\d+)$/.exec(name);
    if (near) { const n = Number(near[2]); return { label: t(near[1] === 'last' ? 'dateLast' : 'dateNext', null, { n: L.n(n) }), value: near[1] === 'last' ? [plus(now, 1 - n), now] : [now, plus(now, n - 1)] }; }
    if (!m) return null;
    const n = Number(m[2] || 0), label = capital(L.near.format(n, m[1]));
    if (m[1] === 'day') return { label, value: [plus(now, n), plus(now, n)] };
    if (m[1] === 'week') { const from = weekStart(plus(now, 7 * n), L.first); return { label, value: [from, plus(from, 6)] }; }
    if (m[1] === 'month') { const from = plusMonths(now.slice(0, 7) + '-01', n); return { label, value: [from, lastOf(from)] }; }
    const year = two(Number(now.slice(0, 4)) + n, 4);
    return { label, value: [year + '-01-01', year + '-12-31'] };
  }
  const spans = (list, L) => list.map((x) => (typeof x === 'string' ? span(x, L) : { label: x.label, value: [].concat(typeof x.value === 'function' ? x.value() : x.value) })).filter(Boolean);

  /* ---- Drawings ------------------------------------------------------------------------ */

  const SVG = 'http://www.w3.org/2000/svg';
  function sheetIcon() {
    const svg = doc.createElementNS(SVG, 'svg'), path = doc.createElementNS(SVG, 'path');
    Object.entries({ class: 'ui-icon', viewBox: '0 0 24 24', width: 20, height: 20, fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' }).forEach(([k, v]) => svg.setAttribute(k, v));
    path.setAttribute('d', 'M6 5h12a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2');
    svg.append(path);
    return svg;
  }
  const button = (word, run, look = '') => node('button', { class: 'ui-btn ui-btn--sm' + look, type: 'button', on: { click: run } }, word);
  const isRtl = (el) => global.getComputedStyle(el).direction === 'rtl';

  /* ---- The calendar -----------------------------------------------------------------------
     calendar(host, { value, kind, months, min, max, off, mark, weeks, first, locale, onPick }): in the page by itself, or in the
     panel of a field. value is a day or [from, to]. `kind` is 'date', 'month' or 'week'. */
  function calendar(host, o = {}) {
    let L = local(o.locale);
    const kind = o.kind || 'date', first = () => (kind === 'week' ? 1 : o.first || L.first), count = o.months || 1;
    const ask = (x) => (typeof x === 'function' ? x() : x);
    const pair = (v) => { const p = [].concat(v || []); return [p[0] || '', p[1] || p[0] || '']; };
    let value = pair(ask(o.value)), view = kind === 'month' ? 'months' : 'days', hover = '';
    let cursor = value[0] || today(), page = cursor.slice(0, 7);
    if (!value[0]) { const min = ask(o.min), max = ask(o.max); if (min && cursor < min) cursor = min; if (max && cursor > max) cursor = max; page = cursor.slice(0, 7); }
    const root = node('div', { class: 'ui-cal' });
    const size = () => (view === 'days' ? 'day' : view === 'months' ? 'month' : 'year');
    const from = (day) => (view === 'days' ? day : view === 'months' ? day.slice(0, 7) + '-01' : day.slice(0, 4) + '-01-01');
    const to = (day) => (view === 'days' ? day : view === 'months' ? lastOf(day) : day.slice(0, 4) + '-12-31');
    // What cannot be chosen: outside min and max, or what the app says. A month or a year goes when all of it does.
    const off = (day) => { const min = ask(o.min), max = ask(o.max); return !!((min && to(day) < min) || (max && from(day) > max) || (view === 'days' && o.off && o.off(day))); };

    function pane(month, n) {
      const arrow = (by, word) => { const last = by < 0 ? n === 0 : n === count - 1 || view !== 'days'; return node('button', { class: 'ui-btn ui-btn--ghost ui-btn--icon ui-cal__step', type: 'button', 'aria-label': t(word, root), style: { visibility: last ? 'visible' : 'hidden' }, on: { click: () => turn(by) } }, UI.icon(by < 0 ? 'chevron-left' : 'chevron-right')); };
      const year = Number(month.slice(0, 4)), base = year - whole(year, 12);
      const words = view === 'days' ? L.month(month + '-01') : view === 'months' ? L.n(year) : L.n(base) + ' – ' + L.n(base + 11);
      const title = view === 'years' ? node('span', { class: 'ui-cal__title', text: words })
        : node('button', { class: 'ui-btn ui-btn--ghost ui-btn--sm ui-cal__title', type: 'button', 'aria-label': words + ', ' + t('dateFar', root), on: { click: () => { view = view === 'days' ? 'months' : 'years'; draw(true); } } }, words, UI.icon('chevron-down'));
      const head = node('div', { class: 'ui-cal__head' }, arrow(-1, 'datePrevious'), title, arrow(1, 'dateNextPage'));
      const cell = (day, text, name, dim) => node('td', { role: 'gridcell' }, node('button', { class: 'ui-cal__cell', type: 'button', tabindex: -1, 'data-day': day, 'data-ui-dim': dim || null, 'aria-label': name }, node('span', { text })));
      let grid;
      if (view === 'days') {
        const start = weekStart(month + '-01', first()), weeks = o.weeks || kind === 'week';
        grid = node('table', { class: 'ui-cal__grid', role: 'grid', 'aria-label': words },
          node('thead', {}, node('tr', {}, weeks && node('th', { class: 'ui-cal__week' }, node('span', { class: 'ui-visually-hidden', text: t('dateWeekShort', root) })), Array.from({ length: 7 }, (_, i) => { const d = whole(first() - 1 + i, 7); return node('th', { scope: 'col', abbr: L.days[d], text: L.dayShort[d].length > 4 ? L.dayTiny[d] : L.dayShort[d] }); }))),
          node('tbody', {}, Array.from({ length: 6 }, (_, w) => node('tr', {}, weeks && node('th', { class: 'ui-cal__week', scope: 'row', text: L.n(Number(weekOf(plus(start, w * 7 + 3)).slice(6))) }),
            Array.from({ length: 7 }, (_, i) => { const day = plus(start, w * 7 + i), out = day.slice(0, 7) !== month; return out && count > 1 ? node('td') : cell(day, L.n(Number(day.slice(8))), L.full(day), out); })))));
      } else {
        const list = view === 'months' ? L.short.map((x, i) => [year + '-' + two(i + 1) + '-01', x, L.month(two(year, 4) + '-' + two(i + 1) + '-01')]) : Array.from({ length: 12 }, (_, i) => [two(base + i, 4) + '-01-01', L.n(base + i), L.n(base + i)]);
        grid = node('table', { class: 'ui-cal__grid ui-cal__grid--wide', role: 'grid', 'aria-label': words }, node('tbody', {}, [0, 3, 6, 9].map((r) => node('tr', {}, list.slice(r, r + 3).map((x) => cell(...x))))));
      }
      return node('div', { class: 'ui-cal__pane' }, head, grid);
    }
    function draw(focus) {
      const held = focus || root.contains(doc.activeElement);
      root.setAttribute('data-ui-view', view);
      root.replaceChildren(...Array.from({ length: view === 'days' ? count : 1 }, (_, n) => pane(plusMonths(page + '-01', n).slice(0, 7), n)));
      paint();
      if (held) stand();
    }
    const cells = () => [...root.querySelectorAll('[data-day]')];
    const stand = () => { const c = cells().find((x) => x.tabIndex === 0); if (c) c.focus({ preventScroll: true }); };
    // Which are chosen, between the two, today, off: marks only, the cells stay.
    function paint() {
      let [a, b] = value;
      if (kind === 'week' && a) { a = weekStart(a, 1); b = plus(a, 6); }
      if (kind === 'week' && hover) hover = weekStart(hover, 1);
      const half = o.half && o.half(), now = today(), list = cells();
      if (half && hover) [a, b] = hover < half ? [hover, half] : [half, hover];
      const at = list.some((c) => c.dataset.day === from(cursor)) ? from(cursor) : (list.find((c) => !c.hasAttribute('data-ui-dim')) || list[0]).dataset.day;
      list.forEach((c) => {
        const day = c.dataset.day, starts = !!a && from(a) === day, ends = !!b && from(b) === day, inside = !!a && day >= from(a) && day <= from(b), no = off(day);
        const set = (k, on) => c.toggleAttribute(k, on);
        set('data-ui-start', starts); set('data-ui-end', ends); set('data-ui-in', inside && from(a) !== from(b));
        set('data-ui-week', kind === 'week' && view === 'days' && !!hover && day >= hover && day <= plus(hover, 6));
        c.parentElement.setAttribute('aria-selected', String(starts || ends || inside));
        if (from(now) === day) c.setAttribute('aria-current', 'date'); else c.removeAttribute('aria-current');
        if (no) c.setAttribute('aria-disabled', 'true'); else c.removeAttribute('aria-disabled');
        c.tabIndex = day === at && c === list.find((x) => x.dataset.day === at) ? 0 : -1;
        const mark = view === 'days' && o.mark && o.mark(day), old = c.querySelector('.ui-cal__mark');
        if (old) old.remove();
        if (mark) { c.append(node('i', { class: 'ui-cal__mark', 'aria-hidden': 'true', 'data-ui-tone': mark.tone || null })); if (mark.label) { c.title = mark.label; c.setAttribute('aria-label', L.full(day) + ', ' + mark.label); } }
      });
    }
    // The page of the calendar: a month, a year or twelve years on.
    const wide = () => ({ days: 1, months: 12, years: 144 })[view];
    function turn(by) { page = plusMonths(page + '-01', by * wide()).slice(0, 7); cursor = plusMonths(cursor, by * wide()); draw(); }
    function go(day) {
      cursor = day;
      const m = day.slice(0, 7), last = plusMonths(page + '-01', count - 1).slice(0, 7);
      const shown = view === 'days' ? m >= page && m <= last : view === 'months' ? m.slice(0, 4) === page.slice(0, 4) : Math.floor(m.slice(0, 4) / 12) === Math.floor(page.slice(0, 4) / 12);
      if (!shown) { page = m < page || count === 1 ? m : plusMonths(m + '-01', 1 - count).slice(0, 7); draw(true); } else { paint(); stand(); }
    }
    function press(day) {
      if (off(day)) return;
      cursor = day;
      if (size() !== kind && !(size() === 'day')) { page = view === 'years' ? day.slice(0, 5) + page.slice(5) : day.slice(0, 7); cursor = page + '-01'; view = view === 'years' ? 'months' : 'days'; draw(true); return; }
      if (!o.value || typeof o.value !== 'function') value = pair(kind === 'week' ? weekStart(day, 1) : day);
      if (o.onPick) o.onPick(kind === 'month' ? day.slice(0, 7) : kind === 'week' ? weekOf(day) : day);
      update();
    }
    root.addEventListener('click', (e) => { const c = e.target.closest('[data-day]'); if (c) press(c.dataset.day); });
    root.addEventListener('pointerover', (e) => { const c = e.target.closest('[data-day]'); if (e.pointerType === 'touch' || (c ? c.dataset.day : '') === hover) return; hover = c ? c.dataset.day : ''; if (kind === 'week' || o.half) paint(); });
    root.addEventListener('pointerleave', () => { if (hover) { hover = ''; paint(); } });
    root.addEventListener('keydown', (e) => {
      if (!e.target.closest('[data-day]') || e.ctrlKey || e.metaKey || e.altKey) return;
      const side = isRtl(root) ? -1 : 1, unit = size(), row = unit === 'day' ? 7 : 3;
      const by = { ArrowRight: side, ArrowLeft: -side, ArrowDown: row, ArrowUp: -row }[e.key], leaf = { PageDown: 1, PageUp: -1 }[e.key];
      const step = (n) => (unit === 'day' ? plus(cursor, n) : plusMonths(cursor, n * (unit === 'month' ? 1 : 12)));
      let next = '';
      if (by) next = step(by);
      else if (leaf) next = plusMonths(cursor, leaf * wide() * (e.shiftKey && unit === 'day' ? 12 : 1));
      else if (e.key === 'Home' || e.key === 'End') { const n = unit === 'day' ? whole(weekday(cursor) - first(), 7) : whole(unit === 'month' ? cursor.slice(5, 7) - 1 : Number(cursor.slice(0, 4)), 3); next = step(e.key === 'Home' ? -n : row === 7 ? 6 - n : 2 - n); }
      if (!next) return;
      e.preventDefault(); e.stopPropagation();
      go(next);
      if (o.half) { hover = next; paint(); }
    });
    // A finger to the side turns the page.
    const stop = UI.drag(root, { filter: (e) => e.pointerType !== 'mouse', late: () => true, start: (d) => Math.abs(d.dx) > Math.abs(d.dy), end: (d) => { if (!d.cancelled) turn((d.dx < 0 ? 1 : -1) * (isRtl(root) ? -1 : 1)); } });

    function update() { value = o.value && typeof o.value === 'function' ? pair(o.value()) : value; paint(); }
    const words = () => { L = local(o.locale); draw(); };
    doc.addEventListener('ui-strings', words);
    draw();
    if (host) host.append(root);
    return {
      node: root,
      get value() { return value[0]; },
      set value(v) { value = pair(v); if (value[0]) { cursor = value[0]; page = cursor.slice(0, 7); } draw(); },
      // Shows a day and what is chosen now, without taking the focus.
      show(day) { value = o.value && typeof o.value === 'function' ? pair(o.value()) : value; if (day) { const m = day.slice(0, 7); cursor = day; if (m < page || m > plusMonths(page + '-01', count - 1).slice(0, 7)) page = m; } if (kind !== 'month') view = 'days'; draw(); },
      update, focus: stand, destroy() { stop(); doc.removeEventListener('ui-strings', words); root.remove(); }
    };
  }

  /* ---- The time: hours and minutes to choose from, or one list where the steps are long ------- */

  function clock(o) {
    const { L } = o, step = o.step / 60, root = node('div', { class: 'ui-clock' });
    const now = () => o.value() || '';
    const list = (key, name, items) => node('div', { class: 'ui-clock__list', role: 'listbox', 'aria-label': name, 'data-col': key }, items.map(([value, text]) => node('div', { class: 'ui-clock__row', role: 'option', tabindex: -1, 'data-value': value, text })));
    const range = (n, by, make) => Array.from({ length: Math.ceil(n / by) }, (_, i) => make(i * by));
    const long = step >= 15;
    let cols;
    if (long) {
      const start = o.min() ? minutes(o.min()) : 0;
      cols = [list('all', t('dateTime', root), range(1440, step, (n) => clockText((n + start) % 1440)).filter((x) => !o.off(x)).map((x) => [x, L.time(x)]))];
    } else {
      const fine = Math.max(1, o.fine || Math.round(step));
      const hours = L.hour12 ? range(12, 1, (n) => [n, L.n(n || 12)]) : range(24, 1, (n) => [n, L.n(n).padStart(2, L.n(0))]);
      cols = [list('h', t('dateHours', root), hours), list('m', t('dateMinutes', root), range(60, fine, (n) => [n, L.n(n).padStart(2, L.n(0))]))];
      if (o.step % 60) cols.push(list('s', t('dateSeconds', root), range(60, Math.max(1, o.step), (n) => [n, L.n(n).padStart(2, L.n(0))])));
      if (L.hour12) cols.push(list('half', t('dateHalf', root), [[0, L.am], [12, L.pm]]));
    }
    root.append(...cols);
    const parts = () => { const [h, m, s] = (now() || '00:00').split(':').map(Number); return { all: clockText(h * 60 + m), h: L.hour12 ? h % 12 : h, m, s: s || 0, half: h < 12 ? 0 : 12 }; };
    function made(key, value) {
      if (key === 'all') return value;
      const p = parts();
      p[key] = Number(value);
      return two(p.h + (L.hour12 ? p.half : 0)) + ':' + two(p.m) + (p.s || o.step % 60 ? ':' + two(p.s) : '');
    }
    // An hour is off when none of its minutes can be had.
    const no = (key, value) => { const x = made(key, value); return key === 'h' || key === 'half' ? range(60, 5, (n) => n).every((m) => o.off(x.slice(0, 3) + two(m))) : o.off(x); };
    function paint(scroll) {
      const p = parts(), any = !!now();
      cols.forEach((col) => {
        let stop = null;
        [...col.children].forEach((r) => {
          const on = any && String(p[col.dataset.col]) === r.dataset.value;
          r.setAttribute('aria-selected', String(on));
          if (no(col.dataset.col, r.dataset.value)) r.setAttribute('aria-disabled', 'true'); else r.removeAttribute('aria-disabled');
          if (on) stop = r;
          r.tabIndex = -1;
        });
        const close = stop || [...col.children].find((r) => (col.dataset.col === 'all' ? r.dataset.value >= '09:00' : Number(r.dataset.value) >= (any ? p[col.dataset.col] : 9))) || col.firstElementChild;
        close.tabIndex = 0;
        if (scroll) col.scrollTop = close.offsetTop - col.clientHeight / 2 + close.offsetHeight / 2;
      });
    }
    const press = (r) => { if (r.getAttribute('aria-disabled') === 'true') return; const col = r.parentElement.dataset.col; o.onPick(made(col, r.dataset.value), col === 'all'); paint(); r.tabIndex = 0; };
    root.addEventListener('click', (e) => { const r = e.target.closest('.ui-clock__row'); if (r) press(r); });
    root.addEventListener('keydown', (e) => {
      const r = e.target.closest('.ui-clock__row');
      if (!r || e.ctrlKey || e.metaKey || e.altKey) return;
      const col = r.parentElement, n = cols.indexOf(col), side = isRtl(root) ? -1 : 1;
      const next = { ArrowDown: r.nextElementSibling || col.firstElementChild, ArrowUp: r.previousElementSibling || col.lastElementChild, Home: col.firstElementChild, End: col.lastElementChild }[e.key];
      const across = { ArrowRight: side, ArrowLeft: -side }[e.key];
      if (next) { e.preventDefault(); r.tabIndex = -1; next.tabIndex = 0; next.focus(); }
      else if (across && cols[n + across]) { e.preventDefault(); cols[n + across].querySelector('[tabindex="0"]').focus(); }
      else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); press(r); if (e.key === 'Enter' && cols[n + 1] && col.dataset.col !== 'all') cols[n + 1].querySelector('[tabindex="0"]').focus(); else if (e.key === 'Enter') o.done(); }
    });
    return { node: root, paint, focus: () => cols[0].querySelector('[tabindex="0"]').focus() };
  }

  /* ---- A field that is typed in, over a native one ---------------------------------------------- */

  // off: a function(day), or a list of days and weekday numbers; in HTML data-off="6 7 2026-12-25".
  function offOf(given) {
    if (typeof given === 'function') return given;
    const list = (Array.isArray(given) ? given : String(given || '').split(/[\s,]+/)).map(String).filter(Boolean);
    return list.length ? (day) => list.includes(day) || list.includes(String(weekday(day))) : null;
  }

  /* entry(native, { box, kind, L, off, key, gone, done }): the text field and what goes between it and the native one. */
  function entry(native, o) {
    const { kind, L } = o;            // L(): the way of writing, asked each time, for the page may change its language
    const text = node('input', { class: 'ui-input ui-date__text', type: 'text', autocomplete: 'off', spellcheck: 'false', autocapitalize: 'off' });
    let telling = false, wrong = false, last = null;
    if (native.classList.contains('ui-input--sm')) text.classList.add('ui-input--sm');
    const show = () => (native.value ? write[kind](native.value, L(), native) : '');
    const stand = UI.standIn(native, { box: o.box, field: text, under: 'ui-date__native', full: o.full, empty: o.empty, key: (e) => o.key(e), gone: o.gone });
    function draw() {
      stand.mirror();
      text.readOnly = native.readOnly;
      text.placeholder = native.dataset.placeholder || { date: L().hint, moment: L().hint + ' ' + L().noTime, time: L().noTime }[kind] || t('selectChoose', native);
      if (!telling && !(wrong && !native.value)) text.value = show();
      if (o.drawn) o.drawn();
    }
    // `why` is said at the field; the form does not go either, as with any wrong field.
    function fault(why) {
      native.setCustomValidity(why || '');
      if (why || wrong) UI.validate(native, why || '');
      wrong = !!why;
    }
    const day = (v) => (kind === 'week' ? dayOfWeek(v) : v.slice(0, 10));
    function set(value) {
      const before = native.value;
      telling = true;
      native.value = last = value;
      telling = false;
      fault(value && o.off && kind !== 'time' && kind !== 'month' && o.off(day(value)) ? t('dateOff', native) : '');
      if (!native.validity.valid && native.value) fault(native.validationMessage);
      text.value = show();
      if (native.value !== before) tell(); else draw();
    }
    function tell() { ['input', 'change'].forEach((type) => native.dispatchEvent(new Event(type, { bubbles: true }))); }
    // What stands in the field now goes to the native one; false when it is no date.
    function commit() {
      const typed = text.value.trim();
      if (typed === show() && !(wrong && typed)) return true;
      const got = typed ? read[kind](typed, L()) : '';
      if (typed && !got) { const had = native.value; telling = true; native.value = ''; telling = false; fault(t(kind === 'time' ? 'dateNotTime' : 'dateNotDay', native, { example: write[kind]({ date: today(), time: '14:30', moment: today() + 'T14:30', month: today().slice(0, 7), week: weekOf(today()) }[kind], L(), native) })); text.value = typed; if (had) tell(); return false; }
      set(got);
      return true;
    }
    text.addEventListener('change', () => { commit(); if (o.typed) o.typed(); });
    text.addEventListener('input', () => { if (o.typing) o.typing(read[kind](text.value, L())); });
    text.addEventListener('keydown', (e) => o.key(e));
    const forget = (e) => { if (e.target === native.form) fault(''); };
    doc.addEventListener('reset', forget);
    const deaf = UI.standIn.hear(native, ['value', 'valueAsDate', 'valueAsNumber'], () => { if (wrong && !telling && native.value && native.value !== last) fault(''); draw(); });
    return { text, native, draw, set, commit, show, name: stand.name, isOff: () => native.matches(':disabled') || native.readOnly, release() { deaf(); doc.removeEventListener('reset', forget); native.setCustomValidity(''); stand.release(); } };
  }

  // Does this phone open the sheet at a touch? Then the keyboard stays away until it is asked for.
  function touch(field, open) {
    const text = field.text, mode = text.inputMode;
    let typing = false;
    text.addEventListener('pointerdown', () => { text.inputMode = UI.panel.phone() && !typing ? 'none' : mode; });
    text.addEventListener('click', () => { if (!typing) open(); });
    text.addEventListener('blur', () => { typing = false; });
    return () => { typing = true; text.inputMode = mode; text.blur(); typing = true; text.focus(); text.select(); };
  }

  /* date(native, { presets, off, mark, weeks, first, clear, locale, onChange }) */
  function date(native, options = {}) {
    if (fields.has(native)) return fields.get(native);
    const kind = KINDS[native.getAttribute('type')];
    if (!kind) throw new Error('UIComponents.date: an <input> of type date, time, datetime-local, month or week is needed');
    const d = native.dataset, L = () => local(options.locale || d.locale), off = offOf(options.off || d.off);
    const presets = options.presets || (d.presets || '').split(/\s+/).filter(Boolean), clears = options.clear !== undefined ? options.clear : d.clear !== undefined && d.clear !== 'false';
    const box = node('span', { class: 'ui-date' });
    const wipe = node('button', { class: 'ui-chip__remove ui-date__clear', type: 'button', tabindex: -1, on: { click: () => { field.set(''); field.text.focus(); } } });
    const drop = node('button', { class: 'ui-date__open', type: 'button', tabindex: -1, 'aria-haspopup': 'dialog', on: { mousedown: (e) => e.preventDefault(), click: () => { if (open) open.close(); else show(true); } } }, kind === 'time' ? UI.icon('clock') : sheetIcon());
    const field = entry(native, { box, kind, L, off, key: keys, gone: () => me.destroy(), typing: (v) => { if (cal && v) cal.show(kind === 'week' ? dayOfWeek(v) : kind === 'month' ? v + '-01' : v.slice(0, 10)); },
      drawn: () => { wipe.hidden = !clears || !native.value || native.matches(':disabled') || native.readOnly; wipe.setAttribute('aria-label', t('clear', native)); drop.setAttribute('aria-label', t(kind === 'time' ? 'dateOpenTime' : 'dateOpen', native)); drop.disabled = native.matches(':disabled') || native.readOnly; if (cal) cal.update(); if (times) times.paint(); } });
    box.append(field.text, wipe, drop);
    let open = null, cal = null, times = null;
    const type = touch(field, () => { if (!open) show(false); });
    const dayPart = () => (kind === 'week' ? native.value && dayOfWeek(native.value) : kind === 'month' ? native.value && native.value + '-01' : native.value.slice(0, 10));
    const timePart = () => (kind === 'moment' ? native.value.slice(11) : native.value);
    const edge = (k) => { const v = native[k]; return !v ? '' : kind === 'week' ? (k === 'min' ? dayOfWeek(v) : plus(dayOfWeek(v), 6)) : kind === 'month' ? (k === 'min' ? v + '-01' : lastOf(v + '-01')) : kind === 'time' ? v : v.slice(0, 10); };
    const step = () => (Number(native.step) > 0 ? Number(native.step) : 60);

    function lateOff(time) {
      const lo = native.min, hi = native.max;
      if (kind === 'time') return lo && hi && lo > hi ? time < lo && time > hi : !!((lo && time < lo) || (hi && time > hi));           // from 22:00 to 06:00 goes over midnight
      const v = (dayPart() || today()) + 'T' + time;
      return !!((lo && v < lo) || (hi && v > hi));
    }
    function show(focus) {
      if (open || field.isOff()) return;
      const sheet = UI.panel.phone(), name = field.name(), both = kind === 'moment';
      cal = kind === 'time' ? null : calendar(null, { locale: options.locale || d.locale, kind: both ? 'date' : kind, value: dayPart, min: () => edge('min'), max: () => edge('max'), off, mark: options.mark, weeks: options.weeks, first: options.first,
        onPick: (v) => { field.set(both ? v + 'T' + (timePart() || nextHour()) : v); if (times) times.paint(true); if (!both) shut(); } });
      times = kind === 'time' || both ? clock({ L: L(), step: step(), fine: Number(native.step) > 0 ? 0 : 5, value: timePart, min: () => (both ? '' : native.min), off: lateOff, done: shut, onPick: (v, last) => { field.set(both ? (dayPart() || today()) + 'T' + v : v); if (last && !both) shut(); } }) : null;
      const now = () => { const n = new Date(), s = step() / 60, m = n.getHours() * 60 + n.getMinutes(), at = clockText(s > 1 ? Math.min(1439, Math.floor(m / s) * s) : m); return kind === 'time' ? at : today() + 'T' + at; };
      const values = { date: today, month: () => today().slice(0, 7), week: () => weekOf(today()), time: now, moment: now };
      const quick = presets.length ? spans(presets, L()).map((x) => [x.label, () => x.value[0]]) : [[capital(L().near.format(0, { date: 'day', month: 'month', week: 'week' }[kind] || 'second')), values[kind]]];
      const fit = (v) => (kind === 'month' ? v.slice(0, 7) : kind === 'week' ? (v.includes('W') ? v : weekOf(v)) : both && v.length === 10 ? v + 'T' + (timePart() || '09:00') : v);
      const foot = node('div', { class: 'ui-date__foot' }, quick.map(([label, value]) => button(label, () => { field.set(fit(value())); if (cal && open) cal.show(dayPart()); if (times) times.paint(true); if (!both) shut(); }, ' ui-btn--ghost')),
        node('span', { class: 'ui-date__room' }), sheet && button(t('dateType', native), () => { shut(); type(); }, ' ui-btn--ghost'), (sheet || both) && button(t('selectDone', native), shut, ' ui-btn--primary'));
      open = UI.panel(box, { sheet, label: name || t('dateOpen', native), title: name, className: 'ui-date__panel', back: field.text, focus: sheet ? null : undefined, onClose: () => { open = null; if (cal) cal.destroy(); cal = null; times = null; drop.setAttribute('aria-expanded', 'false'); },
        content: [node('div', { class: 'ui-date__body' }, cal && cal.node, times && times.node), foot] });
      // The field keeps the focus and the cursor while one clicks about in the calendar.
      if (!sheet) open.node.addEventListener('mousedown', (e) => { if (!e.target.closest('input')) e.preventDefault(); });
      drop.setAttribute('aria-expanded', 'true');
      if (times) times.paint(true);
      if (focus || sheet) (cal || times).focus();
    }
    const nextHour = () => two(Math.min(23, new Date().getHours() + 1)) + ':00';
    const shut = () => { if (open) open.close(); };
    // In a time the arrows change the hour or the minute the cursor stands in.
    function spin(by) {
      const at = field.text.selectionStart || 0, value = native.value || '00:00', hour = at <= field.text.value.search(/\D/) || !native.value;
      const n = whole(minutes(value) + by * (hour ? 60 : Number(native.step) > 0 ? Math.max(1, step() / 60) : 5), 1440);
      field.set(clockText(n));
      field.text.setSelectionRange(at, at);
    }
    function keys(e) {
      if (e.isComposing || e.defaultPrevented) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (field.isOff()) return;
        if (kind === 'time' && !e.altKey) { if (field.commit()) spin(e.key === 'ArrowDown' ? -1 : 1); return; }
        if (e.altKey && e.key === 'ArrowUp') { shut(); return; }
        field.commit();
        if (open) (cal || times).focus(); else show(true);
      } else if (e.key === 'Enter') { const was = !!open; if (!field.commit() || was) e.preventDefault(); shut(); }
      else if (e.key === 'Escape' && !open && field.text.value !== field.show()) { e.preventDefault(); e.stopPropagation(); field.set(native.value); }
      else if (e.key.length === 1 && e.target !== field.text && !e.isTrusted) field.text.value += e.key;                                  // pressed at the native field
    }
    field.text.addEventListener('blur', () => global.setTimeout(() => { if (open && !open.sheet && doc.activeElement !== field.text && !open.node.contains(doc.activeElement)) shut(); }, 0));
    if (options.onChange) native.addEventListener('change', () => options.onChange(native.value));

    const me = {
      node: box, get value() { return native.value; }, set value(v) { native.value = v || ''; },
      open: () => show(true), close: shut, update: field.draw,
      destroy() { shut(); field.release(); fields.delete(native); }
    };
    fields.set(native, me);
    if (options.value !== undefined) me.value = options.value;
    field.draw();
    return me;
  }

  /* ---- Two days: from and to -------------------------------------------------------------------------- */

  /* dateRange(from, to, { presets, off, mark, first, clear, months, locale, onChange }): two <input type="date">. */
  function dateRange(from, to, options = {}) {
    if (fields.has(from)) return fields.get(from);
    const d = from.parentElement.dataset, L = () => local(options.locale || d.locale), off = offOf(options.off || d.off);
    const presets = options.presets || (d.presets === undefined ? ['today', 'last7', 'last30', 'month', 'month-1'] : d.presets.split(/\s+/).filter(Boolean)), clears = options.clear !== undefined ? options.clear : d.clear !== undefined && d.clear !== 'false';
    const box = node('span', { class: 'ui-date ui-date--two' });
    const wipe = node('button', { class: 'ui-chip__remove ui-date__clear', type: 'button', tabindex: -1, on: { click: () => { both('', ''); one.text.focus(); } } });
    const drop = node('button', { class: 'ui-date__open', type: 'button', tabindex: -1, 'aria-haspopup': 'dialog', on: { mousedown: (e) => e.preventDefault(), click: () => { if (open) open.close(); else show(one, true); } } }, sheetIcon());
    let open = null, cal = null, half = '', active = null;
    // What both together are called: data-label, or the label of the field they stand in.
    const title = () => { const field = box.closest('.ui-field, .ui-setting'), own = field && [...field.querySelectorAll('.ui-label')].find((n) => !n.closest('label')); return d.label || (own ? own.textContent.trim() : one.name() || t('dateFrom', from)); };
    const drawn = () => {
      const no = one ? one.isOff() : false;
      wipe.hidden = !clears || no || !(from.value || to.value); drop.disabled = no; box.toggleAttribute('data-ui-off', no); box.toggleAttribute('data-ui-wrong', from.getAttribute('aria-invalid') === 'true' || to.getAttribute('aria-invalid') === 'true');
      wipe.setAttribute('aria-label', t('clear', from)); drop.setAttribute('aria-label', t('dateOpen', from)); if (cal) cal.update();
    };
    // Typed the wrong way round they change places.
    const typed = () => { if (from.value && to.value && from.value > to.value) both(to.value, from.value); };
    const make = (native, empty) => entry(native, { box: native === from ? box : null, full: true, empty, kind: 'date', L, off, drawn, typed, gone: () => me.destroy(), key: (e) => keys(e, native === from ? one : two2), typing: (v) => { if (cal && v) cal.show(v); } });
    let one = null;
    one = make(from, 'dateFrom');
    const two2 = make(to, 'dateTo');
    box.append(one.text, node('span', { class: 'ui-date__dash', 'aria-hidden': 'true', text: '–' }), two2.text, wipe, drop);
    const types = new Map([one, two2].map((f) => [f, touch(f, () => { if (open) { active = f; half = f === two2 && from.value ? from.value : ''; cal.update(); } else show(f, false); })]));
    function both(a, b) { half = ''; one.set(a); two2.set(b); if (options.onChange) options.onChange(a, b); }

    function pick(day) {
      if (!half) { half = day; active = two2; one.text.value = L().day(day); two2.text.value = ''; cal.update(); UI.announce(t('dateThen', from), open.node); return; }
      const pair = [half, day].sort();
      both(...pair);
      if (!open.sheet) shut();
    }
    function show(f, focus) {
      if (open || one.isOff()) return;
      const sheet = UI.panel.phone(), name = title();
      active = f; half = f === two2 && from.value ? from.value : '';
      cal = calendar(null, { locale: options.locale || d.locale, months: options.months || (sheet || global.innerWidth < 760 ? 1 : 2), first: options.first, mark: options.mark, off, half: () => half, min: () => from.min || to.min, max: () => to.max || from.max, value: () => (half ? [half, half] : [from.value || to.value, to.value || from.value]), onPick: pick });
      const quick = node('div', { class: 'ui-date__quick' }, spans(presets, L()).map((x) => button(x.label, () => { both(x.value[0], x.value[1] || x.value[0]); if (open.sheet) cal.show(x.value[0]); else shut(); }, ' ui-btn--ghost')));
      const foot = sheet && node('div', { class: 'ui-date__foot' }, node('span', { class: 'ui-date__room' }), button(t('dateType', from), () => { const g = active; shut(); types.get(g)(); }, ' ui-btn--ghost'), button(t('selectDone', from), () => shut(), ' ui-btn--primary'));
      open = UI.panel(box, { sheet, label: name, title: name, className: 'ui-date__panel', back: f.text, onClose: () => { open = null; cal.destroy(); cal = null; half = ''; one.draw(); two2.draw(); one.text.value = one.show() || one.text.value; two2.text.value = two2.show() || two2.text.value; }, content: [node('div', { class: 'ui-date__body' }, presets.length ? quick : null, cal.node), foot || null] });
      if (!sheet) open.node.addEventListener('mousedown', (e) => e.preventDefault());
      if (focus || sheet) cal.focus();
    }
    const shut = () => { if (open) open.close(); };
    function keys(e, f) {
      if (e.isComposing || e.defaultPrevented) return;
      if (e.key === 'ArrowDown') { e.preventDefault(); f.commit(); if (open) cal.focus(); else show(f, true); }
      else if (e.key === 'Enter') { const was = !!open; if (!f.commit() || was) e.preventDefault(); typed(); shut(); }
      else if (e.key === 'Escape' && !open && f.text.value !== f.show()) { e.preventDefault(); e.stopPropagation(); f.set(f.native.value); }
      else if (e.key.length === 1 && !e.isTrusted) f.text.value += e.key;
    }
    [one, two2].forEach((f) => f.text.addEventListener('blur', () => global.setTimeout(() => { if (open && !open.sheet && !box.contains(doc.activeElement) && !open.node.contains(doc.activeElement)) shut(); }, 0)));

    const me = {
      node: box, get value() { return [from.value, to.value]; }, set value(v) { from.value = (v && v[0]) || ''; to.value = (v && v[1]) || ''; },
      open: () => show(one, true), close: shut, update() { one.draw(); two2.draw(); },
      destroy() { shut(); one.release(); two2.release(); fields.delete(from); }
    };
    fields.set(from, me);
    one.draw(); two2.draw();
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', title());
    return me;
  }

  /* ---- The hours of a week -----------------------------------------------------------------------------
     { mon: [['09:00', '17:00']], … }: ranges of each day in order, '24:00' for its end. Inside they are minutes. A range
     that ends before it begins goes on into the next day. */

  const KEYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'], DAY = 1440;
  const join = (list) => list.slice().sort((a, b) => a[0] - b[0]).reduce((out, [a, b]) => { const last = out[out.length - 1]; if (last && a <= last[1]) last[1] = Math.max(last[1], b); else if (b > a) out.push([a, b]); return out; }, []);
  const without = (list, [a, b]) => list.flatMap(([x, y]) => [[x, Math.min(y, a)], [Math.max(x, b), y]].filter((r) => r[1] > r[0]));
  function readWeek(value) {
    const days = KEYS.map(() => []);
    KEYS.forEach((k, i) => ((value && value[k]) || []).forEach(([from, to]) => {
      const a = minutes(from), b = minutes(to);
      if (b > a) days[i].push([a, b]); else { days[i].push([a, DAY]); if (b) days[(i + 1) % 7].push([0, b]); }
    }));
    return days.map(join);
  }
  const writeWeek = (days) => Object.fromEntries(KEYS.map((k, i) => [k, days[i].map((r) => r.map(clockText))]));

  // The week in a line: "Mon – Fri 09:00 – 17:00, Sat 10:00 – 14:00". A night stays one range.
  function weekText(value, locale) {
    const L = local(locale), days = readWeek(value), order = Array.from({ length: 7 }, (_, i) => whole(L.first - 1 + i, 7));
    if (days.every((d) => !d.length)) return t('weekNever');
    if (days.every((d) => d.length === 1 && d[0][1] - d[0][0] === DAY)) return t('weekAlways');
    const late = (i) => days[i].length && days[i][days[i].length - 1][1] === DAY && days[i][days[i].length - 1][0] > 0, early = (i) => days[i].length && days[i][0][0] === 0 && days[i][0][1] <= 720;
    const say = order.map((i) => days[i].filter((r) => !(r[0] === 0 && early(i) && late((i + 6) % 7))).map(([a, b]) => (a === 0 && b === DAY ? t('weekAllDay') : L.time(clockText(a)) + ' – ' + L.time(clockText(b === DAY ? (late(i) && early((i + 1) % 7) ? days[(i + 1) % 7][0][1] : 0) : b)))).join(', '));
    const groups = [];
    say.forEach((s, n) => { const last = groups[groups.length - 1]; if (last && last.say === s) last.to = n; else groups.push({ say: s, from: n, to: n }); });
    const name = (n) => L.dayShort[order[n]];
    return groups.filter((g) => g.say).map((g) => (g.from === 0 && g.to === 6 ? t('weekEvery') : name(g.from) + (g.to > g.from ? (g.to === g.from + 1 ? ', ' : ' – ') + name(g.to) : '')) + ' ' + g.say).join('; ');
  }
  function inWeek(value, when = new Date()) { const n = when.getHours() * 60 + when.getMinutes(); return readWeek(value)[(when.getDay() + 6) % 7].some(([a, b]) => n >= a && n < b); }

  /* week(where, { value, step, from, to, quick, readOnly, first, locale, label, onChange }): where is an element to draw in, or an
     <input> that holds the JSON. */
  function week(where, options = {}) {
    if (fields.has(where)) return fields.get(where);
    const input = where.tagName === 'INPUT' ? where : null, d = where.dataset, L = local(options.locale || d.locale);
    const step = Number(options.step || d.step || 30), open0 = minutes(options.from || d.from || '00:00'), close0 = minutes(options.to || d.to || '24:00');
    const fixed = options.readOnly || d.readonly !== undefined, first = options.first || L.first, order = Array.from({ length: 7 }, (_, i) => whole(first - 1 + i, 7));
    const parse = (v) => { try { return JSON.parse(v || '{}'); } catch (e) { global.console.error('UIComponents.week: the value is no JSON', e); return {}; } };
    let days = readWeek(options.value || (input ? parse(input.value) : null)), past = [], ahead = [];
    const root = node('div', { class: 'ui-week', role: 'group', 'aria-label': options.label || d.label || t('weekLabel', where), style: { '--ui-hours': String((close0 - open0) / 60) } });
    const snap = (n) => Math.round(n / step) * step, inside = (n) => Math.max(0, Math.min(DAY, n));
    const range = (r) => L.time(clockText(r[0])) + ' – ' + L.time(clockText(r[1] % DAY));

    /* ---- Drawing ---- */
    const columns = order.map((i) => node('div', { class: 'ui-week__day', 'data-day': i, role: 'group', 'aria-label': L.days[i] }));
    const heads = order.map((i) => (fixed ? node('div', { class: 'ui-week__head', text: L.dayShort[i] })
      : node('button', { class: 'ui-week__head', type: 'button', 'aria-label': t('weekAdd', where, { day: L.days[i] }), title: t('weekAdd', where, { day: L.days[i] }), on: { click: () => addTo(i) } }, node('span', { text: L.dayShort[i] }), UI.icon('plus'))));
    const hours = []; for (let n = Math.ceil(open0 / 60); n * 60 <= close0; n++) hours.push(n);
    const axis = node('div', { class: 'ui-week__axis', 'aria-hidden': 'true' }, hours.map((h) => node('span', { text: L.hour(h % 24), style: { insetBlockStart: (h * 60 - open0) / (close0 - open0) * 100 + '%' } })));
    const grid = node('div', { class: 'ui-week__grid' }, node('div', { class: 'ui-week__corner' }), heads, axis, columns);
    const line = node('p', { class: 'ui-week__text', role: 'status' });
    const pct = (n) => (Math.max(open0, Math.min(close0, n)) - open0) / (close0 - open0) * 100 + '%';
    function block(i, r, ghost) {
      const tall = r[1] - r[0], el = node(fixed ? 'div' : 'button', { class: 'ui-week__block', type: fixed ? null : 'button', 'data-from': r[0], 'data-to': r[1], 'data-ui-ghost': ghost || null, 'data-ui-small': tall < 90 || null, 'aria-label': L.days[i] + ' ' + range(r), title: range(r),
        style: { insetBlockStart: pct(r[0]), blockSize: `calc(${pct(r[1])} - ${pct(r[0])})` } },
      !fixed && node('i', { class: 'ui-week__grip', 'data-edge': 'from' }), node('span', { class: 'ui-week__time' }, L.timeParts(clockText(r[0])), L.timeParts(clockText(r[1] % DAY))), !fixed && node('i', { class: 'ui-week__grip', 'data-edge': 'to' }));
      return el;
    }
    // While something is dragged, `shown` is what it would become, and `held` the piece in the hand.
    function draw(shown = days, held = null) {
      columns.forEach((c) => { const i = Number(c.dataset.day); c.replaceChildren(...shown[i].filter((r) => r[1] > open0 && r[0] < close0).map((r) => block(i, r, !!held && held.some((h) => h.i === i && r[0] <= h.r[0] && r[1] >= h.r[1])))); });
      line.textContent = weekText(writeWeek(shown), options.locale || d.locale);
      if (undo) undo.disabled = !past.length;
    }
    const find = (i, n) => { const c = columns.find((x) => Number(x.dataset.day) === i); return c && [...c.children].find((b) => Number(b.dataset.from) <= n && Number(b.dataset.to) > n); };
    function focusOn(i, n) { const b = find(i, n); if (b) b.focus({ preventScroll: true }); }
    function change(next) {
      const text = JSON.stringify(writeWeek(next));
      if (text === JSON.stringify(writeWeek(days))) { draw(); return; }
      past.push(days); ahead = []; days = next.map(join);
      told();
    }
    function told() {
      draw();
      const value = writeWeek(days);
      if (input) { telling = true; input.value = JSON.stringify(value); ['input', 'change'].forEach((type) => input.dispatchEvent(new Event(type, { bubbles: true }))); telling = false; }
      if (options.onChange) options.onChange(value);
      root.dispatchEvent(new CustomEvent('ui-week', { bubbles: true, detail: { value } }));
    }
    let telling = false;
    const back = (from, to) => { if (!from.length) return; to.push(days); days = from.pop(); told(); };
    // days with one range taken out and others put in
    const swap = (out, put) => days.map((list, i) => join((out && out.i === i ? without(list, out.r) : list.map((r) => r.slice())).concat(put.filter((p) => p.i === i).map((p) => p.r.slice()))));

    // The first free place of a day for one from nine to five, or whatever is free.
    function addTo(i) {
      const free = [[540, 1020]].concat(without([[0, DAY]], [-1, -1])).map((want) => days[i].reduce((list, r) => without(list, r), [want]).sort((a, b) => (b[1] - b[0]) - (a[1] - a[0]))[0]).find(Boolean);
      if (!free) return;
      change(swap(null, [{ i, r: free }])); focusOn(i, free[0]); edit(i, free);
    }

    /* ---- The times of one range, to the minute ---- */
    let box = null;
    function edit(i, r) {
      const at = find(i, r[0]);
      if (!at) return;
      if (box) box.close();
      let now = { i, r: [Number(at.dataset.from), Number(at.dataset.to)] };
      const field = (word, n) => { const native = node('input', { class: 'ui-input', type: 'time', value: clockText(n % DAY) }); return node('label', { class: 'ui-field' }, node('span', { class: 'ui-label', text: t(word, where) }), native); };
      const a = field('dateFrom', now.r[0]), b = field('dateTo', now.r[1]), val = (x) => x.querySelector('input[type="time"]').value;
      const also = (list) => { change(days.map((x, n) => (list.includes(n) ? join(x.concat([now.r.slice()])) : x))); };
      const anchor = columns.find((c) => Number(c.dataset.day) === i);
      const body = node('div', { class: 'ui-week__edit' }, node('strong', { text: L.days[i] }), node('div', { class: 'ui-week__pair' }, a, b),
        node('div', { class: 'ui-week__more' }, button(t('weekAlsoAll', where), () => also([0, 1, 2, 3, 4, 5, 6])), button(t('weekAlsoWork', where), () => also(work))),
        node('div', { class: 'ui-week__more' }, button([UI.icon('trash'), t('weekRemove', where)], () => { box.close(); change(swap(now, [])); }, ' ui-btn--danger'), node('span', { class: 'ui-date__room' }), button(t('selectDone', where), () => box.close(), ' ui-btn--primary')));
      const mark = node('span', { class: 'ui-week__at', style: { insetBlockStart: pct(now.r[0]), blockSize: `calc(${pct(now.r[1])} - ${pct(now.r[0])})` } });
      anchor.append(mark);
      body.addEventListener('change', () => {
        const x = val(a), y = val(b);
        if (!x || !y) return;
        const from = minutes(x), to = minutes(y) || DAY, next = to > from ? [{ i, r: [from, to] }] : [{ i, r: [from, DAY] }, { i: (i + 1) % 7, r: [0, to] }];
        change(swap(now, next)); now = next[0];
        anchor.append(mark);
      });
      box = UI.panel(mark, { content: body, label: L.days[i] + ' ' + range(now.r), title: L.days[i], className: 'ui-week__panel', back: root, onClose: () => { box = null; mark.remove(); focusOn(i, now.r[0]); } });
      date(a.querySelector('input')); date(b.querySelector('input'));
      if (!box.sheet) body.querySelector('.ui-date__text').focus();
    }

    /* ---- Pointer: paint on what is free, move a range, pull its ends. A finger rests a moment first, or it scrolls. ---- */
    let act = null, rest = 0;
    const place = (e) => {
      const boxes = columns.map((c) => c.getBoundingClientRect()), n = boxes.reduce((best, r, k) => (Math.abs(e.clientX - r.left - r.width / 2) < Math.abs(e.clientX - boxes[best].left - boxes[best].width / 2) ? k : best), 0);
      return { n, i: order[n], at: inside(open0 + (e.clientY - boxes[n].top) / boxes[n].height * (close0 - open0)) };
    };
    function begin(e) {
      act.on = true;
      root.setAttribute('data-ui-busy', act.kind);
      try { grid.setPointerCapture(act.id); } catch (err) { /* a made-up event */ }
      if (act.touch && global.navigator.vibrate) global.navigator.vibrate(10);
      move(e);
    }
    function pieces(p) {
      if (act.kind === 'paint') {
        const low = Math.floor(Math.min(act.at, p.at) / step) * step, high = Math.min(DAY, Math.max(low + step, Math.ceil(Math.max(act.at, p.at) / step) * step));
        return order.slice(Math.min(act.n, p.n), Math.max(act.n, p.n) + 1).map((i) => ({ i, r: [low, high] }));
      }
      const by = snap(p.at - act.at), [a, b] = act.r;
      if (act.kind === 'from') return [{ i: act.i, r: [inside(Math.min(a + by, b - step)), b] }];
      if (act.kind === 'to') return [{ i: act.i, r: [a, inside(Math.max(b + by, a + step))] }];
      const go = Math.max(-a, Math.min(DAY - b, by));
      return [{ i: p.i, r: [a + go, b + go] }];
    }
    function move(e) { act.now = pieces(place(e)); draw(swap(act.r ? act : null, act.now), act.now); }
    function finish(keep) {
      if (!act) return;
      const was = act;
      global.clearTimeout(rest); act = null; root.removeAttribute('data-ui-busy');
      if (!was.on) return;
      if (keep) { change(swap(was.r ? was : null, was.now)); focusOn(was.now[0].i, was.now[0].r[0]); } else draw();
    }
    if (!fixed) {
      grid.addEventListener('pointerdown', (e) => {
        const c = e.target.closest('.ui-week__day'), b = e.target.closest('.ui-week__block'), grip = e.target.closest('.ui-week__grip');
        if (!c || act || (e.pointerType === 'mouse' && e.button)) return;
        const p = place(e), touchy = e.pointerType === 'touch';
        act = { id: e.pointerId, x: e.clientX, y: e.clientY, kind: grip ? grip.dataset.edge : b ? 'move' : 'paint', i: Number(c.dataset.day), n: p.n, at: p.at, r: b ? [Number(b.dataset.from), Number(b.dataset.to)] : null, touch: touchy, wait: touchy && !grip };
        if (act.wait) rest = global.setTimeout(() => begin(e), 280);
      });
      grid.addEventListener('pointermove', (e) => {
        if (!act || e.pointerId !== act.id) return;
        if (act.on) { move(e); return; }
        if (Math.hypot(e.clientX - act.x, e.clientY - act.y) < 5) return;
        if (act.wait) finish(false); else begin(e);
      });
      grid.addEventListener('pointerup', (e) => { if (act && e.pointerId === act.id) { const tap = !act.on && act; finish(true); if (tap) tapped(tap); } });
      grid.addEventListener('pointercancel', () => finish(false));
      // Once the finger holds something, the page stays where it is.
      grid.addEventListener('touchmove', (e) => { if (act && act.on) e.preventDefault(); }, { passive: false });
      grid.addEventListener('contextmenu', (e) => { if (act && act.touch) e.preventDefault(); });
    }
    let skip = false;
    function tapped(a) {
      skip = true; global.setTimeout(() => { skip = false; }, 0);
      if (a.r) { edit(a.i, a.r); return; }
      const from = Math.min(DAY - 60, Math.floor(a.at / 60) * 60), r = days[a.i].reduce((list, x) => without(list, x), [[from, from + 60]])[0];
      if (r) { change(swap(null, [{ i: a.i, r }])); focusOn(a.i, r[0]); }
    }
    grid.addEventListener('click', (e) => { const b = e.target.closest('.ui-week__block'); if (b && !fixed && !skip && e.detail === 0) edit(Number(b.parentElement.dataset.day), [Number(b.dataset.from), Number(b.dataset.to)]); });

    /* ---- Keys ---- */
    root.addEventListener('keydown', (e) => {
      if (fixed || (e.target.closest && e.target.closest('input'))) return;
      if (e.key === 'Escape' && act) { e.preventDefault(); e.stopPropagation(); finish(false); return; }
      if ((e.ctrlKey || e.metaKey) && /^[zy]$/i.test(e.key)) { e.preventDefault(); if (e.key.toLowerCase() === 'y' || e.shiftKey) back(ahead, past); else back(past, ahead); return; }
      const b = e.target.closest('.ui-week__block');
      if (!b || e.ctrlKey || e.metaKey) return;
      const i = Number(b.parentElement.dataset.day), r = [Number(b.dataset.from), Number(b.dataset.to)], n = order.indexOf(i), side = isRtl(root) ? -1 : 1;
      const by = { ArrowDown: step, ArrowUp: -step }[e.key], across = { ArrowRight: side, ArrowLeft: -side }[e.key];
      let next = null;
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); change(swap({ i, r }, [])); heads[n].focus(); return; }
      if (by && e.altKey) next = { i, r: [inside(Math.min(r[0] + by, r[1] - step)), r[1]] };
      else if (by && e.shiftKey) next = { i, r: [r[0], inside(Math.max(r[1] + by, r[0] + step))] };
      else if (by) { const go = Math.max(-r[0], Math.min(DAY - r[1], by)); next = { i, r: [r[0] + go, r[1] + go] }; }
      else if (across && order[n + across] !== undefined) next = { i: order[n + across], r };
      if (!next) return;
      e.preventDefault(); e.stopPropagation();
      change(swap({ i, r }, [next])); focusOn(next.i, next.r[0]);
      UI.announce(L.days[next.i] + ' ' + range(next.r), root);
    });

    /* ---- The same hours for many days at once ---- */
    const rest1 = L.weekend.map((x) => x - 1), work = [0, 1, 2, 3, 4, 5, 6].filter((i) => !rest1.includes(i));
    let undo = null, quick = null;
    if (!fixed && options.quick !== false && d.quick !== 'false') {
      const from = node('input', { class: 'ui-input', type: 'time', value: '09:00' }), to = node('input', { class: 'ui-input', type: 'time', value: '17:00' });
      const hidden = (word, x) => node('label', {}, node('span', { class: 'ui-label ui-visually-hidden', text: t(word, where) }), x);
      const put = (list) => () => {
        if (!from.value || !to.value) return;
        const a = minutes(from.value), b = minutes(to.value), next = days.map((x, i) => (list.includes(i) ? [] : x.map((r) => r.slice())));
        list.forEach((i) => { if ((b || DAY) > a) next[i].push([a, b || DAY]); else { next[i].push([a, DAY]); next[(i + 1) % 7].push([0, b]); } });
        change(next.map(join));
      };
      undo = node('button', { class: 'ui-btn ui-btn--ghost ui-btn--sm ui-btn--icon', type: 'button', 'aria-label': t('undo', where), title: t('undo', where), on: { click: () => back(past, ahead) } }, UI.icon('undo-2'));
      quick = node('div', { class: 'ui-week__quick' }, node('span', { class: 'ui-week__span' }, hidden('dateFrom', from), node('span', { 'aria-hidden': 'true', text: '–' }), hidden('dateTo', to)),
        button(t('weekEvery', where), put([0, 1, 2, 3, 4, 5, 6])), button(t('weekWork', where), put(work)), button(t('weekEnd', where), put(rest1)),
        node('span', { class: 'ui-date__room' }), undo, button(t('clear', where), () => change(days.map(() => [])), ' ui-btn--ghost'));
      root.append(quick);
    }
    root.append(grid, line);
    if (input) input.after(root); else where.append(root);
    if (quick) quick.querySelectorAll('input[type="time"]').forEach((x) => date(x));
    draw();
    const deaf = input ? UI.standIn.hear(input, ['value'], () => { if (telling) return; const next = readWeek(parse(input.value)); if (JSON.stringify(next) !== JSON.stringify(days)) { days = next; draw(); } }) : null;

    const me = {
      node: root, get value() { return writeWeek(days); }, set value(v) { days = readWeek(v); past = []; ahead = []; if (input) { telling = true; input.value = JSON.stringify(writeWeek(days)); telling = false; } draw(); },
      get text() { return line.textContent; }, undo: () => back(past, ahead), redo: () => back(ahead, past),
      destroy() { if (box) box.close(); if (deaf) deaf(); doc.removeEventListener('ui-strings', words); root.remove(); fields.delete(where); }
    };
    // Another language is another order of the days and other words everywhere: drawn anew under the same handle.
    const words = () => {
      const value = writeWeek(days);
      me.destroy();
      Object.defineProperties(me, Object.getOwnPropertyDescriptors(week(where, Object.assign({}, options, { value }))));
      fields.set(where, me);
    };
    doc.addEventListener('ui-strings', words);
    fields.set(where, me);
    return me;
  }
  week.text = weekText;
  week.now = inWeek;
  week.sums = { read: readWeek, write: writeWeek };

  UI.date = date;
  // For an app's own fields: a value as people here write it, and back.
  UI.date.text = (kind, value, locale) => (value ? write[KINDS[kind] || kind](value, local(locale)) : '');
  UI.date.read = (kind, text, locale) => read[KINDS[kind] || kind](text, local(locale));
  UI.date.span = (name, locale) => { const s = span(name, local(locale)); return s && { label: s.label, from: s.value[0], to: s.value[1] }; };
  UI.date.sums = { plus, plusMonths, weekOf, dayOfWeek, weekStart, local };
  UI.dateRange = dateRange;
  UI.calendar = calendar;
  UI.week = week;
  UI.wire('input[data-ui-date]', (el) => date(el));
  UI.wire('[data-ui-range]', (el) => { const two = el.querySelectorAll('input[type="date"]'); dateRange(two[0], two[1]); });
  UI.wire('input[data-ui-week]', (el) => week(el));
  UI.part('dates', /*@version*/'2.6.0', true);
})(window);
