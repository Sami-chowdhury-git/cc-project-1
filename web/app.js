/* Frontend controller for the 6-Phase C / C++ / Java Compiler IDE */

const PHASE_FILES = {
  1: "compiler/phase1_lexer.l  (Flex)  |  phase1_lexer.py",
  2: "compiler/phase2_parser.y  (Bison)  |  phase2_parser.py",
  3: "compiler/phase3_semantic.py",
  4: "compiler/phase4_icg.py",
  5: "compiler/phase5_optimizer.py",
  6: "compiler/phase6_codegen.py",
};

const FILE_EXT_BY_LANG = {
  c: "main.c",
  cpp: "main.cpp",
  java: "Main.java",
};

const state = {
  language: "c",
  samples: {},
  activePhase: 1,
  lastResult: null,
  tokenFilter: "",
  astViewMode: "tree", // "tree" | "raw"
  icgViewMode: "tac",  // "tac" | "quads"
  showBuiltins: false,
};

const els = {
  langBtns: document.querySelectorAll(".lang-btn"),
  sampleSelect: document.getElementById("sampleSelect"),
  backendSelect: document.getElementById("backendSelect"),
  runBtn: document.getElementById("runBtn"),
  analyzeBtn: document.getElementById("analyzeBtn"),
  fileBadge: document.getElementById("fileBadge"),
  codeEditor: document.getElementById("codeEditor"),
  lineNumbers: document.getElementById("lineNumbers"),
  cursorPos: document.getElementById("cursorPos"),
  fileInput: document.getElementById("fileInput"),
  clearCodeBtn: document.getElementById("clearCodeBtn"),
  stdinBox: document.getElementById("stdinBox"),
  clearInputBtn: document.getElementById("clearInputBtn"),
  inputHintBadge: document.getElementById("inputHintBadge"),
  outputBox: document.getElementById("outputBox"),
  outputStatusBadge: document.getElementById("outputStatusBadge"),
  timingMeta: document.getElementById("timingMeta"),
  clearOutputBtn: document.getElementById("clearOutputBtn"),
  phaseTabs: document.querySelectorAll(".phase-tab"),
  phaseFileLabel: document.getElementById("phaseFileLabel"),
  phaseStatsText: document.getElementById("phaseStatsText"),
  phaseContent: document.getElementById("phaseContent"),
};

// ------------------------------------------------------------------
// Initialization & Samples
// ------------------------------------------------------------------
async function init() {
  try {
    const res = await fetch("/api/samples");
    const data = await res.json();
    state.samples = data.samples || {};
    loadLanguage("c", true);
  } catch (err) {
    els.outputBox.textContent = "Failed to load compiler samples: " + err.message;
  }
}

function loadLanguage(lang, loadFirstSample = true) {
  state.language = lang;
  els.langBtns.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === lang);
  });
  els.fileBadge.textContent = FILE_EXT_BY_LANG[lang] || "main.c";

  const langSamples = state.samples[lang] || {};
  els.sampleSelect.innerHTML = "";
  Object.entries(langSamples).forEach(([key, sample]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = sample.title;
    els.sampleSelect.appendChild(opt);
  });

  if (loadFirstSample) {
    const firstKey = Object.keys(langSamples)[0];
    if (firstKey) {
      applySample(langSamples[firstKey]);
    }
  }
}

function applySample(sample) {
  els.codeEditor.value = sample.code || "";
  els.stdinBox.value = sample.stdin || "";
  updateLineNumbers();
  updateInputHint();
}

// ------------------------------------------------------------------
// Editor helpers
// ------------------------------------------------------------------
function updateLineNumbers() {
  const lines = els.codeEditor.value.split("\n").length;
  let buf = "";
  for (let i = 1; i <= lines; i++) {
    buf += i + (i < lines ? "\n" : "");
  }
  els.lineNumbers.textContent = buf;
  els.lineNumbers.scrollTop = els.codeEditor.scrollTop;
}

