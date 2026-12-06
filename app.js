const main = document.getElementById("main-content");
const toast = document.getElementById("toast");
const state = { pageId: null, auditId: null, audit: null, filter: "all", authMode: "login" };
let liveAuditTimer;
let liveAuditRequest = 0;
const checklistItems = [
  ["tab-reach", "All interactive elements are reachable using Tab"],
  ["focus-visible", "Keyboard focus is clearly visible"],
  ["focus-order", "Focus moves through the page in a logical order"],
  ["activate", "Links, buttons, and form controls work using Enter or Space"],
  ["no-trap", "Keyboard focus is never trapped"],
];

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function csrfToken() {
  const cookie = document.cookie.split("; ").find(item => item.startsWith("csrftoken="));
  return cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  if (options.method && options.method !== "GET") headers["X-CSRFToken"] = csrfToken();
  const response = await fetch(`/api${path}`, { credentials: "same-origin", ...options, headers });
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  const result = contentType.includes("application/json") ? await response.json() : null;
  if (!response.ok) {
    const message = result?.reasons ? `${result.error} ${result.reasons.join(" ")}` : result?.error || "The request failed.";
    throw new Error(message);
  }
  return result;
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 3000);
}

function pageHeader(title, text, action = "") {
  return `<div class="page-header"><div><h1>${escapeHtml(title)}</h1><p>${escapeHtml(text)}</p></div>${action}</div>`;
}

function scoreClass(score) {
  if (score === null || score === undefined) return "";
  if (score < 60) return "danger";
  if (score < 80) return "warning";
  return "";
}

function dateLabel(value) {
  if (!value) return "Not audited";
  return new Date(value).toLocaleString();
}

function setLayout(isAuthenticated) {
  document.querySelector(".sidebar").hidden = !isAuthenticated;
  document.querySelector(".topbar").hidden = !isAuthenticated;
  document.querySelector(".main-column").style.marginLeft = isAuthenticated ? "" : "0";
}

function renderLogin(error = "") {
  setLayout(false);
  main.innerHTML = `<div class="page" style="max-width:430px;padding-top:40px">
    <section class="card"><div class="card-header"><h1 style="margin:0;font-size:22px">${state.authMode === "register" ? "Create your editor account" : "Sign in to AccessCMS"}</h1></div>
      <form class="card-body" id="authForm">
        <div class="field"><label for="email">Email address</label><input id="email" name="email" type="email" autocomplete="email" required></div>
        <div class="field"><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="${state.authMode === "register" ? "new-password" : "current-password"}" minlength="8" required></div>
        ${state.authMode === "register" ? `<p class="form-hint">Use at least 8 characters. Django also checks password strength.</p>` : ""}
        ${error ? `<p class="form-error" role="alert">${escapeHtml(error)}</p>` : ""}
        <button class="button" type="submit" style="width:100%">${state.authMode === "register" ? "Create account" : "Sign in"}</button>
        <p style="text-align:center"><button class="page-link" type="button" id="toggleAuth">${state.authMode === "register" ? "Already have an account? Sign in" : "Create an editor account"}</button></p>
      </form>
    </section>
  </div>`;
}

function renderLoginMode(mode, error = "") {
  state.authMode = mode;
  renderLogin(error);
}

function pageTable(items) {
  if (!items.length) return `<div class="card-body"><p>No pages yet. Create one to start an accessibility audit.</p></div>`;
  return `<div class="table-wrap"><table class="page-table">
    <thead><tr><th>Page</th><th>Status</th><th>Last audited</th><th>Score</th><th>Actions</th></tr></thead>
    <tbody>${items.map(page => `<tr>
      <td><button class="page-link" type="button" data-action="edit-page" data-id="${page.id}">${escapeHtml(page.title)}</button></td>
      <td><span class="status ${page.status}">${escapeHtml(page.status)}</span></td>
      <td>${escapeHtml(dateLabel(page.last_audited_at))}</td>
      <td>${page.score === null ? `<span class="status draft">Not audited</span>` : `<span class="score-badge ${scoreClass(page.score)}">${page.score}/100</span>`}</td>
      <td><button class="button secondary small" type="button" data-action="page-report" data-id="${page.id}">Audit</button>
      <button class="button secondary small" type="button" data-action="page-history" data-id="${page.id}">History</button></td>
    </tr>`).join("")}</tbody>
  </table></div>`;
}

