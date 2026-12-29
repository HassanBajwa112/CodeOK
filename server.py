#!/usr/bin/env python3
"""
CodeOK web UI server (standard library only, single file).

    python3 server.py            # http://127.0.0.1:8000
    python3 server.py --port 9000

Serves an editor UI (embedded below) and a JSON API backed by the
real CodeOK pipeline in codeok.py:

    GET  /              the UI
    GET  /api/samples   {name: source} for samples/*.c
    POST /api/check     {"source": "..."} -> tokens, AST, symbols,
                        TAC, and located errors for every phase

UI design references (see README): Compiler Explorer (auto-check on
edit with debounce, source/output highlighting), VS Code + Error
Lens (inline diagnostics, gutter markers, problems panel, status
bar), and Programiz (editor + output tabs, prominent run button).
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from codeok import check_source, format_ast

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
MAX_SOURCE_BYTES = 200_000


def check_payload(source: str) -> dict:
    """Run the full CodeOK pipeline and shape it for the UI."""
    result = check_source(source)
    return {
        "ok": result.ok,
        "errors": [e.to_dict() for e in result.errors],
        "tokens": [
            {"type": t.type, "value": t.value,
             "line": t.line, "column": t.column}
            for t in result.tokens if t.type != "EOF"
        ],
        "ast": format_ast(result.ast) if result.ast is not None else [],
        "symbols": [s.to_dict() for s in result.symbols],
        "tac": result.tac,
        "stats": {
            "tokens": len(result.tokens) - 1,
            "errors": len(result.errors),
            "symbols": len(result.symbols),
            "tac_lines": len(result.tac),
        },
    }


def samples_payload() -> dict:
    samples = {}
    if SAMPLES.is_dir():
        for path in sorted(SAMPLES.glob("*.c")):
            samples[path.name] = path.read_text(encoding="utf-8")
    return samples


UI_HTML = r"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CodeOK — Simple Code Syntax Checker</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
  <div class="brand">
    <span class="logo" aria-hidden="true">✓</span>
    <div>
      <h1>CodeOK</h1>
      <p>A simple code syntax checker — lexer · parser/AST · symbol table · three-address code</p>
    </div>
  </div>
  <div class="top-actions">
    <span class="group" title="Project group">Maroof-Sohail F2022-734 · Usman Hassan F2022-003 · Sarmad Ejaz F2022-010</span>
    <button id="themeBtn" class="btn ghost" type="button" aria-label="Toggle light/dark theme">◐ Theme</button>
  </div>
</header>

<div class="pipeline" aria-label="Compiler phases">
  <span class="phase" data-phase="lexical">1 · Lexer</span><span class="arrow">›</span>
  <span class="phase" data-phase="syntax">2 · Parser + AST</span><span class="arrow">›</span>
  <span class="phase" data-phase="semantic">3 · Semantic + symbols</span><span class="arrow">›</span>
  <span class="phase" data-phase="tac">4 · Three-address code</span>
  <span class="spacer"></span>
  <span id="statusPill" class="pill idle">Ready</span>
</div>

<main class="layout">
  <section class="panel editor-panel" aria-label="Code editor">
    <div class="panel-head">
      <span class="file-tab">main.c</span>
      <label class="sample-label" for="sampleSelect">Sample</label>
      <select id="sampleSelect" aria-label="Load a sample program"></select>
      <span class="spacer"></span>
      <button id="downloadBtn" class="btn ghost" type="button">Download .c</button>
      <button id="clearBtn" class="btn ghost" type="button">Clear</button>
      <button id="runBtn" class="btn primary" type="button">▶ Check <kbd>Ctrl+Enter</kbd></button>
    </div>
    <div class="editor" id="editor">
      <div class="gutter" id="gutter" aria-hidden="true"></div>
      <div class="code-wrap">
        <pre class="highlight" id="highlight" aria-hidden="true"><code id="highlightCode"></code></pre>
        <textarea id="code" spellcheck="false" autocomplete="off" autocapitalize="off"
                  aria-label="MiniC source code"
                  placeholder="// Write MiniC code here, or pick a sample above…"></textarea>
      </div>
    </div>
    <div class="statusbar">
      <span id="cursorPos">Ln 1, Col 1</span>
      <span>Auto-check on (debounced)</span>
      <span class="spacer"></span>
      <span id="statsLine">—</span>
    </div>
  </section>

  <section class="panel results-panel" aria-label="Results">
    <div class="tabs" role="tablist">
      <button class="tab active" data-tab="problems" role="tab" type="button">Problems <span class="badge" id="problemsBadge">0</span></button>
      <button class="tab" data-tab="tokens" role="tab" type="button">Tokens</button>
      <button class="tab" data-tab="ast" role="tab" type="button">AST</button>
      <button class="tab" data-tab="symbols" role="tab" type="button">Symbols</button>
      <button class="tab" data-tab="tac" role="tab" type="button">TAC</button>
      <span class="spacer"></span>
      <button id="copyTacBtn" class="btn ghost small" type="button">Copy TAC</button>
    </div>
    <div id="banner" class="banner idle">Pick a sample or start typing — CodeOK checks as you write.</div>
    <div class="tab-pages">
      <div class="tab-page active" id="page-problems"></div>
      <div class="tab-page" id="page-tokens"></div>
      <div class="tab-page" id="page-ast"></div>
      <div class="tab-page" id="page-symbols"></div>
      <div class="tab-page" id="page-tac"></div>
    </div>
  </section>
</main>

<footer class="footer">
  Compiler Construction final project · Design references: Compiler Explorer (auto-compile, source↔output highlighting),
  VS Code / Error Lens (inline diagnostics, gutter markers, problems panel), Programiz (editor + output tabs, run button).
</footer>
<script src="app.js"></script>
</body>
</html>
"""


