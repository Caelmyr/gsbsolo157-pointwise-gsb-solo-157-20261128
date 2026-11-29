"use strict";

/* Reflow work-card editor, single-pass planner and independent oven-record check. */

const rc = {
  cardId: null, revision: 0, card: null, proposals: [], chosen: null,
  plans: [], runs: [], planId: null, lastVerdict: null,
};
const MODES_R = ["top", "bottom", "air"];
const MODE_LABEL = {top: "Upper heat", bottom: "Lower heat", air: "Forced air"};
const EXAMPLE_CARD = {
  title: "SG-4 trial reflow card", paste: "SAC305-T4", beat_seconds: 10, final_air_beats: 3, max_beats: 40,
  modes: {top: {name: "Upper heat"}, bottom: {name: "Lower heat"}, air: {name: "Forced air"}},
  probes: [
    {name: "P1 centre pad", entry: 25, top: {equilibrium: 240, ratio: .35}, bottom: {equilibrium: 200, ratio: .30}, air: {equilibrium: 30, ratio: .45}},
    {name: "P2 edge pad", entry: 25, top: {equilibrium: 255, ratio: .40}, bottom: {equilibrium: 210, ratio: .32}, air: {equilibrium: 28, ratio: .50}},
    {name: "W light window", entry: 25, top: {equilibrium: 225, ratio: .33}, bottom: {equilibrium: 195, ratio: .28}, air: {equilibrium: 30, ratio: .42}},
    {name: "A adhesive seat", entry: 25, top: {equilibrium: 235, ratio: .36}, bottom: {equilibrium: 205, ratio: .31}, air: {equilibrium: 30, ratio: .46}},
  ],
  pads: [
    {name: "QFN centre", probe: "P1 centre pad", liquidus: 217, peak: 245, release: 180, liquidus_beats: 2},
    {name: "QFN edge", probe: "P2 edge pad", liquidus: 217, peak: 250, release: 180, liquidus_beats: 2},
  ],
  attachments: [
    {name: "Optical light window", face: "top", probe: "W light window", limit: 230},
    {name: "Back adhesive seat", face: "back", probe: "A adhesive seat", limit: 220},
  ],
};

function rcEl(id) { return document.getElementById(id); }
function rcNotice(value, error = false) {
  const node = rcEl("reflow-card-notice");
  node.textContent = value;
  node.classList.toggle("error", error);
}
function rcInput(tag, value, attrs = {}) {
  const node = document.createElement(tag);
  if (tag === "input") {
    node.type = attrs.type || "number";
    if (node.type === "number") node.step = "any";
  }
  if (value !== undefined && value !== null) node.value = value;
  Object.entries(attrs).forEach(([k, v]) => { if (k !== "type") node[k] = v; });
  return node;
}
function rcSelect(options, value) {
  const node = document.createElement("select");
  node.append(...options.map(item => option(item, item)));
  if (value) node.value = value;
  return node;
}

function blankCard() {
  return {
    title: "", paste: "", beat_seconds: 10, final_air_beats: 3, max_beats: 40,
    modes: {top: {name: "Upper heat"}, bottom: {name: "Lower heat"}, air: {name: "Forced air"}},
    probes: [], pads: [], attachments: [],
  };
}

function renderProbeTable() {
  const table = rcEl("rc-probe-table");
  const head = document.createElement("tr");
  ["Probe row", "Entry °C", ...MODES_R.flatMap(m => [MODE_LABEL[m] + " eq. °C", MODE_LABEL[m] + " ratio"])].forEach(h => {
    const th = document.createElement("th"); th.textContent = h; head.append(th);
  });
  table.replaceChildren(head);
  rc.card.probes.forEach((probe, rowIndex) => {
    const tr = document.createElement("tr");
    const name = rcInput("input", probe.name, {type: "text", maxLength: 48, dataset: {field: "name", row: rowIndex}});
    tr.append(td(name), td(rcInput("input", probe.entry, {dataset: {field: "entry", row: rowIndex}})));
    MODES_R.forEach(mode => {
      tr.append(
        td(rcInput("input", probe[mode].equilibrium, {dataset: {field: "equilibrium", mode, row: rowIndex}})),
        td(rcInput("input", probe[mode].ratio, {dataset: {field: "ratio", mode, row: rowIndex}})),
      );
    });
    tr.append(td(removeButton(() => { rc.card.probes.splice(rowIndex, 1); renderProbeTable(); renderPadTable(); renderAttTable(); })));
    table.append(tr);
  });
}
function td(node) { const cell = document.createElement("td"); cell.append(node); return cell; }
function removeButton(action) {
  const button = document.createElement("button");
  button.type = "button"; button.textContent = "Remove"; button.className = "mini";
  button.addEventListener("click", action);
  return button;
}