async function renderDashboard() {
  const data = await api("/dashboard");
  const pages = data.recent_pages || [];
  main.innerHTML = `<div class="page">
    ${pageHeader("Dashboard", "Accessibility overview for your Mini CMS", `<button class="button" type="button" data-action="new-page">+ New page</button>`)}
    <section class="stats-grid" aria-label="Accessibility summary">
      <article class="card stat-card"><div class="stat-label">TOTAL PAGES</div><div class="stat-row"><strong class="stat-value">${data.total_pages}</strong></div></article>
      <article class="card stat-card"><div class="stat-label">AVERAGE SCORE</div><div class="stat-row"><strong class="stat-value">${data.average_score ?? "—"}</strong></div></article>
      <article class="card stat-card"><div class="stat-label">OPEN ISSUES</div><div class="stat-row"><strong class="stat-value">${data.open_issues}</strong></div></article>
      <article class="card stat-card"><div class="stat-label">CRITICAL ISSUES</div><div class="stat-row"><strong class="stat-value" style="color:#b33a3a">${data.critical_issues}</strong></div></article>
    </section>
    <div class="dashboard-grid">
      <section class="card"><div class="card-header"><h2>Recent pages</h2><button class="button secondary small" type="button" data-view="pages">View all</button></div>${pageTable(pages)}</section>
      <section class="card"><div class="card-header"><h2>Pages needing attention</h2><span class="status draft">${data.needs_attention.length} pages</span></div>
        <div class="card-body">${data.needs_attention.length ? data.needs_attention.map(page => `<div class="attention-item"><div><strong>${escapeHtml(page.title)}</strong><small>${page.issues_count} open issues · ${page.score}/100</small></div><button class="button secondary small" type="button" data-action="edit-page" data-id="${page.id}">Review</button></div>`).join("") : `<p>All audited pages meet the current score threshold.</p>`}</div>
      </section>
    </div>
  </div>`;
}

async function renderPages(search = "") {
  const query = search ? `?q=${encodeURIComponent(search)}` : "";
  const { pages } = await api(`/pages/${query}`);
  main.innerHTML = `<div class="page">
    ${pageHeader("Pages", "Manage, edit, publish, and audit CMS pages", `<button class="button" type="button" data-action="new-page">+ Create page</button>`)}
    <section class="card"><div class="card-header"><h2>All pages</h2><span class="status draft">${pages.length} pages</span></div>${pageTable(pages)}</section>
  </div>`;
}

function makeChecklist(existing = {}) {
  return checklistItems.map(([key, label]) => `<label class="check-row"><input type="checkbox" name="check-${key}" ${existing[key] ? "checked" : ""}><span>${escapeHtml(label)}</span></label>`).join("");
}