function updateCursorPosition() {
  const pos = els.codeEditor.selectionStart || 0;
  const textUpTo = els.codeEditor.value.slice(0, pos);
  const lines = textUpTo.split("\n");
  els.cursorPos.textContent = `Ln ${lines.length}, Col ${lines[lines.length - 1].length + 1}`;
}

function updateInputHint() {
  const src = els.codeEditor.value;
  const expects = /\b(scanf|fscanf|gets|fgets|getchar|cin\s*>>|getline|Scanner|nextInt|nextDouble|nextLine|next\s*\()/.test(src);
  if (expects) {
    els.inputHintBadge.textContent = "Input Expected";
    els.inputHintBadge.className = "pill pill-warn";
  } else {
    els.inputHintBadge.textContent = "Optional stdin";
    els.inputHintBadge.className = "pill pill-neutral";
  }
}

els.codeEditor.addEventListener("input", () => {
  updateLineNumbers();
  updateCursorPosition();
  updateInputHint();
});

els.codeEditor.addEventListener("scroll", () => {
  els.lineNumbers.scrollTop = els.codeEditor.scrollTop;
});

els.codeEditor.addEventListener("click", updateCursorPosition);
els.codeEditor.addEventListener("keyup", updateCursorPosition);

els.codeEditor.addEventListener("keydown", (e) => {
  if (e.key === "Tab") {
    e.preventDefault();
    const start = els.codeEditor.selectionStart;
    const end = els.codeEditor.selectionEnd;
    const val = els.codeEditor.value;
    els.codeEditor.value = val.slice(0, start) + "    " + val.slice(end);
    els.codeEditor.selectionStart = els.codeEditor.selectionEnd = start + 4;
    updateLineNumbers();
  } else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    compileCode(true);
  }
});

els.langBtns.forEach((btn) => {
  btn.addEventListener("click", () => loadLanguage(btn.dataset.lang, true));
});

els.sampleSelect.addEventListener("change", () => {
  const key = els.sampleSelect.value;
  const sample = (state.samples[state.language] || {})[key];
  if (sample) applySample(sample);
});

els.fileInput.addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const ext = file.name.split(".").pop().toLowerCase();
  if (ext === "c") loadLanguage("c", false);
  else if (["cpp", "cc", "cxx", "hpp"].includes(ext)) loadLanguage("cpp", false);
  else if (ext === "java") loadLanguage("java", false);
  els.fileBadge.textContent = file.name;
  const reader = new FileReader();
  reader.onload = () => {
    els.codeEditor.value = reader.result || "";
    updateLineNumbers();
    updateInputHint();
  };
  reader.readAsText(file);
  e.target.value = "";
});

els.clearCodeBtn.addEventListener("click", () => {
  els.codeEditor.value = "";
  updateLineNumbers();
  updateInputHint();
});

els.clearInputBtn.addEventListener("click", () => {
  els.stdinBox.value = "";
});

els.clearOutputBtn.addEventListener("click", () => {
  els.outputBox.textContent = "";
  els.outputBox.className = "output-box";
  els.outputStatusBadge.textContent = "Ready";
  els.outputStatusBadge.className = "pill pill-neutral";
  els.timingMeta.textContent = "";
});

els.runBtn.addEventListener("click", () => compileCode(true));
els.analyzeBtn.addEventListener("click", () => compileCode(false));

els.phaseTabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    state.activePhase = Number(tab.dataset.phase);
    els.phaseTabs.forEach((t) => t.classList.toggle("active", Number(t.dataset.phase) === state.activePhase));
    renderActivePhase();
  });
});

