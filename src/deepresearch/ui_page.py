INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Deep Research Workbench</title>
  <style>
    :root {
      --bg: #f3efe5;
      --bg-accent: #e5dcc8;
      --panel: rgba(255, 252, 246, 0.92);
      --panel-strong: #fffaf0;
      --line: rgba(63, 52, 41, 0.14);
      --ink: #241d17;
      --ink-soft: #65584d;
      --brand: #1d6b57;
      --brand-strong: #0e4d3f;
      --warm: #b0693f;
      --danger: #8b3a2d;
      --shadow: 0 18px 50px rgba(61, 44, 20, 0.12);
      --radius-lg: 22px;
      --radius-md: 16px;
      --radius-sm: 12px;
      --font-sans: "IBM Plex Sans", "Segoe UI", sans-serif;
      --font-serif: "Iowan Old Style", "Palatino Linotype", serif;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      color: var(--ink);
      font-family: var(--font-sans);
      background:
        radial-gradient(circle at top left, rgba(255,255,255,0.6), transparent 34%),
        radial-gradient(circle at right, rgba(29,107,87,0.08), transparent 26%),
        linear-gradient(160deg, var(--bg) 0%, #f7f3eb 52%, var(--bg-accent) 100%);
      min-height: 100vh;
    }

    .shell {
      display: grid;
      grid-template-columns: 320px minmax(0, 1fr);
      min-height: 100vh;
    }

    .sidebar {
      border-right: 1px solid var(--line);
      padding: 22px 18px;
      background: rgba(255, 248, 238, 0.78);
      backdrop-filter: blur(18px);
    }

    .brand {
      padding: 12px 12px 16px;
      border-radius: var(--radius-md);
      background: linear-gradient(145deg, rgba(255,255,255,0.85), rgba(255,249,240,0.68));
      box-shadow: var(--shadow);
      margin-bottom: 18px;
    }

    .brand h1 {
      margin: 0 0 8px;
      font-family: var(--font-serif);
      font-size: 1.5rem;
      line-height: 1.1;
    }

    .brand p, .muted { color: var(--ink-soft); }
    .brand p { margin: 0; font-size: 0.95rem; }

    .sidebar-actions {
      display: flex;
      gap: 10px;
      margin-bottom: 18px;
    }

    button, select, textarea, input {
      font: inherit;
    }

    button {
      border: 0;
      border-radius: 999px;
      padding: 10px 16px;
      cursor: pointer;
      transition: transform 120ms ease, opacity 120ms ease, background 120ms ease;
    }

    button:hover { transform: translateY(-1px); }
    button:disabled { opacity: 0.6; cursor: wait; transform: none; }

    .btn-primary {
      background: linear-gradient(135deg, var(--brand), var(--brand-strong));
      color: white;
      box-shadow: 0 10px 25px rgba(29, 107, 87, 0.22);
    }

    .btn-secondary {
      background: rgba(255,255,255,0.78);
      color: var(--ink);
      border: 1px solid var(--line);
    }

    .session-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .session-item {
      padding: 14px 14px 13px;
      border: 1px solid transparent;
      border-radius: var(--radius-md);
      background: rgba(255,255,255,0.68);
      cursor: pointer;
      transition: border-color 120ms ease, background 120ms ease, transform 120ms ease;
    }

    .session-item:hover {
      border-color: rgba(29,107,87,0.18);
      background: rgba(255,255,255,0.88);
      transform: translateY(-1px);
    }

    .session-item.active {
      border-color: rgba(29,107,87,0.34);
      background: rgba(255,253,248,0.95);
      box-shadow: 0 12px 24px rgba(61, 44, 20, 0.08);
    }

    .session-item strong {
      display: block;
      font-size: 0.95rem;
      margin-bottom: 6px;
    }

    .workspace {
      padding: 26px;
    }

    .hero {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      margin-bottom: 18px;
    }

    .hero h2 {
      margin: 0 0 8px;
      font-family: var(--font-serif);
      font-size: clamp(1.75rem, 4vw, 2.4rem);
      line-height: 1.05;
    }

    .status-pill {
      min-width: 160px;
      padding: 12px 14px;
      border-radius: 999px;
      background: rgba(255,255,255,0.88);
      border: 1px solid var(--line);
      color: var(--ink-soft);
      text-align: center;
      font-size: 0.92rem;
    }

    .status-pill.live {
      color: var(--brand-strong);
      border-color: rgba(29,107,87,0.24);
      background: rgba(240, 252, 247, 0.9);
    }

    .grid {
      display: grid;
      grid-template-columns: minmax(0, 1.3fr) minmax(320px, 0.9fr);
      gap: 18px;
    }

    .panel {
      border: 1px solid var(--line);
      border-radius: var(--radius-lg);
      background: var(--panel);
      box-shadow: var(--shadow);
      overflow: hidden;
    }

    .panel-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 18px 20px 0;
    }

    .panel-head h3 {
      margin: 0;
      font-size: 1rem;
      letter-spacing: 0.01em;
    }

    .panel-body {
      padding: 18px 20px 20px;
    }

    .stack {
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    label {
      display: block;
      font-size: 0.92rem;
      font-weight: 600;
      margin-bottom: 8px;
    }

    textarea, select {
      width: 100%;
      border: 1px solid rgba(63, 52, 41, 0.16);
      border-radius: var(--radius-sm);
      background: rgba(255,255,255,0.86);
      padding: 13px 14px;
      color: var(--ink);
      resize: vertical;
    }

    textarea {
      min-height: 124px;
      line-height: 1.5;
    }

    .composer-actions {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      flex-wrap: wrap;
    }

    .checkbox-row {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: var(--ink-soft);
      font-size: 0.92rem;
    }

    .checkbox-row input {
      width: 16px;
      height: 16px;
      accent-color: var(--brand);
    }

    .thread {
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-height: 300px;
    }

    .empty-state {
      padding: 32px;
      border-radius: var(--radius-md);
      border: 1px dashed rgba(63, 52, 41, 0.18);
      background: rgba(255,255,255,0.48);
      color: var(--ink-soft);
    }

    .bubble {
      padding: 16px 18px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.82);
    }

    .bubble.user {
      background: linear-gradient(135deg, rgba(29,107,87,0.1), rgba(29,107,87,0.06));
      border-color: rgba(29,107,87,0.18);
    }

    .bubble header {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: baseline;
      margin-bottom: 10px;
    }

    .bubble header strong {
      font-size: 0.96rem;
    }

    .bubble header span {
      color: var(--ink-soft);
      font-size: 0.85rem;
    }

    .bubble p {
      margin: 0;
      line-height: 1.65;
      white-space: pre-wrap;
    }

    .report-card {
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .report-block {
      padding: 16px 16px 14px;
      border-radius: var(--radius-md);
      background: rgba(255,255,255,0.66);
      border: 1px solid rgba(63, 52, 41, 0.12);
    }

    .report-block h4 {
      margin: 0 0 10px;
      font-size: 0.95rem;
      color: var(--ink-soft);
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }

    .report-block p, .report-block li {
      margin: 0;
      line-height: 1.65;
    }

    .report-block ul {
      margin: 0;
      padding-left: 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .source-list {
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .source-card {
      padding: 14px;
      border-radius: var(--radius-md);
      background: rgba(255,255,255,0.74);
      border: 1px solid rgba(63, 52, 41, 0.12);
    }

    .source-card a {
      color: var(--brand-strong);
      text-decoration: none;
    }

    .source-card a:hover { text-decoration: underline; }

    .tiny {
      font-size: 0.84rem;
      color: var(--ink-soft);
    }

    .error {
      color: var(--danger);
      white-space: pre-wrap;
    }

    @media (max-width: 1100px) {
      .shell { grid-template-columns: 1fr; }
      .sidebar { border-right: 0; border-bottom: 1px solid var(--line); }
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <h1 id="app-title">Deep Research Workbench</h1>
        <p id="app-subtitle">Plan, gather evidence, reconcile conflicts, and keep a working research thread.</p>
      </div>
      <div class="sidebar-actions">
        <button class="btn-primary" id="new-session-btn">New Thread</button>
        <button class="btn-secondary" id="refresh-sessions-btn">Refresh</button>
      </div>
      <div class="session-list" id="session-list"></div>
    </aside>

    <main class="workspace">
      <div class="hero">
        <div>
          <h2>Research Like A Workbench, Not A One-Shot Prompt</h2>
          <p class="muted">Keep context across turns, switch models per question, and inspect the evidence-backed synthesis in one place.</p>
        </div>
        <div class="status-pill" id="status-pill">Idle</div>
      </div>

      <div class="grid">
        <section class="panel">
          <div class="panel-head">
            <h3>Research Thread</h3>
            <span class="tiny" id="thread-meta">No session selected</span>
          </div>
          <div class="panel-body">
            <div class="stack">
              <div>
                <label for="model-select">Model</label>
                <select id="model-select"></select>
              </div>
              <div>
                <label for="question-input">Question</label>
                <textarea id="question-input" placeholder="Ask a research question that deserves decomposition, evidence gathering, and citation-backed synthesis."></textarea>
              </div>
              <div>
                <label for="context-input">Context Or Constraints</label>
                <textarea id="context-input" placeholder="Optional: product context, thesis you want stress-tested, constraints, prior assumptions, or scope guidance."></textarea>
              </div>
              <div class="composer-actions">
                <label class="checkbox-row"><input id="context-toggle" type="checkbox" checked> Include prior thread context</label>
                <button class="btn-primary" id="run-btn">Run Deep Research</button>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <h3>Latest Report</h3>
            <span class="tiny" id="latest-model">No model used yet</span>
          </div>
          <div class="panel-body">
            <div id="report-root" class="empty-state">Run a question to see the executive summary, answer, findings, uncertainty, and sources.</div>
          </div>
        </section>
      </div>

      <section class="panel" style="margin-top: 18px;">
        <div class="panel-head">
          <h3>Conversation</h3>
          <span class="tiny">Questions and research outputs stay threaded together in memory while this server is running.</span>
        </div>
        <div class="panel-body">
          <div id="thread-root" class="thread">
            <div class="empty-state">Start a new thread or select an existing one from the sidebar.</div>
          </div>
        </div>
      </section>
    </main>
  </div>

  <script>
    const state = {
      sessions: [],
      currentSessionId: null,
      currentSession: null,
      models: [],
      busy: false,
      ui: null,
    };

    const els = {
      sessionList: document.getElementById("session-list"),
      newSessionBtn: document.getElementById("new-session-btn"),
      refreshSessionsBtn: document.getElementById("refresh-sessions-btn"),
      modelSelect: document.getElementById("model-select"),
      questionInput: document.getElementById("question-input"),
      contextInput: document.getElementById("context-input"),
      contextToggle: document.getElementById("context-toggle"),
      runBtn: document.getElementById("run-btn"),
      statusPill: document.getElementById("status-pill"),
      reportRoot: document.getElementById("report-root"),
      threadRoot: document.getElementById("thread-root"),
      threadMeta: document.getElementById("thread-meta"),
      latestModel: document.getElementById("latest-model"),
      appTitle: document.getElementById("app-title"),
      appSubtitle: document.getElementById("app-subtitle"),
    };

    function setBusy(value, message) {
      state.busy = value;
      els.runBtn.disabled = value;
      els.newSessionBtn.disabled = value;
      els.refreshSessionsBtn.disabled = value;
      els.statusPill.textContent = message;
      els.statusPill.classList.toggle("live", value);
    }

    function escapeHtml(value) {
      return value
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }

    function renderText(value) {
      return escapeHtml(value || "").replaceAll("\\n", "<br>");
    }

    async function fetchJson(url, options) {
      const response = await fetch(url, options);
      const text = await response.text();
      let payload = {};
      if (text) {
        try {
          payload = JSON.parse(text);
        } catch {
          payload = { detail: text };
        }
      }
      if (!response.ok) {
        throw new Error(payload.detail || payload.message || text || "Request failed");
      }
      return payload;
    }

    function renderModels() {
      els.modelSelect.innerHTML = "";
      for (const model of state.models) {
        const option = document.createElement("option");
        option.value = model.id;
        option.textContent = `${model.label} · ${model.model}`;
        els.modelSelect.appendChild(option);
      }
    }

    function renderSessions() {
      els.sessionList.innerHTML = "";
      if (!state.sessions.length) {
        els.sessionList.innerHTML = '<div class="empty-state">No threads yet. Start one and the sidebar will keep your research history here.</div>';
        return;
      }
      for (const session of state.sessions) {
        const item = document.createElement("button");
        item.type = "button";
        item.className = "session-item" + (session.session_id === state.currentSessionId ? " active" : "");
        item.innerHTML = `
          <strong>${escapeHtml(session.title)}</strong>
          <div class="tiny">${session.turn_count} turn${session.turn_count === 1 ? "" : "s"}</div>
          <div class="tiny">${escapeHtml(session.last_question || "No question yet")}</div>
        `;
        item.addEventListener("click", () => loadSession(session.session_id));
        els.sessionList.appendChild(item);
      }
    }

    function renderThread() {
      const session = state.currentSession;
      if (!session || !session.turns.length) {
        els.threadRoot.innerHTML = '<div class="empty-state">Start a new thread or select an existing one from the sidebar.</div>';
        els.threadMeta.textContent = session ? "Thread is empty" : "No session selected";
        return;
      }
      els.threadMeta.textContent = `${session.turns.length} turn${session.turns.length === 1 ? "" : "s"} in this thread`;
      els.threadRoot.innerHTML = session.turns.map((turn) => `
        <div class="bubble user">
          <header>
            <strong>User Question</strong>
            <span>${new Date(turn.created_at).toLocaleString()}</span>
          </header>
          <p>${renderText(turn.question)}</p>
          ${turn.context ? `<p class="tiny" style="margin-top: 10px;">Context: ${renderText(turn.context)}</p>` : ""}
        </div>
        <div class="bubble">
          <header>
            <strong>Deep Research</strong>
            <span>${escapeHtml(turn.model_id)}</span>
          </header>
          <p>${renderText(turn.report.synthesis.executive_summary)}</p>
        </div>
      `).join("");
    }

    function renderReport(report, modelId) {
      if (!report) {
        els.reportRoot.className = "empty-state";
        els.reportRoot.textContent = "Run a question to see the executive summary, answer, findings, uncertainty, and sources.";
        els.latestModel.textContent = "No model used yet";
        return;
      }
      els.latestModel.textContent = `Latest model: ${modelId}`;
      const findings = report.synthesis.key_findings.length
        ? `<ul>${report.synthesis.key_findings.map((item) => `<li>${renderText(item.statement)} <span class="tiny">${escapeHtml((item.citations || []).join(", "))}</span></li>`).join("")}</ul>`
        : '<p class="tiny">No structured key findings were returned.</p>';
      const conflicts = report.synthesis.conflicts.length
        ? `<ul>${report.synthesis.conflicts.map((item) => `<li><strong>${renderText(item.topic)}</strong><br>${renderText(item.description)}<br><span class="tiny">${renderText(item.likely_explanation)}</span></li>`).join("")}</ul>`
        : '<p class="tiny">No material conflicts were identified in the selected sources.</p>';
      const uncertainty = report.synthesis.uncertainty.length
        ? `<ul>${report.synthesis.uncertainty.map((item) => `<li><strong>${renderText(item.issue)}</strong><br>${renderText(item.impact)}</li>`).join("")}</ul>`
        : '<p class="tiny">No major unresolved uncertainty was flagged.</p>';
      const sources = report.sources.length
        ? `<div class="source-list">${report.sources.map((source) => `
            <div class="source-card">
              <div><strong>[${escapeHtml(source.source_id)}]</strong> ${escapeHtml(source.title)}</div>
              <div class="tiny">${escapeHtml(source.domain)} · usefulness ${Number(source.usefulness_score).toFixed(2)} · reliability ${Number(source.reliability_score).toFixed(2)}</div>
              <div style="margin-top: 8px;">${renderText(source.summary || "")}</div>
              <div class="tiny" style="margin-top: 8px;"><a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">Open source</a></div>
            </div>
          `).join("")}</div>`
        : '<p class="tiny">No sources were available.</p>';

      els.reportRoot.className = "report-card";
      els.reportRoot.innerHTML = `
        <div class="report-block">
          <h4>Executive Summary</h4>
          <p>${renderText(report.synthesis.executive_summary)}</p>
        </div>
        <div class="report-block">
          <h4>Answer</h4>
          <p>${renderText(report.synthesis.answer_markdown)}</p>
        </div>
        <div class="report-block">
          <h4>Key Findings</h4>
          ${findings}
        </div>
        <div class="report-block">
          <h4>Conflicts</h4>
          ${conflicts}
        </div>
        <div class="report-block">
          <h4>Uncertainty</h4>
          ${uncertainty}
        </div>
        <div class="report-block">
          <h4>Sources</h4>
          ${sources}
        </div>
      `;
    }

    async function refreshSessions() {
      state.sessions = await fetchJson("/api/sessions");
      renderSessions();
    }

    async function loadSession(sessionId) {
      state.currentSession = await fetchJson(`/api/sessions/${sessionId}`);
      state.currentSessionId = state.currentSession.session_id;
      renderSessions();
      renderThread();
      const latestTurn = state.currentSession.turns[state.currentSession.turns.length - 1];
      renderReport(latestTurn ? latestTurn.report : null, latestTurn ? latestTurn.model_id : null);
    }

    async function createSession() {
      const session = await fetchJson("/api/sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      await refreshSessions();
      await loadSession(session.session_id);
    }

    async function runResearch() {
      const question = els.questionInput.value.trim();
      if (question.length < 5) {
        setBusy(false, "Question too short");
        return;
      }
      setBusy(true, "Researching...");
      try {
        const payload = {
          question,
          context: els.contextInput.value.trim(),
          session_id: state.currentSessionId,
          model_id: els.modelSelect.value,
          use_session_context: els.contextToggle.checked,
        };
        const response = await fetchJson("/api/research", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        state.currentSession = response.session;
        state.currentSessionId = response.session.session_id;
        els.questionInput.value = "";
        renderReport(response.report, response.turn.model_id);
        renderThread();
        await refreshSessions();
        setBusy(false, "Ready");
      } catch (error) {
        els.reportRoot.className = "report-card";
        els.reportRoot.innerHTML = `<div class="report-block"><h4>Request Failed</h4><p class="error">${renderText(error.message || String(error))}</p></div>`;
        setBusy(false, "Request failed");
      }
    }

    async function boot() {
      setBusy(true, "Loading...");
      try {
        const bootstrap = await fetchJson("/api/bootstrap");
        state.models = bootstrap.models;
        state.sessions = bootstrap.sessions;
        state.ui = bootstrap.ui;
        els.appTitle.textContent = bootstrap.ui.title;
        els.appSubtitle.textContent = bootstrap.ui.subtitle;
        renderModels();
        renderSessions();
        if (bootstrap.sessions.length) {
          await loadSession(bootstrap.sessions[0].session_id);
        } else {
          renderThread();
          renderReport(null, null);
        }
        setBusy(false, "Ready");
      } catch (error) {
        els.reportRoot.className = "report-card";
        els.reportRoot.innerHTML = `<div class="report-block"><h4>Startup Failed</h4><p class="error">${renderText(error.message || String(error))}</p></div>`;
        setBusy(false, "Startup failed");
      }
    }

    els.newSessionBtn.addEventListener("click", createSession);
    els.refreshSessionsBtn.addEventListener("click", refreshSessions);
    els.runBtn.addEventListener("click", runResearch);

    boot();
  </script>
</body>
</html>
"""