function renderEditorMarkup(page = null) {
  state.pageId = page?.id ?? null;
  const title = page?.title || "";
  const body = page?.body_html || "";
  return `<div class="page">
    ${pageHeader(page ? "Page editor" : "Create page", page ? `${page.status} · Updated ${dateLabel(page.updated_at)}` : "Add content, then run an accessibility audit",
      `<div><button class="button secondary" type="button" data-action="save-page">Save draft</button><button class="button" type="button" data-action="run-audit">Run audit</button></div>`)}
    <form id="pageForm">
      <div class="editor-layout">
        <section class="card"><div class="card-header"><h2>Page content</h2><span class="status ${page?.status || "draft"}">${page?.status || "draft"}</span></div>
          <div class="card-body">
            <div class="field"><label for="pageTitle">Page title</label><input class="title-input" id="pageTitle" maxlength="200" value="${escapeHtml(title)}" required></div>
            <div class="field"><label for="pageBody">HTML content</label><textarea class="rich-editor" id="pageBody" aria-describedby="bodyHint">${escapeHtml(body)}</textarea><small id="bodyHint">HTML is sanitized before storage. Audit results need human review.</small></div>
            <details class="checklist-panel"><summary>Keyboard navigation checklist</summary>${makeChecklist()}<p class="field-note">These checks are manual; the scanner cannot reliably test keyboard behavior from HTML alone.</p></details>
          </div>
        </section>
        <aside>
          <section class="card"><div class="card-header"><h2>Scan source and contrast</h2></div><div class="card-body">
            <div class="field"><label for="scanUrl">Optional public page URL</label><input id="scanUrl" type="url" placeholder="https://example.com/page"><small>Only public HTTP(S) addresses are accepted.</small></div>
            <div class="field"><label for="foreground">Text color</label><input id="foreground" value="#172235" pattern="#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?"></div>
            <div class="field"><label for="background">Background color</label><input id="background" value="#ffffff" pattern="#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?"></div>
            <label class="check-row"><input id="largeText" type="checkbox"><span>Large text (3:1 target)</span></label>
            <button class="button secondary" type="button" data-action="check-contrast" style="width:100%">Check contrast</button>
            <div id="contrastResult" role="status"></div>
          </div></section>
          <section class="card" style="margin-top:18px"><div class="card-header"><h2>Publish gate</h2></div><div class="card-body">
            <p><strong>Required score:</strong> <span id="minimumScoreLabel">80</span>/100</p><p style="color:var(--muted)">Publishing follows your saved audit rules.</p>
            <button class="button secondary" type="button" data-action="publish-page" style="width:100%" ${page ? "" : "disabled"}>Publish page</button>
          </div></section>
        </aside>
      </div>
      <section class="card live-audit-card" aria-labelledby="liveAuditTitle">
        <div class="card-header"><h2 id="liveAuditTitle">Live audit preview</h2><span class="status draft">Unsaved draft</span></div>
        <div class="card-body" id="liveAudit" role="status" aria-live="polite" aria-atomic="true"><p>Enter page content to see accessibility feedback here.</p></div>
      </section>
    </form>
  </div>`;
}

async function renderEditor(pageId = null) {
  const page = pageId ? (await api(`/pages/${pageId}/`)).page : null;
  main.innerHTML = renderEditorMarkup(page);
  if (page) state.pageId = page.id;
  try {
    const settings = await api("/settings");
    const label = document.getElementById("minimumScoreLabel");
    if (label) label.textContent = settings.minimum_score;
  } catch (error) {
    showToast(error.message);
  }
  scheduleLiveAudit();
}

function scheduleLiveAudit() {
  clearTimeout(liveAuditTimer);
  const requestId = ++liveAuditRequest;
  const html = document.getElementById("pageBody")?.value || "";
  const panel = document.getElementById("liveAudit");
  if (!panel) return;
  if (!html.trim()) {
    panel.innerHTML = "<p>Enter page content to see accessibility feedback here.</p>";
    return;
  }
  panel.innerHTML = "<p>Checking the current draft...</p>";
  liveAuditTimer = setTimeout(async () => {
    try {
      const result = await api("/audit/preview", { method: "POST", body: { html } });
      if (requestId !== liveAuditRequest) return;
      const findings = result.findings || [];
      const summary = result.summary || {};
      panel.innerHTML = `<p><strong>Draft score: ${result.score}/100</strong> · ${summary.violationsCount || 0} potential issue(s). This preview is not saved.</p>
        ${findings.length ? `<ul>${findings.slice(0, 5).map(finding => `<li><strong>${escapeHtml(finding.severity)}:</strong> ${escapeHtml(finding.title)} — ${escapeHtml(finding.recommendation)}</li>`).join("")}</ul>` : "<p>No automated findings. Manual checks are still recommended.</p>"}
        ${findings.length > 5 ? `<p>${findings.length - 5} more finding(s) will be available in the full audit report.</p>` : ""}`;
    } catch (error) {
      if (requestId === liveAuditRequest) panel.innerHTML = `<p role="alert">${escapeHtml(error.message)}</p>`;
    }
  }, 500);
}