function renderPadTable() {
  const table = rcEl("rc-pad-table");
  const head = document.createElement("tr");
  ["Position", "Probe row", "Liquidus °C", "Peak °C", "Release °C", "Liquidus beats"].forEach(h => {
    const th = document.createElement("th"); th.textContent = h; head.append(th);
  });
  table.replaceChildren(head);
  const probeNames = rc.card.probes.map(p => p.name);
  rc.card.pads.forEach((pad, rowIndex) => {
    const tr = document.createElement("tr");
    tr.append(
      td(rcInput("input", pad.name, {type: "text", maxLength: 48, dataset: {field: "name", row: rowIndex}})),
      td(rcSelect(probeNames, pad.probe)),
      td(rcInput("input", pad.liquidus, {dataset: {field: "liquidus", row: rowIndex}})),
      td(rcInput("input", pad.peak, {dataset: {field: "peak", row: rowIndex}})),
      td(rcInput("input", pad.release, {dataset: {field: "release", row: rowIndex}})),
      td(rcInput("input", pad.liquidus_beats, {dataset: {field: "liquidus_beats", row: rowIndex}})),
      td(removeButton(() => { rc.card.pads.splice(rowIndex, 1); renderPadTable(); })),
    );
    tr.querySelector("select").dataset.field = "probe";
    tr.querySelector("select").dataset.row = rowIndex;
    table.append(tr);
  });
}

function renderAttTable() {
  const table = rcEl("rc-att-table");
  const head = document.createElement("tr");
  ["Attachment", "Face", "Probe row", "Limit °C"].forEach(h => {
    const th = document.createElement("th"); th.textContent = h; head.append(th);
  });
  table.replaceChildren(head);
  const probeNames = rc.card.probes.map(p => p.name);
  rc.card.attachments.forEach((item, rowIndex) => {
    const tr = document.createElement("tr");
    tr.append(
      td(rcInput("input", item.name, {type: "text", maxLength: 48, dataset: {field: "name", row: rowIndex}})),
      td(rcSelect(["top", "back"], item.face)),
      td(rcSelect(probeNames, item.probe)),
      td(rcInput("input", item.limit, {dataset: {field: "limit", row: rowIndex}})),
      td(removeButton(() => { rc.card.attachments.splice(rowIndex, 1); renderAttTable(); })),
    );
    const selects = tr.querySelectorAll("select");
    selects[0].dataset.field = "face"; selects[0].dataset.row = rowIndex;
    selects[1].dataset.field = "probe"; selects[1].dataset.row = rowIndex;
    table.append(tr);
  });
}

