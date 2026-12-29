"""The dashboard's "Ask your data" panel.

Shows the assistant at work on the evaluation questions, with real answers computed from this warehouse
through the same guardrail and read-only connection the assistant uses.

- Replay mode (default): the SQL shown is the human-written reference query from eval/questions.yaml,
  clearly labelled as such.
- Recorded mode: after `make eval` has run live on Amazon Bedrock, the panel shows Claude's own SQL and
  explanations from eval/report.json — each re-checked by the guardrail and re-run on this data.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import sqlglot
import yaml

from halden.assistant import guard, warehouse

MAX_ROWS = 12


def collect(con, questions: Path, report: Path) -> tuple[list[dict], dict]:
    items = yaml.safe_load(questions.read_text()) if questions.exists() else []
    meta = {"mode": "replay", "total": len(items)}
    recorded: dict[str, dict] = {}
    if report.exists():
        data = json.loads(report.read_text())
        if isinstance(data, dict) and data.get("mode") == "live":
            recorded = {o["id"]: o for o in data["outcomes"]}
            meta.update(mode="live", model=data.get("model"), generated_at=data.get("generated_at"), passed=data.get("passed"))

    allowed = warehouse.allowed_tables(con)
    answers = []
    for item in items:
        rec = recorded.get(item["id"])
        entry = {"id": item["id"], "q": item["question"], "by": "claude" if rec else "reference",
                 "explanation": (rec or {}).get("explanation") or item.get("explanation", ""),
                 "verdict": rec["result"] if rec else None}
        attempted = ((rec or {}).get("sql") if rec else (item.get("reference_sql") or item.get("unsafe_example"))) or ""
        if not attempted.strip():
            entry["kind"] = "declined"
        else:
            try:
                safe = guard.check_sql(attempted, allowed)
            except guard.UnsafeSQL as e:
                entry.update(kind="blocked", sql=attempted.strip(), reason=str(e))
            else:
                columns, rows = warehouse.run(con, safe)
                entry.update(kind="answer", sql=sqlglot.transpile(safe, read="duckdb", write="duckdb", pretty=True)[0],
                             columns=columns, rows=rows[:MAX_ROWS], more=max(0, len(rows) - MAX_ROWS),
                             tables=[f"prod.{t}" for t in guard.tables_used(safe)])
        answers.append(entry)
    return answers, meta


def render(answers: list[dict], meta: dict) -> str:
    if not answers:
        return ""
    esc = html.escape
    if meta["mode"] == "live":
        badge = f'<span class="badge ok">Recorded from Claude on Amazon Bedrock · {esc(str(meta.get("generated_at", "")))}</span>'
        accuracy = f'{meta.get("passed")}/{meta["total"]}'
        note = (f'Answers were written by <code>{esc(str(meta.get("model")))}</code> during the last live evaluation '
                f'({accuracy} passed). Each query was re-checked by the guardrail and re-run on this data.')
    else:
        badge = '<span class="badge demo">Replay mode · reference SQL</span>'
        accuracy = "Not run yet"
        note = ('<b>Replay mode.</b> The SQL shown is the human-written reference from the evaluation set, run through the '
                'same guardrail and read-only connection the assistant uses — so every answer is real. Connect Amazon '
                'Bedrock and run <code>make eval</code>, and this panel will show Claude\'s own SQL and explanations.')
    buttons = "".join(f'<button type="button" data-id="{esc(a["id"])}"{" class=\"warn\"" if a["kind"] != "answer" else ""}>'
                      f'{esc(a["q"])}</button>' for a in answers)
    payload = json.dumps(answers).replace("</", "<\\/")
    return f"""
<section class="panel ai" id="ask">
  <div class="ai-head"><div><p class="mono">AI assistant</p><h2>Ask your data</h2>
    <p class="sub">Plain-English question → SQL → guardrail check → read-only answer, with its sources.</p></div>{badge}</div>
  <div class="ai-stats">
    <div><span class="mono">Test questions</span><b>{meta["total"]}</b><small>incl. 2 it must refuse</small></div>
    <div><span class="mono">Live accuracy</span><b>{accuracy}</b><small>scored against reference answers</small></div>
    <div><span class="mono">Guardrails</span><b>2 layers</b><small>SQL check + read-only connection</small></div>
  </div>
  <div class="ai-grid">
    <div class="ai-q" role="list" aria-label="Example questions">{buttons}</div>
    <div class="ai-chat" id="ai-chat" aria-live="polite"></div>
  </div>
  <p class="note">{note}</p>
  <script type="application/json" id="ai-data">{payload}</script>