async function savePage() {
  const title = document.getElementById("pageTitle").value.trim();
  const bodyHtml = document.getElementById("pageBody").value;
  if (!title) throw new Error("Enter a page title first.");
  let page;
  if (state.pageId) {
    page = (await api(`/pages/${state.pageId}/`, { method: "PATCH", body: { title, body_html: bodyHtml } })).page;
  } else {
    page = (await api("/pages/", { method: "POST", body: { title, body_html: bodyHtml } })).page;
  }
  state.pageId = page.id;
  return page;
}

function selectedChecklist() {
  return Object.fromEntries(checklistItems.map(([key]) => [
    key,
    document.querySelector(`[name="check-${key}"]`)?.checked || false,
  ]));
}

async function runAudit() {
  const url = document.getElementById("scanUrl").value.trim();
  let payload = {
    foreground: document.getElementById("foreground").value.trim(),
    background: document.getElementById("background").value.trim(),
    large_text: document.getElementById("largeText").checked,
    checklist: selectedChecklist(),
  };
  if (url) {
    payload.url = url;
    payload.title = document.getElementById("pageTitle").value.trim() || "URL audit";
  } else {
    const page = await savePage();
    payload.page_id = page.id;
  }
  const result = await api("/audit", { method: "POST", body: payload });
  state.pageId = result.page.id;
  state.auditId = result.audit.id;
  state.audit = result.audit;
  await renderReport();
}

async function renderReport(auditId = state.auditId) {
  if (!auditId) {
    const page = state.pageId ? (await api(`/pages/${state.pageId}/`)).page : null;
    if (page?.id) {
      const { audits } = await api(`/pages/${page.id}/audits`);
      auditId = audits[0]?.id;
    }
  }
  if (!auditId) {
    main.innerHTML = `<div class="page">${pageHeader("Audit report", "Run an audit to see accessibility findings")}<section class="card card-body"><p>No audit report is available yet.</p><button class="button" type="button" data-action="new-page">Start an audit</button></section></div>`;
    return;
  }
  const { audit } = await api(`/audits/${auditId}`);
  state.audit = audit;
  state.auditId = audit.id;
  state.pageId = audit.page_id;
  const findings = audit.findings || [];
  const summary = audit.summary || {};
  const statusText = audit.score >= 90 ? "Looking good" : audit.score >= 80 ? "Nearly there" : "Needs improvement";
  main.innerHTML = `<div class="page">
    ${pageHeader("Accessibility audit report", `Audited ${dateLabel(audit.created_at)}`,
      `<div><button class="button secondary" type="button" data-action="export-csv">Export CSV</button><button class="button" type="button" data-action="edit-page" data-id="${audit.page_id}">Back to editor</button></div>`)}
    <section class="card audit-summary"><div class="card-body score-panel"><div class="score-circle">${audit.score}</div><strong>${statusText}</strong></div>
      <div class="card-body summary-list">
        <div class="summary-stat"><strong style="color:#b33a3a">${summary.criticalCount || 0}</strong><span>Critical issues</span></div>
        <div class="summary-stat"><strong style="color:#9a6500">${summary.warningCount || 0}</strong><span>Warnings</span></div>
        <div class="summary-stat"><strong style="color:#245da8">${summary.passesCount || 0}</strong><span>Passed checks</span></div>
      </div>
    </section>
    ${audit.contrast?.ratio ? `<section class="card" style="margin-bottom:18px"><div class="card-body"><strong>Contrast check:</strong> ${escapeHtml(audit.contrast.foreground)} on ${escapeHtml(audit.contrast.background)} = ${audit.contrast.ratio}:1 · target ${audit.contrast.threshold}:1 · ${audit.contrast.passes ? "Pass" : "Needs improvement"}</div></section>` : ""}
    <section class="card"><div class="card-header"><h2>Findings</h2><span class="status draft">${findings.length} findings</span></div>
      <div class="card-body"><div class="filter-row" aria-label="Filter findings">
        ${["all", "critical", "warning", "info"].map(value => `<button class="filter-button ${state.filter === value ? "active" : ""}" type="button" data-filter="${value}">${value === "all" ? "All" : value}</button>`).join("")}
      </div><div class="issue-list">${findings.map(issueRow).join("") || `<div class="status published">No automated findings. Manual checks are still recommended.</div>`}</div>
      <h2 style="font-size:16px;margin-top:22px">Keyboard checklist status</h2><p class="field-note">This section records your manual review; it is not an automated result.</p><ul>${checklistItems.map(([key, label]) => `<li>${audit.checklist?.[key] ? "Complete" : "Needs review"} — ${escapeHtml(label)}</li>`).join("")}</ul>
      </div>
    </section>
  </div>`;
}

