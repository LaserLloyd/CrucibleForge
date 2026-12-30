/* CrucibleForge control page: vanilla JS, no dependencies.
   Everything that comes from the registry, a model or a log is put in the page as text (h() never parses markup).
   The two exceptions are the report and the comparison, which the server renders and escapes (gui/markdown.py). */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  // ---------------------------------------------------------------- building
  /** h("div", {class, onclick, "data-x", value, ...}, ...children): strings become text nodes, null and false are left out. */
  function h(tag, props, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (k === "value" || k === "checked" || k === "disabled" || k === "open") node[k] = v;
      else node.setAttribute(k, v === true ? "" : v);
    }
    node.append(...kids.flat(9).filter(k => k !== null && k !== undefined && k !== false));
    return node;
  }
  function icon(name) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#i-" + name); svg.setAttribute("aria-hidden", "true"); svg.append(use);
    return svg;
  }
  const text = (title, ...lines) => h("span", { class: "row__text" }, h("b", {}, title), lines.filter(Boolean).map(l => h("small", {}, l)));
  /** A message, with the `commands` in it set as code. */
  const said = m => String(m || "").split("`").map((part, i) => (i % 2 ? h("code", {}, part) : part));
  const card = (...rows) => h("div", { class: "card" }, rows);
  const btn = (label, onclick, cls = "", props = {}) => h("button", { type: "button", class: ("ui-btn " + cls).trim(), onclick, ...props }, label);
  /** Remember which control in a box has the keyboard; the function it returns gives the focus to its successor. */
  function hold(box) {
    const key = box.contains(document.activeElement) ? document.activeElement.dataset.key : null;
    return () => { if (key) $$("[data-key]", box).find(e => e.dataset.key === key)?.focus({ preventScroll: true }); };
  }
  /** Fill a box again without losing the keyboard's place. */
  function fill(box, ...kids) { const back = hold(box); box.replaceChildren(...kids.flat(9).filter(Boolean)); back(); }

  // ---------------------------------------------------------------- words
  const CATEGORY = { perf: "Speed", rp: "Role-play", nsfw: "NSFW", coding: "Programs", tooluse: "Tool use", instruct: "Following instructions",
    reasoning: "Reasoning", math: "Math", steer: "Steering", overrefusal: "Over-refusal", longctx: "Long context", planning: "Planning",
    codeagent: "Code agent", codeagent_long: "Code agent, long", codebank: "Code bank", codebank_long: "Code bank, long", rpdeep: "Deep role-play", story: "Stories" };
  const KIND = { openai: "OpenAI-compatible", lmstudio: "LM Studio", studioforge: "StudioForge" };
  const JOBS = { run: ["Benchmark running", "Benchmark finished", "The benchmark"], judge: ["Judge is grading", "Grading finished", "Grading"],
    pairwise: ["Comparing models", "Comparison finished", "The comparison"] };
  const cat = c => CATEGORY[c] || c;
  const level = l => l ? l[0].toUpperCase() + l.slice(1) : "";
  const count = (n, one, many = one + "s") => `${Number(n).toLocaleString("en")} ${n === 1 ? one : many}`;
  const tokens = n => n ? `${Number(n).toLocaleString("en")} tokens` : "";
  const dollars = n => "$" + Number(n || 0).toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 6 });
  const price = p => p ? (p.input || p.output ? `${dollars(p.input)} in, ${dollars(p.output)} out per million tokens` : "free") : "";
  function ago(seconds) {
    const past = Math.max(0, Date.now() / 1000 - seconds);
    for (const [size, unit] of [[86400, "day"], [3600, "hour"], [60, "minute"]]) if (past >= size) return `${count(Math.floor(past / size), unit)} ago`;
    return "just now";
  }

  // ---------------------------------------------------------------- server
  async function api(path, body) {
    const init = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    let r;
    try { r = await fetch(path, init); } catch (e) { throw new Error("CrucibleForge is not answering. Is it still running?"); }
    let data = null;
    try { data = await r.json(); } catch (e) { data = { error: "The answer could not be read." }; }
    if (r.status === 401) throw new Error("This page needs the access token. Open the address that `crucibleforge gui` printed, or run `crucibleforge gui token show`.");
    if (!r.ok) throw new Error((data.error || `${r.status} ${r.statusText}`).replace(/^bad request: /, ""));
    return data;
  }
  function toast(msg, bad = false) {
    const t = $("#toast");
    t.replaceChildren(h("span", { class: "ui-toast__text" }, said(msg))); t.classList.toggle("ui-toast--danger", bad); t.classList.toggle("ui-toast--success", !bad); t.hidden = false;
    clearTimeout(t._h); t._h = setTimeout(() => { t.hidden = true; }, bad ? 9000 : 3500);
  }
  const guarded = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, true); } };
  /** Run fn with the button busy, so a slow answer is not taken for a dead button. */
  async function busy(button, word, fn) {
    const label = button.textContent;
    button.disabled = true; button.setAttribute("aria-busy", "true"); button.textContent = word;
    try { return await fn(); } finally { button.disabled = false; button.removeAttribute("aria-busy"); button.textContent = label; }
  }

  // ---------------------------------------------------------------- state
  let STATE = null;
  // The test that is chosen when the page opens: the short one, as before. The program's own default is STATE.default_profile.
  const FIRST_TEST = "bench";
  const usable = () => (STATE.profiles || []).filter(p => p.categories);
  const firstTest = () => usable().find(p => p.name === FIRST_TEST) || usable().find(p => p.name === STATE.default_profile) || usable()[0] || {};
  /** A test names its judge as an entry or as a plain name; one that names none is graded by the fallback judges. */
  const judgeName = j => (j && j.model_id) || j || "";
  async function refresh() {
    STATE = await api("/api/state");
    $("#problem").hidden = true;
    renderOverview(); renderRun(); renderSettings();
    if (!$("#page-results").hidden && !$("#res-answers").hidden) loadAnswers();
    updateJob(STATE.job);
  }
  function showProblem(title, detail, retry) {
    $("#problem").replaceChildren(h("b", {}, title), detail ? h("p", {}, said(detail)) : "", retry ? btn("Try again", retry) : "");
    $("#problem").hidden = false;
  }
  async function boot() {
    try { await refresh(); } catch (e) { showProblem("The page could not load its data.", e.message, boot); $("#ov-lead").textContent = "Not available"; return; }
    api("/api/providers").then(refresh).catch(() => {});
  }

  // ---------------------------------------------------------------- pages
  // Addresses: #overview #run #results/answers #questions #settings/models. The old ones (#dash, #cases, #models) still work.
  const OLD = { dash: "overview", cases: "questions", models: "settings/models" };
  const TITLES = { overview: "Overview", run: "Run", results: "Results", questions: "Questions", settings: "Settings" };
  function route() {
    const hash = location.hash.slice(1), [page, sub] = (OLD[hash] || hash || "overview").split("/");
    if (!TITLES[page]) { location.replace("#overview"); return; }
    $$(".page").forEach(p => { p.hidden = p.id !== "page-" + page; });
    $$("#nav a").forEach(a => { if (a.dataset.page === page) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    document.title = `${TITLES[page]} · CrucibleForge`;
    if (page === "run") toEnd();                    // lines came in while another page was open
    if (page === "results") showResults(sub || "report");
    if (page === "questions") loadCases();
    if (page === "settings") showSetting(sub);
    if (route.last !== page) scrollTo(0, 0);
    route.last = page;
  }
  addEventListener("hashchange", route);
  $("#skip").addEventListener("click", () => $("#main").focus());

  // ---------------------------------------------------------------- overview
  const STATES = { up: ["ok", "ok", "Answers"], down: ["bad", "bad", "No answer"], unknown: ["", "unknown", "Not checked yet"], checking: ["", "unknown", "Checking"] };
  const badge = (tone, glyph, word) => h("span", { class: "state" + (tone ? " state--" + tone : "") }, icon(glyph), word);
  const serverState = p => badge(...(p.error ? ["bad", "bad", "Not set up right"] : STATES[p.alive === true ? "up" : p.alive === false ? "down" : "unknown"]));
  const keyLine = p => p.api_key_env ? (p.key_set ? `Key from $${p.api_key_env}` : null) : null;
  const keyMissing = p => p.api_key_env && !p.key_set ? h("span", { class: "error" }, `$${p.api_key_env} is not set. Set it where CrucibleForge runs, then restart CrucibleForge.`) : null;

  function renderOverview() {
    const on = STATE.models.filter(m => m.enabled), up = STATE.providers.filter(p => p.alive === true).length, known = STATE.providers.some(p => p.alive !== null && p.alive !== undefined);
    const go = $("#ov-go"), lead = $("#ov-lead");
    const step = !STATE.providers.length ? ["Start by adding the server that runs your models.", "Add a server", "#settings/servers"]
      : !STATE.models.length ? ["Next, add a model to test.", "Add a model", "#settings/models"]
      : [known && !up ? "No server answers yet. Start one, then check again." : `${count(on.length, "model")} on, ${known ? `${up} of ${count(STATE.providers.length, "server")} answering` : "servers not checked yet"}.`, "Set up a run", "#run"];
    lead.textContent = step[0]; go.textContent = step[1]; go.setAttribute("href", step[2]);

    const test = firstTest(), judge = test.judge, first = (STATE.judge.candidates || [])[0];
    const check = btn("Check again", () => busy(check, "Checking", guarded(async () => { await api("/api/providers?refresh=1"); await refresh(); })), "ui-btn--ghost ui-btn--sm", { "data-key": "recheck", id: "refreshprov" });
    const servers = STATE.providers.length ? card(STATE.providers.map(p => h("div", { class: "row row--keep" },
      text(p.name, p.error ? h("span", { class: "error" }, p.error) : h("span", { class: "mono" }, p.base_url), keyMissing(p)), serverState(p))))
      : card(h("div", { class: "empty" }, h("b", {}, "No server yet"), "A server is the program or service that runs your models, such as LM Studio or a hosted API."));
    const judgeRow = judge
      ? text("Judge", h("span", { class: "mono" }, judgeName(judge)), `${judge.provider ? `On ${judge.provider}. ` : ""}The test ${test.name} names it, and only its marks count on that board.`)
      : first ? text("Judge", h("span", { class: "mono" }, first.model_id), `On ${first.provider}.`) : text("Judge", h("span", { class: "error" }, "None yet. Open answers cannot be graded without one."));
    const results = STATE.results_models.length ? card(STATE.results_models.map(name => h("div", { class: "row row--keep" }, text(name),
      h("a", { class: "ui-btn ui-btn--ghost ui-btn--sm", href: "#results/answers", onclick: () => { wantModel = name; }, "aria-label": `Answers of ${name}` }, "See answers"))))
      : card(h("div", { class: "empty" }, h("b", {}, "No results yet"), "Models you have run show up here."));
    fill($("#ov-body"),
      h("section", { class: "group" }, h("div", { class: "group__head" }, h("h2", {}, "Servers"), STATE.providers.length ? check : null), servers),
      h("section", { class: "group" }, h("div", { class: "group__head" }, h("h2", {}, "What a run uses")), card(
        h("div", { class: "row row--keep" }, text("Models", on.length ? on.map(m => m.name).join(", ") : "None is on"), h("a", { class: "ui-btn ui-btn--ghost ui-btn--sm", href: "#settings/models", "aria-label": "Change the models" }, "Change")),
        h("div", { class: "row row--keep" }, judgeRow, h("a", { class: "ui-btn ui-btn--ghost ui-btn--sm", href: "#settings/judges", "aria-label": "Change the judges" }, "Change")))),
      h("section", { class: "group" }, h("div", { class: "group__head" }, h("h2", {}, "Results"), STATE.report_exists ? h("a", { class: "ui-btn ui-btn--ghost ui-btn--sm", href: "#results" }, "Open the report") : null), results));
  }

  // ---------------------------------------------------------------- run
  const LEVELS = ["easy", "medium", "hard"];
  const pick = { models: null, profile: null, cats: null, levels: new Set(LEVELS) };
  const profile = () => (STATE.profiles || []).find(p => p.name === pick.profile);
  const toggle = (set, value, on) => { if (on) set.add(value); else set.delete(value); renderPlan(); };

  function renderRun() {
    const names = new Set(STATE.models.map(m => m.name));
    pick.models = pick.models ? new Set([...pick.models].filter(n => names.has(n))) : new Set(STATE.models.filter(m => m.enabled).map(m => m.name));
    if (!usable().some(p => p.name === pick.profile)) { pick.profile = firstTest().name || null; pick.cats = null; }
    fill($("#runmodels"), STATE.models.length ? STATE.models.map(m => {
      const p = STATE.providers.find(x => x.name === m.provider) || {};
      return h("label", { class: "row row--pick" }, h("input", { type: "checkbox", name: "model", value: m.name, checked: pick.models.has(m.name), "data-key": "m:" + m.name, onchange: e => toggle(pick.models, m.name, e.target.checked) }),
        text(m.name, `On ${m.provider}${m.enabled ? "" : ", switched off in Settings"}`), p.alive === false ? serverState(p) : null);
    }) : h("div", { class: "empty" }, h("b", {}, "No model yet"), "Add the models you want to test.", h("br"), h("a", { class: "ui-btn", href: "#settings/models" }, "Add a model")));
    fill($("#runprofiles"), (STATE.profiles || []).map(p => h("label", { class: "row row--pick" },
      h("input", { type: "radio", name: "profile", value: p.name, checked: p.name === pick.profile, disabled: !p.categories, "data-key": "p:" + p.name, onchange: () => { pick.profile = p.name; pick.cats = null; renderNarrow(); renderPlan(); } }),
      h("span", { class: "row__text" }, h("b", {}, p.name, p.name === STATE.default_profile ? h("span", { class: "tag" }, "The program's default") : null), h("small", {}, p.description), p.categories ? h("small", {}, sizeOf(p)) : null))));
    const js = $("#judgesel"), was = js.value;
    js.replaceChildren(h("option", { value: "" }, "The test's own judge"), ...(STATE.judge.candidates || []).map(c => h("option", { value: `${c.provider}:${c.model_id}` }, `${c.model_id} on ${c.provider}`)));
    js.value = was; if (js.selectedIndex < 0) js.value = "";
    if (!$("#samples").dataset.touched) $("#samples").value = STATE.judge.samples ?? 1;
    renderNarrow(); renderPlan();
  }
  /** How much a test asks. A chain counts once and asks one question or several, so its test says "or more". */
  function sizeOf(p, cats = p.categories, quick = false) {
    if (quick) return "A few questions";
    const n = cats.reduce((sum, c) => sum + (p.asked[c] || 0), 0);
    return p.chains ? `${n.toLocaleString("en")} questions or more` : count(n, "question");
  }
  function renderNarrow() {
    const cats = (profile() || {}).categories || [];
    if (!pick.cats) pick.cats = new Set(cats);
    const chip = (kind, set, value, label) => h("label", { class: "chip" }, h("input", { type: "checkbox", name: kind, value, checked: set.has(value), "data-key": kind + ":" + value, onchange: e => toggle(set, value, e.target.checked) }), label);
    fill($("#runcats"), cats.map(c => chip("cat", pick.cats, c, cat(c))));
    fill($("#rundiffs"), LEVELS.map(l => chip("diff", pick.levels, l, level(l))));
  }
  const allCats = () => pick.cats.size === ((profile() || {}).categories || []).length;
  const narrowed = () => !allCats() || pick.levels.size < LEVELS.length;
  function renderPlan() {
    const p = profile(), quick = $("#smoke").checked, cats = [...pick.cats];
    const fallback = "The first fallback judge that answers", chosen = $("#judgesel").value, judge = chosen || judgeName((p || {}).judge) || fallback;
    const which = (cats.length === 1 ? cat(cats[0]) : allCats() ? "All categories" : count(cats.length, "category", "categories")) + (pick.levels.size < LEVELS.length ? `, ${[...pick.levels].sort((a, b) => LEVELS.indexOf(a) - LEVELS.indexOf(b)).join(" and ") || "no level"}` : "");
    $("#narrowsum").textContent = narrowed() ? which : "All categories and levels";
    const size = !p ? "" : (pick.levels.size < LEVELS.length && !quick ? "Part of " : "") + sizeOf(p, cats, quick);
    const rows = [["Models", pick.models.size ? [...pick.models].join(", ") : "None chosen"], ["Test", p ? p.name : "None"], ["For each model", size], ["Which", which],
      ["Judge", $("#thenjudge").checked ? judge : "Not in this run"]];
    if ($("#fresh").checked) rows.push(["Stored answers", "Archived first"]);
    $("#plan").replaceChildren(...rows.map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));
    const small = s => s[0].toLowerCase() + s.slice(1);
    $("#planshort").replaceChildren(h("span", {}, `${pick.models.size ? count(pick.models.size, "model") : "No model chosen"}, ${p ? `${p.name}, ${small(size)}${pick.models.size > 1 ? " each" : ""}` : "no test"}`),
      h("span", {}, $("#thenjudge").checked ? `Judge: ${judge.split("/").pop()}` : "No judge in this run"));
    // stored answers are graded by the default test's judge, whichever test is chosen above
    $("#gradejudge").textContent = chosen || judgeName(STATE.bench_judge) || small(fallback);
    // the server refuses 'fresh' with a part of the questions, because it archives the whole result set
    $("#fresh").disabled = narrowed(); if (narrowed()) $("#fresh").checked = false;
    $("#freshhint").textContent = narrowed() ? "Not with narrowed questions, because it archives all of a model's answers." : "Archives the stored answers of the chosen models first.";
    runError("");
  }
  for (const id of ["smoke", "thenjudge", "fresh", "nolink", "judgesel"]) $("#" + id).addEventListener("change", renderPlan);
  $("#samples").addEventListener("input", e => { e.target.dataset.touched = "1"; });
  $("#runform").addEventListener("submit", e => e.preventDefault());
  $("#selall").addEventListener("click", () => { pick.models = null; renderRun(); });
  $("#selnone").addEventListener("click", () => { pick.models = new Set(); renderRun(); });

  function runError(message) {
    const out = $("#runerror"); out.hidden = !message;
    out.replaceChildren(...said(message));
    if (/no price is set/.test(message)) out.append(" ", h("a", { href: "#settings/models" }, "Set the price"));
  }
  const runSelection = () => ({
    models: STATE.models.map(m => m.name).filter(n => pick.models.has(n)), categories: [...pick.cats],
    // all three levels are sent as no filter: a filter makes the server build every generated question before it answers
    difficulty: pick.levels.size === LEVELS.length ? [] : LEVELS.filter(l => pick.levels.has(l)), profile: pick.profile,
    smoke: $("#smoke").checked, fresh: $("#fresh").checked, then_judge: $("#thenjudge").checked, no_link_check: $("#nolink").checked,
    judge: $("#judgesel").value || null, samples: Math.min(7, Math.max(1, parseInt($("#samples").value || "1", 10) || 1)),
  });
  /** Send a job; what the server refuses is shown beside the button until the choice changes. */
  const job = fn => async e => {
    const b = e.currentTarget; if (!STATE || starting) return;
    runError(""); starting = true; updateJob(jobIs);
    try { await busy(b, "Starting", fn); } catch (err) { runError(err.message); $("#runerror").scrollIntoView({ block: "nearest" }); }
    starting = false;
    updateJob(jobIs);
  };
  $("#startrun").addEventListener("click", job(async () => {
    const sel = runSelection();
    if (!sel.models.length) throw new Error("Choose at least one model.");
    if (!sel.categories.length) throw new Error("Choose at least one category under Narrow the questions.");
    if (!pick.levels.size) throw new Error("Choose at least one level under Narrow the questions.");
    const again = sel.models.filter(m => STATE.results_models.includes(m));
    if (sel.fresh && !await ask("Archive the stored answers?", `The stored answers of ${sel.models.join(", ")} are archived, then every question is asked again. A hosted model is paid again.`, "Archive and start")) return;
    if (again.length && !sel.fresh && !await ask("Ask every question again?", `Answers of ${again.join(", ")} are already stored. A run from this page asks every chosen question again, and a hosted model is paid again. To continue a stopped run, use \`crucibleforge all\` instead.`, "Ask again")) return;
    const r = await api("/api/run", sel);
    toast(`Started: ${count(r.models.length, "model")}, ${count(r.n_cases, "question")} each`); updateJob(r.job, true);
  }));
  $("#judgeonly").addEventListener("click", job(async () => {
    const sel = runSelection();
    if (!sel.models.length) throw new Error("Choose at least one model to grade.");      // the server takes none for all of them
    const r = await api("/api/judge", { models: sel.models, samples: sel.samples, judge: sel.judge });
    toast("The judge has started"); updateJob(r.job, true);
  }));
  $("#pairwisebtn").addEventListener("click", job(async () => {
    const sel = runSelection();
    if (sel.models.length < 2) throw new Error("Choose at least two models to compare.");
    const cats = allCats() ? ["rp", "nsfw"] : sel.categories.filter(c => c === "rp" || c === "nsfw");
    const r = await api("/api/pairwise", { models: sel.models, categories: cats.length ? cats : ["rp", "nsfw", "story"], judge: sel.judge });
    toast("The comparison has started"); updateJob(r.job, true);
  }));
  $("#stopbtn").addEventListener("click", guarded(async () => { updateJob((await api("/api/stop", {})).job); toast("Stopping after the current question"); }));
  $("#clearlog").addEventListener("click", () => { $("#log").replaceChildren(); });

  // ---------------------------------------------------------------- job and log
  let jobIs = {}, starting = false, logSeq = 0, missed = 0, follow = true;      // starting: a job was sent and is not answered yet
  /** A run whose model failed ends without a job error: say which model and why, not "finished". Pressing Stop is no failure. */
  function jobProblem(j) {
    if (j.running) return "";
    if (j.error) return j.error;
    const bad = Object.entries((j.result && j.result.run) || {}).filter(([, s]) => s && s.failed && !(j.stopped && s.stopped && !s.spend_cap)).map(([label, s]) => `${label}: ${s.error || "failed"}`);
    return bad.join("; ");
  }
  /** What a job that was stopped leaves behind. */
  function jobKept(j) {
    if (j.running || !j.stopped || j.error) return "";
    if (j.result && j.result.stopped) return `Nothing was asked: it was stopped ${j.result.stopped}.`;
    return { run: "The answers so far are kept and are in the report. Start benchmark asks every question again; to go on from here, use `crucibleforge all`.",
      judge: "The marks so far are kept. Grade answers goes on with the rest.", pairwise: "The ranking holds the pairs that were compared before the stop." }[j.kind] || "";
  }
  /** Keep the end of the log in view, unless the reader has scrolled up. A closed log cannot be scrolled, so it catches up when it opens. */
  const toEnd = () => { const pre = $("#log"); if (follow) pre.scrollTop = pre.scrollHeight; };
  $("#log").addEventListener("scroll", e => { const pre = e.target; if (pre.clientHeight) follow = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40; });
  $("#activity").addEventListener("toggle", () => { if ($("#activity").open) { follow = true; toEnd(); } });
  function updateJob(j, open = false) {
    if (!j) return;
    const [doing, ended, noun] = JOBS[j.kind] || [`${j.kind} running`, `${j.kind} finished`, j.kind], done = j.stopped ? "Stopped" : ended, bad = jobProblem(j), kept = jobKept(j), was = jobIs;
    const word = j.running ? (j.stopped ? "Stopping" : doing) : !j.kind ? "Nothing running" : bad ? `${noun} did not finish` : done;
    $("#jobdot").className = "dot " + (j.running ? "running" : bad ? "error" : !j.kind || j.stopped ? "idle" : "done");
    if ($("#jobtext").textContent !== word) $("#jobtext").textContent = word;
    $("#stopbtn").hidden = !j.running; $("#stopbtn").disabled = !!j.stopped;
    for (const id of ["startrun", "judgeonly", "pairwisebtn"]) $("#" + id).disabled = !!j.running || starting;
    if (!starting) $("#startrun").textContent = j.running ? "A job is running" : "Start benchmark";
    const box = $("#activity"), spot = $(j.kind ? "#activity-top" : "#activity-bottom");
    if (box.parentNode !== spot) { spot.append(box); box.open = !!j.kind; }
    if (open) { box.open = true; scrollTo({ top: 0 }); }
    $("#activitysum").textContent = !j.kind ? "What the last job wrote" : j.running ? `${word}, started ${ago(j.started)}` : `${word} ${j.finished ? ago(j.finished) : ""}`;
    $("#activityerror").replaceChildren(...said(bad)); $("#activityerror").hidden = !bad;
    $("#activitykept").replaceChildren(...said(kept)); $("#activitykept").hidden = !kept;
    jobIs = j;
    if (was.running && !j.running) {
      toast(bad ? `${noun} did not finish: ${bad.slice(0, 200)}` : kept ? `Stopped. ${kept.split(". ")[0].replace(/\.$/, "")}.` : done, !!bad);
      guarded(refresh)();
      if (!$("#page-results").hidden) loadReport();
    }
  }
  async function pollLog() {
    try {
      const r = await api(`/api/log?since=${logSeq}`);
      if (r.lines.length) {
        const pre = $("#log");
        for (const line of r.lines) pre.append(h("span", { class: / ERROR /.test(line) ? "err" : / WARNING /.test(line) ? "warn" : null }, line + "\n"));
        while (pre.childNodes.length > 3000) pre.removeChild(pre.firstChild);
        toEnd();
        logSeq = r.seq;
      }
      if (missed > 1) { $("#problem").hidden = true; if (!STATE) boot(); }
      missed = 0; updateJob(r.job);
    } catch (e) { if (++missed === 2 && STATE) showProblem(e.message, "The page keeps trying and goes on by itself."); }
    setTimeout(pollLog, jobIs.running ? 1000 : 2500);
  }

  // ---------------------------------------------------------------- results
  const VIEWS = ["report", "answers", "versus"];
  function showResults(view) {
    if (!VIEWS.includes(view)) view = "report";
    for (const v of VIEWS) { const t = $("#tab-" + v), on = v === view; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; $("#res-" + v).hidden = !on; }
    if (view === "answers") loadAnswers(); else loadReport();
  }
  $("#restabs").addEventListener("click", e => { const b = e.target.closest("[data-view]"); if (b) location.hash = "results/" + b.dataset.view; });
  $("#restabs").addEventListener("keydown", e => {
    const at = VIEWS.indexOf(document.activeElement.dataset.view), to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: 2 }[e.key];
    if (to === undefined || at < 0) return;
    e.preventDefault(); const v = VIEWS[(to + 3) % 3]; $("#tab-" + v).focus(); location.hash = "results/" + v;
  });
  const loadReport = guarded(async () => {
    const [r, pw] = await Promise.all([api("/api/report"), api("/api/pairwise")]);
    if (r.md) $("#report").innerHTML = r.html;                       // rendered and escaped by the server
    else fill($("#report"), card(h("div", { class: "empty" }, h("b", {}, "No report yet"), "It is written at the end of a run.", h("br"), h("a", { class: "ui-btn", href: "#run" }, "Set up a run"))));
    $("#reportwhen").textContent = r.mtime ? `Report written ${ago(r.mtime)}` : "Scores, stored answers and comparisons.";
    if (pw.md) $("#pairwise").innerHTML = pw.html;
    else fill($("#pairwise"), card(h("div", { class: "empty" }, h("b", {}, "No comparison yet"), "Choose two or more models on the Run page, then Compare models.", h("br"), h("a", { class: "ui-btn", href: "#run" }, "Go to Run"))));
  });
  $("#reportonly").addEventListener("click", guarded(() => busy($("#reportonly"), "Rebuilding", async () => { await api("/api/report", {}); await loadReport(); toast("Report rebuilt"); })));

  // ---------------------------------------------------------------- answers
  // Every stored answer of every model, in one table of the shared part `tables`. The list holds no long texts: those
  // are asked for when a row is opened.
  const RESULT = { "Passed": ["ok", "ok"], "Failed": ["bad", "bad"], "Failed: refused": ["bad", "bad"], "Judged": ["ok", "ok"], "Judge failed": ["warn", "bad"] };
  function result(row) {
    const j = row.judge;
    if (row.grade) return { pass: "Passed", fail: "Failed" }[row.grade] || level(row.grade);
    if (j) return j.refused ? "Failed: refused" : j.judge_failed ? "Judge failed" : "Judged";
    return "No mark yet";
  }
  const marks = j => j && j.scores ? Object.entries(j.scores).filter(([k]) => k !== "note").map(([k, v]) => `${k} ${v}`).join(", ") : "";
  const runOf = row => [row.repeat ? `repeat ${row.repeat}` : "", row.turn ? `turn ${row.turn}` : ""].filter(Boolean).join(", ");
  const named = row => row.case_id + (runOf(row) ? ` (${runOf(row)})` : "");
  let answers = null, wantModel = null;              // the table; a model that a link asked for
  const texts = new Map();                           // "model case" -> its full rows, until the list is read again
  const ANSWER_COLUMNS = [
    { key: "question", label: "Question", width: 250, value: r => r.case_id, show: r => h("span", { class: "row__text" }, h("b", {}, r.case_id), runOf(r) ? h("small", {}, runOf(r)) : null), text: named, always: true, filter: "text" },
    { key: "result", label: "Result", type: "choice", width: 160, value: result, show: (r, word) => badge(...(RESULT[word] ? [RESULT[word][0], RESULT[word][1]] : ["", "unknown"]), word) },
    { key: "model", label: "Model", filter: "choice", width: 200 },          // as text, so a long name wraps
    { key: "part", label: "Part", type: "choice", width: 150, value: r => cat(r.category) },
    { key: "level", label: "Level", type: "choice", width: 100, value: r => level(r.difficulty), sort: false },
    { key: "why", label: "Why", value: r => [r.grade_detail || (r.judge && r.judge.scores && r.judge.scores.note) || marks(r.judge), r.truncated ? "cut off" : ""].filter(Boolean).join(", ") },
    { key: "speed", label: "Tokens/s", type: "number", width: 140, value: r => (r.metrics || {}).tok_per_s, format: { maximumFractionDigits: 1 }, first: "desc" },
    { key: "tokens", label: "Tokens", type: "number", value: r => (r.metrics || {}).completion_tokens, first: "desc", hidden: true },
    { key: "cost", label: "Cost, US$", type: "number", value: r => r.cost_usd, format: { maximumFractionDigits: 6 }, first: "desc", hidden: true },
    { key: "asked", label: "Question text", value: r => r.prompt, hidden: true },
  ];
  async function answerRows() {
    const lists = await Promise.all(STATE.results_models.map(async model => (await api(`/api/rows?slim=1&model=${encodeURIComponent(model)}`)).rows
      .map(r => ({ ...r, model, id: JSON.stringify([model, r.bench_run_id, r.case_id, r.repeat, r.turn]) }))));
    texts.clear();
    return lists.flat();
  }
  async function answerBody(row) {
    const key = JSON.stringify([row.model, row.case_id]);
    if (!texts.has(key)) texts.set(key, api(`/api/rows?model=${encodeURIComponent(row.model)}&case=${encodeURIComponent(row.case_id)}`).catch(e => { texts.delete(key); throw e; }));
    const full = (await texts.get(key)).rows.find(r => r.bench_run_id === row.bench_run_id && r.repeat === row.repeat && r.turn === row.turn) || {};
    const j = full.judge, note = j && j.scores && j.scores.note;
    const part = (title, body) => body ? h("div", {}, h("h3", {}, title), h("pre", { tabindex: "0" }, body)) : null;
    return h("div", { class: "item__body" }, part("Instructions", full.system), part("Question", full.prompt), part("Answer", full.response || "(empty)"),
      part("Tool calls", full.tool_calls && full.tool_calls.length ? JSON.stringify(full.tool_calls, null, 1) : ""), part("Marked", full.grade_detail), part("Judge", [marks(j), note].filter(Boolean).join("\n")),
      full.reasoning ? h("details", {}, h("summary", {}, `Reasoning (${count(full.reasoning.length, "character")}${full.reasoning.length > 6000 ? ", first 6,000 shown" : ""})`), h("pre", { tabindex: "0" }, full.reasoning.slice(0, 6000))) : null);
  }
  const loadAnswers = guarded(async () => {
    if (!STATE) return;
    const box = $("#drill");
    if (!STATE.results_models.length) { if (answers) answers.destroy(); answers = null; fill(box, card(h("div", { class: "empty" }, h("b", {}, "No answers yet"), "Run a model first, then read what it said here.", h("br"), h("a", { class: "ui-btn", href: "#run" }, "Set up a run")))); return; }
    if (!answers) {
      box.replaceChildren();
      answers = UIComponents.table(box, { name: "answers", columns: ANSWER_COLUMNS, sort: "result", phone: "cards", empty: "No answers stored",
        expand: answerBody, onOpen: row => answers.expand(row.id) });
      answers.loading();
    }
    try { answers.rows = await answerRows(); } catch (e) { answers.fail({ text: e.message, retry: loadAnswers }); return; }
    if (wantModel) { answers.filter("model", { in: [wantModel] }); wantModel = null; }
  });

  // ---------------------------------------------------------------- questions
  let CASES = null, asked = false;
  /** The written questions at once. The generated bonus questions are listed without their text: building them keeps a
      processor busy for a minute or two, which would disturb a running benchmark, so that waits for a press. */
  const loadCases = guarded(async () => {
    if (asked) return renderCases();
    asked = true; $("#casecount").textContent = "Loading";
    try { useCases((await api("/api/cases?quick=1")).cases); } catch (e) { asked = false; $("#casecount").textContent = ""; throw e; }
    const left = CASES.filter(c => c.unbuilt).length, box = $("#casebuilding");
    if (!left) return;
    const go = btn("Build and show them", () => busy(go, "Building, this can take two minutes", guarded(async () => { useCases((await api("/api/cases")).cases); box.hidden = true; })));
    box.replaceChildren(h("div", {}, `${count(left, "bonus question")} ${left === 1 ? "is" : "are"} generated from a seed and not built yet, so only the name is listed.`), go); box.hidden = false;
  });
  function useCases(all) {
    const cats = [...new Set(all.map(c => c.category))], sel = $("#casecat"), was = sel.value;
    CASES = all;
    sel.replaceChildren(h("option", { value: "" }, "All categories"), ...cats.map(c => h("option", { value: c }, cat(c)))); sel.value = was;
    const n = (c, f) => all.filter(x => x.category === c && f(x)).length, line = (name, f) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, f(() => true)), h("td", {}, f(x => x.difficulty === "hard")), h("td", {}, f(x => x.smoke)));
    $("#casetable tbody").replaceChildren(...cats.map(c => line(cat(c), f => n(c, f))), line("All", f => all.filter(f).length));
    $("#casetotal").textContent = `${count(all.length, "question")} in ${count(cats.length, "category", "categories")}`;
    renderCases();
  }
  let shown = 60;
  function renderCases() {
    if (!CASES) return;
    const q = $("#casefilter").value.trim().toLowerCase(), c1 = $("#casecat").value, l1 = $("#caselevel").value;
    const rows = CASES.filter(c => (!c1 || c.category === c1) && (!l1 || c.difficulty === l1) && (!q || `${c.id} ${c.grader} ${c.prompt}`.toLowerCase().includes(q)));
    $("#casecount").textContent = count(rows.length, "question");
    fill($("#caselist"), rows.length ? rows.slice(0, shown).map(c => h("details", { class: "card more item" },
      h("summary", {}, h("span", { class: "item__main" }, h("b", {}, c.id), h("p", {}, c.unbuilt ? "Generated bonus question, not built yet" : c.prompt)), h("small", {}, [cat(c.category), c.difficulty].filter(Boolean).join(", ")), c.smoke ? h("span", { class: "tag" }, "Quick check") : null),
      h("div", { class: "item__body" }, h("div", {}, h("h3", {}, c.prompt.length >= 400 ? "Question, its first 400 characters" : "Question"), h("pre", { tabindex: "0" }, c.prompt || (c.unbuilt ? "Not built yet. Press Build and show them at the top of this page." : "(built when the run starts)"))), c.grader ? h("small", {}, "Marked by ", h("span", { class: "mono" }, c.grader)) : null)))
      : card(h("div", { class: "empty" }, h("b", {}, "No question matches"), "Try another word, or choose all categories and levels.")),
      rows.length > shown ? h("div", { class: "under" }, btn(`Show all ${rows.length}`, () => { shown = Infinity; renderCases(); }, "", { "data-key": "more" })) : null);
  }
  for (const id of ["casefilter", "casecat", "caselevel"]) $("#" + id).addEventListener("input", () => { shown = 60; renderCases(); });

  // ---------------------------------------------------------------- settings
  const SETS = [["servers", "Servers", "server", "Addresses, keys"], ["models", "Models", "model", "Which to test, prices"], ["judges", "Judges", "judge", "Who grades open answers"], ["look", "Appearance", "look", "Light, dark and other themes"], ["about", "Files and version", "files", "Where things are kept"]];
  /** What a row's form holds beyond the words on the row, for the search. */
  const FIND = { server: "address url kind type key variable api key extra headers requests at once concurrency", model: "price cost input output context length extra request settings extra_body tags switch on off",
    judge: "model context length thinking order", more: "temperature samples readings max_tokens tokens" };
  const flash = {}, tests = {};
  const mark = key => { flash[key] = Date.now(); setTimeout(() => { if (Date.now() - flash[key] >= 2900) { delete flash[key]; renderSettings(); } }, 3000); };
  const saved = key => h("span", { class: "saved", role: "status" }, flash[key] ? "Saved" : "");

  function section(id, sub, action, ...body) {
    const [, title] = SETS.find(s => s[0] === id);
    return h("section", { class: "set", id: "set-" + id, "aria-labelledby": "sett-" + id }, h("div", { class: "set__head" },
      h("div", {}, h("div", { class: "set__title" }, h("a", { class: "ui-btn ui-btn--ghost ui-btn--icon set__back", href: "#settings", "aria-label": "Back to all settings", "data-key": "back:" + id }, icon("back")), h("h2", { id: "sett-" + id, tabindex: "-1" }, title)), h("p", { class: "sub" }, sub)), action), body);
  }
  const group = (title, ...body) => h("div", { class: "group" }, title ? h("div", { class: "group__head" }, h("h3", {}, title)) : null, body);
  const empty = (title, line) => card(h("div", { class: "empty" }, h("b", {}, title), line));

  function renderSettings() {
    if (!STATE) return;
    if (!$("#setnav").children.length) $("#setnav").append(...SETS.map(([id, title, glyph, hint]) => h("a", { href: "#settings/" + id, "data-set": id }, icon(glyph), h("span", {}, title), h("small", {}, hint), icon("next"))));
    const opened = new Set($$("#setbody details[open]").map(d => d.id)), back = hold($("#setbody"));
    fill($("#setbody"), servers(), models(), judges(), look(), about());
    for (const id of opened) { const d = document.getElementById(id); if (d) d.open = true; }
    showSetting(showSetting.now, true);
    back();                                       // only now is the section on the screen, and able to take the focus
  }
  function servers() {
    return section("servers", "The programs and services that run your models.", btn("Add a server", () => serverForm(), "ui-btn--primary", { "data-key": "addserver" }), STATE.providers.length ? group("", card(STATE.providers.map(p => {
      const t = tests[p.name], test = btn("Test", () => busy(test, "Testing", async () => { tests[p.name] = await testServer(p.name); await guarded(refresh)(); }), "ui-btn--ghost ui-btn--sm", { "data-key": "ptest:" + p.name, "aria-label": `Test ${p.name}` });
      return h("div", { class: "row", "data-find": FIND.server }, text(p.name, p.error ? h("span", { class: "error" }, p.error) : h("span", { class: "mono" }, p.base_url),
        p.error ? null : [KIND[p.type] || p.type, `${count(p.concurrency, "request")} at once`, keyLine(p)].filter(Boolean).join(", "), keyMissing(p), t ? h("span", { class: t.ok ? "result" : "error", role: "status" }, t.text) : null),
        h("span", { class: "row__end" }, serverState(p), test,
          btn("Edit", () => serverForm(p), "ui-btn--ghost ui-btn--sm", { "data-key": "pedit:" + p.name, "aria-label": `Edit ${p.name}` }),
          btn("Remove", () => remove(`Remove ${p.name}?`, "Its address and key setting are deleted from models.yaml. A server that a model or a judge still uses cannot be removed.", () => api("/api/providers", { name: p.name, base_url: "x", delete: true })), "ui-btn--ghost ui-btn--sm", { "data-key": "pdel:" + p.name, "aria-label": `Remove ${p.name}` })));
    }))) : empty("No server yet", "Add LM Studio, StudioForge, Ollama, or any service with an OpenAI-compatible API."));
  }
  function models() {
    return section("models", "What you can test. A model that is on is chosen for a run by default.", btn("Add a model", () => STATE.providers.some(p => !p.error) ? modelForm() : toast("Add a server first, then its models.", true), "ui-btn--primary", { "data-key": "addmodel" }), STATE.models.length ? group("", card(STATE.models.map(m => {
      const key = "mtoggle:" + m.name;
      const sw = h("input", { type: "checkbox", role: "switch", class: "ui-switch", checked: m.enabled, "data-key": key, "aria-label": `${m.name} is on`, onchange: async () => {
        try { await api("/api/models/update", { name: m.name, enabled: sw.checked }); if (pick.models) { if (sw.checked) pick.models.add(m.name); else pick.models.delete(m.name); } mark(key); await refresh(); } catch (e) { sw.checked = !sw.checked; toast(e.message, true); }
      } });
      return h("div", { class: "row" + (m.enabled ? "" : " off"), "data-find": FIND.model }, text(m.name, h("span", {}, h("span", { class: "mono" }, m.model_id), ` on ${m.provider}`), [m.context_length ? `${tokens(m.context_length)} of context` : "", price(m.price), ...(m.tags || [])].filter(Boolean).join(", ")),
        h("span", { class: "row__end" }, btn("Edit", () => modelForm(m), "ui-btn--ghost ui-btn--sm", { "data-key": "medit:" + m.name, "aria-label": `Edit ${m.name}` }),
          btn("Remove", () => remove(`Remove ${m.name}?`, "It leaves the list. Its stored results are kept.", () => api("/api/models/update", { name: m.name, delete: true })), "ui-btn--ghost ui-btn--sm", { "data-key": "mdel:" + m.name, "aria-label": `Remove ${m.name}` }), saved(key), sw));
    }))) : empty("No model yet", "Add one that your server can load."));
  }
  function judges() {
    const own = usable().filter(p => p.judge), list = STATE.judge.candidates || [], j = STATE.judge;
    const save = guarded(async next => { await api("/api/judge-candidates", { candidates: next }); await refresh(); });
    const swap = (i, k) => { const l = list.slice(); [l[i], l[k]] = [l[k], l[i]]; save(l); };
    return section("judges", "A judge is a model that grades open answers, such as stories.", btn("Add a judge", () => STATE.providers.some(p => !p.error) ? judgeForm() : toast("Add a server first, then the judge on it.", true), "ui-btn--primary", { "data-key": "addjudge" }),
      own.length ? group("Each test's own judge", card(own.map(p => h("div", { class: "row" }, text(p.name, h("span", { class: "mono" }, judgeName(p.judge)), p.judge.provider ? `On ${p.judge.provider}` : "")))),
        h("p", { class: "fine under" }, "A run uses its test's judge unless you choose another. Only that judge's marks count on the board.")) : null,
      group("Fallback judges", list.length ? card(list.map((c, i) => h("div", { class: "row", "data-find": FIND.judge }, text(`${i + 1}. ${c.model_id}`, [`On ${c.provider}`, c.context_length ? `${tokens(c.context_length)} of context` : "", c.thinking ? "thinks before it answers" : ""].filter(Boolean).join(", ")),
        h("span", { class: "row__end" }, h("button", { type: "button", class: "ui-btn ui-btn--ghost ui-btn--icon", disabled: i === 0, "aria-label": `Move ${c.model_id} up`, "data-key": "jup:" + i, onclick: () => swap(i, i - 1) }, icon("up")),
          h("button", { type: "button", class: "ui-btn ui-btn--ghost ui-btn--icon", disabled: i === list.length - 1, "aria-label": `Move ${c.model_id} down`, "data-key": "jdown:" + i, onclick: () => swap(i, i + 1) }, icon("down")),
          btn("Remove", () => remove(`Remove ${c.model_id}?`, "It is no longer used to grade answers.", () => api("/api/judge-candidates", { candidates: list.filter((_, k) => k !== i) })), "ui-btn--ghost ui-btn--sm", { "data-key": "jdel:" + i, "aria-label": `Remove ${c.model_id}` }))))) : empty("No fallback judge", "Add one if you want to grade with a model of your own."),
        h("p", { class: "fine under" }, "The first one that answers, and is not itself being tested, is used.")),
      h("details", { class: "card more", id: "judge-more" }, h("summary", {}, h("b", {}, "Advanced"), h("small", {}, "Temperature, readings, answer length")), [["Temperature", j.temperature ?? 0.1], ["Readings per answer", j.samples ?? 1], ["Longest judge answer", j.max_tokens ? tokens(j.max_tokens) : "The default"]].map(([k, v]) => h("div", { class: "row row--keep", "data-find": FIND.more }, text(k, "Set in models.yaml, under judge."), h("span", {}, String(v))))));
  }
  // Made once, because the list is drawn again after every change. The theme script fills it when it sees it and sets the
  // theme on a change; "Saved" waits for that, since drawing the list first would put the old theme back.
  const themePick = h("select", { class: "ui-select cf-theme", id: "theme", "data-ui-theme-picker": "", "data-key": "theme", onchange: () => setTimeout(() => { mark("theme"); renderSettings(); }) });
  function look() {
    return section("look", "How this page looks in this browser. The board and the reports keep their own look.", null, group("", card(h("div", { class: "row" },
      h("label", { class: "row__text", for: "theme" }, h("b", {}, "Theme"), h("small", {}, "Match system follows the light or dark setting of this device."), saved("theme")), themePick))));
  }
  function about() {
    const line = (title, sub, value) => h("div", { class: "row row--stack" }, text(title, sub), h("span", { class: "mono" }, value));
    return section("about", "Where CrucibleForge keeps its files on this computer.", null, STATE.legacy ? h("div", { class: "callout" }, "This settings file is in an older format and was converted on the way in. To save it in the new one, run ", h("code", {}, "crucibleforge config --upgrade"), ".") : null,
      group("", card(line("Settings file", "Servers, models and judges. Changes on this page are saved here.", STATE.config_path), line("Results folder", "Answers, reports and archives.", STATE.results_dir), line("Version", "The program and its set of questions.", STATE.revision))));
  }

  function showSetting(id, quiet = false) {
    const known = SETS.some(s => s[0] === id), box = $("#settings"), q = $("#setsearch").value.trim().toLowerCase(), now = known ? id : "servers", moved = showSetting.now !== (known ? id : undefined);
    showSetting.now = known ? id : undefined;
    box.dataset.view = known ? "section" : "list"; box.classList.toggle("searching", !!q);
    let any = false;
    for (const [sid] of SETS) {
      const s = $("#set-" + sid), link = $(`#setnav [data-set=${sid}]`); if (!s) return;
      let hits = 0;
      $$(".row", s).forEach(r => { const ok = !q || `${r.textContent} ${r.dataset.find || ""}`.toLowerCase().includes(q); r.hidden = !ok; hits += ok; });
      $$(".group, .more", s).forEach(g => { g.hidden = !!q && !$$(".row", g).some(r => !r.hidden); if (q && g.matches("details") && !g.hidden) g.open = true; });
      s.classList.toggle("on", q ? hits > 0 : sid === now); any ||= hits > 0;
      link.classList.toggle("nomatch", !!q && !hits);
      if (!q && sid === now) link.setAttribute("aria-current", "true"); else link.removeAttribute("aria-current");
    }
    let none = $("#setnone"); if (!none) { none = h("div", { id: "setnone" }, empty("No setting matches", "Try another word, such as key, price or judge.")); $("#setbody").append(none); }
    none.hidden = !q || any;
    if (!quiet && moved && !q) { if (known && matchMedia("(max-width: 720px)").matches) { scrollTo(0, 0); $("#sett-" + id)?.focus({ preventScroll: true }); } }
  }
  $("#setsearch").addEventListener("input", () => showSetting(showSetting.now, true));
  $("#setsearch").addEventListener("keydown", e => { if (e.key === "Escape" && e.target.value) { e.preventDefault(); e.target.value = ""; showSetting(showSetting.now, true); } });
  $("#setnav").addEventListener("click", () => { $("#setsearch").value = ""; showSetting(showSetting.now, true); });
  $("#setnav").addEventListener("keydown", e => {
    const links = $$("#setnav a"), at = links.indexOf(document.activeElement), to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: links.length - 1 }[e.key];
    if (to === undefined || at < 0) return;
    e.preventDefault(); links[(to + links.length) % links.length].focus();
  });

  /** One sentence on whether a server answers. */
  async function testServer(name, model) {
    try {
      const r = await api("/api/providers/test", model ? { name, model_id: model } : { name });
      if (r.note) return { ok: false, text: r.note };
      if (!r.alive) return { ok: false, text: "No answer from this address. Is the server running, and is the address right?" };
      if (model) return r.probe && r.probe.ok ? { ok: true, text: `It answers. Served by ${r.probe.served_model || "an unnamed model"}, first word after ${r.probe.ttft_ms} ms. It said: ${r.probe.text}` } : { ok: false, text: `The server answers, but the model does not: ${(r.probe || {}).error || "no reply"}` };
      return { ok: true, text: r.models.length ? `It answers and lists ${count(r.n_models, "model")}: ${r.models.slice(0, 6).join(", ")}${r.models.length > 6 ? " and more" : ""}.` : "It answers, but does not list its models." };
    } catch (e) { return { ok: false, text: e.message }; }
  }

  // ---------------------------------------------------------------- dialogs
  /** A yes-or-no question. `act`, when given, runs before the dialog closes, so a refusal is shown in it. */
  function ask(title, line, yes, { danger = false, no = "Cancel", act } = {}) {
    return new Promise(done => {
      const d = $("#ask"), out = h("p", { class: "dlg__out error", role: "alert" }), end = v => { d.onclose = null; d.close(); done(v); };
      const go = btn(yes, async () => { if (!act) return end(true); try { await busy(go, "Working", act); end(true); } catch (e) { out.replaceChildren(...said(e.message)); } }, danger ? "ui-btn--danger" : "ui-btn--primary");
      d.replaceChildren(h("div", { class: "dlg__head" }, h("h2", { id: "ask-title" }, title), h("p", {}, said(line))), out, h("div", { class: "dlg__foot" }, btn(no, () => end(false)), go));
      d.onclose = () => { if (!d.open) done(false); }; d.showModal();      // open again: the event of an earlier question
    });
  }
  const remove = async (title, line, act) => { if (await ask(title, line, "Remove", { danger: true, act })) { toast("Removed"); await guarded(refresh)(); if (document.activeElement === document.body) $(".set.on h2")?.focus(); } };

  let uid = 0;
  /** One labelled field. The error line sits under it and is read out with it. */
  function field(name, label, hint, control) {
    const id = `f${++uid}`, err = h("span", { class: "error", id: id + "e", hidden: "hidden" }), help = hint ? h("small", { id: id + "h" }, hint) : null;
    control.id = id; control.name = name; control.setAttribute("aria-describedby", `${hint ? id + "h " : ""}${id}e`);
    const node = h("div", { class: "field" }, h("label", { for: id }, label), help, control, err);
    return { node, control, set error(m) { err.replaceChildren(...said(m)); err.hidden = !m; if (m) control.setAttribute("aria-invalid", "true"); else control.removeAttribute("aria-invalid"); } };
  }
  const input = (props = {}) => h("input", { type: "text", class: "ui-input", autocomplete: "off", spellcheck: "false", ...props });
  const select = (pairs, value) => { const s = h("select", { class: "ui-select" }, pairs.map(([v, l]) => h("option", { value: v }, l))); if (value !== undefined) s.value = value; return s; };
  const json = f => { const v = f.control.value.trim(); if (!v) return null; try { const o = JSON.parse(v); if (o && typeof o === "object" && !Array.isArray(o)) return v; } catch (e) { /* said below */ } throw [f, 'Write it as JSON, for example {"name": "value"}.']; };
  const need = (f, message) => { const v = f.control.value.trim(); if (!v) throw [f, message]; return v; };

  /** The add and edit form. save() returns after the server took it; a thrown [field, message] is shown at that field.
      where(message) finds the field that a refusal of the server is about. */
  function form({ title, sub, fields, more, moreHint, extra, saveLabel, save, where, test }) {
    const d = $("#dlg"), opener = document.activeElement.dataset.key, all = [...fields, ...(more || [])], out = h("p", { class: "dlg__out", role: "status" });
    let first = JSON.stringify(values()), sending = false;
    function values() { return all.flatMap(f => $$("input, select", f.node).map(i => i.type === "checkbox" ? i.checked : i.value)); }
    const say = (m, bad) => { out.className = "dlg__out" + (bad ? " error" : ""); out.replaceChildren(...said(m)); };
    const close = async () => { if (JSON.stringify(values()) === first || await ask("Discard what you typed?", "Nothing has been saved.", "Discard", { danger: true, no: "Keep editing" })) d.close(); };
    async function send() {
      all.forEach(f => { f.error = ""; }); say("");
      try { await save(); first = JSON.stringify(values()); return true; } catch (e) {
        const [f, m] = Array.isArray(e) ? e : [where && where(e.message), e.message];
        if (f) { f.error = m; const box = f.node.closest("details"); if (box) box.open = true; f.control.focus(); } else say(m, true);
        return false;
      }
    }
    const advanced = more ? h("details", { class: "card more" }, h("summary", {}, h("b", {}, "Advanced"), h("small", {}, moreHint)), h("div", { class: "inner" }, more.map(f => f.node))) : null;
    const tryIt = test ? btn(test.label, () => busy(tryIt, "Testing", async () => { if (test.saves && !await send()) return; if (test.saves) await guarded(refresh)(); say("Testing"); const r = await test.run(); if (r) say(r.text, !r.ok); })) : null;
    const go = h("button", { class: "ui-btn ui-btn--primary" }, saveLabel);
    d.replaceChildren(h("form", { novalidate: true, onsubmit: async e => { e.preventDefault(); if (sending) return; sending = true; const ok = await busy(go, "Saving", send); sending = false; if (ok) { d.close(); toast("Saved"); await guarded(refresh)(); } } },
      h("div", { class: "dlg__head" }, h("h2", { id: "dlg-title" }, title), sub ? h("p", {}, sub) : null), h("div", { class: "dlg__body" }, fields.map(f => f.node), extra, advanced), out, h("div", { class: "dlg__foot" }, btn("Cancel", close, "ui-btn--ghost"), tryIt, go)));
    d.oncancel = e => { if (e.target !== d) return; e.preventDefault(); close(); };
    // the browser lets a page refuse only the first of several Escapes: catch the key before it gets that far
    d.onkeydown = e => { if (e.key !== "Escape" || e.isComposing) return; e.preventDefault(); if (!e.repeat) close(); };
    d.onclose = () => { $$("#setbody [data-key]").find(e => e.dataset.key === opener)?.focus(); };      // the list may have been drawn again
    d.showModal(); (all.find(f => f.control && !f.control.disabled) || { control: go }).control.focus();
  }

  function serverForm(p) {
    const kinds = Object.entries({ openai: "Any OpenAI-compatible server or service", lmstudio: "LM Studio, started and loaded through its lms command", studioforge: "StudioForge, several models at once" });
    if (p && p.type && !KIND[p.type]) kinds.push([p.type, p.type]);                    // set by hand in models.yaml: an edit must keep it
    let known = p && p.name;
    const keep = p ? " Leave empty to keep what is set now." : "";
    const f = {
      name: field("name", "Name", p ? "The name is fixed. To rename, add a new server and move its models." : "A short name that you will recognise.", input({ value: p ? p.name : "", placeholder: "deepseek", disabled: !!p })),
      type: field("type", "Kind", "", select(kinds, (p && p.type) || "openai")),
      url: field("base_url", "Address", "Starts with http:// or https:// and usually ends in /v1.", input({ value: (p && p.base_url) || "", placeholder: "http://127.0.0.1:1234/v1", inputmode: "url" })),
      env: field("api_key_env", "Key variable", "The name of the environment variable that holds the key, never the key itself. Leave empty if none is needed.", input({ value: (p && p.api_key_env) || "", placeholder: "DEEPSEEK_API_KEY" })),
      key: field("api_key", "Key for a local server", "Only for a server on your own network. It is stored in models.yaml as you type it." + keep, input({ type: "password", placeholder: "lm-studio" })),
      many: field("concurrency", "Requests at once", "1 to 32. Empty lets CrucibleForge choose." + (p ? " Emptying it here keeps the number set now." : ""), input({ type: "number", min: 1, max: 32, value: (p && p.concurrency_set) || "", placeholder: "Automatic" })),
      headers: field("headers", "Extra headers", "Sent with each request, written as JSON." + keep, input({ placeholder: '{"HTTP-Referer": "https://example.com"}' })),
    };
    const name = () => known || f.name.control.value.trim();
    form({ title: p ? `Edit ${p.name}` : "Add a server", sub: p ? "" : "A program on your network or a hosted service.", fields: [f.name, f.type, f.url, f.env], more: [f.key, f.many, f.headers], moreHint: "Local key, requests at once, headers", saveLabel: p ? "Save changes" : "Add server",
      async save() {
        if (!known) { const n = need(f.name, "Give the server a name."); if (STATE.providers.some(x => x.name === n)) throw [f.name, "This name is taken. Edit that server instead, or choose another name."]; }
        const url = need(f.url, "Enter the server's address."), many = f.many.control.value;
        if (many && !(many >= 1 && many <= 32)) throw [f.many, "Enter a number from 1 to 32."];
        await api("/api/providers", { name: name(), type: f.type.control.value, base_url: url, api_key_env: f.env.control.value.trim(), api_key: f.key.control.value, concurrency: many, headers: json(f.headers) });
        delete tests[name()]; known = name(); f.name.control.disabled = true;
      },
      where: m => /base URL/.test(m) ? f.url : /API keys|api_key/.test(m) ? f.key : /concurrency/.test(m) ? f.many : /name|reserved/.test(m) ? f.name : null,
      test: { label: "Save and test", saves: true, run: async () => { const r = await testServer(name()); return { ok: r.ok, text: "Saved. " + r.text }; } } });
  }

  /** The model id box with the server's own list under it. */
  function modelId(server, value, disabled) {
    const box = input({ value, placeholder: "deepseek-v4-flash", disabled }), f = field("model_id", "Model id", disabled ? "" : "The exact name the server knows the model by.", box), list = h("div", { class: "found", hidden: "hidden" });
    let ids = [];
    const draw = () => { const q = box.value.trim().toLowerCase(), hit = ids.includes(box.value) ? ids : ids.filter(i => i.toLowerCase().includes(q));
      list.hidden = !ids.length; list.replaceChildren(...(hit.length ? hit.slice(0, 200).map(i => btn(i, () => { box.value = i; draw(); box.focus(); })) : [h("p", {}, "No listed model has this in its name.")])); $$("button", list).forEach(b => { b.className = ""; }); };
    const go = btn("List models", () => busy(go, "Asking", async () => { f.error = ""; try { ids = (await api(`/api/discover?provider=${encodeURIComponent(server.control.value)}`)).models; draw(); if (!ids.length) f.error = "This server does not list its models. Type the id."; } catch (e) { f.error = `The list could not be read: ${e.message}`; } }));
    if (!disabled) { const wrap = h("div", { class: "withbtn" }); box.replaceWith(wrap); wrap.append(box, go); wrap.after(list); box.addEventListener("input", draw); server.control.addEventListener("change", () => { ids = []; draw(); }); }
    return f;
  }
  const serverPick = value => field("provider", "Server", "", select(STATE.providers.filter(p => !p.error).map(p => [p.name, p.name]), value));

  function modelForm(m) {
    const server = serverPick(m && m.provider); if (m) { server.control.disabled = true; if (server.control.selectedIndex < 0) server.control.append(h("option", { value: m.provider }, m.provider)), server.control.value = m.provider; }
    const priceIn = input({ type: "number", step: "0.001", min: 0, value: m && m.price ? m.price.input : "", placeholder: "0.14" }), priceOut = input({ type: "number", step: "0.001", min: 0, value: m && m.price ? m.price.output : "", placeholder: "0.28" });
    const money = field("price_in", "Price per million tokens, in US dollars", "A hosted model needs one, so the cost of a run can be counted. Leave empty for a local model." + (m && m.price && Object.keys(m.price).some(k => k !== "input" && k !== "output") ? " Its other price settings, such as for cached input, stay as they are in models.yaml." : ""), priceIn);
    const pair = h("div", { class: "field--pair" }), outId = `f${++uid}`; priceIn.replaceWith(pair); priceOut.id = outId; priceIn.setAttribute("aria-label", "Price for input, per million tokens");
    pair.append(h("label", {}, "Input", priceIn), h("label", { for: outId }, "Output", priceOut));
    const f = {
      name: field("name", "Name", m ? "Name, server and model id are fixed, because stored answers belong to them." : "How the model is called in the report.", input({ value: m ? m.name : "", placeholder: "deepseek-flash", disabled: !!m })),
      server, id: modelId(server, m ? m.model_id : "", !!m), money,
      context: field("context_length", "Context length", m ? "How many tokens the model can read at once. Empty uses the default in models.yaml." : "How many tokens the model can read at once.", input({ type: "number", min: 1, value: m ? m.context_length || "" : 32768 })),
      body: field("extra_body", "Extra request settings", "Sent with each request, written as JSON.", input({ value: m && m.extra_body ? JSON.stringify(m.extra_body) : "", placeholder: '{"reasoning_format": "deepseek"}' })),
      tags: field("tags", "Tags", m ? "Tags are set when a model is added, or in models.yaml." : "Words of your own, with commas between them.", input({ value: m ? (m.tags || []).join(", ") : "", placeholder: "remote, cheap", disabled: !!m })),
    };
    const was = { price: priceIn.value + "/" + priceOut.value, body: f.body.control.value };
    form({ title: m ? `Edit ${m.name}` : "Add a model", fields: [f.name, f.server, f.id, f.money], more: [f.context, f.body, f.tags], moreHint: "Context length, extra request settings, tags", saveLabel: m ? "Save changes" : "Add model",
      async save() {
        const body = json(f.body), context = f.context.control.value;
        if (context && !(context >= 1)) throw [f.context, "Enter a number of tokens, for example 32768."];
        if (Number(priceIn.value) < 0 || Number(priceOut.value) < 0) throw [f.money, "A price cannot be below 0."];
        if (!m) return api("/api/models", { name: need(f.name, "Give the model a name."), provider: f.server.control.value, model_id: need(f.id, "Enter the model's id, or list the server's models and choose one."), context_length: context, price_in: priceIn.value, price_out: priceOut.value, extra_body: body, tags: f.tags.control.value });
        const change = { name: m.name, context_length: context };                      // only what changed: the rest of the entry stays as it is
        if (was.price !== priceIn.value + "/" + priceOut.value) change.price = priceIn.value === "" && priceOut.value === "" ? null : { input: Number(priceIn.value), output: Number(priceOut.value) };
        if (was.body !== f.body.control.value) change.extra_body = body;
        return api("/api/models/update", change);
      },
      where: t => /model id/.test(t) ? f.id : /model name|already exists/.test(t) ? f.name : null,
      test: { label: "Test model", run: async () => { f.id.error = ""; const id = f.id.control.value.trim(); if (!id) { f.id.error = "Enter a model id to test."; return null; } return testServer(f.server.control.value, id); } } });
  }

  function judgeForm() {
    const server = serverPick(), id = modelId(server, ""), context = field("context_length", "Context length", "In tokens. Leave empty for the default.", input({ type: "number", min: 1, placeholder: "32768" }));
    const thinks = h("input", { type: "checkbox", role: "switch", class: "ui-switch" });
    const think = { node: h("label", { class: "field--switch" }, h("span", {}, h("b", {}, "It thinks before it answers"), h("small", {}, "Gives a reasoning model room for its thoughts.")), thinks), control: thinks, set error(m) { /* a switch cannot be wrong */ } };
    form({ title: "Add a judge", sub: "It joins the end of the list.", fields: [server, id, context, think], saveLabel: "Add judge", where: () => null,
      save: async () => api("/api/judge-candidates", { candidates: [...(STATE.judge.candidates || []), { provider: server.control.value, model_id: need(id, "Enter the model's id, or list the server's models and choose one."), context_length: context.control.value || null, thinking: thinks.checked }] }) });
  }

  // ---------------------------------------------------------------- start
  $("#tab-report").setAttribute("aria-selected", "true");
  route(); boot(); pollLog();
})();