function collectCard() {
  const data = {
    title: rcEl("rc-title").value.trim(),
    paste: rcEl("rc-paste").value.trim(),
    beat_seconds: Number(rcEl("rc-beat-seconds").value),
    final_air_beats: Number(rcEl("rc-final-air").value),
    max_beats: Number(rcEl("rc-max-beats").value),
    modes: {
      top: {name: rcEl("rc-mode-top").value},
      bottom: {name: rcEl("rc-mode-bottom").value},
      air: {name: rcEl("rc-mode-air").value},
    },
    probes: [], pads: [], attachments: [],
  };
  rcEl("rc-probe-table").querySelectorAll("tr").forEach((tr, index) => {
    if (!index) return;
    const probe = {name: tr.querySelector('[data-field="name"]').value.trim(), entry: null};
    probe.entry = Number(tr.querySelector('[data-field="entry"]').value);
    MODES_R.forEach(mode => {
      probe[mode] = {
        equilibrium: Number(tr.querySelector(`[data-field="equilibrium"][data-mode="${mode}"]`).value),
        ratio: Number(tr.querySelector(`[data-field="ratio"][data-mode="${mode}"]`).value),
      };
    });
    data.probes.push(probe);
  });
  rcEl("rc-pad-table").querySelectorAll("tr").forEach((tr, index) => {
    if (!index) return;
    data.pads.push({
      name: tr.querySelector('[data-field="name"]').value.trim(),
      probe: tr.querySelector('[data-field="probe"]').value,
      liquidus: Number(tr.querySelector('[data-field="liquidus"]').value),
      peak: Number(tr.querySelector('[data-field="peak"]').value),
      release: Number(tr.querySelector('[data-field="release"]').value),
      liquidus_beats: Number(tr.querySelector('[data-field="liquidus_beats"]').value),
    });
  });
  rcEl("rc-att-table").querySelectorAll("tr").forEach((tr, index) => {
    if (!index) return;
    data.attachments.push({
      name: tr.querySelector('[data-field="name"]').value.trim(),
      face: tr.querySelector('[data-field="face"]').value,
      probe: tr.querySelector('[data-field="probe"]').value,
      limit: Number(tr.querySelector('[data-field="limit"]').value),
    });
  });
  return data;
}

function loadCardIntoForm(card) {
  rc.card = JSON.parse(JSON.stringify(card));
  rcEl("rc-title").value = card.title;
  rcEl("rc-paste").value = card.paste;
  rcEl("rc-beat-seconds").value = card.beat_seconds;
  rcEl("rc-final-air").value = card.final_air_beats;
  rcEl("rc-max-beats").value = card.max_beats;
  rcEl("rc-mode-top").value = card.modes.top.name;
  rcEl("rc-mode-bottom").value = card.modes.bottom.name;
  rcEl("rc-mode-air").value = card.modes.air.name;
  renderProbeTable(); renderPadTable(); renderAttTable();
}

async function refreshCardList(selectId) {
  const data = await fetchJSON(surveyURL("reflow/cards"));
  const select = rcEl(selectId);
  const previous = select.value;
  select.replaceChildren(option("", "Choose a saved card"), ...data.cards.map(item => option(item.id, item.title)));
  if (previous) select.value = previous;
  return data.cards;
}

async function selectReflowCard(id) {
  if (!id) {
    rc.cardId = null; rc.revision = 0; rc.card = blankCard();
    loadCardIntoForm(rc.card);
    rcEl("reflow-card-meta").textContent = "Unsaved card.";
    rcEl("reflow-card-delete").hidden = true;
    return;
  }
  const data = await fetchJSON("/api/reflow/cards/" + id);
  rc.cardId = data.id; rc.revision = data.revision;
  loadCardIntoForm(data.card);
  rcEl("reflow-card-meta").textContent = `Revision ${data.revision} · updated ${longDate(data.updated_at)}`;
  rcEl("reflow-card-delete").hidden = false;
}

function beatTable(beats, card, actual) {
  const wrap = document.createElement("div");
  const table = document.createElement("table");
  const probeNames = card.probes.map(p => p.name);
  const head = document.createElement("tr");
  ["Beat", "Mode", ...probeNames].forEach(h => { const th = document.createElement("th"); th.textContent = h; head.append(th); });
  table.append(head);
  beats.forEach(row => {
    const tr = document.createElement("tr");
    tr.append(tdText(row.beat), tdText((card.modes[row.mode]?.name) || MODE_LABEL[row.mode] || row.mode));
    probeNames.forEach(name => {
      const value = row.temperatures[name];
      tr.append(tdText(value === null || value === undefined ? "—" : value));
    });
    table.append(tr);
  });
  wrap.append(table);
  return wrap;
}
function tdText(value) { const cell = document.createElement("td"); cell.textContent = value; return cell; }