function issueRow(finding) {
  return `<article class="issue-row" data-severity="${escapeHtml(finding.severity)}">
    <span class="severity ${escapeHtml(finding.severity)}">${escapeHtml(finding.severity)}</span>
    <div><strong>${escapeHtml(finding.title)}</strong><p>${escapeHtml(finding.category)} · ${escapeHtml(finding.detail)}</p>
      <small>${escapeHtml(finding.wcag_reference)}${finding.fixed ? " · Fixed" : ""}</small></div>
    <button class="button secondary small" type="button" data-action="view-issue" data-id="${finding.id}">View issue</button>
  </article>`;
}

async function renderIssue(findingId) {
  const finding = state.audit?.findings.find(item => item.id === Number(findingId));
  if (!finding) throw new Error("That finding is no longer available. Open the report again.");
  const needsText = [
    "img-alt-missing", "img-alt-empty", "img-alt-suspicious", "img-alt-generic",
    "link-empty", "link-generic", "link-raw-url", "link-duplicate-label",
  ].includes(finding.rule_id);
  const supportsApply = needsText || ["heading-empty", "heading-level-skipped"].includes(finding.rule_id);
  const applyMarkup = finding.fixed
    ? `<p class="status published">Marked fixed. Run a fresh audit to verify the result.</p>`
    : supportsApply
      ? `<div class="apply-fix">
          ${needsText ? `<div class="field"><label for="fixText">${finding.rule_id.startsWith("img-alt-") ? "Descriptive alternative text" : "Descriptive link text"}</label><input id="fixText" maxlength="${finding.rule_id.startsWith("img-alt-") ? 500 : 300}" required></div>` : `<p>This structural change can be applied without guessing content.</p>`}
          <button class="button" type="button" data-action="apply-fix" data-id="${finding.id}">Apply fix to page</button>
        </div>`
      : "";
  main.innerHTML = `<div class="page">${pageHeader(finding.title, `${finding.category} · ${finding.severity} · ${finding.wcag_reference}`,
      `<button class="button secondary" type="button" data-view="report">Back to report</button>`)}
    <div class="detail-grid">
      <section class="card"><div class="card-header"><h2>Why this matters</h2></div><div class="card-body">
        <p>${escapeHtml(finding.detail)}</p><strong>Affected element</strong><pre class="code-example">${escapeHtml(finding.element || "Manual review item")}</pre>
        <p><strong>WCAG reference:</strong> ${escapeHtml(finding.wcag_reference)}</p>
      </div></section>
      <section class="card"><div class="card-header"><h2>How to fix it</h2></div><div class="card-body">
        <p>${escapeHtml(finding.recommendation)}</p>
        ${applyMarkup}
        <button class="button" type="button" data-action="mark-fixed" data-id="${finding.id}">${finding.fixed ? "Mark as open" : "Mark as fixed"}</button>
      </div></section>
    </div>
  </div>`;
}

