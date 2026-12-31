/* GENERATED part ui-tables.js: ThemeForge 2.6.2, drop-in bundle (ui-theme/).
   https://github.com/LaserLloyd/ThemeForge . Do not edit this copy: update the whole
   folder (python ui-theme/update.py) and keep app styles in the app.
   body sha256: eb46299b6c86bca2 */
/* ui-tables.js: tables with search, filters, columns to move and resize, rows to choose, open and edit, groups,
   totals, and any number of rows (optional part of ThemeForge; needs ui-components.js, ui-layers.js, ui-lists.js,
   ui-menus.js, ui-select.js and ui-dates.js). Directions: docs/parts/tables.md, tables.data.md, tables.edit.md

     <table class="ui-table" data-ui-table="models" data-tools> … <th data-sort="number">Size</th> … </table>
     UIComponents.table(host, { name: 'models', columns: [{ key: 'name', label: 'Name' }, { key: 'size', type: 'number' }], rows });
*/
(function (global) {
  'use strict';
  const UI = global.UIComponents;
  if (!UI || !UI.panel || !UI.table || !UI.menu || !UI.select || !UI.date) { global.console.error('ui-tables.js needs ui-components.js, ui-layers.js, ui-lists.js, ui-menus.js, ui-select.js and ui-dates.js of the same release before it'); return; }
  if (UI.table.full) return;
  const doc = global.document;
  const { node, t } = UI;
  const small = UI.table, { compare, collator, cellValue } = small.sums;
  const tables = new WeakMap();
  const MANY = 150;                  // from here on only the rows in sight are drawn
  const PAGE = 100;                  // rows asked of a source at once
  const SPARE = 8;                   // rows drawn above and below those in sight
  const OWN = 44;                    // px: the columns for the tick and for "more"
  const lower = (s) => String(s === null || s === undefined ? '' : s).toLowerCase();
  const isRtl = (el) => global.getComputedStyle(el).direction === 'rtl';
  const nothing = (v) => v === null || v === undefined || v === '';

  /* ---- What a value is, and how it reads ------------------------------------------ */

  // The day of a date, here: '2026-12-30' stays what it is, a moment becomes the day it falls on.
  function dayOf(v) {
    if (typeof v === 'string' && /^\d{4}-\d\d-\d\d$/.test(v)) return v;
    const d = new Date(v), two = (n) => String(n).padStart(2, '0');
    return Number.isNaN(d.getTime()) ? '' : d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate());
  }
  // As UI.formatNumber and formatDate, with the formatter kept: a search reads every cell of every row.
  const makers = new Map();
  function format(Kind, v, options) {
    const key = UI.locale() + Kind.name + JSON.stringify(options || null);
    if (!makers.has(key)) { try { makers.set(key, new Kind(UI.locale(), options)); } catch (e) { makers.set(key, { format: String }); } }
    try { return makers.get(key).format(v); } catch (e) { return String(v); }
  }
  const choicesOf = (col) => (col.choices || []).map((c) => (typeof c === 'object' ? c : { value: c, label: String(c) }));
  function words(col, v) {
    if (nothing(v)) return '';
    if (col.type === 'number') return Number.isNaN(Number(v)) ? String(v) : format(Intl.NumberFormat, Number(v), col.format);
    if (col.type === 'date') { const day = typeof v === 'string' && v.length === 10; return format(Intl.DateTimeFormat, new Date(day ? v + 'T12:00' : v), col.format || (day ? { dateStyle: 'medium' } : { dateStyle: 'medium', timeStyle: 'short' })); }
    if (col.type === 'switch') return t(v && v !== 'false' ? 'tableYes' : 'tableNo');
    if (col.type === 'choice') { const c = choicesOf(col).find((x) => String(x.value) === String(v)); return c ? String(c.label) : String(v); }
    return String(v);
  }
  // A choice stands where the app's list has it: easy, medium, hard. Without a list, by its name.
  const placeOf = (col, v) => { const i = choicesOf(col).findIndex((x) => String(x.value) === String(v)); return i < 0 ? words(col, v) : i; };
  const sorted = (col, v) => (nothing(v) ? null : col.type === 'number' ? Number(v) : col.type === 'date' ? new Date(v).getTime() : col.type === 'switch' ? Number(!!v && v !== 'false') : col.type === 'choice' ? placeOf(col, v) : String(v));

  // filters: { text } | { min, max } | { from, to } | { in: [values] }
  function fits(col, f, v) {
    if (f.in) return f.in.map(String).includes(col.type === 'switch' ? String(!!v && v !== 'false') : nothing(v) ? '' : String(v));
    if (f.text !== undefined) return lower(words(col, v)).includes(lower(f.text).trim());
    if (nothing(v)) return false;
    if (f.from !== undefined || f.to !== undefined) { const day = dayOf(v); return !!day && (!f.from || day >= f.from) && (!f.to || day <= f.to); }
    return (nothing(f.min) || Number(v) >= Number(f.min)) && (nothing(f.max) || Number(v) <= Number(f.max));
  }
  const idle = (f) => !f || (f.in ? !f.in.length : ['text', 'min', 'max', 'from', 'to'].every((k) => nothing(f[k])));
  function told(col, f) {
    if (f.in) return f.in.map((v) => (v === '' ? t('tableBlank') : words(col, col.type === 'switch' ? v === 'true' || v === true : v))).join(', ');
    if (f.text !== undefined) return '“' + f.text + '”';
    const w = (v) => words(col, v);
    const low = f.min === undefined ? f.from : f.min, high = f.max === undefined ? f.to : f.max;
    return nothing(high) ? '≥ ' + w(low) : nothing(low) ? '≤ ' + w(high) : w(low) + ' – ' + w(high);
  }
  const SUMS = {
    sum: (n) => n.reduce((a, b) => a + b, 0), mean: (n) => (n.length ? SUMS.sum(n) / n.length : null), min: (n) => (n.length ? n.reduce((a, b) => Math.min(a, b)) : null),
    max: (n) => (n.length ? n.reduce((a, b) => Math.max(a, b)) : null), count: (n, all) => all.length
  };
  const line = (cells) => cells.map((c) => (/[",\n\r]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c)).join(',');

  /* table(el, options): el is a <table> with its rows in it, or a place for one that is drawn from `rows` or `source`. */
  function table(el, options = {}) {
    if (tables.has(el)) return tables.get(el);
    if (small.of(el)) small.of(el).destroy();
    const o = options, given = el.tagName === 'TABLE' ? el : null, d = el.dataset, plain = !!given && !o.rows && !o.source && !o.columns;
    const flag = (name) => (o[name] !== undefined ? o[name] : d[name] === undefined ? undefined : d[name] === '' ? true : d[name] === 'false' ? false : d[name]);
    const name = o.name || d.uiTable || '', store = name ? UI.keep('ui-table:' + name) : null, saved = (store && store.get()) || {};
    const tools = flag('tools') === undefined ? !plain : flag('tools'), pick = flag('select'), more = o.expand || (plain && given.querySelector('tr[data-more]') ? true : null), phone = flag('phone') || 'scroll';
    const grid = given || node('table', { class: 'ui-table ui-table--hover' });
    if (!grid.tHead) grid.createTHead();
    if (!grid.tBodies.length) grid.append(node('tbody'));

    /* ---- Columns ---- */
    const heads = [...(grid.tHead.rows.length ? grid.tHead.rows[grid.tHead.rows.length - 1].cells : [])];
    const fromHead = (h, i) => {
      const x = h.dataset, type = x.sort || x.type || 'text';
      return { key: x.key || h.textContent.trim(), label: h.textContent.trim(), type, th: h, at: i, sort: x.sort !== undefined, filter: x.filter === 'off' ? false : x.filter || x.sort !== undefined, first: x.first, always: x.always !== undefined, total: x.total, edit: x.edit !== undefined, hidden: x.hidden !== undefined, width: x.width ? Number(x.width) : undefined, choices: x.choices ? x.choices.split(/\s*,\s*/) : undefined };
    };
    const cols = (o.columns ? o.columns.map((c) => (typeof c === 'string' ? { key: c } : Object.assign({}, c))) : heads.map(fromHead));
    cols.forEach((c) => { c.type = c.type || 'text'; if (c.label === undefined) c.label = c.key; if (c.sort === undefined) c.sort = true; if (c.filter === undefined) c.filter = true; });
    const byKey = new Map(cols.map((c) => [c.key, c])), editable = cols.some((c) => c.edit), rowKeys = !editable && !!(o.onOpen || pick);
    const known = (keys) => (keys || []).filter((k) => byKey.has(k));

    /* ---- What the person has chosen: kept under the table's name ---- */
    const first = () => ({ sort: [].concat(o.sort || []).map((s) => (typeof s === 'string' ? { key: s, way: 1 } : { key: s.key, way: s.way === 'desc' || s.way < 0 ? -1 : 1 })), hidden: cols.filter((c) => c.hidden).map((c) => c.key), order: cols.map((c) => c.key), widths: {}, filters: {}, group: flag('group') || '', density: flag('density') || '' });
    const state = first();
    function take(s) {
      if (s.sort) state.sort = [].concat(s.sort).filter((x) => byKey.has(x.key)).map((x) => ({ key: x.key, way: x.way === 'desc' || x.way < 0 ? -1 : 1 }));
      if (s.hidden) state.hidden = known(s.hidden);
      if (s.order) { const had = known(s.order); state.order = had.concat(cols.map((c) => c.key).filter((k) => !had.includes(k))); }
      if (s.widths) state.widths = Object.assign({}, s.widths);
      if (s.filters) state.filters = Object.fromEntries(Object.entries(s.filters).filter(([k, f]) => byKey.has(k) && !idle(f)));
      if (s.group !== undefined) state.group = typeof s.group === 'function' || byKey.has(s.group) ? s.group : '';
      if (s.density !== undefined) state.density = s.density;
    }
    take(saved);
    function keep() { if (store) store.set(Object.assign({}, state, { group: typeof state.group === 'string' ? state.group : '' })); if (o.onState) o.onState(me.state); }
    const shownCols = () => state.order.map((k) => byKey.get(k)).filter((c) => !state.hidden.includes(c.key));

    /* ---- Rows: a record knows its row, or its <tr> and cells where the page has them already ---- */
    let recs = [], mode = 'ready', trouble = null, counter = 0;
    const seen = new WeakMap(), chosen = new Set(), openRows = new Set(), shut = new Set();
    const idOf = (row, n) => (typeof o.id === 'function' ? o.id(row) : row[o.id || 'id'] !== undefined ? row[o.id || 'id'] : n);
    const raw = (rec, c) => (plain ? cellValue({ cells: [rec.cells[c.key]] }, 0, 'text') : c.value ? c.value(rec.row) : rec.row[c.key]);
    function valueOf(rec, c) {
      if (rec.v.has(c.key)) return rec.v.get(c.key);
      let v = raw(rec, c);
      if (plain && c.type === 'number') v = cellValue({ cells: [rec.cells[c.key]] }, 0, 'number');
      rec.v.set(c.key, v);
      return v;
    }
    const textOf = (rec) => (rec.text === undefined ? (rec.text = plain ? lower(rec.tr.textContent) : cols.map((c) => lower(words(c, valueOf(rec, c)))).join(' ')) : rec.text);
    const record = (row, n) => ({ id: String(idOf(row, n)), row, v: new Map(), text: undefined });
    // The rows of a table that is in the page: those that came since are taken in, the others are read again.
    function gather() {
      const begin = !recs.length;
      let before = -1;
      recs = [];
      [...grid.tBodies].forEach((body) => [...body.rows].forEach((tr) => {
        if (tr.hasAttribute('data-ui-made')) return;
        if (tr.dataset.more !== undefined) { const last = recs[recs.length - 1]; if (last) last.more = tr; return; }
        let rec = seen.get(tr);
        if (!rec) {
          const cells = {};
          cols.forEach((c) => { if (tr.cells[c.at]) cells[c.key] = tr.cells[c.at]; });
          rec = { id: String(tr.dataset.id || tr.id || '#' + (++counter)), row: tr, tr, cells, more: null, at: begin ? counter : before + 1e-6, v: new Map() };   // a new one belongs after the one it stands behind
          seen.set(tr, rec);
          cols.forEach((c) => { if (cells[c.key] && c.edit) dress(cells[c.key], rec, c); });
          const lead = owns(rec); if (lead.length) tr.prepend(...lead);
        }
        rec.v.clear(); rec.text = undefined; rec.body = body; before = rec.at;
        recs.push(rec);
      }));
      recs.sort((a, b) => a.at - b.at);
    }

    /* ---- The frame around it ---- */
    const root = node('div', { class: 'ui-tables', 'data-ui-sticky': (flag('sticky') === 'both' ? 'head first' : flag('sticky') === false ? null : 'head'), 'data-ui-phone': phone });
    const wrap = given && given.parentElement && given.parentElement.classList.contains('ui-table-wrap') ? given.parentElement : node('div', { class: 'ui-table-wrap' });
    if (given) { (wrap.contains(given) ? wrap : given).before(root); wrap.append(given); } else { wrap.append(grid); el.append(root); }
    wrap.classList.add('ui-tables__wrap');
    const height = flag('height');
    if (height) wrap.style.maxHeight = typeof height === 'number' || /^\d+$/.test(height) ? height + 'px' : height;
    const outer = o.filter || (d.filter && doc.querySelector(d.filter)), ext = typeof outer === 'string' ? doc.querySelector(outer) : outer;
    const search = ext || (tools ? node('input', { class: 'ui-input', type: 'search', placeholder: t('tableSearch', el), 'aria-label': t('tableSearch', el) }) : null);
    const count = node('span', { class: 'ui-tables__count', role: 'status' });
    const top = tools ? node('div', { class: 'ui-tables__top' }) : null, chips = node('div', { class: 'ui-tables__chips', hidden: true }), bar = node('div', { class: 'ui-tables__bar', role: 'group', hidden: true });
    const filterable = () => cols.filter((c) => c.filter);
    function topBar() {
      if (!top) return;
      const b = (word, icon, run) => node('button', { class: 'ui-btn ui-btn--sm', type: 'button', 'aria-haspopup': 'menu', on: { click: (e) => run(e.currentTarget) } }, UI.icon(icon), t(word, el));
      if (search && !ext) { search.placeholder = t('tableSearch', el); search.setAttribute('aria-label', t('tableSearch', el)); }
      top.replaceChildren(...[search && !ext && node('div', { class: 'ui-search ui-tables__search' }, UI.icon('search'), search, node('button', { class: 'ui-search__clear', type: 'button', 'aria-label': t('clear', el) })),
        filterable().length && b('tableFilter', 'sliders-horizontal', (at) => UI.menu(filterable().map((c) => ({ label: c.label, checked: !!state.filters[c.key], run: () => ask(c) })), { at, sheet: 'phone', label: t('tableFilter', el) })),
        node('span', { class: 'ui-tables__room' }), count, ...[].concat(o.toolbar || []), b('tableView', 'columns', (at) => UI.menu(view(), { at, sheet: 'phone', label: t('tableView', el) }))].filter(Boolean));
    }
    // Everything about the look in one menu; the sorting too, for cards have no heads to press.
    function view() {
      const way = (k) => { const s = state.sort.find((x) => x.key === k); return s ? s.way : 0; };
      return [
        { label: t('tableColumns', el), icon: 'columns', items: me.columns() },
        { label: t('tableSortBy', el), icon: 'arrow-up-down', items: cols.filter((c) => c.sort).map((c) => ({ label: c.label, checked: !!way(c.key), radio: true, tail: way(c.key) ? UI.icon(way(c.key) > 0 ? 'arrow-up' : 'arrow-down') : undefined, run: () => sort(c) })) },
        !o.source && !plain && { label: t('tableGroupBy', el), icon: 'list', items: [{ label: t('tableNoGroups', el), radio: true, checked: !state.group, run: () => group('') }].concat(cols.map((c) => ({ label: c.label, radio: true, checked: state.group === c.key, run: () => group(c.key) }))) },
        { label: t('tableRows', el), icon: 'menu', items: ['compact', 'comfortable', 'spacious'].map((x) => ({ label: t('table' + x[0].toUpperCase() + x.slice(1), el), radio: true, checked: state.density === x, run: () => { state.density = state.density === x ? '' : x; keep(); look(); resize(); } })) },
        '-', { label: t('tableCopy', el), icon: 'copy', run: () => me.copy() }, { label: t('tableExport', el), icon: 'download', run: () => me.export() },
        '-', { label: t('tableReset', el), icon: 'undo-2', run: () => me.reset() }
      ].filter(Boolean);
    }
    const look = () => { if (state.density) wrap.setAttribute('data-density', state.density); else wrap.removeAttribute('data-density'); };

    /* ---- The heads ---- */
    const colgroup = grid.querySelector('colgroup') || node('colgroup');
    if (!colgroup.isConnected) grid.prepend(colgroup);
    const ownKeys = [more && 'more', pick && 'pick'].filter(Boolean);
    let all = null, frozen = null, headNow = '';
    function headCell(c) {
      const th = c.th || node('th', { scope: 'col', title: c.hint || null });
      if (!c.made) {
        const held = plain ? [...th.childNodes] : [c.label];
        const face = c.sort ? node('button', { class: 'ui-table__sort', type: 'button', on: { click: (e) => sort(c, 0, e.shiftKey) } }, node('span', { class: 'ui-tables__label' }, held)) : node('span', { class: 'ui-tables__label' }, held);
        c.mark = node('span', { class: 'ui-tables__mark' });
        if (c.sort) face.append(c.mark);
        c.th = th; c.made = true;
        th.replaceChildren(node('span', { class: 'ui-tables__head' }, face, tools && node('button', { class: 'ui-tables__menu', type: 'button', 'aria-haspopup': 'menu', on: { click: (e) => UI.menu(headMenu(c), { at: e.currentTarget, sheet: 'phone', label: c.label }) } }, UI.icon('chevron-down'))));
        if (tools) { th.append(node('i', { class: 'ui-tables__grip', 'aria-hidden': 'true' })); hold(c, th); }
        if (c.type === 'number' && !plain) th.classList.add('num');
        th.setAttribute('data-key', c.key);
      }
      const m = th.querySelector('.ui-tables__menu');
      if (m) m.setAttribute('aria-label', t('tableMenu', el, { name: c.label }));
      if (c.sort) {
        const n = state.sort.findIndex((s) => s.key === c.key), s = state.sort[n];
        th.setAttribute('aria-sort', s ? (s.way > 0 ? 'ascending' : 'descending') : 'none');
        c.mark.replaceChildren(UI.icon(s ? (s.way > 0 ? 'arrow-up' : 'arrow-down') : 'arrow-up-down', { className: 'ui-table__sort-icon' }), ...(s && state.sort.length > 1 ? [node('small', { text: UI.formatNumber(n + 1) })] : []));
      }
      return th;
    }
    function headMenu(c) {
      const list = shownCols(), n = list.indexOf(c), s = state.sort.find((x) => x.key === c.key);
      return [
        c.sort && { label: t('tableUp', el), icon: 'arrow-up', radio: true, checked: !!s && s.way > 0, run: () => sort(c, 1) },
        c.sort && { label: t('tableDown', el), icon: 'arrow-down', radio: true, checked: !!s && s.way < 0, run: () => sort(c, -1) },
        c.sort && state.sort.length && !s && { label: t('tableThen', el), icon: 'arrow-up-down', run: () => sort(c, 0, true) },
        c.sort && '-', c.filter && { label: t('tableFilterThis', el), icon: 'sliders-horizontal', run: () => ask(c) },
        !o.source && !plain && { label: t(state.group === c.key ? 'tableNoGroups' : 'tableGroup', el), icon: 'list', run: () => group(state.group === c.key ? '' : c.key) },
        '-', n > 0 && { label: t('tableEarlier', el), icon: 'arrow-left', run: () => place(c.key, n - 1) }, n < list.length - 1 && { label: t('tableLater', el), icon: 'arrow-right', run: () => place(c.key, n + 1) },
        { label: t('tableFit', el), icon: 'maximize-2', run: () => fit(c) },
        !c.always && list.length > 1 && { label: t('tableHide', el), icon: 'eye-off', run: () => me.show(c.key, false) }
      ].filter(Boolean);
    }
    function drawHead() {
      const list = shownCols(), key = ownKeys.concat(list.map((c) => c.key)).join('\n');
      const cells = list.map(headCell);
      if (key !== headNow || !grid.tHead.rows.length) {
        headNow = key;
        if (pick && !all && pick !== 'one') { all = node('input', { class: 'ui-checkbox', type: 'checkbox', on: { change: () => choose(rowsShown().map((r) => r.id), all.checked) } }); }
        const lead = ownKeys.map((k) => node('th', { class: 'ui-tables__own', 'data-own': k, scope: 'col' }, k === 'pick' && all ? node('label', { class: 'ui-tables__tick' }, all) : null));
        const tr = plain ? grid.tHead.rows[grid.tHead.rows.length - 1] : node('tr');
        const away = plain ? cols.filter((c) => !list.includes(c)).map((c) => { headCell(c).hidden = true; return c.th; }) : [];
        cells.forEach((th) => { th.hidden = false; });
        tr.replaceChildren(...lead, ...cells, ...away);
        if (!plain) grid.tHead.replaceChildren(tr);
      }
      if (all) all.setAttribute('aria-label', t('tableAll', el));
      cells.forEach((th, i) => th.classList.toggle('ui-tables__first', i === 0));
      widths();
    }

    /* ---- Widths. As the browser has it, until a column is pulled or the rows are too many to draw: then each has its own. ---- */
    function freeze() {
      if (frozen) return;
      frozen = {};
      shownCols().forEach((c) => { frozen[c.key] = Math.ceil(c.th.getBoundingClientRect().width) || c.width || 140; });
      widths();
    }
    const widthOf = (c) => state.widths[c.key] || c.width || (frozen && frozen[c.key]) || 0;
    function widths() {
      const list = shownCols();
      if (!frozen && Object.keys(state.widths).length && grid.isConnected && list.every((c) => c.th.offsetWidth)) { freeze(); return; }
      colgroup.replaceChildren(...ownKeys.map(() => node('col', { style: { width: OWN + 'px' } })), ...list.map((c) => node('col', { style: widthOf(c) ? { width: widthOf(c) + 'px' } : {} })));
      grid.toggleAttribute('data-ui-fixed', !!frozen);
      grid.style.minWidth = frozen ? list.reduce((n, c) => n + (widthOf(c) || 140), ownKeys.length * OWN) + 'px' : '';
      root.style.setProperty('--ui-own', ownKeys.length * OWN + 'px');
    }
    function setWidth(c, px) { freeze(); state.widths[c.key] = Math.max(48, Math.round(px)); widths(); }
    // As wide as what stands in it now.
    function fit(c) {
      delete state.widths[c.key];
      const was = grid.style.minWidth;
      frozen = null; colgroup.replaceChildren(); grid.removeAttribute('data-ui-fixed'); grid.style.minWidth = 'max-content'; grid.style.width = 'auto';
      const wide = Math.ceil(c.th.getBoundingClientRect().width);
      grid.style.width = ''; grid.style.minWidth = was;
      drawHead(); setWidth(c, wide); keep(); resize();
    }
    function hold(c, th) {
      const grip = th.querySelector('.ui-tables__grip');
      let from = 0, side = 1, marker = null, to = -1;
      UI.drag(grip, { slop: 2, start: () => { freeze(); from = th.getBoundingClientRect().width; side = isRtl(th) ? -1 : 1; root.setAttribute('data-ui-pull', ''); }, move: (m) => setWidth(c, from + m.dx * side), end: () => { root.removeAttribute('data-ui-pull'); keep(); resize(); } });
      grip.addEventListener('dblclick', () => fit(c));
      grip.addEventListener('click', (e) => e.stopPropagation());
      // A head carried to another place. By finger that would be scrolling: there it is in the menu.
      UI.drag(th, {
        filter: (e) => e.pointerType === 'mouse' && !e.target.closest('.ui-tables__grip, .ui-tables__menu'), late: () => true,
        start: () => { marker = node('i', { class: 'ui-tables__marker' }); root.append(marker); th.setAttribute('data-ui-held', ''); },
        move: (m) => {
          const list = shownCols(), boxes = list.map((x) => x.th.getBoundingClientRect()), rtl = isRtl(th), w = wrap.getBoundingClientRect();
          to = boxes.filter((b) => (rtl ? m.x < b.left + b.width / 2 : m.x > b.left + b.width / 2)).length;
          const b = boxes[Math.min(to, boxes.length - 1)], after = to === boxes.length;
          const x = after !== rtl ? b.right : b.left;
          Object.assign(marker.style, { left: Math.max(w.left, Math.min(w.right, x)) - 1 + 'px', top: b.top + 'px', height: Math.min(w.bottom, global.innerHeight) - b.top + 'px' });
        },
        end: (m) => { marker.remove(); th.removeAttribute('data-ui-held'); const n = shownCols().indexOf(c); if (!m.cancelled && to >= 0) place(c.key, to > n ? to - 1 : to); to = -1; }
      });
      th.addEventListener('keydown', (e) => {
        const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key] * (isRtl(th) ? -1 : 1);
        if (!by || !e.altKey) return;
        e.preventDefault();
        if (e.shiftKey) { setWidth(c, th.getBoundingClientRect().width + by * 16); keep(); } else { const f = doc.activeElement; place(c.key, shownCols().indexOf(c) + by); f.focus(); }
      });
    }
    // Column `key` to place n among those that show.
    function place(key, n) {
      const list = shownCols().map((c) => c.key), was = list.indexOf(key);
      if (n < 0 || n >= list.length || n === was) return;
      list.splice(was, 1); list.splice(n, 0, key);
      // The hidden ones keep the neighbour they had before them.
      const out = [];
      let k = 0;
      state.order.forEach((x) => { out.push(state.hidden.includes(x) ? x : list[k++]); });
      state.order = out;
      keep(); draw();
      UI.announce(t('tableMoved', el, { name: byKey.get(key).label, n: n + 1, total: list.length }), el);
    }

    /* ---- Sorting, groups, filters ---- */
    function sort(c, way, also) {
      const n = state.sort.findIndex((s) => s.key === c.key), s = state.sort[n];
      const next = way || (s ? -s.way : c.first === 'desc' ? -1 : 1);
      if (also) { if (s) s.way = next; else state.sort.push({ key: c.key, way: next }); } else state.sort = [{ key: c.key, way: next }];
      keep(); again();
      UI.announce(t(next > 0 ? 'sortedUp' : 'sortedDown', el, { name: c.label }), el);
    }
    function group(key) { state.group = key; shut.clear(); keep(); again(); }
    function setFilter(key, f) { if (idle(f)) delete state.filters[key]; else state.filters[key] = f; keep(); drawChips(); again(true); }
    const say = () => { global.clearTimeout(say.t); say.t = global.setTimeout(() => UI.announce(t('tableFound', el, { count: UI.formatNumber(shown) }), el), 700); };

    let asking = null;                                            // the column whose filter is being made
    function drawChips() {
      const list = Object.keys(state.filters).concat(asking && !state.filters[asking] ? [asking] : []).map((k) => byKey.get(k));
      chips.hidden = !list.length;
      const had = new Map([...chips.children].map((c) => [c.dataset.key, c]));
      const make = (c) => node('span', { class: 'ui-chip ui-tables__chip', 'data-key': c.key }, node('button', { class: 'ui-tables__edit', type: 'button', 'aria-haspopup': 'dialog', on: { click: () => ask(c) } }), node('button', { class: 'ui-chip__remove', type: 'button', on: { click: () => { setFilter(c.key, null); if (search) search.focus(); } } }));
      const now = list.map((c) => {
        const chip = had.get(c.key) || make(c), f = state.filters[c.key];
        chip.firstChild.replaceChildren(node('b', { text: c.label }), f ? ' ' + told(c, f) : ' …');
        chip.lastChild.setAttribute('aria-label', t('selectRemove', el, { name: c.label }));
        return chip;
      });
      const clear = list.length > 1 ? chips.querySelector('.ui-tables__none') || node('button', { class: 'ui-btn ui-btn--ghost ui-btn--sm ui-tables__none', type: 'button', on: { click: () => { state.filters = {}; keep(); drawChips(); again(true); } } }) : null;
      if (clear) clear.textContent = t('tableNoFilters', el);
      const want = clear ? now.concat(clear) : now;
      if (want.length !== chips.children.length || want.some((x, i) => chips.children[i] !== x)) chips.replaceChildren(...want);
    }
    const filterKind = (c) => (typeof c.filter === 'string' ? c.filter : c.type);
    function ask(c) {
      asking = c.key;
      drawChips();
      const chip = [...chips.children].find((x) => x.dataset.key === c.key), kind = filterKind(c), f = Object.assign({}, state.filters[c.key]);
      const set = (next) => setFilter(c.key, next);
      let body, focus;
      const field = (word, input) => node('label', { class: 'ui-field' }, node('span', { class: 'ui-label', text: t(word, el) }), input);
      if (kind === 'number') {
        const make = (k) => node('input', { class: 'ui-input', type: 'number', step: 'any', value: nothing(f[k]) ? null : f[k], on: { input: (e) => { f[k] = e.target.value === '' ? null : Number(e.target.value); set({ min: f.min, max: f.max }); } } });
        focus = make('min'); body = node('div', { class: 'ui-tables__pair' }, field('tableMin', focus), field('tableMax', make('max')));
      } else if (kind === 'date') {
        const a = node('input', { type: 'date', value: f.from || null }), b = node('input', { type: 'date', value: f.to || null });
        body = node('div', { class: 'ui-tables__days' }, a, b);
        body.addEventListener('change', (e) => { if (e.target === a || e.target === b) set({ from: a.value, to: b.value }); });
      } else if (kind === 'choice' || kind === 'switch') {
        const tally = new Map();
        if (!o.source) recs.forEach((r) => { const v = valueOf(r, c), k = kind === 'switch' ? String(!!v && v !== 'false') : nothing(v) ? '' : String(v); tally.set(k, (tally.get(k) || 0) + 1); });
        const list = kind === 'switch' ? ['true', 'false'] : c.choices ? choicesOf(c).map((x) => String(x.value)).concat(tally.has('') ? [''] : []) : [...tally.keys()].sort((x, y) => (x === '') - (y === '') || collator().compare(x, y));
        const on = new Set((f.in || []).map(String));
        const rows = list.map((v) => node('label', { class: 'ui-check ui-tables__choice' }, node('input', { class: 'ui-checkbox', type: 'checkbox', checked: on.has(v) || null, on: { change: (e) => { if (e.target.checked) on.add(v); else on.delete(v); set({ in: list.filter((x) => on.has(x)) }); } } }),
          node('span', { text: v === '' ? t('tableBlank', el) : words(c, kind === 'switch' ? v === 'true' : v) }), !o.source && node('small', { text: UI.formatNumber(tally.get(v) || 0) })));
        const find = list.length > 8 ? node('input', { class: 'ui-input', type: 'search', placeholder: t('pickSearch', el), 'aria-label': t('pickSearch', el), on: { input: (e) => rows.forEach((r) => { r.hidden = !lower(r.textContent).includes(lower(e.target.value)); }) } }) : null;
        focus = find || rows[0] && rows[0].querySelector('input');
        body = node('div', { class: 'ui-tables__choices' }, find, node('div', { class: 'ui-tables__list' }, rows));
      } else {
        focus = node('input', { class: 'ui-input', type: 'text', value: f.text || null, on: { input: (e) => set({ text: e.target.value }), keydown: (e) => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); box.close(); } } } });
        body = field('tableContains', focus);
      }
      const box = UI.panel(chip, { content: node('div', { class: 'ui-tables__ask' }, body), label: c.label, title: c.label, className: 'ui-tables__panel', focus, back: chip.firstChild, onClose: () => { asking = null; drawChips(); } });
      if (kind === 'date') { const r = UI.dateRange(...body.querySelectorAll('input[type="date"]')); if (!box.sheet) r.node.querySelector('.ui-date__text').focus(); }
    }

    /* ---- Which rows, in which order: `lines` ---- */
    let lines = [], shown = 0;
    const lineAt = (n) => (o.source ? { kind: 'row', rec: far.rows.get(n) || null } : lines[n]);
    const lineCount = () => (o.source ? far.total || 0 : lines.length);
    const keyAt = (n) => { const x = lineAt(n); return x.kind === 'group' ? 'g' + x.label : x.rec ? 'r' + x.rec.id : '#' + n; };
    const rowsShown = () => (o.source ? [...far.rows.entries()].sort((a, b) => a[0] - b[0]).map((x) => x[1]) : lines.flatMap((x) => (x.kind === 'row' ? [x.rec] : x.open ? [] : x.rows)));
    function compute() {
      if (o.source) { shown = far.total || 0; return; }
      const want = lower(search && search.value).split(/\s+/).filter(Boolean), filters = Object.entries(state.filters).map(([k, f]) => [byKey.get(k), f]);
      let list = recs.filter((r) => want.every((w) => textOf(r).includes(w)) && filters.every(([c, f]) => fits(c, f, valueOf(r, c))));
      if (state.sort.length) {
        const say2 = collator(), by = state.sort.map((s) => [byKey.get(s.key), s.way]);
        list = list.map((r, n) => ({ r, n, k: by.map(([c]) => sorted(c, valueOf(r, c))) })).sort((a, b) => { for (let i = 0; i < by.length; i++) { const x = compare(a.k[i], b.k[i], by[i][1], say2); if (x) return x; } return a.n - b.n; }).map((x) => x.r);
      }
      shown = list.length;
      lines = [];
      if (!state.group) { list.forEach((rec) => lines.push({ kind: 'row', rec })); return; }
      const c = byKey.get(state.group), groups = new Map();
      list.forEach((r) => { const k = typeof state.group === 'function' ? String(state.group(r.row)) : words(c, valueOf(r, c)); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); });
      groups.forEach((rows, k) => { const open = !shut.has(k); lines.push({ kind: 'group', label: k, rows, open }); if (open) rows.forEach((rec) => lines.push({ kind: 'row', rec })); });
    }

    /* ---- Drawing one line ---- */
    const owns = (rec) => ownKeys.map((k) => {
      if (k === 'pick') return node('td', { class: 'ui-tables__own', 'data-own': k }, node('label', { class: 'ui-tables__tick' }, node('input', { class: 'ui-checkbox', type: 'checkbox', checked: chosen.has(rec.id) || null, 'aria-label': t('tablePick', el, { name: titleOf(rec) }) })));
      return node('td', { class: 'ui-tables__own', 'data-own': k }, (!plain || rec.more) && node('button', { class: 'ui-tables__open', type: 'button', 'aria-expanded': String(openRows.has(rec.id)), 'aria-label': t('tableMore', el, { name: titleOf(rec) }) }, UI.icon('chevron-right')));
    });
    const titleOf = (rec) => { const c = shownCols()[0]; return c ? words(c, valueOf(rec, c)) : rec.id; };
    function face(td, rec, c) {
      const v = valueOf(rec, c), show = c.show && c.show(rec.row, v);
      if (c.edit && c.type === 'switch') td.replaceChildren(node('input', { class: 'ui-switch', type: 'checkbox', role: 'switch', checked: (!!v && v !== 'false') || null, 'aria-label': c.label, tabindex: -1 }));
      else if (show !== undefined && show !== null && show !== false) td.replaceChildren(show.nodeType ? show : String(show));
      else td.textContent = words(c, v);
    }
    function dress(td, rec, c) {
      td.setAttribute('data-key', c.key);
      if (phone === 'cards') td.setAttribute('data-label', c.label);
      if (editable) td.tabIndex = -1;
      if (c.edit) td.setAttribute('data-ui-edit', ''); else if (editable) td.setAttribute('aria-readonly', 'true');
      if (plain && c.type === 'switch' && c.edit) face(td, rec, c);
    }
    function cellOf(rec, c, i) {
      const td = node('td', { class: ((c.type === 'number' && c.align !== 'start') || c.align === 'end' ? 'num' : '') + (i === 0 ? ' ui-tables__first' : '') + (c.type === 'text' ? '' : ' ui-tables__line') + (c.className ? ' ' + c.className : '') });
      dress(td, rec, c); face(td, rec, c);
      return td;
    }
    const wide = () => ownKeys.length + shownCols().length;
    function marks(tr, rec) {
      if (pick) { tr.setAttribute('aria-selected', String(chosen.has(rec.id))); const box = tr.querySelector('[data-own="pick"] input'); if (box) box.checked = chosen.has(rec.id); }
      const b = tr.querySelector('.ui-tables__open'); if (b) b.setAttribute('aria-expanded', String(openRows.has(rec.id)));
    }
    function moreRow(rec) {
      const cell = node('td', { colspan: wide() }), got = o.expand(rec.row, cell);
      if (got && got.then) { cell.append(node('span', { class: 'ui-spinner' }), ' ' + t('waitLoading', el)); got.then((x) => { cell.replaceChildren(x && x.nodeType ? x : String(x === undefined ? '' : x)); resize(); }, (e) => { cell.replaceChildren(UI.fault({ details: e })); resize(); }); } else if (got) cell.append(got.nodeType ? got : String(got));
      return node('tr', { class: 'ui-tables__more', 'data-ui-made': '' }, cell);
    }
    function groupRow(x) {
      const c = byKey.get(state.group), sums = shownCols().filter((k) => k.total && k !== c).map((k) => k.label + ' ' + total(k, x.rows)).join(' · ');
      return node('tr', { class: 'ui-tables__group', 'data-ui-made': '' }, node('th', { colspan: wide(), scope: 'rowgroup' }, node('button', { class: 'ui-tables__fold', type: 'button', 'aria-expanded': String(x.open), 'data-group': x.label }, UI.icon('chevron-right'), node('span', { text: x.label || t('tableBlank', el) }), node('small', { text: UI.formatNumber(x.rows.length) }), sums && node('small', { class: 'ui-tables__sums', text: sums }))));
    }
    function build(n) {
      const x = lineAt(n);
      if (x.kind === 'group') return [groupRow(x)];
      if (!x.rec) return [node('tr', { class: 'ui-tables__blank', 'aria-hidden': 'true' }, Array.from({ length: wide() }, () => node('td', {}, node('span', { class: 'ui-skeleton' }))))];
      const rec = x.rec, tr = node('tr', { 'data-id': rec.id, class: o.rowClass ? o.rowClass(rec.row) || '' : '' }, owns(rec), shownCols().map((c, i) => cellOf(rec, c, i)));
      if (rowKeys) tr.tabIndex = -1;
      if (o.onOpen) tr.setAttribute('data-ui-open', '');
      marks(tr, rec);
      return openRows.has(rec.id) && o.expand ? [tr, moreRow(rec)] : [tr];
    }

    /* ---- Drawing the body: the rows in sight, and an empty stretch above and below for the others ---- */
    let drawn = new Map(), tall = [], tops = null, usual = 0, span = '';
    const body = () => grid.tBodies[0];
    const many = () => !plain && (!!o.source || lineCount() > MANY);
    function measure() {
      const n = lineCount();
      if (tops && tops.length === n + 1) return;
      tops = new Float64Array(n + 1);
      for (let i = 0; i < n; i++) tops[i + 1] = tops[i] + (tall[i] || usual || 45);
    }
    const lineUnder = (y) => { let a = 0, b = lineCount() - 1; while (a < b) { const m = (a + b + 1) >> 1; if (tops[m] <= y) a = m; else b = m - 1; } return Math.max(0, a); };
    function sight() {
      const w = wrap.getBoundingClientRect(), b = body().getBoundingClientRect(), roof = Math.max(w.top + grid.tHead.offsetHeight, 0), floor = Math.min(w.bottom, global.innerHeight);
      return floor > roof ? [roof - b.top, floor - b.top] : [0, w.height ? -1 : 600];
    }
    function paint(force) {
      const n = lineCount();
      if (plain || mode !== 'ready' || !n) return;
      measure();
      let from = 0, to = n - 1;
      if (many()) { const [a, b] = sight(); if (b < a) { if (drawn.size) return; } from = Math.max(0, lineUnder(a) - SPARE); to = Math.min(n - 1, lineUnder(Math.max(a, b)) + SPARE); }
      if (!force && span === from + ' ' + to) return;
      span = from + ' ' + to;
      const want = [];
      for (let i = from; i <= to; i++) want.push(i);
      // The row that has the focus stays, wherever one scrolls: the keys go on from it.
      const held = [...drawn.values()].find((x) => x.rows.some((r) => r.contains(doc.activeElement)));
      if (held && !force && (held.n < from || held.n > to) && held.n < n) { want.push(held.n); want.sort((x, y) => x - y); }
      const next = new Map(), out = [];
      const gap = (px) => node('tr', { class: 'ui-tables__gap', 'aria-hidden': 'true', 'data-ui-made': '' }, node('td', { colspan: wide(), style: { height: px + 'px' } }));
      let last = -1;
      want.forEach((i) => {
        if (i !== last + 1) out.push(gap(tops[i] - tops[last + 1]));
        const key = keyAt(i), x = drawn.get(key) || { rows: build(i) };
        x.n = i; next.set(key, x); out.push(...x.rows); last = i;
        if (many()) x.rows[0].setAttribute('aria-rowindex', i + 2);
      });
      if (last < n - 1) out.push(gap(tops[n] - tops[last + 1]));
      drawn = next;
      const b = body();
      let at = b.firstChild;
      out.forEach((r) => { if (at === r) at = at.nextSibling; else b.insertBefore(r, at); });
      while (at) { const gone = at; at = at.nextSibling; gone.remove(); }
      if (many()) {
        grid.setAttribute('aria-rowcount', n + 1);
        if (!frozen && grid.offsetWidth) freeze();
        // What a row really measures; the guess for the others is what most of them have.
        let moved = false;
        drawn.forEach((x) => { const h = x.rows.reduce((s, r) => s + r.getBoundingClientRect().height, 0); if (h && Math.abs((tall[x.n] || usual || 45) - h) > .5) { tall[x.n] = h; moved = true; } });
        if (!usual) { const hs = [...drawn.values()].filter((x) => !x.rows[0].matches('.ui-tables__group, .ui-tables__blank')).map((x) => tall[x.n] || 45).sort((x, y) => x - y); if (hs.length) { usual = hs[hs.length >> 1]; moved = true; } }
        if (moved) { tops = null; measure(); const gaps = [...b.querySelectorAll('.ui-tables__gap > td')]; let g = 0, l = -1; want.forEach((i) => { if (i !== l + 1) gaps[g++].style.height = tops[i] - tops[l + 1] + 'px'; l = i; }); if (l < n - 1 && gaps[g]) gaps[g].style.height = tops[n] - tops[l + 1] + 'px'; }
        if (o.source) far.need(from, to);
      } else grid.removeAttribute('aria-rowcount');
      stop();
    }
    // One stop for Tab in the body: the cell or the row where one was, else the first.
    let cursor = null;                                            // { key of the line, column }
    function stop() {
      if (!editable && !rowKeys) return;
      const cells = [...body().querySelectorAll(editable ? 'td[data-key]' : 'tr[data-id]')].filter((x) => !x.hidden && !x.parentElement.hidden);
      let here = null;
      cells.forEach((x) => { const on = cursor && x.closest('tr').dataset.id === cursor.id && (!editable || x.dataset.key === cursor.col); x.tabIndex = on ? 0 : -1; if (on) here = x; });
      if (!here && cells[0]) cells[0].tabIndex = 0;
    }
    function resize() { tall = []; tops = null; usual = 0; paint(true); }

    // A table that is in the page: its own rows change places, and those that do not fit are hidden.
    function drawPlain() {
      const list = shownCols();
      grid.querySelectorAll('tbody > tr[data-ui-made]').forEach((r) => r.remove());
      const good = new Set(lines.filter((x) => x.kind === 'row').map((x) => x.rec));
      recs.forEach((r) => {
        r.tr.hidden = !good.has(r);
        if (r.more) { r.more.hidden = !good.has(r) || !openRows.has(r.id); const cell = r.more.cells[0]; if (r.more.cells.length === 1) cell.colSpan = wide(); }
        const now = list.map((c) => r.cells[c.key]).filter(Boolean), away = cols.filter((c) => !list.includes(c)).map((c) => r.cells[c.key]).filter(Boolean);
        if (now.concat(away).some((c, i) => r.tr.cells[ownKeys.length + i] !== c)) r.tr.append(...now, ...away);
        now.forEach((c, i) => { c.hidden = false; c.classList.toggle('ui-tables__first', i === 0); if (phone === 'cards') c.setAttribute('data-label', list[i].label); });
        away.forEach((c) => { c.hidden = true; });
        marks(r.tr, r);
        if (rowKeys) r.tr.tabIndex = -1;
        r.tr.setAttribute('data-id', r.id);
        if (o.onOpen) r.tr.setAttribute('data-ui-open', '');
      });
      [...grid.tBodies].forEach((b) => {
        const mine = lines.flatMap((x) => (x.kind === 'group' ? (b === body() ? [groupRow(x)] : []) : x.rec.body === b ? [x.rec.tr].concat(x.rec.more || []) : [])), rest = recs.filter((r) => r.body === b && !good.has(r)).flatMap((r) => [r.tr].concat(r.more || []));
        const want = mine.concat(rest);
        if (want.some((r, i) => b.rows[i] !== r)) b.append(...want);
      });
      stop();
    }

    function notice() {
      const cell = (x) => { body().replaceChildren(node('tr', { class: 'ui-tables__notice', 'data-ui-made': '' }, node('td', { colspan: wide() }, x))); drawn = new Map(); span = ''; };
      if (mode === 'loading') { body().replaceChildren(...Array.from({ length: 6 }, () => node('tr', { class: 'ui-tables__blank', 'data-ui-made': '' }, Array.from({ length: wide() }, () => node('td', {}, node('span', { class: 'ui-skeleton' })))))); drawn = new Map(); span = ''; grid.setAttribute('aria-busy', 'true'); UI.announce(t('waitLoading', el), el); return true; }
      grid.removeAttribute('aria-busy');
      if (mode === 'failed') { cell(UI.fault({ title: trouble.title, text: trouble.text, details: trouble.details, retry: trouble.retry })); return true; }
      if (shown) return false;
      const filtered = (search && search.value.trim()) || Object.keys(state.filters).length;
      const empty = filtered ? UI.empty({ icon: 'search', title: t('tableNoMatch', el), action: { label: t('tableNoFilters', el), onClick: () => { state.filters = {}; if (search) search.value = ''; keep(); drawChips(); again(true); } } }) : o.empty && o.empty.nodeType ? o.empty : UI.empty(Object.assign({ title: t('tableEmpty', el) }, typeof o.empty === 'string' ? { title: o.empty } : o.empty));
      if (plain) { drawPlain(); body().append(node('tr', { class: 'ui-tables__notice', 'data-ui-made': '' }, node('td', { colspan: wide() }, empty))); } else cell(empty);
      return true;
    }

    /* ---- The foot: totals of what shows ---- */
    function total(c, rows) {
      if (typeof c.total === 'function') return c.total(rows.map((r) => r.row));
      const v = SUMS[c.total](rows.map((r) => valueOf(r, c)).filter((x) => !nothing(x)).map(Number), rows);
      return c.total === 'count' ? UI.formatNumber(v) : words(Object.assign({}, c, c.total === 'mean' ? { format: Object.assign({ maximumFractionDigits: Math.max(1, (c.format && c.format.minimumFractionDigits) || 0) }, c.format) } : {}), v);
    }
    let foot = null;
    function drawFoot() {
      const list = shownCols(), sums = list.some((c) => c.total) && mode === 'ready' && shown;
      if (!sums) { if (foot) foot.remove(); foot = null; return; }
      const rows = o.source ? [] : lines.flatMap((x) => (x.kind === 'group' ? x.rows : state.group ? [] : [x.rec]));
      const said = (c) => (o.source ? (far.totals && !nothing(far.totals[c.key]) ? words(c, far.totals[c.key]) : '') : total(c, rows));
      const tr = node('tr', { class: 'ui-tables__total', 'data-ui-made': '' }, ownKeys.map((k) => node('td', { class: 'ui-tables__own', 'data-own': k })), list.map((c, i) => { const x = c.total ? said(c) : i === 0 ? t('tableTotal', el) : ''; return node(i ? 'td' : 'th', { scope: i ? null : 'row', class: (c.type === 'number' ? 'num' : '') + (i === 0 ? ' ui-tables__first' : ''), 'data-label': phone === 'cards' && c.total ? c.label : null }, x && x.nodeType ? x : String(x)); }));
      if (foot) foot.replaceWith(tr); else (grid.tFoot || grid.createTFoot()).append(tr);
      foot = tr;
      // A sum can be longer than anything above it.
      if (frozen) list.forEach((c, i) => { const x = tr.cells[ownKeys.length + i]; if (c.total && !state.widths[c.key] && x.scrollWidth > x.clientWidth + 1) { frozen[c.key] = widthOf(c) + x.scrollWidth - x.clientWidth + 16; c.width = 0; widths(); } });
    }

    /* ---- All of it ---- */
    function draw() {
      if (editing) editing.drop();
      const held = body().contains(doc.activeElement);
      drawHead();
      drawn = new Map(); span = ''; tops = null; tall = [];
      if (!notice()) { if (plain) drawPlain(); else paint(true); }
      root.toggleAttribute('data-ui-many', many());
      drawFoot(); drawBar();
      // The keys go on from the row where one was, wherever it is now.
      if (held && !body().contains(doc.activeElement)) { const x = body().querySelector('[tabindex="0"]'); if (x) x.focus({ preventScroll: true }); }
      const n = o.source ? far.total : recs.length;
      count.textContent = mode === 'ready' && n !== null ? (shown === n || o.source ? t('tableCount', el, { count: UI.formatNumber(shown) }) : t('tableOf', el, { n: UI.formatNumber(shown), total: UI.formatNumber(n) })) : '';
      root.dispatchEvent(new CustomEvent('ui-table', { bubbles: true, detail: { shown } }));
      return shown;
    }
    // Another order or other rows: asked of the source, or worked out here.
    function again(rewind) {
      if (o.source) { far.ask(); return shown; }
      if (plain) gather();
      compute();
      if (rewind && many()) wrap.scrollTop = 0;
      return draw();
    }

    /* ---- Rows from a server, page by page ---- */
    const far = {
      rows: new Map(), total: null, totals: null, pages: new Map(), call: null, turn: 0,
      ask() {
        if (far.call) far.call.abort();
        far.call = new AbortController(); far.turn++;
        far.rows.clear(); far.pages.clear(); far.total = null; far.totals = null;
        mode = 'loading'; wrap.scrollTop = 0; compute(); draw();
        far.page(0);
      },
      need(from, to) { for (let p = Math.floor(from / PAGE); p <= Math.floor(to / PAGE); p++) if (!far.pages.has(p)) far.page(p); },
      query: () => ({ sort: state.sort.map((s) => ({ key: s.key, way: s.way > 0 ? 'asc' : 'desc' })), filters: Object.assign({}, state.filters), search: search ? search.value.trim() : '' }),
      async page(p) {
        const turn = far.turn;
        far.pages.set(p, 'asked');
        try {
          const got = await o.source(Object.assign({ offset: p * PAGE, limit: PAGE, signal: far.call.signal }, far.query()));
          if (turn !== far.turn) return;
          const rows = Array.isArray(got) ? got : got.rows, fresh = far.total === null;
          rows.forEach((row, i) => far.rows.set(p * PAGE + i, record(row, p * PAGE + i)));
          far.total = Array.isArray(got) ? Math.max(far.total || 0, p * PAGE + rows.length + (rows.length === PAGE ? 1 : 0)) : got.total;
          if (got.totals) far.totals = got.totals;
          mode = 'ready';
          if (fresh || Array.isArray(got)) { compute(); draw(); if (fresh) say(); } else { drawn.forEach((x, k) => { if (k[0] === '#') drawn.delete(k); }); tops = null; paint(true); }
        } catch (e) {
          if (turn !== far.turn) return;
          global.console.error('UIComponents.table: source failed', e);
          far.pages.delete(p);
          mode = 'failed'; trouble = { details: e, retry: () => { if (far.total === null) far.ask(); else { mode = 'ready'; draw(); } } };
          draw();
        }
      }
    };

    /* ---- Choosing rows ---- */
    let lastPick = null;
    const pickedRows = () => (o.source ? [...far.rows.values()] : recs).filter((r) => chosen.has(r.id)).map((r) => r.row);
    function choose(ids, on) {
      if (pick === 'one' && on) chosen.clear();
      ids.forEach((id) => { if (on) chosen.add(String(id)); else chosen.delete(String(id)); });
      grid.querySelectorAll('tbody > tr[data-id]').forEach((tr) => marks(tr, { id: tr.dataset.id }));
      drawBar();
      if (o.onSelect) o.onSelect(pickedRows());
      root.dispatchEvent(new CustomEvent('ui-table-select', { bubbles: true, detail: { ids: [...chosen] } }));
    }
    function drawBar() {
      if (!pick) return;
      const n = chosen.size, now = rowsShown();
      if (all) { const on = now.filter((r) => chosen.has(r.id)).length; all.checked = !!on && on === now.length; all.indeterminate = !!on && on < now.length; }
      const acts = typeof o.actions === 'function' ? o.actions(pickedRows()) : o.actions || [];
      bar.hidden = !n || !acts.length;
      if (bar.hidden) return;
      bar.setAttribute('aria-label', t('boardPicked', el, { count: UI.formatNumber(n) }));
      bar.replaceChildren(node('strong', { text: t('boardPicked', el, { count: UI.formatNumber(n) }) }), ...acts.map((a) => node('button', { class: 'ui-btn ui-btn--sm' + (a.danger ? ' ui-btn--danger' : ''), type: 'button', disabled: a.disabled, on: { click: () => a.run(pickedRows(), me) } }, a.icon && UI.icon(a.icon), a.label)),
        node('span', { class: 'ui-tables__room' }), node('button', { class: 'ui-btn ui-btn--ghost ui-btn--sm', type: 'button', on: { click: () => choose([...chosen], false) } }, t('selectNone', el)));
    }
    const recById = (id) => (o.source ? [...far.rows.values()] : recs).find((r) => r.id === String(id));
    function expand(id, on) {
      const rec = recById(id);
      if (!rec) return;
      const now = on === undefined ? !openRows.has(rec.id) : on;
      if (now) openRows.add(rec.id); else openRows.delete(rec.id);
      if (plain) { drawPlain(); return; }
      const x = drawn.get('r' + rec.id);
      if (!x) return;
      if (now && x.rows.length === 1) { const m = moreRow(rec); x.rows[0].after(m); x.rows.push(m); } else if (!now && x.rows.length > 1) x.rows.pop().remove();
      marks(x.rows[0], rec);
      tall[x.n] = 0; tops = null; span = ''; paint();
    }

    /* ---- Changing a cell ---- */
    let editing = null;
    function write(rec, c, v) {
      if (plain) { const td = rec.cells[c.key]; if (td.dataset.value !== undefined || c.type !== 'text') td.dataset.value = v === null ? '' : v; if (c.type !== 'switch') td.textContent = words(c, v); }
      else if (c.set) c.set(rec.row, v); else rec.row[c.key] = v;
      rec.v.clear(); rec.text = undefined;
    }
    // onEdit(row, key, value): nothing or true is saved; false, a text or an error is not, and is said at the cell.
    async function send(rec, c, v) {
      try { const got = o.onEdit ? await o.onEdit(rec.row, c.key, v) : true; return got === false ? t('notSaved', el) : typeof got === 'string' ? got : ''; } catch (e) { return (e && e.message) || t('notSaved', el); }
    }
    function trouble2(td, why) {
      const old = td.querySelector('.ui-tables__why');
      if (old) old.remove();
      td.toggleAttribute('data-ui-wrong', !!why);
      if (!why) return;
      td.append(node('span', { class: 'ui-error ui-tables__why', text: why }));
      UI.announce(why, el);
    }
    function edit(td, seed) {
      const rec = recById(td.parentElement.dataset.id), c = byKey.get(td.dataset.key);
      if (!rec || !c || !c.edit) return;
      if (c.type === 'switch') { const s = td.querySelector('input'); s.checked = !s.checked; s.dispatchEvent(new Event('change', { bubbles: true })); return; }
      if (editing) editing.save('');
      if (!root.hasAttribute('data-ui-cards')) freeze();               // the field must not push the columns about
      const v = valueOf(rec, c), more2 = typeof c.edit === 'object' ? c.edit : {}, wide2 = td.getBoundingClientRect().width;
      const before = [...td.childNodes];
      let input, tool = null, wrote = false, want = '';
      if (c.type === 'choice') input = node('select', { class: 'ui-select' }, (nothing(v) || more2.blank) && node('option', { value: '' }), choicesOf(c).map((x) => { const p = node('option', { value: x.value, 'data-icon': x.icon, 'data-hint': x.hint, text: x.label }); p.selected = String(x.value) === String(v); return p; }));
      else input = node('input', { class: 'ui-input', type: c.type === 'number' ? 'number' : c.type === 'date' ? (String(v || '').length > 10 ? 'datetime-local' : 'date') : 'text', step: c.type === 'number' ? 'any' : null });
      Object.keys(more2).forEach((k) => { if (k !== 'blank') input.setAttribute(k, more2[k]); });
      input.setAttribute('aria-label', c.label);
      if (c.type !== 'choice') input.value = seed !== undefined && c.type !== 'date' ? seed : nothing(v) ? '' : v;
      td.replaceChildren(node('span', { class: 'ui-tables__editor', style: root.hasAttribute('data-ui-cards') ? {} : { minWidth: Math.min(wide2 - 8, 360) + 'px' } }, input));
      td.setAttribute('data-ui-editing', '');
      if (c.type === 'choice') tool = UI.select(input); else if (c.type === 'date') tool = UI.date(input);
      const front = () => (tool ? tool.node.querySelector('[role="combobox"], .ui-date__text') : input);
      const read = () => (c.type === 'number' ? (input.value === '' ? null : Number(input.value)) : input.value);
      let busy = false, over = false;
      const close = () => { over = true; editing = null; td.removeAttribute('data-ui-editing'); td.removeAttribute('aria-busy'); trouble2(td, ''); if (tool) tool.destroy(); if (!plain) face(td, rec, c); else if (!wrote) td.replaceChildren(...before); if (!many()) return; const x = drawn.get('r' + rec.id); if (x) { tall[x.n] = 0; } };
      const me2 = {
        drop: close,
        // `go`: where the focus goes afterwards; '' leaves it where it is.
        async save(go) {
          if (go) want = go;
          if (busy || over) return;
          const next = read();
          if (String(nothing(next) ? '' : next) === String(nothing(v) ? '' : v)) { close(); if (go) step(td, go); return; }
          if (input.validity && !input.validity.valid) { trouble2(td, input.validationMessage); return; }
          busy = true; td.setAttribute('aria-busy', 'true');
          const why = await send(rec, c, next);
          busy = false;
          if (over) return;
          td.removeAttribute('aria-busy');
          if (why) { trouble2(td, why); if (want) front().focus(); want = ''; return; }
          write(rec, c, next); wrote = true; close(); drawFoot();
          if (want) step(td, want);
        }
      };
      editing = me2;
      td.onkeydown = (e) => {
        if (over || e.defaultPrevented || e.isComposing || e.keyCode === 229 || !td.contains(e.target)) return;
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); td.focus(); } else if (e.key === 'Enter' && c.type !== 'choice') { e.preventDefault(); e.stopPropagation(); me2.save('down'); } else if (e.key === 'Tab') { e.preventDefault(); e.stopPropagation(); me2.save(e.shiftKey ? 'back' : 'next'); } else e.stopPropagation();
      };
      td.onfocusout = () => global.setTimeout(() => { const a = doc.activeElement; if (!over && !busy && !td.contains(a) && !(a && a.closest('.ui-combo__panel, .ui-date__panel')) && !td.hasAttribute('data-ui-wrong')) me2.save(''); }, 0);
      if (c.type === 'choice') input.addEventListener('change', () => me2.save('stay'));
      front().focus();
      if (input.select && seed === undefined && !tool) input.select();
      if (c.type === 'choice') tool.open();
    }
    // After a cell: the one below, the next that can be changed, or the same.
    function step(td, go) {
      if (go === 'stay') { td.focus(); return; }
      if (go === 'down') { if (!move(td, 1, 0)) td.focus(); return; }
      const list = shownCols(), by = go === 'back' ? -1 : 1, open = list.filter((c) => c.edit), at = open.findIndex((c) => c.key === td.dataset.key) + by;
      if (open[at]) { const next = td.parentElement.querySelector('td[data-key="' + CSS.escape(open[at].key) + '"]'); next.focus(); if (open[at].type !== 'switch') edit(next); return; }
      const n = lineOf(td.parentElement) + by;
      if (n < 0 || n >= lineCount() || lineAt(n).kind !== 'row') { td.focus(); return; }
      const next = focusAt(n, open[by > 0 ? 0 : open.length - 1].key);
      if (next && open[by > 0 ? 0 : open.length - 1].type !== 'switch') edit(next);
    }

    /* ---- Keys: from cell to cell where cells can be changed, else from row to row ---- */
    const lineOf = (tr) => { const x = drawn.get('r' + tr.dataset.id); return x ? x.n : lines.findIndex((l) => l.kind === 'row' && l.rec.id === tr.dataset.id); };
    function bring(n) {
      if (!many()) return;
      measure();
      const [a, b] = sight(), up = tops[n], down = tops[n + 1];
      const by = up < a ? up - a : down > b ? down - b : 0;
      if (by) { const was = wrap.scrollTop; wrap.scrollTop += by; const rest = by - (wrap.scrollTop - was); if (Math.abs(rest) > 1) global.scrollBy(0, rest); }
      paint();
    }
    function focusAt(n, key) {
      bring(n);
      const x = lineAt(n), tr = x.kind === 'group' ? null : plain ? x.rec.tr : (drawn.get(keyAt(n)) || { rows: [] }).rows[0];
      if (x.kind === 'group') { const b = [...grid.querySelectorAll('.ui-tables__fold')].find((f) => f.dataset.group === x.label); if (b) b.focus(); return null; }
      if (!tr) return null;
      const target = editable ? tr.querySelector('td[data-key="' + CSS.escape(key) + '"]') : tr;
      if (!target) return null;
      cursor = { id: tr.dataset.id, col: key };
      stop(); target.focus({ preventScroll: many() });
      if (!many() || editable) target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      return target;
    }
    function move(td, down, across, far2) {
      const list = shownCols(), n = lineOf(td.closest('tr')), i = list.findIndex((c) => c.key === td.dataset.key);
      const to = Math.max(0, Math.min(lineCount() - 1, n + down)), col = list[Math.max(0, Math.min(list.length - 1, i + across))];
      if (to === n && down && !far2) return null;
      return focusAt(to, col ? col.key : '');
    }
    grid.addEventListener('keydown', (e) => {
      const cell = e.target.closest('tbody td[data-key], tbody tr[data-id], .ui-tables__fold');
      if (e.defaultPrevented || !cell || e.target !== cell || (!editable && !rowKeys)) return;
      const ctrl = e.ctrlKey || e.metaKey, fold = cell.matches('.ui-tables__fold'), n = fold ? lines.findIndex((l) => l.kind === 'group' && l.label === cell.dataset.group) : lineOf(cell.closest('tr')), key = cell.dataset.key || (cursor && cursor.col) || (shownCols()[0] || {}).key, list = shownCols(), side = isRtl(grid) ? -1 : 1;
      const go = (to, k = key) => { e.preventDefault(); focusAt(Math.max(0, Math.min(lineCount() - 1, to)), k); };
      const beside = { ArrowRight: side, ArrowLeft: -side }[e.key];
      if (e.altKey) return;
      if (e.key === 'ArrowDown') go(n + 1);
      else if (e.key === 'ArrowUp') { if (n > 0) go(n - 1); }
      else if (e.key === 'PageDown') go(n + 10);
      else if (e.key === 'PageUp') go(n - 10);
      else if (e.key === 'Home') go(editable && !ctrl ? n : 0, list[0].key);
      else if (e.key === 'End') go(editable && !ctrl ? n : lineCount() - 1, editable ? list[list.length - 1].key : key);
      else if (fold) return;
      else if (beside && editable) { const c = list[list.findIndex((x) => x.key === key) + beside]; if (c) go(n, c.key); }
      else if (e.key === ' ' && pick && !(cell.dataset.key && byKey.get(cell.dataset.key).edit && byKey.get(cell.dataset.key).type === 'switch')) { e.preventDefault(); const id = cell.closest('tr').dataset.id; choose([id], !chosen.has(id)); lastPick = id; }
      else if (e.key === 'Enter' || e.key === 'F2' || (e.key === ' ' && editable)) {
        const c = byKey.get(cell.dataset.key);
        if (c && c.edit) { e.preventDefault(); edit(cell); } else if (e.key === 'Enter' && o.onOpen) { e.preventDefault(); o.onOpen(recById(cell.closest('tr').dataset.id).row, e); } else if (more && e.key === 'Enter') { e.preventDefault(); expand(cell.closest('tr').dataset.id); }
      } else if (e.key.length === 1 && !ctrl && editable) { const c = byKey.get(cell.dataset.key); if (c && c.edit && (c.type === 'text' || c.type === 'number')) { e.preventDefault(); edit(cell, e.key); } }
      else if ((e.key === 'Delete' || e.key === 'Backspace') && editable) { const c = byKey.get(cell.dataset.key); if (c && c.edit && (c.type === 'text' || c.type === 'number')) { e.preventDefault(); edit(cell, ''); } }
    });
    grid.addEventListener('focusin', (e) => { const x = e.target.closest('tbody td[data-key], tbody tr[data-id]'); if (x && (editable || rowKeys)) { cursor = { id: x.closest('tr').dataset.id, col: x.dataset.key }; stop(); } });
    grid.addEventListener('click', (e) => {
      const tr = e.target.closest('tbody > tr'), fold = e.target.closest('.ui-tables__fold');
      if (!tr || !grid.contains(tr)) return;
      if (fold) { const k = fold.dataset.group; if (shut.has(k)) shut.delete(k); else shut.add(k); compute(); const y = wrap.scrollTop; draw(); wrap.scrollTop = y; paint(); const b = [...grid.querySelectorAll('.ui-tables__fold')].find((f) => f.dataset.group === k); if (b) b.focus({ preventScroll: true }); return; }
      if (e.target.closest('.ui-tables__open')) { expand(tr.dataset.id); return; }
      const box = e.target.closest('[data-own="pick"] input');
      if (box) {
        // With Shift: all from the last one to this.
        const rows = rowsShown().map((r) => r.id), a = rows.indexOf(lastPick), b = rows.indexOf(tr.dataset.id);
        choose(e.shiftKey && a >= 0 ? rows.slice(Math.min(a, b), Math.max(a, b) + 1) : [tr.dataset.id], box.checked);
        lastPick = tr.dataset.id;
        return;
      }
      if (o.onOpen && tr.dataset.id && !e.target.closest('a, button, input, select, textarea, label, [data-ui-editing], [data-ui-edit], .ui-tables__own') && !String(global.getSelection())) o.onOpen(recById(tr.dataset.id).row, e);
    });
    grid.addEventListener('dblclick', (e) => { const td = e.target.closest('td[data-ui-edit]'); if (td && !td.hasAttribute('data-ui-editing') && !e.target.closest('input')) edit(td); });
    // A finger has no double click to give: a press on the cell that has the focus already.
    grid.addEventListener('pointerup', (e) => { const td = e.target.closest('td[data-ui-edit]'); if (e.pointerType === 'touch' && td && doc.activeElement === td && !td.hasAttribute('data-ui-editing')) edit(td); });
    grid.addEventListener('change', async (e) => {
      const td = e.target.matches('.ui-switch') && e.target.closest('td[data-ui-edit]');
      if (!td || td.hasAttribute('data-ui-editing')) return;
      const rec = recById(td.parentElement.dataset.id), c = byKey.get(td.dataset.key), v = e.target.checked;
      td.setAttribute('aria-busy', 'true'); trouble2(td, '');
      const why = await send(rec, c, v);
      td.removeAttribute('aria-busy');
      if (why) { e.target.checked = !v; trouble2(td, why); } else { write(rec, c, v); drawFoot(); }
    });

    /* ---- The page around it ---- */
    let frame = 0, waitFor = 0;
    const onScroll = (e) => { if (!many() || (e.target !== doc && e.target.contains && !e.target.contains(grid))) return; if (!frame) frame = global.requestAnimationFrame(() => { frame = 0; paint(); }); };
    doc.addEventListener('scroll', onScroll, { capture: true, passive: true });
    let was = 0;
    const settle = () => {
      const w = root.clientWidth;
      root.toggleAttribute('data-ui-cards', phone === 'cards' && !!w && w < 600);
      // While it fits, the head can stay at the top of the window; a frame that scrolls keeps it to itself.
      if (!height) { root.removeAttribute('data-ui-fits'); root.toggleAttribute('data-ui-fits', wrap.scrollWidth <= wrap.clientWidth + 1); }
      if (w !== was) { const had = was; was = w; if (had && w) resize(); else if (w) { widths(); paint(true); } }
    };
    const eye = new global.ResizeObserver(() => (was ? global.requestAnimationFrame(settle) : settle()));      // drawing inside the observer makes the browser complain
    eye.observe(root);
    const typed = () => { if (o.source) { global.clearTimeout(waitFor); waitFor = global.setTimeout(() => far.ask(), 200); return; } again(true); say(); };
    if (search) search.addEventListener('input', typed);
    // Rows that are not drawn are not found by the browser's search; the table's own finds them. Once more, and it is the browser's.
    root.addEventListener('keydown', (e) => { if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'f' && many() && search && doc.activeElement !== search) { e.preventDefault(); search.focus(); search.select(); } });
    const spoke = () => { topBar(); drawChips(); recs.forEach((r) => { r.text = undefined; }); headNow = ''; draw(); };
    doc.addEventListener('ui-strings', spoke);

    // Everything that fits, as rows of texts; from a source page after page.
    async function sheet() {
      const list = shownCols();
      let rows = rowsShown();
      if (chosen.size) rows = rows.filter((r) => chosen.has(r.id));
      else if (o.source) { rows = []; for (let at = 0; at < far.total; at += PAGE) { const got = await o.source(Object.assign({ offset: at, limit: PAGE, signal: far.call.signal }, far.query())); rows.push(...(Array.isArray(got) ? got : got.rows).map(record)); } }
      const cell = (r, c) => { const v = valueOf(r, c); return c.text ? String(c.text(r.row)) : nothing(v) ? '' : c.type === 'number' || c.type === 'date' ? String(v) : words(c, v); };
      return [list.map((c) => c.label)].concat(rows.map((r) => list.map((c) => cell(r, c))));
    }

    const me = {
      node: root,
      get rows() { return recs.map((r) => r.row); },
      // Other rows: what is chosen, open and scrolled to stays, by id.
      set rows(next) { load(next); },
      get shown() { return rowsShown().map((r) => r.row); },
      get selected() { return pickedRows(); },
      set selected(ids) { chosen.clear(); choose([].concat(ids || []).map((x) => (x !== null && typeof x === 'object' ? String(idOf(x)) : x)), true); },
      get state() { return JSON.parse(JSON.stringify(Object.assign({}, state, { group: typeof state.group === 'string' ? state.group : '' }))); },
      set state(s) { take(s); if (s.widths) frozen = null; headNow = ''; keep(); look(); drawChips(); again(); },
      sort(which, way) { const c = typeof which === 'number' ? cols[which] : byKey.get(which); if (c) sort(c, way === 'desc' ? -1 : way === 'asc' ? 1 : 0); },
      filter(key, f) { if (byKey.has(key)) setFilter(key, f); },
      group, expand,
      show(key, on) { state.hidden = state.hidden.filter((k) => k !== key); if (!on) state.hidden.push(key); frozen = null; keep(); draw(); if (many()) resize(); },
      columns: () => state.order.map((k) => byKey.get(k)).map((c) => ({ label: c.label, checked: !state.hidden.includes(c.key), stay: true, disabled: c.always, run: (on) => me.show(c.key, on) })),
      // After something changed: all of it, or one row by its id.
      update(id) {
        if (id === undefined) { recs.forEach((r) => { r.v.clear(); r.text = undefined; }); const y = wrap.scrollTop, n = again(); wrap.scrollTop = y; return n; }
        const rec = recById(id);
        if (!rec || plain) return again();
        rec.v.clear(); rec.text = undefined;
        const x = drawn.get('r' + rec.id);
        if (x && !x.rows[0].querySelector('[data-ui-editing]')) { const held = x.rows[0].contains(doc.activeElement), next = build(x.n); x.rows[0].before(...next); x.rows.forEach((r) => r.remove()); x.rows = next; stop(); if (held) { const f = next[0].querySelector('[tabindex="0"]') || next[0]; f.focus({ preventScroll: true }); } }
        drawFoot();
        return shown;
      },
      reload() { if (o.source) far.ask(); else if (typeof o.rows === 'function') load(o.rows); },
      edit(id, key) { const n = lines.findIndex((l) => l.kind === 'row' && l.rec.id === String(id)), td = n >= 0 && focusAt(n, key); if (td) edit(td); },
      loading() { mode = 'loading'; draw(); },
      fail(why = {}) { mode = 'failed'; trouble = why instanceof Error ? { details: why } : why; draw(); },
      csv: async () => (await sheet()).map(line).join('\r\n'),
      async copy() { const rows = await sheet(), ok = await UI.copy(rows.map((r) => r.map((c) => c.replace(/[\t\r\n]+/g, ' ')).join('\t')).join('\n')); UI.announce(t(ok ? 'copied' : 'copyFailed', el), el); return ok; },
      async export(file) {
        const url = URL.createObjectURL(new Blob(['\ufeff' + await me.csv()], { type: 'text/csv;charset=utf-8' })), a = node('a', { download: file || (name || 'table') + '.csv' });
        a.href = url; root.append(a); a.click(); a.remove();
        global.setTimeout(() => URL.revokeObjectURL(url), 10000);
      },
      reset() { Object.assign(state, first()); frozen = null; headNow = ''; if (search) search.value = ''; keep(); look(); drawChips(); again(true); },
      destroy() {
        eye.disconnect(); doc.removeEventListener('scroll', onScroll, { capture: true }); doc.removeEventListener('ui-strings', spoke); if (search) search.removeEventListener('input', typed);
        if (far.call) far.call.abort();
        if (given) root.replaceWith(given); else root.remove();
        tables.delete(el);
      }
    };
    // Rows, a promise of them, or a function that gives either and is asked again by Retry and reload().
    let turn = 0;
    function load(rows) {
      const mine = ++turn, got = typeof rows === 'function' ? new Promise((ok) => ok(rows())) : rows;
      if (got && got.then) {
        mode = 'loading'; draw();
        return got.then((x) => { if (mine === turn) load(x); }, (e) => { if (mine !== turn) return; global.console.error('UIComponents.table: rows failed', e); mode = 'failed'; trouble = { details: e, retry: typeof rows === 'function' ? () => load(rows) : null }; draw(); });
      }
      const y = wrap.scrollTop;
      mode = 'ready'; recs = (got || []).map(record);
      const ids = new Set(recs.map((r) => r.id));
      [...chosen].forEach((id) => { if (!ids.has(id)) chosen.delete(id); });
      compute(); draw();
      if (y) { wrap.scrollTop = y; paint(); }
      return undefined;
    }

    root.append(...[top, chips, wrap, pick ? bar : null].filter(Boolean));
    grid.classList.add('ui-tables__table');
    if (editable) grid.setAttribute('role', 'grid');
    tables.set(el, me);
    look(); topBar(); drawChips();
    if (o.source) far.ask(); else if (plain) again(); else load(o.rows);
    return me;
  }

  UI.table = table;
  UI.table.full = true;
  UI.table.of = (el) => tables.get(el) || small.of(el);
  UI.table.sums = { compare, collator, cellValue, fits, told, words, csv: (rows) => rows.map(line).join('\r\n') };
  // Those the small one of `lists` took before this file came.
  doc.querySelectorAll('table[data-ui-table]').forEach((el) => { if (small.of(el)) table(el); });
  UI.part('tables', /*@version*/'2.6.2', true);
})(window);