function renderProposals(proposals, card) {
  rc.proposals = proposals;
  const host = rcEl("reflow-proposals");
  host.replaceChildren();
  if (!proposals.length) { host.append(make("p", "No feasible single pass was found.")); return; }
  const retained = proposals[0].retained_attachments.length;
  host.append(make("p", `Every option below retains ${retained} attachment(s) — the most one pass can cover. Pick the beat table you can actually run; removed attachments must be built separately.`));
  proposals.forEach((proposal, index) => {
    const button = make("button", `${proposal.board_type} · ${proposal.beat_count} beats · keep ${proposal.retained_attachments.join(", ") || "none"}`);
    button.type = "button";
    button.addEventListener("click", () => chooseProposal(index));
    if (proposal.removed_attachments.length) {
      button.append(make("small", ` · remove ${proposal.removed_attachments.join(", ")}`));
    }
    host.append(button);
  });
}

function chooseProposal(index) {
  rc.chosen = rc.proposals[index];
  const proposal = rc.chosen;
  rcEl("reflow-plan-detail").hidden = false;
  rcEl("rp-board-type").textContent = proposal.board_type;
  rcEl("rp-title").value = proposal.board_type;
  const summary = rcEl("rp-summary");
  summary.replaceChildren(
    metric(proposal.beat_count, "Beats"),
    metric(proposal.beat_count * rc.card.beat_seconds, "Seconds in zone"),
    metric(proposal.retained_attachments.join(", ") || "Bare board", "Retained"),
    metric(proposal.removed_attachments.join(", ") || "None", "Removed / separate build"),
  );
  rcEl("rp-beats").replaceChildren(beatTable(proposal.beats, rc.card));
  const padHost = rcEl("rp-pads");
  padHost.replaceChildren(make("h3", "Solder position checks"));
  proposal.pad_checks.forEach(check => {
    const item = make("details");
    item.append(make("summary", `${check.name} · ${check.ok ? "passes" : "FAILS"}`));
    const table = document.createElement("table");
    [["Observed peak", check.observed_peak + "° / limit " + check.peak_limit + "°"],
     ["Longest continuous liquidus", `${check.longest_liquidus_beats} beat(s) ${check.liquidus_span ? "(" + check.liquidus_span.join("–") + ")" : ""} / need ${check.required_liquidus_beats}`],
     ["Exit temperature", check.exit_temperature + "° / release " + check.release + "°"],
     ["Over-limit beats", check.over_limit_beats.join(", ") || "none"]].forEach(([k, v]) => {
      const tr = document.createElement("tr"); tr.append(tdText(k), tdText(v)); table.append(tr);
    });
    item.append(table); padHost.append(item);
  });
  const attHost = rcEl("rp-attachments");
  attHost.replaceChildren(make("h3", "Attachment whole-run limits"));
  proposal.attachment_checks.forEach(check => {
    attHost.append(make("p", `${check.name} (${check.face}) · peak ${check.observed_peak}° / limit ${check.limit}° · ${check.ok ? "retained" : "must be removed"}`));
  });
  populateFindingSelects();
}

function metric(value, label) {
  const node = document.createElement("div");
  node.className = "metric";
  node.append(make("strong", valueLabel(value)), make("small", label));
  return node;
}

async function populateFindingSelects() {
  if (!state.survey) return;
  const data = await fetchJSON(surveyURL("results"));
  state.results = data.results;
  const aperture = rcEl("rp-aperture");
  const transfer = rcEl("rp-transfer");
  const apertureItems = state.results.filter(r => r.operation === "paste-apertures");
  const transferItems = state.results.filter(r => r.operation === "paste-transfer");
  aperture.replaceChildren(option("", "No linked aperture ledger"), ...apertureItems.map(r => option(r.id, r.title)));
  transfer.replaceChildren(option("", "No linked pad transfer check"), ...transferItems.map(r => option(r.id, r.title)));
}

async function saveReflowPlan() {
  if (!rc.chosen) throw new Error("Build and choose a beat table first.");
  if (!rc.cardId) await saveCard();
  const body = {
    card_id: rc.cardId,
    title: rcEl("rp-title").value,
    schedule: rc.chosen.schedule,
    aperture_result_id: rcEl("rp-aperture").value || null,
    transfer_result_id: rcEl("rp-transfer").value || null,
  };
  const saved = await fetchJSON(surveyURL("reflow/plans"), json(body));
  rcNotice("Whole-pass finding saved.", false);
  await listReflowPlans();
  await refreshPlanSelect(saved.id);
}