async function renderHistory(pageId = state.pageId) {
  const { page, audits } = await api(`/pages/${pageId}/audits`);
  const maxScore = 100;
  main.innerHTML = `<div class="page">${pageHeader(`Audit history: ${page.title}`, "Score trend from saved audit runs",
      `<button class="button secondary" type="button" data-action="edit-page" data-id="${pageId}">Back to editor</button>`)}
    <section class="card"><div class="card-header"><h2>Accessibility score over time</h2><span class="status published">${audits.length} audits</span></div>
      <div class="card-body">${audits.length ? `<div class="chart" aria-label="Audit score history">${[...audits].reverse().map(audit => `<button class="chart-column chart-button" type="button" data-action="open-audit" data-id="${audit.id}" aria-label="Open audit score ${audit.score}">
        <strong>${audit.score}</strong><span class="chart-bar" style="height:${Math.max(4, audit.score / maxScore * 160)}px"></span><small>${escapeHtml(new Date(audit.created_at).toLocaleDateString())}</small></button>`).join("")}</div>` : `<p>No audit history yet.</p>`}
      </div></section>
    <section class="card" style="margin-top:18px"><div class="card-header"><h2>Previous reports</h2></div><div class="card-body">${audits.map(audit => `<div class="setting-row"><div><strong>${dateLabel(audit.created_at)}</strong><span>Score ${audit.score}/100</span></div><button class="button secondary small" data-action="open-audit" data-id="${audit.id}" type="button">View</button></div>`).join("") || "Run an audit to start tracking improvements."}</div></section>
  </div>`;
}

async function renderSettings() {
  const config = await api("/settings");
  const labels = {
    images: ["Missing alt text", "Flag images without alternative text"],
    headings: ["Heading hierarchy", "Detect skipped heading levels"],
    links: ["Link purpose", "Flag vague or empty link text"],
    contrast: ["Color contrast", "Check user-provided theme colors"],
    keyboard: ["Keyboard review", "Include manual keyboard checklist"],
  };
  main.innerHTML = `<div class="page">${pageHeader("Rules / settings", "Configure audit checks and publishing requirements")}
    <form id="settingsForm" class="settings-grid">
      <section class="card"><div class="card-header"><h2>Enabled checks</h2></div><div class="card-body">
        ${Object.entries(labels).map(([key, [title, text]]) => `<div class="setting-row"><div><strong>${title}</strong><span>${text}</span></div><button class="switch ${config.enabled_checks[key] ? "on" : ""}" type="button" role="switch" aria-checked="${Boolean(config.enabled_checks[key])}" aria-label="${title}" data-check="${key}"></button></div>`).join("")}
      </div></section>
      <section class="card"><div class="card-header"><h2>Publishing rules</h2></div><div class="card-body">
        <div class="field"><label for="minimumScore">Minimum accessibility score</label><input id="minimumScore" type="number" min="0" max="100" value="${config.minimum_score}"></div>
        ${switchMarkup("block_critical", "Block critical issues", "Prevent publishing pages with critical findings", config.block_critical)}
        ${switchMarkup("block_low_contrast", "Block low contrast", "Prevent publishing pages with contrast failures", config.block_low_contrast)}
        <button class="button" type="submit" style="width:100%">Save settings</button>
      </div></section>
    </form>
  </div>`;
}

function switchMarkup(key, title, text, enabled) {
  return `<div class="setting-row"><div><strong>${title}</strong><span>${text}</span></div><button class="switch ${enabled ? "on" : ""}" type="button" role="switch" aria-checked="${Boolean(enabled)}" aria-label="${title}" data-setting="${key}"></button></div>`;
}

function renderGuidelines() {
  const content = [
    ["Alternative text", "Describe the meaning or purpose of meaningful images. Decorative images can use empty alt text.", '<img src="campus.jpg" alt="Students walking across campus">'],
    ["Heading order", "Use a logical heading outline. Avoid skipping levels such as H2 directly to H4.", "H1 → H2 → H3"],
    ["Link text", "Make links meaningful out of context; avoid labels like “click here.”", '<a href="/apply">View application dates</a>'],
    ["Color contrast", "WCAG AA generally requires 4.5:1 for normal text and 3:1 for large text.", "Use the editor contrast checker"],
    ["Keyboard and focus", "Test Tab order, visible focus, and keyboard access manually.", "Automated HTML checks cannot confirm real keyboard usability"],
  ];
  main.innerHTML = `<div class="page">${pageHeader("Accessibility guidelines", "Plain-language help for the checks in this tool")}
    <div class="guideline-grid">${content.map(([title, text, example]) => `<section class="card guideline-card"><h2>${title}</h2><p>${text}</p><code>${escapeHtml(example)}</code></section>`).join("")}</div>
  </div>`;
}

