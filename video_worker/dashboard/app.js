/* Local studio. All state changes go through the shared API. */
"use strict";
const $ = id => document.getElementById(id);
const state = { jobs: [], selected: null, view: "desk", token: "", urls: [], busy: false,
  processing: false, refreshId: 0 };
const running = j => ["GENERATING", "RENDERING", "VALIDATING"].includes(j.status);
let publishingEnabled = false;
const groups = {
  review: ["READY_FOR_REVIEW"],
  active: ["PENDING", "GENERATING", "RENDERING", "VALIDATING"],
  approved: ["APPROVED"],
  published: ["PRIVATE_UPLOADED", "SCHEDULED", "PUBLISHED", "UPLOAD_UNVERIFIED"]
};
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(text, cls, fn) {
  const b = el("button", text, cls);
  b.type = "button";
  b.addEventListener("click", fn);
  return b;
}
function notice(message, error = false) {
  $("notice").textContent = message;
  $("notice").className = "notice" + (error ? " error" : "");
  $("notice").hidden = false;
  clearTimeout(notice.timer);
  notice.timer = setTimeout(() => { $("notice").hidden = true; }, 6500);
}
async function request(path, data, blob = false) {
  const headers = {};
  if (state.token) headers.Authorization = "Bearer " + state.token;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {method: data === undefined ? "GET" : "POST", headers,
    body: data === undefined ? undefined : JSON.stringify(data), cache: "no-store"});
  if (!response.ok) {
    let message = "Request failed (" + response.status + ")";
    try { message = (await response.json()).error || message; } catch (_) {}
    throw new Error(message);
  }
  return blob ? response.blob() : response.json();
}
function statusGroup(s) {
  for (const key of ["review", "active", "approved"]) if (groups[key].includes(s)) return key;
  return ["FAILED", "QUOTA_EXHAUSTED", "CANCELLED"].includes(s) ? "error" : "";
}
function label(s) { return (s || "Unknown").toLowerCase().replaceAll("_", " ").replace(/^./, c => c.toUpperCase()); }
function badge(s) { return el("span", label(s), "badge " + statusGroup(s)); }
function ist(value) {
  if (!value) return "Not scheduled";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short"
  }).format(date) + " IST";
}
function clearMedia() {
  state.urls.forEach(u => URL.revokeObjectURL(u));
  state.urls = [];
}
function objectURL(blob) {
  const url = URL.createObjectURL(blob);
  state.urls.push(url);
  return url;
}
async function refresh(poll = false) {
  clearTimeout(refresh.timer);
  const id = ++state.refreshId;
  try {
    const [jobs, health] = await Promise.all([request("/jobs"), request("/health")]);
    if (health.project) {
      document.title = "World in Context · Project " + health.project;
      document.querySelector(".brand small").textContent = "PROJECT " + health.project + " · GEMINI";
      const other = $("other-project");
      const number = health.project === 1 ? 2 : 1;
      other.href = "http://127.0.0.1:" + (8765 + number) + "/dashboard/";
      other.textContent = "Open Project " + number + " ↗";
      other.className = "nav";
      other.hidden = false;
    }
    if (id !== state.refreshId) return;
    const previous = state.jobs.find(j => j.id === state.selected);
    const publishingChanged = publishingEnabled !== health.publishing_enabled;
    publishingEnabled = health.publishing_enabled === true;
    state.jobs = jobs;
    $("connection").className = "connection";
    $("connection").replaceChildren(el("i"), document.createTextNode(" Connected"));
    if (state.followProcess && jobs.some(running)) {
      state.selected = jobs.find(running).id;
      state.followProcess = false;
    } else if (!jobs.some(j => j.id === state.selected)) {
      state.selected = (jobs.find(running) || jobs.slice().reverse().find(j => j.status === "READY_FOR_REVIEW") || jobs[0] || {}).id || null;
    }
    renderQueue();
    const current = jobs.find(j => j.id === state.selected);
    if (!poll || publishingChanged || JSON.stringify(previous) !== JSON.stringify(current)) renderDetail();
  } catch (e) {
    if (id !== state.refreshId) return;
    $("connection").className = "connection offline";
    $("connection").replaceChildren(el("i"), document.createTextNode(" Offline"));
    $("queue").replaceChildren(el("p", "Unable to load the queue. Check API access and refresh.", "empty"));
    notice(e.message, true);
  } finally {
    if (id === state.refreshId && (state.processing || state.jobs.some(running)))
      refresh.timer = setTimeout(() => refresh(true), 2000);
  }
}
function renderQueue() {
  const count = group => state.jobs.filter(j => groups[group].includes(j.status)).length;
  $("m-review").textContent = count("review");
  $("m-active").textContent = count("active");
  $("m-approved").textContent = count("approved");
  $("m-published").textContent = count("published");
  const filter = $("filter").value;
  const jobs = state.jobs.filter(j => filter === "all" ||
    (filter === "other" ? ![...groups.review, ...groups.active, ...groups.approved].includes(j.status) :
      groups[filter].includes(j.status)));
  const queue = $("queue");
  queue.replaceChildren();
  if (!jobs.length) queue.append(el("p", "No stories in this view.", "empty"));
  jobs.slice().reverse().forEach(j => {
    const b = button("", "story" + (j.id === state.selected ? " selected" : ""), () => {
      state.followProcess = false;
      state.selected = j.id;
      renderQueue();
      renderDetail();
    });
    b.setAttribute("aria-pressed", String(j.id === state.selected));
    b.append(badge(j.status), el("strong", j.title || j.topic),
      el("small", label(j.category) + " · " + ist(j.created)));
    queue.append(b);
  });
}
function fact(container, name, value) {
  const row = el("div");
  row.append(el("dt", name), el("dd", value));
  container.append(row);
}
function renderDetail() {
  clearMedia();
  const target = $("detail");
  target.replaceChildren();
  const j = state.jobs.find(x => x.id === state.selected);
  if (!j) {
    target.append(el("p", "Your review desk is ready. Add a story to begin.", "empty"));
    return;
  }
  const title = el("div", null, "detail-title");
  const name = el("div");
  name.append(el("div", "STORY DETAILS", "eyebrow"), el("h2", j.title || j.topic));
  title.append(name, badge(j.status));
  target.append(title);
  const preview = el("div", null, "preview");
  const screen = el("div", null, "screen");
  screen.append(el("span", j.video_path ? "Loading preview…" : "No video yet"));
  const facts = el("dl", null, "facts");
  fact(facts, "Category", label(j.category));
  fact(facts, "Audience", j.audience || "Global English");
  if (j.stage) fact(facts, "Last production stage", label(j.stage));
  fact(facts, "Duration", j.duration ? Number(j.duration).toFixed(1) + " seconds" : "Awaiting render");
  if (j.publish_at) fact(facts, j.status === "SCHEDULED" ? "Scheduled release" : "Proposed release", ist(j.publish_at));
  if (j.hashtags) fact(facts, "Tags", j.hashtags);
  if (j.error) fact(facts, "Last error", j.error);
  if (j.cancel_requested && running(j))
    fact(facts, "Cancellation", "Requested. The current stage will finish safely.");
  if (j.youtube_id) fact(facts, "YouTube ID", j.youtube_id);
  if (j.video_path) {
    request("/jobs/" + j.id + "/thumbnail", undefined, true).then(blob => {
      if (state.selected !== j.id || !screen.isConnected || screen.querySelector("video")) return;
      const img = el("img");
      img.alt = "Story thumbnail";
      img.src = objectURL(blob);
      screen.replaceChildren(img);
    }).catch(() => { if (!screen.querySelector("video")) screen.replaceChildren(el("span", "Preview unavailable")); });
    facts.append(button("▶ Play video", "secondary", async () => {
      try {
        const blob = await request("/jobs/" + j.id + "/video", undefined, true);
        if (state.selected !== j.id || !screen.isConnected) return;
        const video = el("video");
        video.controls = true;
        video.src = objectURL(blob);
        screen.replaceChildren(video);
        video.play().catch(() => {});
      } catch (e) { notice(e.message, true); }
    }));
  }
  preview.append(screen, facts);
  target.append(preview);
  const tabs = el("div", null, "tabs");
  const body = el("div");
  if (j.has_preview || (j.status === "PENDING" && j.brief && JSON.parse(j.brief)?.scenes)) {
    tabs.append(button("Scene preview", "small", async () => {
      body.replaceChildren(el("p", "Preparing layout locally…", "subtle"));
      try {
        const blob = await request("/jobs/" + j.id + "/preview", undefined, true);
        if (!body.isConnected) return;
        const sheet = el("img", null, "scene-sheet");
        sheet.src = objectURL(blob);
        sheet.alt = "One preview frame from each scene before narration";
        body.replaceChildren(sheet, el("p", "Layout preview. Check final caption timing in the video.", "subtle"));
      } catch (e) { body.replaceChildren(el("p", e.message, "empty")); }
    }));
    target.append(tabs, body);
  }
  if (j.script_path) {
    const show = async kind => {
      body.replaceChildren(el("p", "Loading…", "empty"));
      try {
        const data = await request("/jobs/" + j.id + "/" + kind);
        if (!body.isConnected) return;
        body.replaceChildren();
        if (kind === "script") {
          if (data.date) body.append(el("p", data.date + (data.as_of ? " · Sources checked " + data.as_of : ""), "subtle"));
          (data.scenes || []).forEach((scene, i) => {
            const block = el("div", null, "script-block");
            block.append(el("strong", (i + 1) + ". " + (scene.headline || scene.caption || "Scene")),
              el("p", scene.narration || ""));
            const source = (data.sources || [])[scene.source];
            if (source) block.append(el("small", "Source · " + source.name, "subtle"));
            body.append(block);
          });
          (data.sources || []).forEach(source => {
            try {
              const url = new URL(source.url);
              if (url.protocol !== "https:") return;
              const link = el("a", source.name);
              link.href = url.href; link.target = "_blank"; link.rel = "noopener noreferrer";
              body.append(link, el("br"));
            } catch (_) {}
          });
        } else body.append(el("pre", JSON.stringify(data, null, 2), "script-block"));
      } catch (e) { body.replaceChildren(el("p", e.message, "empty")); }
    };
    tabs.append(button("Script & sources", "small", () => show("script")),
      button("Video details", "small", () => {
        body.replaceChildren(el("strong", j.title), el("pre", j.description || "", "script-block"),
          el("p", j.hashtags || ""));
      }),
      button("Quality report", "small", () => show("quality")),
      button("Package manifest", "small", () => show("manifest")),
      button("Source record", "small", () => show("sources")),
      ...["captions", "subtitles"].map(kind => button(label(kind), "small", async () => {
        try {
          const blob = await request("/jobs/" + j.id + "/" + kind, undefined, true);
          body.replaceChildren(el("pre", await blob.text(), "script-block"));
        } catch (e) { body.replaceChildren(el("p", e.message, "empty")); }
      })));
    target.append(tabs, body);
  }
  const actions = el("div", null, "actions");
  const act = (name, data) => runAction(j.id, name, data);
  if (j.status === "READY_FOR_REVIEW" || j.status === "APPROVED") {
    if (publishingEnabled) actions.append(button("Approve & schedule", "primary", async () => {
      try {
        const preview = await request("/jobs/" + j.id + "/suggest-release", {});
        if (state.selected !== j.id) return;
        confirmAction("Schedule public release",
          "I watched “" + (preview.title || j.topic) + "” and checked the script, sources, thumbnail and metadata. " +
          "Upload to YouTube now and make it public on " + ist(preview.time) +
          ". This is a suggested time for a mixed audience. It replaces any proposed time.",
          "Approve, upload & schedule", () => act("approve-schedule", {...preview, reviewed:true,
            authorize_upload:true, authorize_publication:true}));
      } catch (e) { notice(e.message, true); }
    }));
    if (publishingEnabled) actions.append(button("Publish now", "secondary", async () => {
      try {
        const preview = await request("/jobs/" + j.id + "/preview-now", {});
        if (state.selected !== j.id) return;
        confirmAction("Publish publicly now?",
          "I watched " + (preview.title || j.topic) + " and checked the script, sources, thumbnail and metadata. " +
          "Upload to YouTube now and make the video public as soon as it processes. This replaces any proposed time.",
          "Publish now", () => act("publish-now", {...preview, reviewed:true, publish_now:true,
            authorize_upload:true, authorize_publication:true}));
      } catch (e) { notice(e.message, true); }
    }));
    else actions.append(el("p", "YouTube publishing is disabled in this studio.", "subtle"));
  }
  if (publishingEnabled && j.upload_pending) {
    actions.append(button("Inspect upload", "secondary", () => runAction(j.id, "reconcile", {})));
    actions.append(button("Resume upload", "secondary", () => confirmAction("Resume upload",
      "Resume the existing upload with its original visibility? A public upload may go live immediately.",
      "Authorize resume", () => act("reconcile", {authorize_resume:true}))));
  }
  if (!j.upload_pending && ["FAILED", "QUOTA_EXHAUSTED"].includes(j.status))
    actions.append(button("Retry", "secondary", () => act("retry", {})));
  if (["READY_FOR_REVIEW", "APPROVED"].includes(j.status)) actions.append(button("Reject", "secondary", () => {
    const content = el("div");
    const reason = field(content, "Reason for rejection", "textarea");
    reason.required = true;
    modal("Reject story", content, "Reject", () => act("reject", {reason:reason.value.trim()}));
  }));
  if (j.status === "PENDING")
    actions.append(button("Cancel story", "small", () => confirmAction("Cancel story",
      "Cancel this queue item?", "Cancel story", () => act("cancel", {}))));
  if (running(j) && !j.cancel_requested)
    actions.append(button("Stop job", "small", () => confirmAction("Stop job",
      "The current stage will finish before the job stops.", "Stop job", () => act("cancel", {}))));
  target.append(actions);
}
async function runAction(id, name, data) {
  if (state.busy) return;
  state.busy = true;
  try {
    const releasing = name === "approve-schedule" || name === "publish-now";
    if (releasing) notice("Checking the video and uploading to YouTube. Keep the laptop awake.");
    const result = await request("/jobs/" + id + "/" + name, data);
    if (releasing) {
      if (result.status === "PUBLISHED") notice("YouTube confirmed public visibility. Processing may take a few minutes.");
      else if (result.status === "SCHEDULED") notice("YouTube confirmed public release on " + ist(result.publish_at));
      else notice(result.error || "Check the upload in YouTube Studio.", true);
    } else notice(name === "reconcile" && !result.complete ?
      "Upload session has received " + result.received_bytes + " bytes." : "Action completed.");
    await refresh();
  } catch (e) { notice(e.message, true); }
  finally { state.busy = false; }
}
function modal(title, content, confirmText, callback) {
  $("modal-title").textContent = title;
  $("modal-body").replaceChildren(content);
  $("confirm").textContent = confirmText;
  $("modal-form").onsubmit = async e => {
    e.preventDefault();
    $("modal").close();
    try { await callback(); } catch (err) { notice(err.message, true); }
  };
  $("modal").showModal();
}
function confirmAction(title, message, confirmText, callback) {
  modal(title, el("p", message), confirmText, callback);
}
function field(parent, title, type, value = "") {
  const label = el("label", title);
  const input = el(type === "textarea" ? "textarea" : "input");
  if (type !== "textarea") input.type = type;
  input.value = value;
  label.append(input); parent.append(label);
  return input;
}
function addDialog(topic = "", category = "history") {
  const content = el("div");
  const name = field(content, "Topic", "text", topic);
  name.required = true; name.maxLength = 200;
  const cat = field(content, "Category (history, politics, news)", "text", category);
  const brief = field(content, "Optional sourced brief (JSON)", "textarea");
  content.append(el("p", "Curated topics can run without a brief. New topics need a sourced brief or source notes.", "subtle"));
  modal("Add story", content, "Add to queue", async () => {
    const data = {topic:name.value.trim(), category:cat.value.trim()};
    if (brief.value.trim()) data.brief = JSON.parse(brief.value);
    const result = await request("/jobs", data);
    state.selected = result.id;
    $("filter").value = "all";
    showView("desk");
    await refresh();
    notice("Story added to the queue.");
  });
}
function showView(view) {
  state.view = view;
  ["desk", "research", "usage"].forEach(v => { $(v).hidden = v !== view; });
  document.querySelectorAll(".nav[data-view]").forEach(b => {
    b.classList.toggle("active", b.dataset.view === view);
    if (b.dataset.view === view) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("crumb").textContent = {desk:"Review desk", research:"Research", usage:"Usage & health"}[view];
  if (view === "research") loadResearch();
  if (view === "usage") loadUsage();
}
async function loadResearch() {
  const target = $("research-list");
  target.replaceChildren(el("p", "Loading…", "empty"));
  try {
    const rows = await request("/research");
    target.replaceChildren();
    if (!rows.length) target.append(el("p", "No remaining curated suggestions.", "empty"));
    rows.forEach(r => {
      const row = el("div", null, "research-row");
      row.append(el("strong", r.title), button("Add story", "small", () => addDialog(r.title)));
      target.append(row);
    });
  } catch (e) { target.replaceChildren(el("p", e.message, "empty")); }
  await loadBacklog();
}
async function loadBacklog() {
  const target = $("backlog-list");
  try {
    const rows = await request("/backlog");
    target.replaceChildren();
    if (!rows.length) target.append(el("p", "No research leads saved.", "empty"));
    rows.forEach(item => {
      const row = el("div", null, "research-row");
      const details = el("div");
      details.append(el("strong", item.title), el("p", label(item.status) + " · " + item.niche, "subtle"));
      row.append(details);
      if (item.status === "RESEARCH_REQUIRED") row.append(button("Find sources", "small", async () => {
        try {
          const sources = await request("/backlog/" + item.id + "/sources", {});
          const content = el("div");
          content.append(el("p", "Search results are candidates. Verify relevance and find independent corroboration."));
          if (!sources.length) content.append(el("p", "No candidates found."));
          sources.forEach(source => {
            const link = el("a", source.title);
            link.href = source.url; link.target = "_blank"; link.rel = "noopener noreferrer";
            content.append(link);
          });
          modal("Source candidates", content, "Close", async () => {});
        } catch (e) { notice(e.message, true); }
      }));
      if (item.status === "RESEARCH_REQUIRED") row.append(button("Add source notes", "small", () => {
        const content = el("div");
        const notes = field(content, "Source notes JSON", "textarea");
        notes.required = true;
        content.append(el("p", "Use the source notes format in example-notes.json. Verify claims against the sources.", "subtle"));
        modal("Queue researched story", content, "Queue", async () => {
          await request("/backlog/" + item.id + "/queue", {notes: JSON.parse(notes.value)});
          notice("Story queued.");
          await loadBacklog();
        });
      }));
      target.append(row);
    });
  } catch (e) { target.replaceChildren(el("p", e.message, "empty")); }
}
async function loadUsage() {
  const target = $("usage-list");
  target.replaceChildren(el("p", "Loading…", "empty"));
  try {
    const data = await request("/quotas");
    target.replaceChildren();
    for (const [role, status] of Object.entries(data.roles || {})) {
      target.append(el("p", role + " · " + status, "script-block"));
    }
    if (!data.usage.length) target.append(el("p", "No local usage recorded.", "empty"));
    data.usage.forEach(r => {
      const row = el("div", null, "ledger-row");
      row.append(el("strong", r.provider + " / " + r.model),
        el("span", r.day + " · " + r.requests + " requests · " + r.characters + " characters"));
      target.append(row);
    });
    target.append(el("h3", "Provider circuits"));
    if (!data.health.length) target.append(el("p", "No provider failures recorded.", "empty"));
    data.health.forEach(r => target.append(el("p", r.provider + " · " + r.failures +
      " failures · Blocked until " + ist(r.blocked_until), "script-block")));
  } catch (e) { target.replaceChildren(el("p", e.message, "empty")); }
}
document.querySelectorAll(".nav[data-view]").forEach(b => b.addEventListener("click", () => showView(b.dataset.view)));
$("refresh").onclick = () => refresh();
$("filter").onchange = renderQueue;
$("add").onclick = () => addDialog();
$("load-research").onclick = loadResearch;
$("load-usage").onclick = loadUsage;
$("discover").onclick = async () => {
  $("discover").disabled = true;
  try {
    const result = await request("/backlog/discover", {});
    notice(result.added + " leads saved for research.");
    await loadBacklog();
  } catch (e) { notice(e.message, true); }
  finally { $("discover").disabled = false; }
};
$("settings").onclick = async () => {
  try {
    const current = await request("/production-settings");
    const content = el("div");
    const modeLabel = el("label", "Production mode");
    const mode = el("select");
    ["autonomous", "assisted", "manual"].forEach(value => {
      const option = el("option", label(value)); option.value = value; mode.append(option);
    });
    mode.value = current.mode; modeLabel.append(mode); content.append(modeLabel);
    const niches = field(content, "Preferred niches, separated by commas", "text", current.niches.join(", "));
    const daily = field(content, "Maximum videos per UTC day", "number", current.daily_videos);
    daily.min = 1; daily.max = 3; daily.required = true;
    const pauseLabel = el("label", "Pause new production");
    const pause = el("input"); pause.type = "checkbox"; pause.checked = current.paused;
    pauseLabel.append(pause); content.append(pauseLabel);
    content.append(el("p", "Pause applies before the next job. A current render continues.", "subtle"));
    modal("Production settings", content, "Save settings", async () => {
      await request("/production-settings", {mode: mode.value, niches: niches.value.split(",").map(n => n.trim()).filter(Boolean),
        daily_videos: Number(daily.value), paused: pause.checked});
      notice("Production settings saved.");
    });
  } catch (e) { notice(e.message, true); }
};
$("dismiss").onclick = () => $("modal").close();
$("access").onclick = () => {
  const content = el("div");
  const token = field(content, "Worker token (if configured)", "password", state.token);
  token.autocomplete = "off";
  content.append(el("p", "The token is held in this page's memory only.", "subtle"));
  modal("API access", content, "Connect", async () => { state.token = token.value; await refresh(); });
};
$("process").onclick = () => confirmAction("Process next story",
  "This may use configured provider budgets and render one queued video. The daily limit still applies.",
  "Process", async () => {
    if (state.processing || state.busy) return;
    state.processing = true;
    state.followProcess = true;
    $("process").disabled = true;
    clearTimeout(refresh.timer);
    refresh.timer = setTimeout(() => refresh(true), 600);
    notice("Processing may take several minutes.");
    try {
      const result = await request("/process", {});
      if (result && result.id && state.followProcess) state.selected = result.id;
      notice(result ? "Processing finished: " + label(result.status) : "No eligible story to process.");
    } catch (e) { notice(e.message, true); }
    finally {
      state.processing = false;
      state.followProcess = false;
      $("process").disabled = false;
      await refresh(true);
    }
  });
refresh();