async function listReflowPlans() {
  const data = await fetchJSON(surveyURL("reflow/plans"));
  rc.plans = data.plans;
  const host = rcEl("reflow-saved-plans");
  host.replaceChildren(...rc.plans.map(plan => {
    const button = make("button", `${plan.title} · ${plan.schedule.length} beats · ${plan.board_type}`);
    button.type = "button";
    button.addEventListener("click", () => openSavedPlan(plan.id).catch(err));
    return button;
  }));
  if (!rc.plans.length) host.append(make("p", "No saved whole-pass findings yet."));
}

async function openSavedPlan(id) {
  const plan = await fetchJSON("/api/reflow/plans/" + id);
  rc.planId = id;
  rc.card = plan.card_snapshot;
  rcEl("rr-plan-select").value = id;
  buildRunMatrix(plan);
}

async function refreshPlanSelect(preferred) {
  await listReflowPlans();
  const select = rcEl("rr-plan-select");
  select.replaceChildren(option("", "Choose a saved plan"), ...rc.plans.map(p => option(p.id, p.title)));
  if (preferred) select.value = preferred;
  if (select.value) await openSavedPlan(select.value);
}

function buildRunMatrix(plan) {
  const card = plan.card_snapshot;
  const entry = rcEl("rr-entry");
  entry.replaceChildren(...card.probes.map(probe => {
    const label = document.createElement("label");
    label.textContent = probe.name + " entry °C";
    const input = rcInput("input", probe.entry, {dataset: {probe: probe.name}});
    label.append(input);
    return label;
  }));
  const matrix = rcEl("rr-matrix");
  const table = document.createElement("table");
  const head = document.createElement("tr");
  ["Beat", "Mode", ...card.probes.map(p => p.name)].forEach(h => { const th = document.createElement("th"); th.textContent = h; head.append(th); });
  table.append(head);
  plan.schedule.forEach((mode, index) => {
    const tr = document.createElement("tr");
    tr.append(tdText(index + 1));
    const modeSelect = rcSelect(MODES_R, mode);
    modeSelect.dataset.beat = index + 1;
    tr.append(td(modeSelect));
    card.probes.forEach(probe => {
      const input = rcInput("input", null, {placeholder: "blank = obscured", dataset: {beat: index + 1, probe: probe.name}});
      tr.append(td(input));
    });
    table.append(tr);
  });
  matrix.replaceChildren(table);
  rcEl("rr-verdict").replaceChildren();
  rcEl("rr-verify").hidden = true;
  rc.lastVerdict = null;
}

function collectRun() {
  const plan = rc.plans.find(p => p.id === rcEl("rr-plan-select").value);
  if (!plan) throw new Error("Choose a saved plan / work order first.");
  const card = plan.card_snapshot;
  const entry = {};
  rcEl("rr-entry").querySelectorAll("input").forEach(input => {
    entry[input.dataset.probe] = input.value === "" ? null : Number(input.value);
  });
  const rows = [];
  rcEl("rr-matrix").querySelectorAll("tr").forEach((tr, index) => {
    if (!index) return;
    const beat = Number(tr.querySelector("select").dataset.beat);
    const mode = tr.querySelector("select").value;
    const temperatures = {};
    tr.querySelectorAll("input").forEach(input => {
      temperatures[input.dataset.probe] = input.value === "" ? null : Number(input.value);
    });
    rows.push({beat, mode, temperatures});
  });
  return {plan, entry, readings: rows};
}

function statusBadge(status) {
  const badge = make("span", status);
  badge.className = "status-badge status-" + status;
  return badge;
}