function renderDemo() {
  main.innerHTML = `<div class="page">${pageHeader("Demo page", "Run a real audit on intentionally flawed sample HTML",
    `<button class="button" type="button" data-action="run-demo">Run demo audit</button>`)}
    <div class="demo-grid">
      <section class="card demo-panel bad-page"><h2>Before: inaccessible</h2><h4>Information</h4><p><a class="bad-link" href="#">Click here</a> for details.</p><img src="campus.jpg" style="width:100%;height:100px"></section>
      <section class="card demo-panel good-page"><h2>After: improved</h2><h3>Application information</h3><p><a class="good-link" href="/apply">View application dates</a></p><img src="campus.jpg" alt="Students walking on campus" style="width:100%;height:100px"></section>
    </div>
  </div>`;
}

async function renderPublic(pageId = state.pageId) {
  if (!pageId) throw new Error("Choose a page to preview.");
  const { page } = await api(`/pages/${pageId}/public`);
  main.innerHTML = `<div class="page">${pageHeader(`Public preview: ${page.title}`, "Published page view",
    `<button class="button secondary" type="button" data-action="edit-page" data-id="${page.id}">Back to editor</button>`)}
    <article class="public-page"><h1>${escapeHtml(page.title)}</h1><div class="sanitized-content">${page.body_html}</div></article>
  </div>`;
}

async function renderView(view) {
  const renderers = {
    dashboard: renderDashboard, pages: renderPages, editor: () => renderEditor(state.pageId),
    report: () => renderReport(), history: () => renderHistory(), guidelines: renderGuidelines,
    settings: renderSettings, demo: renderDemo, public: () => renderPublic(),
  };
  try {
    await (renderers[view] || renderDashboard)();
    document.querySelectorAll(".nav-item").forEach(element => element.classList.toggle("active", element.dataset.view === view));
    document.querySelector(".sidebar").classList.remove("open");
    document.getElementById("menuButton").setAttribute("aria-expanded", "false");
    main.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    showToast(error.message);
  }
}