// ------------------------------------------------------------------
// Compile & Run API Call
// ------------------------------------------------------------------
async function compileCode(execute) {
  const source = els.codeEditor.value;
  if (!source.trim()) {
    els.outputBox.textContent = "Please enter some source code before compiling.";
    els.outputBox.className = "output-box error-output";
    return;
  }

  els.runBtn.disabled = true;
  els.analyzeBtn.disabled = true;
  els.outputStatusBadge.textContent = execute ? "Compiling & Running..." : "Analyzing...";
  els.outputStatusBadge.className = "pill pill-warn";

  try {
    const res = await fetch("/api/compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        language: state.language,
        source,
        stdin: els.stdinBox.value,
        backend: els.backendSelect.value,
        execute,
      }),
    });
    const data = await res.json();
    state.lastResult = data;
    updatePhaseIndicators(data);
    renderOutputBox(data, execute);
    // If failed at an earlier phase, jump directly to that failed phase tab
    if (!data.success && data.failed_phase) {
      const m = data.failed_phase.match(/Phase (\d+)/);
      if (m) {
        state.activePhase = Number(m[1]);
        els.phaseTabs.forEach((t) => t.classList.toggle("active", Number(t.dataset.phase) === state.activePhase));
      }
    }
    renderActivePhase();
  } catch (err) {
    els.outputBox.textContent =
      "Server error: " + err.message + "\n\nMake sure the compiler server is running:\n  python main.py --port 8765";
    els.outputBox.className = "output-box error-output";
    els.outputStatusBadge.textContent = "Server Offline";
    els.outputStatusBadge.className = "pill pill-err";
    els.timingMeta.textContent = "";
  } finally {
    els.runBtn.disabled = false;
    els.analyzeBtn.disabled = false;
  }
}

function updatePhaseIndicators(data) {
  const map = {
    1: data.phase1_lexical,
    2: data.phase2_syntax,
    3: data.phase3_semantic,
    4: data.phase4_icg,
    5: data.phase5_optimization,
    6: data.phase6_codegen,
  };
  for (let p = 1; p <= 6; p++) {
    const dot = document.getElementById(`dot-${p}`);
    const obj = map[p];
    if (!obj) {
      dot.className = "phase-dot skip";
    } else if (obj.success) {
      dot.className = "phase-dot ok";
    } else {
      dot.className = "phase-dot err";
    }
  }
}

function renderOutputBox(data, executed) {
  els.timingMeta.textContent = "";
  if (!data.success) {
    const errs = (data.diagnostics || [])
      .filter((d) => d.severity === "error")
      .map((d) => {
        const loc = d.line ? ` (Line ${d.line}, Col ${d.column})` : "";
        return `[${d.phase}] ERROR${loc}: ${d.message}`;
      });
    const p6 = data.phase6_codegen;
    let extra = "";
    if (p6 && p6.compile_stderr) extra += "\n--- Native Compiler stderr ---\n" + p6.compile_stderr;
    if (p6 && p6.program_stderr) extra += "\n--- Program stderr ---\n" + p6.program_stderr;
    els.outputBox.textContent = (errs.join("\n") + extra).trim() || "Compilation failed.";
    els.outputBox.className = "output-box error-output";
    els.outputStatusBadge.textContent = data.failed_phase || "Failed";
    els.outputStatusBadge.className = "pill pill-err";
    return;
  }

  const p6 = data.phase6_codegen;
  if (!executed) {
    els.outputBox.textContent =
      "All 6 compiler phases succeeded.\n" +
      "Inspect Phases 1-6 on the right panel, or click 'Compile & Run' to execute.";
    els.outputBox.className = "output-box";
    els.outputStatusBadge.textContent = "Analyzed OK";
    els.outputStatusBadge.className = "pill pill-ok";
    return;
  }

  let outText = p6.program_stdout || "";
  if (p6.program_stderr) {
    outText += (outText ? "\n" : "") + "[stderr]\n" + p6.program_stderr;
  }
  if (!outText) {
    outText = `(Program finished with exit code ${p6.exit_code ?? 0} and produced no stdout output)`;
  }
  els.outputBox.textContent = outText;
  els.outputBox.className = p6.exit_code === 0 ? "output-box" : "output-box error-output";
  els.outputStatusBadge.textContent = `Exit ${p6.exit_code ?? 0}`;
  els.outputStatusBadge.className = p6.exit_code === 0 ? "pill pill-ok" : "pill pill-warn";
  const parts = [];
  if (p6.compile_time_ms) parts.push(`Compile ${Math.round(p6.compile_time_ms)}ms`);
  if (p6.run_time_ms !== undefined) parts.push(`Run ${Math.round(p6.run_time_ms)}ms`);
  els.timingMeta.textContent = parts.join(" · ");
}