function renderVerdict(verdict) {
  rc.lastVerdict = verdict;
  const host = rcEl("rr-verdict");
  host.replaceChildren();
  host.append(make("h3", `Run check: ${verdict.status.toUpperCase()}`), statusBadge(verdict.status));
  const groups = [
    ["Solder positions", verdict.pad_results, "name"],
    ["Promised attachments", verdict.attachment_results, "name"],
    ["Furnace entry", verdict.entry_checks, "probe"],
  ];
  groups.forEach(([heading, rows, nameKey]) => {
    const details = make("details");
    details.open = true;
    details.append(make("summary", `${heading} · ${rows.length}`));
    const table = document.createElement("table");
    rows.forEach(row => {
      const tr = document.createElement("tr");
      tr.append(tdText(row[nameKey]), td(statusBadge(row.status)), tdText(row.reason || ""));
      if (row.over_limit_beats) tr.append(tdText("beats: " + row.over_limit_beats.join(",")));
      table.append(tr);
    });
    details.append(table);
    host.append(details);
  });
  if (verdict.mode_mismatch_beats.length) {
    host.append(make("p", "Actual mode differs from the saved plan at beats " + verdict.mode_mismatch_beats.join(", "), "error-note"));
  }
  rcEl("rr-verify").hidden = verdict.status !== "passed";
  if (verdict.status === "failed") host.append(make("p", "This run has proven overheating or insufficient continuous liquidus beats and cannot be verified.", "error-note"));
  if (verdict.status === "pending") host.append(make("p", "Obscured readings are listed as pending. Supply them before this order can be verified.", "soft-note"));
}

async function checkRun() {
  const {plan, entry, readings} = collectRun();
  const saved = await fetchJSON(surveyURL("reflow/runs"), json({
    plan_id: plan.id, title: rcEl("rr-title").value || "Independent oven record",
    readings, entry,
  }));
  renderVerdict(saved.verdict);
  rc.runId = saved.id;
  await listReflowRuns();
}

async function verifyRunRecord() {
  if (!rc.runId) throw new Error("Check an actual run first.");
  const data = await fetchJSON(`/api/reflow/runs/${rc.runId}/review`, json({
    status: "verified", reviewer: rcEl("rr-reviewer").value, note: rcEl("rr-note").value,
  }));
  await listReflowRuns();
  rcNotice(`Oven record ${data.id.slice(0, 8)} verified against the work order.`);
}

async function listReflowRuns() {
  const data = await fetchJSON(surveyURL("reflow/runs"));
  rc.runs = data.runs;
  const host = rcEl("reflow-saved-runs");
  host.replaceChildren(...rc.runs.map(run => {
    const button = make("button");
    button.type = "button";
    button.append(make("strong", run.title), statusBadge(run.status), make("small", ` ${run.beat_count} beats · ${longDate(run.created_at)}`));
    button.addEventListener("click", () => reopenRun(run));
    return button;
  }));
  if (!rc.runs.length) host.append(make("p", "No independent oven records yet."));
}

function reopenRun(run) {
  rc.runId = run.id;
  rcEl("rr-title").value = run.title;
  renderVerdict(run.verdict);
  const plan = rc.plans.find(p => p.id === run.plan_id);
  if (plan) {
    rcEl("rr-plan-select").value = plan.id;
    buildRunMatrix(plan);
    rcEl("rr-matrix").querySelectorAll("input").forEach(input => {
      const row = run.verdict.readings.find(item => item.beat === Number(input.dataset.beat));
      const value = row?.temperatures[input.dataset.probe];
      if (value !== null && value !== undefined) input.value = value;
    });
    rcEl("rr-entry").querySelectorAll("input").forEach(input => {
      const value = run.verdict.entry_actual?.[input.dataset.probe];
      if (value !== null && value !== undefined) input.value = value;
    });
  }
  showReflowSubtab("run");
}