UI_CSS = r"""
:root{
  --bg:#0d1526; --panel:#131e33; --panel2:#0f1930; --border:#24365c;
  --text:#e8eef8; --muted:#93a5c4; --accent:#14b8a6; --accent2:#0e7c66;
  --navy:#14365d; --gold:#e8a33d; --red:#f87171; --red-bg:rgba(248,113,113,.13);
  --green:#34d399; --green-bg:rgba(52,211,153,.12);
  --code-bg:#0a1120; --gutter:#0d1730;
  --kw:#7dd3fc; --str:#fbbf24; --num:#f0abfc; --com:#64748b; --pre:#f472b6;
  --shadow:0 10px 30px rgba(0,0,0,.35);
}
html[data-theme="light"]{
  --bg:#eef2f8; --panel:#ffffff; --panel2:#f4f7fc; --border:#cbd8ec;
  --text:#16233c; --muted:#5a6b8a; --accent:#0e7c66; --accent2:#0e7c66;
  --red:#dc2626; --red-bg:rgba(220,38,38,.08);
  --green:#059669; --green-bg:rgba(5,150,105,.10);
  --code-bg:#fbfcfe; --gutter:#eef2f8;
  --kw:#0369a1; --str:#b45309; --num:#a21caf; --com:#94a3b8; --pre:#be185d;
  --shadow:0 10px 30px rgba(20,54,93,.12);
}
*{box-sizing:border-box}
body{margin:0;font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  background:var(--bg);color:var(--text);min-height:100vh;display:flex;flex-direction:column}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:16px;
  padding:14px 22px;background:linear-gradient(90deg,var(--navy),#0d2a4a);color:#fff;flex-wrap:wrap}
.brand{display:flex;gap:14px;align-items:center}
.logo{width:46px;height:46px;border-radius:12px;background:var(--accent2);
  display:grid;place-items:center;font-size:26px;font-weight:800;box-shadow:var(--shadow)}
.brand h1{margin:0;font-size:28px;letter-spacing:.3px}
.brand p{margin:2px 0 0;color:#bcd0ee;font-size:13px}
.top-actions{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.group{font-size:12.5px;color:#bcd0ee}
.pipeline{display:flex;align-items:center;gap:8px;padding:10px 22px;flex-wrap:wrap;
  background:var(--panel2);border-bottom:1px solid var(--border);font-size:13px}
.phase{padding:5px 12px;border:1px solid var(--border);border-radius:999px;color:var(--muted);
  background:var(--panel);transition:all .2s}
.phase.ok{color:var(--green);border-color:var(--green)}
.phase.fail{color:var(--red);border-color:var(--red);background:var(--red-bg);font-weight:700}
.arrow{color:var(--muted)}
.spacer{flex:1}
.pill{padding:5px 14px;border-radius:999px;font-weight:700;font-size:13px;
  border:1px solid var(--border);color:var(--muted)}
.pill.ok{color:var(--green);border-color:var(--green);background:var(--green-bg)}
.pill.fail{color:var(--red);border-color:var(--red);background:var(--red-bg)}
.layout{flex:1;display:grid;grid-template-columns:1.15fr .85fr;gap:16px;padding:16px 22px;min-height:0}
@media(max-width:980px){.layout{grid-template-columns:1fr}}
.panel{background:var(--panel);border:1px solid var(--border);border-radius:14px;
  box-shadow:var(--shadow);display:flex;flex-direction:column;overflow:hidden;min-height:480px}
.panel-head,.tabs{display:flex;align-items:center;gap:10px;padding:10px 14px;
  border-bottom:1px solid var(--border);background:var(--panel2);flex-wrap:wrap}
.file-tab{font-family:ui-monospace,Consolas,monospace;font-size:13px;padding:5px 12px;
  background:var(--code-bg);border:1px solid var(--border);border-bottom:2px solid var(--accent);
  border-radius:8px 8px 0 0}
.sample-label{font-size:13px;color:var(--muted)}
select{background:var(--panel);color:var(--text);border:1px solid var(--border);
  border-radius:8px;padding:6px 8px;font-size:13px}
.btn{border:1px solid var(--border);background:var(--panel);color:var(--text);
  padding:7px 14px;border-radius:9px;cursor:pointer;font-size:13.5px;font-weight:600}
.btn:hover{border-color:var(--accent)}
.btn.primary{background:var(--accent2);border-color:var(--accent2);color:#fff;padding:8px 18px}
.btn.primary:hover{filter:brightness(1.12)}
.btn.ghost{background:transparent}
.btn.small{padding:5px 10px;font-size:12.5px}
kbd{font-family:inherit;font-size:11px;opacity:.85;border:1px solid rgba(255,255,255,.4);
  border-radius:4px;padding:1px 5px;margin-left:4px}
.editor{flex:1;display:flex;min-height:380px;background:var(--code-bg)}
.gutter{width:58px;flex:none;background:var(--gutter);border-right:1px solid var(--border);
  padding:14px 0;overflow:hidden;text-align:right;
  font-family:ui-monospace,Consolas,monospace;font-size:13.5px;line-height:1.55;color:var(--muted)}
.gutter .ln{padding:0 10px 0 4px;position:relative;white-space:nowrap}
.gutter .ln.err{color:var(--red);font-weight:800;background:var(--red-bg)}
.gutter .ln.err::before{content:"●";position:absolute;left:6px;font-size:9px;top:4px}
.code-wrap{position:relative;flex:1;min-width:0}
.highlight,#code{position:absolute;inset:0;margin:0;padding:14px 16px;
  font-family:ui-monospace,"Cascadia Code",Consolas,monospace;
  font-size:13.5px;line-height:1.55;tab-size:4;white-space:pre;overflow:auto}
.highlight{pointer-events:none;color:var(--text)}
.highlight .line{display:block;min-height:1.55em;border-radius:3px}
.highlight .line.err{background:var(--red-bg);box-shadow:inset 3px 0 0 var(--red)}
#code{background:transparent;color:transparent;caret-color:var(--accent);
  border:0;outline:none;resize:none;width:100%;height:100%}
#code::selection{background:rgba(20,184,166,.35)}
.tok-kw{color:var(--kw);font-weight:600}.tok-str{color:var(--str)}
.tok-num{color:var(--num)}.tok-com{color:var(--com);font-style:italic}
.tok-pre{color:var(--pre)}
.statusbar{display:flex;gap:18px;align-items:center;padding:7px 14px;font-size:12.5px;
  color:var(--muted);border-top:1px solid var(--border);background:var(--panel2);flex-wrap:wrap}
.tab{border:0;background:transparent;color:var(--muted);font-size:14px;font-weight:600;
  padding:7px 12px;cursor:pointer;border-radius:8px}
.tab:hover{color:var(--text)}
.tab.active{color:var(--text);background:var(--panel);box-shadow:inset 0 -2px 0 var(--accent)}
.badge{background:var(--border);color:var(--text);border-radius:999px;
  padding:1px 8px;font-size:11.5px;margin-left:4px}
.badge.bad{background:var(--red);color:#fff}
.banner{margin:12px 14px 0;padding:11px 14px;border-radius:10px;font-size:14px;
  border:1px solid var(--border);color:var(--muted)}
.banner.ok{color:var(--green);border-color:var(--green);background:var(--green-bg);font-weight:700}
.banner.fail{color:var(--red);border-color:var(--red);background:var(--red-bg);font-weight:700}
.tab-pages{flex:1;overflow:auto;padding:12px 14px;min-height:300px}
.tab-page{display:none}
.tab-page.active{display:block}
.problem{display:flex;gap:10px;width:100%;text-align:left;background:var(--panel2);
  border:1px solid var(--border);border-left:4px solid var(--red);border-radius:10px;
  padding:10px 12px;margin-bottom:9px;cursor:pointer;color:var(--text);font-size:13.5px}
.problem:hover{border-color:var(--red)}
.problem .kind{font-weight:800;color:var(--red);text-transform:uppercase;font-size:11px;letter-spacing:.4px}
.problem .loc{color:var(--muted);font-family:ui-monospace,Consolas,monospace;font-size:12px}
.empty{color:var(--muted);font-size:14px;padding:18px 6px;text-align:center}
table{width:100%;border-collapse:collapse;font-size:13px;
  font-family:ui-monospace,Consolas,monospace}
th,td{text-align:left;padding:6px 9px;border-bottom:1px solid var(--border)}
th{color:var(--muted);font-family:Inter,system-ui,sans-serif;font-size:11.5px;
  text-transform:uppercase;letter-spacing:.5px;position:sticky;top:0;background:var(--panel)}
pre.out{margin:0;font-family:ui-monospace,Consolas,monospace;font-size:13px;
  line-height:1.6;white-space:pre;overflow:auto}
.footer{padding:10px 22px 16px;color:var(--muted);font-size:12px;text-align:center}
"""