// ------------------------------------------------------------------
// Phase Renderers
// ------------------------------------------------------------------
function renderActivePhase() {
  const phase = state.activePhase;
  els.phaseFileLabel.textContent = PHASE_FILES[phase];

  if (!state.lastResult) {
    els.phaseStatsText.textContent = "Run compilation to inspect phase output.";
    return;
  }

  const r = state.lastResult;
  if (phase === 1) renderPhase1(r.phase1_lexical);
  else if (phase === 2) renderPhase2(r.phase2_syntax);
  else if (phase === 3) renderPhase3(r.phase3_semantic);
  else if (phase === 4) renderPhase4(r.phase4_icg);
  else if (phase === 5) renderPhase5(r.phase5_optimization);
  else if (phase === 6) renderPhase6(r.phase6_codegen);
}

function renderDiagnostics(diags) {
  if (!diags || !diags.length) return "";
  return `<div class="diag-list">${diags
    .map((d) => {
      const cls = d.severity === "error" ? "diag-error" : "diag-warning";
      const loc = d.line ? ` (Line ${d.line}, Col ${d.column})` : "";
      return `<div class="diag-item ${cls}"><strong>${escapeHtml(d.severity.toUpperCase())}${loc}:</strong> ${escapeHtml(d.message)}</div>`;
    })
    .join("")}</div>`;
}

function renderNotReached(phaseName) {
  els.phaseStatsText.textContent = "Skipped (earlier phase failed)";
  els.phaseContent.innerHTML = `<div class="empty-state"><h3>${phaseName} Not Reached</h3><p>Fix the errors reported in the earlier phase first.</p></div>`;
}

// Phase 1: Lexical Analysis
function renderPhase1(p1) {
  if (!p1) return renderNotReached("Phase 1: Lexical Analysis");
  const s = p1.summary || {};
  els.phaseStatsText.textContent = `${s.total_tokens || 0} tokens | ${s.lines_scanned || 0} lines`;

  const byType = Object.entries(s.by_type || {})
    .map(([k, v]) => `<div class="stat-chip">${escapeHtml(k)}: <strong>${v}</strong></div>`)
    .join("");

  const filter = state.tokenFilter.toLowerCase();
  const filtered = (p1.tokens || []).filter(
    (t) => !filter || t.lexeme.toLowerCase().includes(filter) || t.token_type.toLowerCase().includes(filter)
  );

  const rows = filtered
    .map(
      (t) => `<tr>
      <td>${t.index}</td>
      <td><span class="tok-badge tok-${escapeHtml(t.token_type)}">${escapeHtml(t.token_type)}</span></td>
      <td>${escapeHtml(t.lexeme)}</td>
      <td>${t.line}</td>
      <td>${t.column}</td>
    </tr>`
    )
    .join("");

  els.phaseContent.innerHTML = `
    ${renderDiagnostics(p1.diagnostics)}
    <div class="stats-row">
      <div class="stat-chip">Total Tokens: <strong>${s.total_tokens || 0}</strong></div>
      ${byType}
    </div>
    <div class="sub-toolbar">
      <input id="tokenSearch" class="search-input" placeholder="Filter tokens by lexeme or type..." value="${escapeHtml(state.tokenFilter)}" />
      <span class="meta-text">Showing ${filtered.length} of ${(p1.tokens || []).length}</span>
    </div>
    <table class="data-table">
      <thead><tr><th>#</th><th>Token Type</th><th>Lexeme</th><th>Line</th><th>Col</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  `;

  const searchEl = document.getElementById("tokenSearch");
  if (searchEl) {
    searchEl.addEventListener("input", (e) => {
      state.tokenFilter = e.target.value;
      renderPhase1(p1);
      const next = document.getElementById("tokenSearch");
      if (next) {
        next.focus();
        next.setSelectionRange(next.value.length, next.value.length);
      }
    });
  }
}