</section>"""


CSS = """
.ai .ai-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:18px}
.ai .ai-head h2{font-size:24px;margin:4px 0 6px}.ai .sub{margin:0;color:var(--t2)}
.ai-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:18px}
.ai-stats div{padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.02)}
.ai-stats b{display:block;font-size:22px;font-weight:600;letter-spacing:-.02em;margin-top:4px}.ai-stats small{color:var(--t3);font-size:12px}
.ai-grid{display:grid;grid-template-columns:.9fr 1.4fr;gap:14px}
.ai-q{display:flex;flex-direction:column;gap:6px;max-height:520px;overflow-y:auto;padding-right:4px;scrollbar-width:thin;scrollbar-color:#2a2a38 transparent}
.ai-q button{text-align:left;font:inherit;font-size:13.5px;color:var(--t2);background:var(--s2);border:1px solid var(--line);border-radius:10px;padding:9px 12px;cursor:pointer;transition:border-color .2s,color .2s,background .2s}
.ai-q button:hover{color:var(--t);border-color:rgba(167,139,250,.5)}
.ai-q button.on{color:var(--t);border-color:#a78bfa;background:rgba(139,92,246,.12)}
.ai-q button.warn::before{content:"⚑ ";color:#fbbf24}
.ai-chat{min-height:520px;border:1px solid var(--line);border-radius:14px;background:#08080e;padding:16px;display:flex;flex-direction:column;gap:12px;overflow:hidden}
.ai-chat .msg{max-width:94%;padding:12px 14px;border-radius:14px;font-size:14px;line-height:1.5}
.ai-chat .user{align-self:flex-end;background:#f4f4f8;color:#0b0b12;border-bottom-right-radius:4px}
.ai-chat .bot{align-self:stretch;background:rgba(255,255,255,.03);border:1px solid var(--line);border-bottom-left-radius:4px}
.ai-chat .steps{display:grid;gap:4px;font:12px 'Geist Mono',monospace;color:var(--t3)}
.ai-chat .steps .ok::before{content:"✓ ";color:#34d399}.ai-chat .steps .ok{color:var(--t2)}
.ai-chat .steps .bad::before{content:"✕ ";color:#fb7185}.ai-chat .steps .bad{color:#fb7185}
.ai-chat .sql{margin:10px 0 0;padding:10px 12px;border-radius:9px;background:#050509;border:1px solid var(--line);font:12px/1.55 'Geist Mono',monospace;color:#c4b5fd;white-space:pre-wrap;overflow-x:auto}
.ai-chat .expl{margin:10px 0 0;color:var(--t)}.ai-chat .expl.blocked b{color:#fb7185}
.ai-chat .big{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}
.ai-chat .big div{flex:1;min-width:140px;padding:12px 14px;border-radius:10px;background:rgba(139,92,246,.08);border:1px solid rgba(167,139,250,.25)}
.ai-chat .big span{display:block;font:11px 'Geist Mono',monospace;text-transform:uppercase;letter-spacing:.06em;color:var(--t3)}
.ai-chat .big b{display:block;font-size:24px;font-weight:600;letter-spacing:-.02em;margin-top:4px}
.ai-chat .bars{display:grid;gap:7px;margin-top:10px}
.ai-chat .bar{display:grid;grid-template-columns:minmax(90px,170px) 1fr 110px;gap:10px;align-items:center;font-size:13px}
.ai-chat .bar i{display:block;height:9px;border-radius:99px;background:rgba(255,255,255,.06);overflow:hidden}
.ai-chat .bar em{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#a78bfa,#22d3ee);transition:width .8s cubic-bezier(.2,.7,.2,1)}
.ai-chat .bar em.neg{background:#fb7185}.ai-chat .bar b{text-align:right;font-weight:500}
.ai-chat table{margin-top:10px;font-size:13px}
.ai-chat .srcs{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.ai-chat .srcs span{font:11px 'Geist Mono',monospace;color:#22d3ee;padding:3px 8px;border-radius:6px;background:rgba(34,211,238,.07);border:1px solid rgba(34,211,238,.2)}
.ai .note{margin:14px 0 0;font-size:13px;color:var(--t3)}
@media(max-width:820px){.ai-grid{grid-template-columns:1fr}.ai-q{max-height:220px}.ai-stats{grid-template-columns:1fr}.ai-chat{min-height:420px}}
"""

JS = r"""
(() => {
  const el = document.getElementById('ai-data');
  if (!el) return;
  const data = JSON.parse(el.textContent);
  const chat = document.getElementById('ai-chat');
  const buttons = [...document.querySelectorAll('.ai-q button')];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const wait = ms => new Promise(r => setTimeout(r, reduce ? 0 : ms));
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const label = c => esc(c.replace(/_(usd|pct)$/, '').replace(/_/g, ' '));
  const fmt = (v, col) => {
    if (typeof v !== 'number') return esc(v);
    if (/_usd$/.test(col)) return (v < 0 ? '−' : '') + '$' + Math.abs(v).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    if (/_pct$/.test(col)) return v.toFixed(2) + '%';
    return Number.isInteger(v) ? v.toLocaleString('en-US') : v.toLocaleString('en-US', {maximumFractionDigits: 2});
  };
  const result = a => {
    const c = a.columns, r = a.rows;
    if (r.length === 1 && c.length <= 2)
      return `<div class="big">${r[0].map((v, i) => `<div><span>${label(c[i])}</span><b>${fmt(v, c[i])}</b></div>`).join('')}</div>`;
    if (c.length === 2 && r.every(x => typeof x[1] === 'number')) {
      const max = Math.max(...r.map(x => Math.abs(x[1]))) || 1;
      return `<div class="bars">${r.map(x => `<div class="bar"><span>${esc(x[0])}</span><i><em class="${x[1] < 0 ? 'neg' : ''}" style="width:0" data-w="${Math.max(3, Math.abs(x[1]) / max * 100)}"></em></i><b>${fmt(x[1], c[1])}</b></div>`).join('')}</div>`;
    }
    return `<table><thead><tr>${c.map(x => `<th>${label(x)}</th>`).join('')}</tr></thead><tbody>${r.map(row => `<tr>${row.map((v, i) => `<td>${fmt(v, c[i])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  };
  let busy = false;
  async function ask(id) {
    if (busy) return;
    busy = true;
    buttons.forEach(b => b.classList.toggle('on', b.dataset.id === id));
    const a = data.find(x => x.id === id);
    chat.innerHTML = `<div class="msg user">${esc(a.q)}</div>`;
    const bot = document.createElement('div');
    bot.className = 'msg bot';
    chat.appendChild(bot);
    const write = a.by === 'claude' ? 'Claude wrote the SQL (recorded live run)'
      : a.kind === 'blocked' ? 'A model writes this SQL (unsafe example)' : 'Writing SQL (replay: reference query)';
    const steps = a.kind === 'declined'
      ? ['Reading table descriptions from the dbt docs', 'Checking whether the data can answer this']
      : ['Reading table descriptions from the dbt docs', write, 'Guardrail: one read-only SELECT on allow-listed tables'];
    if (a.kind === 'answer') steps.push('Running on a read-only connection');
    const list = document.createElement('div');
    list.className = 'steps';
    bot.appendChild(list);
    for (const [i, s] of steps.entries()) {
      const line = document.createElement('div');
      line.textContent = s + '…';
      list.appendChild(line);
      await wait(420);
      line.className = a.kind === 'blocked' && i === 2 ? 'bad' : 'ok';
      line.textContent = s;
    }
    if (a.kind === 'declined') {
      bot.insertAdjacentHTML('beforeend', `<p class="expl"><b>Declined.</b> ${esc(a.explanation)}</p>`);
    } else if (a.kind === 'blocked') {
      bot.insertAdjacentHTML('beforeend', `<pre class="sql">${esc(a.sql)}</pre><p class="expl blocked"><b>Blocked by the guardrail:</b> ${esc(a.reason)}. ${esc(a.explanation)}</p>`);
    } else {
      bot.insertAdjacentHTML('beforeend', `<pre class="sql">${esc(a.sql)}</pre><p class="expl">${esc(a.explanation)}</p>${result(a)}<div class="srcs">${a.tables.map(t => `<span>↳ ${esc(t)}</span>`).join('')}</div>`);
      await wait(40);
      bot.querySelectorAll('em[data-w]').forEach(e => { e.style.width = e.dataset.w + '%'; });
    }
    busy = false;
  }
  buttons.forEach(b => b.addEventListener('click', () => ask(b.dataset.id)));
  const linked = (location.hash.match(/^#ask-(q\d+)$/) || [])[1];
  ask(data.some(x => x.id === linked) ? linked : (data[1] ? data[1].id : data[0].id));
})();
"""