UI_JS = r"""
"use strict";
const $ = (id) => document.getElementById(id);
const codeEl = $("code"), gutterEl = $("gutter"), hlEl = $("highlight"),
      hlCode = $("highlightCode");
let samples = {}, lastResult = null, debounce = null, errorLines = new Set();

const KEYWORDS = new Set(["int","float","double","char","void","bool","if",
  "else","while","for","return","break","continue","true","false"]);

function escapeHtml(s){
  return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function highlightLine(line){
  // Tokenize one line: preprocessor, comments, strings, chars, numbers, words.
  let out = "", i = 0;
  const esc = escapeHtml;
  if (/^\s*#/.test(line)) return '<span class="tok-pre">' + esc(line) + "</span>";
  while (i < line.length){
    const rest = line.slice(i);
    let m;
    if ((m = rest.match(/^\/\/.*/))) { out += '<span class="tok-com">' + esc(m[0]) + "</span>"; i += m[0].length; }
    else if ((m = rest.match(/^\/\*.*?\*\//))) { out += '<span class="tok-com">' + esc(m[0]) + "</span>"; i += m[0].length; }
    else if ((m = rest.match(/^"(\\.|[^"\\])*"?/))) { out += '<span class="tok-str">' + esc(m[0]) + "</span>"; i += m[0].length; }
    else if ((m = rest.match(/^'(\\.|[^'\\])'?/))) { out += '<span class="tok-str">' + esc(m[0]) + "</span>"; i += m[0].length; }
    else if ((m = rest.match(/^\d+(\.\d+)?/))) { out += '<span class="tok-num">' + esc(m[0]) + "</span>"; i += m[0].length; }
    else if ((m = rest.match(/^[A-Za-z_]\w*/))) {
      out += KEYWORDS.has(m[0]) ? '<span class="tok-kw">' + esc(m[0]) + "</span>" : esc(m[0]);
      i += m[0].length;
    }
    else { out += esc(line[i]); i += 1; }
  }
  return out || " ";
}
function renderEditor(){
  const lines = codeEl.value.split("\n");
  gutterEl.innerHTML = lines.map((_, i) =>
    '<div class="ln' + (errorLines.has(i + 1) ? " err" : "") + '">' + (i + 1) + "</div>").join("");
  hlCode.innerHTML = lines.map((line, i) =>
    '<span class="line' + (errorLines.has(i + 1) ? " err" : "") + '">' +
    highlightLine(line) + "</span>").join("");
  syncScroll();
}
function syncScroll(){
  hlEl.scrollTop = codeEl.scrollTop;
  hlEl.scrollLeft = codeEl.scrollLeft;
  gutterEl.scrollTop = codeEl.scrollTop;
}
function updateCursor(){
  const upto = codeEl.value.slice(0, codeEl.selectionStart);
  const line = upto.split("\n").length;
  const col = upto.length - upto.lastIndexOf("\n");
  $("cursorPos").textContent = "Ln " + line + ", Col " + col;
}

function setPhaseStates(result){
  const kinds = new Set(result.errors.map(e => e.kind.toLowerCase()));
  document.querySelectorAll(".phase").forEach(el => {
    const phase = el.dataset.phase;
    el.classList.remove("ok", "fail");
    if (phase === "tac") {
      el.classList.add(result.tac.length ? "ok" : (result.ok ? "ok" : "fail"));
    } else if (kinds.has(phase)) {
      el.classList.add("fail");
    } else if (![...kinds].some(k =>
        ["lexical","syntax","semantic"].indexOf(k) <
        ["lexical","syntax","semantic"].indexOf(phase))) {
      el.classList.add("ok");
    }
  });
}

function tableHtml(headers, rows){
  if (!rows.length) return '<div class="empty">Nothing here yet.</div>';
  return "<table><thead><tr>" + headers.map(h => "<th>" + h + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows.map(r => "<tr>" + r.map(c => "<td>" + escapeHtml(String(c)) + "</td>").join("") + "</tr>").join("") +
    "</tbody></table>";
}

function renderResult(result){
  lastResult = result;
  errorLines = new Set(result.errors.map(e => e.line));
  renderEditor();
  setPhaseStates(result);

  const pill = $("statusPill"), banner = $("banner");
  if (result.ok) {
    pill.textContent = "✓ CodeOK"; pill.className = "pill ok";
    banner.textContent = "✓ No errors — lexical, syntax, and semantic checks passed. Three-address code generated.";
    banner.className = "banner ok";
  } else {
    pill.textContent = result.errors.length + " error(s)"; pill.className = "pill fail";
    banner.textContent = "✗ " + result.errors.length + " error(s) found — click a problem to jump to its line.";
    banner.className = "banner fail";
  }
  const badge = $("problemsBadge");
  badge.textContent = result.errors.length;
  badge.className = "badge" + (result.errors.length ? " bad" : "");
  $("statsLine").textContent =
    result.stats.tokens + " tokens · " + result.stats.symbols +
    " symbols · " + result.stats.tac_lines + " TAC lines";

  $("page-problems").innerHTML = result.errors.length
    ? result.errors.map((e, i) =>
        '<button class="problem" data-line="' + e.line + '" data-col="' + e.column + '">' +
        '<span><span class="kind">' + escapeHtml(e.kind) + ' error</span><br>' +
        escapeHtml(e.message) + '</span><span class="spacer"></span>' +
        '<span class="loc">Ln ' + e.line + ", Col " + e.column + "</span></button>").join("")
    : '<div class="empty">No problems. Your code is CodeOK ✓</div>';
  document.querySelectorAll(".problem").forEach(btn =>
    btn.addEventListener("click", () => jumpToLine(+btn.dataset.line, +btn.dataset.col)));

  $("page-tokens").innerHTML = tableHtml(["#", "Type", "Value", "Line:Col"],
    result.tokens.map((t, i) => [i + 1, t.type, t.value, t.line + ":" + t.column]));
  $("page-ast").innerHTML = result.ast.length
    ? '<pre class="out">' + escapeHtml(result.ast.join("\n")) + "</pre>"
    : '<div class="empty">No AST.</div>';
  $("page-symbols").innerHTML = result.symbols.length
    ? tableHtml(["Name", "Type", "Kind", "Scope", "Line"],
        result.symbols.map(s => [s.name, s.type, s.kind, s.scope, s.line]))
    : '<div class="empty">Symbol table is empty — semantic analysis runs once the code is syntactically clean.</div>';
  $("page-tac").innerHTML = result.tac.length
    ? '<pre class="out">' + escapeHtml(result.tac.join("\n")) + "</pre>"
    : '<div class="empty">TAC is generated only for error-free code.</div>';
}

function jumpToLine(line, col){
  const lines = codeEl.value.split("\n");
  let pos = 0;
  for (let i = 0; i < line - 1 && i < lines.length; i++) pos += lines[i].length + 1;
  pos += Math.max(0, (col || 1) - 1);
  codeEl.focus();
  codeEl.setSelectionRange(pos, pos);
  const lineHeight = 13.5 * 1.55;
  codeEl.scrollTop = Math.max(0, (line - 4) * lineHeight);
  syncScroll(); updateCursor();
}

async function runCheck(){
  try {
    const res = await fetch("/api/check", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({source: codeEl.value})
    });
    if (!res.ok) throw new Error("server returned " + res.status);
    renderResult(await res.json());
  } catch (err) {
    $("banner").textContent = "Could not reach the CodeOK server: " + err.message;
    $("banner").className = "banner fail";
  }
}
function scheduleCheck(){
  clearTimeout(debounce);
  debounce = setTimeout(runCheck, 600);  // auto-check, Compiler-Explorer style
}

codeEl.addEventListener("input", () => { renderEditor(); updateCursor(); scheduleCheck(); });
codeEl.addEventListener("scroll", syncScroll);
codeEl.addEventListener("click", updateCursor);
codeEl.addEventListener("keyup", updateCursor);
codeEl.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); runCheck(); return; }
  const pairs = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"};
  if (e.key === "Tab") {
    e.preventDefault();
    document.execCommand("insertText", false, "    ");
  } else if (pairs[e.key] && codeEl.selectionStart === codeEl.selectionEnd) {
    e.preventDefault();
    const pos = codeEl.selectionStart;
    document.execCommand("insertText", false, e.key + pairs[e.key]);
    codeEl.setSelectionRange(pos + 1, pos + 1);
  } else if (e.key === "Enter") {
    const upto = codeEl.value.slice(0, codeEl.selectionStart);
    const line = upto.split("\n").pop();
    const indent = (line.match(/^\s*/) || [""])[0] + (line.trimEnd().endsWith("{") ? "    " : "");
    if (indent) {
      e.preventDefault();
      document.execCommand("insertText", false, "\n" + indent);
    }
  }
});

$("runBtn").addEventListener("click", runCheck);
$("clearBtn").addEventListener("click", () => {
  codeEl.value = ""; errorLines = new Set(); renderEditor(); scheduleCheck(); codeEl.focus();
});
$("downloadBtn").addEventListener("click", () => {
  const blob = new Blob([codeEl.value], {type: "text/plain"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "main.c"; a.click();
  URL.revokeObjectURL(a.href);
});
$("copyTacBtn").addEventListener("click", async () => {
  if (lastResult && lastResult.tac.length) {
    await navigator.clipboard.writeText(lastResult.tac.join("\n"));
    $("copyTacBtn").textContent = "Copied ✓";
    setTimeout(() => $("copyTacBtn").textContent = "Copy TAC", 1500);
  }
});
$("themeBtn").addEventListener("click", () => {
  const html = document.documentElement;
  html.dataset.theme = html.dataset.theme === "dark" ? "light" : "dark";
});
document.querySelectorAll(".tab").forEach(tab =>
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t === tab));
    document.querySelectorAll(".tab-page").forEach(p =>
      p.classList.toggle("active", p.id === "page-" + tab.dataset.tab));
  }));

async function init(){
  try {
    samples = await (await fetch("/api/samples")).json();
  } catch (e) { samples = {}; }
  const select = $("sampleSelect");
  const names = Object.keys(samples);
  select.innerHTML = names.map(n => '<option value="' + escapeHtml(n) + '">' + escapeHtml(n) + "</option>").join("");
  select.addEventListener("change", () => {
    codeEl.value = samples[select.value] || "";
    renderEditor(); updateCursor(); runCheck();
  });
  codeEl.value = samples["valid.c"] || (names.length ? samples[names[0]] : "");
  if (samples["valid.c"]) select.value = "valid.c";
  renderEditor(); updateCursor(); runCheck();
}
init();
"""

STATIC_ROUTES = {
    "/": (UI_HTML, "text/html; charset=utf-8"),
    "/index.html": (UI_HTML, "text/html; charset=utf-8"),
    "/style.css": (UI_CSS, "text/css; charset=utf-8"),
    "/app.js": (UI_JS, "text/javascript; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "CodeOK/1.0"

    def log_message(self, *args):  # keep the console clean
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path == "/api/samples":
            self._send_json(200, samples_payload())
            return
        entry = STATIC_ROUTES.get(self.path)
        if entry is None:
            self._send_json(404, {"error": "not found"})
            return
        body, content_type = entry
        self._send(200, body.encode("utf-8"), content_type)

    def do_POST(self) -> None:
        if self.path != "/api/check":
            self._send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_SOURCE_BYTES:
            self._send_json(413, {"error": "source missing or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            source = payload["source"]
            if not isinstance(source, str):
                raise TypeError("source must be a string")
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            self._send_json(400, {"error": 'expected JSON {"source": "..."}'})
            return
        self._send_json(200, check_payload(source))


def make_server(port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description="CodeOK web UI server")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = make_server(args.port)
    print(f"CodeOK UI running at http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