// Phase 2: Syntax Analysis (AST)
function renderPhase2(p2) {
  if (!p2) return renderNotReached("Phase 2: Syntax Analysis");
  const s = p2.summary || {};
  els.phaseStatsText.textContent = `${s.total_ast_nodes || 0} AST nodes | ${s.top_level_items || 0} top-level items`;

  let bodyHtml = "";
  if (state.astViewMode === "raw") {
    bodyHtml = `<pre class="code-block">${escapeHtml(p2.ast_text || "")}</pre>`;
  } else if (p2.ast) {
    bodyHtml = `<div id="astTreeContainer">${buildAstHtml(p2.ast, true)}</div>`;
  }

  els.phaseContent.innerHTML = `
    ${renderDiagnostics(p2.diagnostics)}
    <div class="sub-toolbar">
      <div class="stats-row" style="margin-bottom:0">
        <div class="stat-chip">AST Nodes: <strong>${s.total_ast_nodes || 0}</strong></div>
        <div class="stat-chip">Top-Level Decls: <strong>${s.top_level_items || 0}</strong></div>
      </div>
      <div>
        <button id="astModeBtn" class="btn-mini">${state.astViewMode === "tree" ? "Show Text Tree" : "Show Interactive Tree"}</button>
        ${state.astViewMode === "tree" ? '<button id="expandAllBtn" class="btn-mini">Expand All</button> <button id="collapseAllBtn" class="btn-mini">Collapse All</button>' : ""}
      </div>
    </div>
    ${bodyHtml}
  `;

  document.getElementById("astModeBtn")?.addEventListener("click", () => {
    state.astViewMode = state.astViewMode === "tree" ? "raw" : "tree";
    renderPhase2(p2);
  });

  if (state.astViewMode === "tree") {
    document.querySelectorAll(".ast-line").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const children = el.nextElementSibling;
        if (children && children.classList.contains("ast-children")) {
          const isCol = children.classList.toggle("collapsed");
          const tog = el.querySelector(".ast-toggle");
          if (tog) tog.textContent = isCol ? "+" : "-";
        }
      });
    });
    document.getElementById("expandAllBtn")?.addEventListener("click", () => {
      document.querySelectorAll(".ast-children").forEach((c) => c.classList.remove("collapsed"));
      document.querySelectorAll(".ast-toggle").forEach((t) => { if (t.textContent === "+") t.textContent = "-"; });
    });
    document.getElementById("collapseAllBtn")?.addEventListener("click", () => {
      document.querySelectorAll(".ast-children").forEach((c) => c.classList.add("collapsed"));
      document.querySelectorAll(".ast-toggle").forEach((t) => { if (t.textContent === "-") t.textContent = "+"; });
    });
  }
}

function buildAstHtml(node, isRoot = false) {
  const hasChildren = node.children && node.children.length > 0;
  const valStr = node.value !== null && node.value !== undefined ? `<span class="ast-val">${escapeHtml(JSON.stringify(node.value))}</span>` : "";
  const typeStr = node.data_type ? `<span class="ast-type">&lt;${escapeHtml(node.data_type)}&gt;</span>` : "";
  const locStr = node.line ? `<span class="ast-loc">L${node.line}:${node.column}</span>` : "";
  const toggle = hasChildren ? `<span class="ast-toggle">-</span>` : `<span class="ast-toggle">&bull;</span>`;
  const childrenHtml = hasChildren
    ? `<div class="ast-children">${node.children.map((c) => buildAstHtml(c, false)).join("")}</div>`
    : "";

  return `<div class="ast-node ${isRoot ? "ast-root" : ""}">
    <div class="ast-line">${toggle}<span class="ast-kind">${escapeHtml(node.kind)}</span>${valStr}${typeStr}${locStr}</div>
    ${childrenHtml}
  </div>`;
}