function showReflowSubtab(key) {
  ["card", "plan", "run"].forEach(name => {
    rcEl(`reflow-${name}-view`).hidden = name !== key;
    const tab = rcEl(`reflow-${name}-tab`);
    if (name === key) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
}

async function buildPlan() {
  rcNotice("Planning a single continuous pass…");
  const payload = rc.cardId ? {card_id: rc.cardId} : {card: collectCard()};
  try {
    const data = await fetchJSON(surveyURL("reflow/plan"), json(payload));
    rc.card = data.card;
    renderProposals(data.proposals, data.card);
    rcEl("reflow-plan-detail").hidden = true;
    showReflowSubtab("plan");
    rcNotice(`${data.proposals.length} feasible beat table(s).`);
  } catch (error) {
    rcNotice(error.message, true);
  }
}

async function saveCard() {
  const body = collectCard();
  let saved;
  if (rc.cardId) {
    body.revision = rc.revision;
    saved = await fetchJSON("/api/reflow/cards/" + rc.cardId, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    if (!saved.ok) throw new Error((await saved.json()).error);
    saved = await saved.json();
  } else {
    saved = await fetchJSON(surveyURL("reflow/cards"), json(body));
  }
  rc.cardId = saved.id; rc.revision = saved.revision;
  rcEl("reflow-card-meta").textContent = `Revision ${saved.revision} · saved`;
  rcEl("reflow-card-delete").hidden = false;
  await refreshCardList("reflow-card-select");
  rcEl("reflow-card-select").value = saved.id;
  rcNotice("Work card saved. Re-run the planner after any calibration change.");
}

let reflowBound = false;
async function bootReflowData() {
  if (!reflowBound) {
    bootReflow();
    reflowBound = true;
  }
  await refreshCardList("reflow-card-select");
  if (!rc.card) await selectReflowCard("");
  await listReflowPlans();
  await listReflowRuns();
  const planSelect = rcEl("rr-plan-select");
  planSelect.replaceChildren(option("", "Choose a saved plan"), ...rc.plans.map(p => option(p.id, p.title)));
}

async function bootReflow() {
  rcEl("reflow-card-new").addEventListener("click", () => selectReflowCard("").catch(err));
  rcEl("reflow-card-example").addEventListener("click", () => { loadCardIntoForm(EXAMPLE_CARD); rcNotice("Example card loaded; edit and save or plan directly."); });
  rcEl("reflow-card-save").addEventListener("click", () => saveCard().catch(err));
  rcEl("reflow-card-delete").addEventListener("click", async () => {
    if (!rc.cardId || !confirm("Delete this work card and its saved plans and oven records?")) return;
    await fetchJSON("/api/reflow/cards/" + rc.cardId, {method: "DELETE"});
    rc.cardId = null;
    await refreshCardList("reflow-card-select");
    await selectReflowCard("");
    await listReflowPlans();
  });
  rcEl("reflow-card-select").addEventListener("change", ev => selectReflowCard(ev.target.value).catch(err));
  rcEl("rc-probe-add").addEventListener("click", () => {
    const name = "Probe " + (rc.card.probes.length + 1);
    rc.card.probes.push({name, entry: 25, top: {equilibrium: 200, ratio: .3}, bottom: {equilibrium: 180, ratio: .3}, air: {equilibrium: 30, ratio: .4}});
    renderProbeTable();
  });
  rcEl("rc-pad-add").addEventListener("click", () => {
    if (!rc.card.probes.length) return rcNotice("Add a probe row before solder positions.", true);
    rc.card.pads.push({name: "Position " + (rc.card.pads.length + 1), probe: rc.card.probes[0].name, liquidus: 217, peak: 240, release: 180, liquidus_beats: 2});
    renderPadTable();
  });
  rcEl("rc-att-add").addEventListener("click", () => {
    if (!rc.card.probes.length) return rcNotice("Add a probe row before attachments.", true);
    rc.card.attachments.push({name: "Attachment " + (rc.card.attachments.length + 1), face: "top", probe: rc.card.probes[0].name, limit: 230});
    renderAttTable();
  });
  rcEl("reflow-plan-build").addEventListener("click", () => buildPlan().catch(err));
  rcEl("rp-save").addEventListener("click", () => saveReflowPlan().catch(err));
  rcEl("rr-plan-select").addEventListener("change", ev => { if (ev.target.value) openSavedPlan(ev.target.value).catch(err); });
  rcEl("rr-new").addEventListener("click", () => { if (rcEl("rr-plan-select").value) openSavedPlan(rcEl("rr-plan-select").value).catch(err); });
  rcEl("rr-check").addEventListener("click", () => checkRun().catch(err));
  rcEl("rr-verify").addEventListener("click", () => verifyRunRecord().catch(err));
  ["card", "plan", "run"].forEach(name => rcEl(`reflow-${name}-tab`).addEventListener("click", () => {
    showReflowSubtab(name);
    if (name === "plan") populateFindingSelects().catch(err);
    if (name === "run") refreshPlanSelect(rcEl("rr-plan-select").value).catch(err);
  }));
}