async function exportCsv() {
  const response = await fetch(`/api/audits/${state.auditId}/export.csv`, { credentials: "same-origin" });
  if (!response.ok) {
    const result = await response.json();
    throw new Error(result.error || "Could not export this report.");
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = `accessibility-audit-${state.auditId}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

document.addEventListener("click", async event => {
  const viewButton = event.target.closest("[data-view]");
  if (viewButton) {
    await renderView(viewButton.dataset.view);
    return;
  }

  const filterButton = event.target.closest("[data-filter]");
  if (filterButton) {
    state.filter = filterButton.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach(button => button.classList.toggle("active", button === filterButton));
    document.querySelectorAll(".issue-row").forEach(row => row.hidden = state.filter !== "all" && row.dataset.severity !== state.filter);
    return;
  }

  const switchButton = event.target.closest(".switch");
  if (switchButton) {
    const enabled = switchButton.classList.toggle("on");
    switchButton.setAttribute("aria-checked", String(enabled));
    return;
  }

  const button = event.target.closest("[data-action]");
  if (!button) return;
  const id = button.dataset.id;
  try {
    switch (button.dataset.action) {
      case "new-page":
        state.pageId = null;
        await renderEditor();
        break;
      case "logout":
        await api("/auth/logout", { method: "POST", body: {} });
        setLayout(false);
        renderLoginMode("login");
        break;
      case "edit-page":
        state.pageId = Number(id);
        await renderEditor(state.pageId);
        break;
      case "page-report":
        state.pageId = Number(id);
        await renderEditor(state.pageId);
        showToast("Run the audit from the editor.");
        break;
      case "page-history":
        state.pageId = Number(id);
        await renderHistory(state.pageId);
        break;
      case "save-page":
        await savePage();
        showToast("Draft saved.");
        break;
      case "run-audit":
        await runAudit();
        break;
      case "publish-page": {
        const result = await api(`/pages/${state.pageId}/publish`, { method: "POST", body: {} });
        showToast(`Published: ${result.page.title}`);
        await renderEditor(state.pageId);
        break;
      }
      case "view-issue":
        await renderIssue(id);
        break;
      case "mark-fixed": {
        const finding = state.audit.findings.find(item => item.id === Number(id));
        await api(`/findings/${id}`, { method: "POST", body: { fixed: !finding.fixed } });
        state.audit = (await api(`/audits/${state.auditId}`)).audit;
        await renderIssue(id);
        showToast(finding.fixed ? "Finding reopened." : "Finding marked fixed.");
        break;
      }
      case "apply-fix": {
        const replacementText = document.getElementById("fixText")?.value || "";
        await api(`/findings/${id}/apply-fix`, { method: "POST", body: { replacement_text: replacementText } });
        state.audit = (await api(`/audits/${state.auditId}`)).audit;
        await renderIssue(id);
        showToast("Fix applied to page. Run a fresh audit to verify it.");
        break;
      }
      case "export-csv":
        await exportCsv();
        break;
      case "open-audit":
        await renderReport(Number(id));
        break;
      case "run-demo": {
        const result = await api("/audit", { method: "POST", body: {
          title: "Accessibility demo",
          rawHtml: '<h1>Demo</h1><h4>Skipped heading</h4><a href="/info">Click here</a><img src="sample.jpg">',
        } });
        state.pageId = result.page.id;
        state.auditId = result.audit.id;
        state.audit = result.audit;
        await renderReport();
        break;
      }
      case "check-contrast": {
        const result = await api("/contrast", { method: "POST", body: {
          foreground: document.getElementById("foreground").value,
          background: document.getElementById("background").value,
          large_text: document.getElementById("largeText").checked,
        } });
        document.getElementById("contrastResult").textContent = `${result.ratio}:1 — ${result.passes ? "passes" : "below"} ${result.threshold}:1 target`;
        break;
      }
      default:
        break;
    }
  } catch (error) {
    showToast(error.message);
  }
});

document.getElementById("menuButton").addEventListener("click", event => {
  const sidebar = document.querySelector(".sidebar");
  sidebar.classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(sidebar.classList.contains("open")));
});

document.getElementById("globalSearch").addEventListener("keydown", async event => {
  if (event.key === "Enter") {
    event.preventDefault();
    try { await renderPages(event.currentTarget.value.trim()); }
    catch (error) { showToast(error.message); }
  }
});

document.addEventListener("submit", async event => {
  if (event.target.id === "authForm") {
    event.preventDefault();
    const data = new FormData(event.target);
    const endpoint = state.authMode === "register" ? "/auth/register" : "/auth/login";
    try {
      await api(endpoint, { method: "POST", body: { email: data.get("email"), password: data.get("password") } });
      setLayout(true);
      await renderView("dashboard");
    } catch (error) {
      renderLoginMode(state.authMode, error.message);
    }
  }
  if (event.target.id === "settingsForm") {
    event.preventDefault();
    const switches = [...event.target.querySelectorAll(".switch")];
    const enabledChecks = Object.fromEntries(switches.filter(item => item.dataset.check).map(item => [item.dataset.check, item.classList.contains("on")]));
    const settings = {
      minimum_score: Number(document.getElementById("minimumScore").value),
      enabled_checks: enabledChecks,
      block_critical: switches.find(item => item.dataset.setting === "block_critical").classList.contains("on"),
      block_low_contrast: switches.find(item => item.dataset.setting === "block_low_contrast").classList.contains("on"),
    };
    try {
      await api("/settings", { method: "POST", body: settings });
      showToast("Accessibility settings saved.");
    } catch (error) { showToast(error.message); }
  }
});

document.addEventListener("input", event => {
  if (event.target.id === "pageBody") scheduleLiveAudit();
});

document.addEventListener("click", event => {
  if (event.target.id === "toggleAuth") {
    renderLoginMode(state.authMode === "login" ? "register" : "login");
  }
});

async function start() {
  try {
    const session = await api("/auth/me");
    if (session.authenticated) {
      setLayout(true);
      await renderView("dashboard");
    } else {
      renderLoginMode("login");
    }
  } catch {
    renderLoginMode("login");
  }
}

start();