// Phase 3: Semantic Analysis
function renderPhase3(p3) {
  if (!p3) return renderNotReached("Phase 3: Semantic Analysis");
  const s = p3.summary || {};
  els.phaseStatsText.textContent = `${s.user_symbols || 0} user symbols | ${s.error_count || 0} errors | ${s.warning_count || 0} warnings`;

  const allSyms = p3.symbols || [];
  const syms = state.showBuiltins ? allSyms : allSyms.filter((x) => x.kind !== "builtin");

  const rows = syms
    .map(
      (sym) => `<tr>
      <td>${escapeHtml(sym.name)}</td>
      <td>${escapeHtml(sym.kind)}</td>
      <td><span class="ast-type">${escapeHtml(sym.data_type)}</span></td>
      <td>${escapeHtml(sym.scope)}</td>
      <td>${sym.line || "-"}</td>
      <td>${sym.initialized ? "Yes" : "No"}</td>
      <td>${sym.used ? "Yes" : "No"}</td>
      <td>${escapeHtml(sym.size || (sym.params ? "(" + sym.params.join(", ") + ")" : "-"))}</td>
    </tr>`
    )
    .join("");

  els.phaseContent.innerHTML = `
    ${renderDiagnostics(p3.diagnostics)}
    <div class="sub-toolbar">
      <div class="stats-row" style="margin-bottom:0">
        <div class="stat-chip">User Symbols: <strong>${s.user_symbols || 0}</strong></div>
        <div class="stat-chip">Errors: <strong>${s.error_count || 0}</strong></div>
        <div class="stat-chip">Warnings: <strong>${s.warning_count || 0}</strong></div>
      </div>
      <button id="toggleBuiltinsBtn" class="btn-mini">${state.showBuiltins ? "Hide Builtins" : "Show Language Builtins"}</button>
    </div>
    <table class="data-table">
      <thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Scope</th><th>Line</th><th>Init</th><th>Used</th><th>Size / Params</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="8" style="color:var(--text-muted)">No user symbols found.</td></tr>'}</tbody>
    </table>
  `;

  document.getElementById("toggleBuiltinsBtn")?.addEventListener("click", () => {
    state.showBuiltins = !state.showBuiltins;
    renderPhase3(p3);
  });
}

// Phase 4: Intermediate Code Generation (TAC & Quadruples)
function renderPhase4(p4) {
  if (!p4) return renderNotReached("Phase 4: Intermediate Code Generation");
  const s = p4.summary || {};
  els.phaseStatsText.textContent = `${s.total_instructions || 0} TAC instructions | ${s.temporaries_created || 0} temps | ${s.labels_created || 0} labels`;

  let bodyHtml = "";
  if (state.icgViewMode === "quads") {
    const rows = (p4.quadruples || [])
      .map(
        (q) => `<tr>
        <td>${q.index}</td>
        <td>${escapeHtml(q.op)}</td>
        <td>${escapeHtml(q.arg1)}</td>
        <td>${escapeHtml(q.arg2)}</td>
        <td>${escapeHtml(q.result)}</td>
      </tr>`
      )
      .join("");
    bodyHtml = `<table class="data-table">
      <thead><tr><th>#</th><th>Op</th><th>Arg1</th><th>Arg2</th><th>Result</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
  } else {
    bodyHtml = `<pre class="code-block">${escapeHtml(p4.tac_text || "")}</pre>`;
  }

  els.phaseContent.innerHTML = `
    ${renderDiagnostics(p4.diagnostics)}
    <div class="sub-toolbar">
      <div class="stats-row" style="margin-bottom:0">
        <div class="stat-chip">Instructions: <strong>${s.total_instructions || 0}</strong></div>
        <div class="stat-chip">Temporaries: <strong>${s.temporaries_created || 0}</strong></div>
        <div class="stat-chip">Labels: <strong>${s.labels_created || 0}</strong></div>
      </div>
      <button id="icgModeBtn" class="btn-mini">${state.icgViewMode === "tac" ? "Show Quadruples Table" : "Show Three-Address Code"}</button>
    </div>
    ${bodyHtml}
  `;

  document.getElementById("icgModeBtn")?.addEventListener("click", () => {
    state.icgViewMode = state.icgViewMode === "tac" ? "quads" : "tac";
    renderPhase4(p4);
  });
}

// Phase 5: Code Optimization
function renderPhase5(p5) {
  if (!p5) return renderNotReached("Phase 5: Code Optimization");
  const s = p5.summary || {};
  els.phaseStatsText.textContent = `${s.original_instructions || 0} -> ${s.optimized_instructions || 0} instructions (${s.reduction_percent || 0}% reduced)`;

  const logsHtml = (p5.logs || []).length
    ? p5.logs
        .map(
          (l) => `<div class="opt-log-item">
          <div><span class="opt-pass-name">${escapeHtml(l.pass_name)}</span> ${escapeHtml(l.description)}</div>
          <div class="opt-diff">
            <span class="opt-before">- ${escapeHtml(l.before)}</span>
            <span class="opt-after">+ ${escapeHtml(l.after)}</span>
          </div>
        </div>`
        )
        .join("")
    : `<p class="meta-text">No redundant instructions or foldable constants detected in this program.</p>`;

  els.phaseContent.innerHTML = `
    <div class="stats-row">
      <div class="stat-chip">Before: <strong>${s.original_instructions || 0}</strong></div>
      <div class="stat-chip">After: <strong>${s.optimized_instructions || 0}</strong></div>
      <div class="stat-chip">Reduction: <strong>${s.reduction_percent || 0}%</strong></div>
      <div class="stat-chip">Optimizations: <strong>${s.optimizations_applied || 0}</strong></div>
    </div>

    <div class="two-col" style="margin-bottom:14px">
      <div>
        <h4 class="panel-subtitle">Unoptimized TAC (Phase 4)</h4>
        <pre class="code-block" style="max-height:240px">${escapeHtml(p5.original_tac_text || "")}</pre>
      </div>
      <div>
        <h4 class="panel-subtitle">Optimized TAC (Phase 5)</h4>
        <pre class="code-block" style="max-height:240px">${escapeHtml(p5.optimized_tac_text || "")}</pre>
      </div>
    </div>

    <h4 class="panel-subtitle">Applied Optimization Passes (${(p5.logs || []).length})</h4>
    ${logsHtml}
  `;
}

// Phase 6: Code Generation
function renderPhase6(p6) {
  if (!p6) return renderNotReached("Phase 6: Code Generation");
  const s = p6.summary || {};
  els.phaseStatsText.textContent = `${s.assembly_lines || 0} lines of x86-64 Assembly | Backend: ${p6.execution_backend}`;

  const cmdInfo = p6.compile_command
    ? `<div class="stat-chip">Command: <strong>${escapeHtml(p6.compile_command)}</strong></div>`
    : "";

  els.phaseContent.innerHTML = `
    ${renderDiagnostics(p6.diagnostics)}
    <div class="sub-toolbar">
      <div class="stats-row" style="margin-bottom:0">
        <div class="stat-chip">Target: <strong>${escapeHtml(p6.target_language || "x86-64 Assembly")}</strong></div>
        <div class="stat-chip">Asm Lines: <strong>${s.assembly_lines || 0}</strong></div>
        ${cmdInfo}
      </div>
      <button id="copyAsmBtn" class="btn-mini">Copy Assembly</button>
    </div>
    <pre class="code-block">${escapeHtml(p6.assembly || "")}</pre>
  `;

  document.getElementById("copyAsmBtn")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(p6.assembly || "");
      const btn = document.getElementById("copyAsmBtn");
      if (btn) btn.textContent = "Copied!";
    } catch {
      /* ignore clipboard denial */
    }
  });
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
