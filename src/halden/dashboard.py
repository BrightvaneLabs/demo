"""Build a static HTML dashboard (dashboard/index.html) from the prod marts.

One self-contained file with no server and no external libraries: charts are inline SVG and the
"Ask your data" panel uses a few lines of inline JavaScript, so the page can be hosted anywhere
(e.g. GitHub Pages). Also reports how many data tests passed in the last dbt run.
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path

from halden import ai_panel
from halden.assistant import warehouse as wh

VIOLET, CYAN, ROSE, GREEN = "#a78bfa", "#22d3ee", "#fb7185", "#34d399"


def money(v: float, decimals: int = 0) -> str:
    sign = "−" if v < 0 else ""
    v = abs(v)
    if v >= 1_000_000:
        return f"{sign}${v / 1_000_000:.2f}M"
    if v >= 10_000:
        return f"{sign}${v / 1_000:.1f}k"
    return f"{sign}${v:,.{decimals}f}"


def monthly_chart(rows: list[tuple]) -> str:
    """Grouped bars: net revenue (violet) and contribution profit (cyan) per month."""
    w, h, pad_l, pad_b, pad_t = 920, 300, 64, 34, 16
    top = max(r[1] for r in rows) * 1.08
    slot = (w - pad_l) / len(rows)
    bar = slot * 0.32
    y = lambda v: pad_t + (h - pad_t - pad_b) * (1 - v / top)
    parts = []
    for i in range(5):
        v = top * i / 4
        parts.append(f'<line x1="{pad_l}" x2="{w}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="rgba(255,255,255,.07)"/>'
                     f'<text x="{pad_l - 10}" y="{y(v) + 4:.1f}" text-anchor="end">{money(v)}</text>')
    for i, (month, revenue, profit) in enumerate(rows):
        x = pad_l + i * slot + slot * 0.16
        parts.append(f'<rect x="{x:.1f}" y="{y(revenue):.1f}" width="{bar:.1f}" height="{y(0) - y(revenue):.1f}" rx="3" fill="{VIOLET}"><title>{month:%b %Y} revenue {money(revenue)}</title></rect>')
        parts.append(f'<rect x="{x + bar + 3:.1f}" y="{y(max(profit, 0)):.1f}" width="{bar:.1f}" height="{abs(y(0) - y(profit)):.1f}" rx="3" fill="{CYAN}"><title>{month:%b %Y} contribution profit {money(profit)}</title></rect>')
        parts.append(f'<text x="{x + bar:.1f}" y="{h - 10}" text-anchor="middle">{month:%b}</text>')
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Monthly net revenue and contribution profit">{"".join(parts)}</svg>'


def product_chart(rows: list[tuple]) -> str:
    """Horizontal bars of net profit per product; losses in red."""
    w, row_h, label_w = 920, 30, 210
    lo, hi = min(min(r[1] for r in rows), 0), max(r[1] for r in rows)
    span = hi - lo
    x = lambda v: label_w + 6 + (w - label_w - 96) * (v - lo) / span
    zero = x(0)
    parts = [f'<line x1="{zero:.1f}" x2="{zero:.1f}" y1="0" y2="{len(rows) * row_h}" stroke="rgba(255,255,255,.18)"/>']
    for i, (name, profit, margin) in enumerate(rows):
        yy = i * row_h
        colour = ROSE if profit < 0 else VIOLET
        left, width = (x(profit), zero - x(profit)) if profit < 0 else (zero, x(profit) - zero)
        parts.append(f'<text x="{label_w - 12}" y="{yy + 19}" text-anchor="end" class="lbl">{html.escape(name)}</text>'
                     f'<rect x="{left:.1f}" y="{yy + 7}" width="{max(width, 1):.1f}" height="16" rx="3" fill="{colour}"><title>{html.escape(name)}: {money(profit)} ({margin:.1%})</title></rect>'
                     + (f'<text x="{left + width + 8:.1f}" y="{yy + 19}">{money(profit)}</text>' if profit >= 0
                        else f'<text x="{zero + 8:.1f}" y="{yy + 19}" style="fill:{ROSE}">{money(profit)}</text>'))
    return f'<svg viewBox="0 0 {w} {len(rows) * row_h}" role="img" aria-label="Net profit by product">{"".join(parts)}</svg>'


def tests_passed(run_results: Path) -> tuple[int, int]:
    if not run_results.exists():
        return 0, 0
    results = json.loads(run_results.read_text())["results"]
    tests = [r for r in results if r["unique_id"].startswith("test.")]
    return sum(r["status"] == "pass" for r in tests), len(tests)


def build(warehouse: Path, out: Path, run_results: Path, questions: Path, report: Path) -> Path:
    with wh.connect(warehouse) as con:
        kpi = con.execute("""
            select sum(net_revenue), sum(gross_profit), sum(ad_spend), sum(contribution_profit),
                   sum(net_revenue) / sum(orders), sum(net_revenue) / sum(ad_spend), max(kpi_date)
            from prod.mart_daily_kpis""").fetchall()[0]
        months = con.execute("""
            select date_trunc('month', kpi_date) as m, sum(net_revenue), sum(contribution_profit)
            from prod.mart_daily_kpis group by 1 order by 1""").fetchall()
        products = con.execute("""
            select product_name, sum(net_profit) as profit, sum(net_profit) / sum(net_revenue)
            from prod.mart_product_profit group by 1 order by profit desc""").fetchall()
        worst = con.execute("""
            select product_name, sum(net_revenue), sum(net_profit), sum(refunds) / sum(net_revenue)
            from prod.mart_product_profit group by 1 order by sum(net_profit) limit 1""").fetchall()[0]
        channels = con.execute("""
            select channel, sum(orders), sum(net_revenue), sum(ad_spend),
                   sum(net_revenue) / nullif(sum(ad_spend), 0), sum(profit_after_ads) / nullif(sum(ad_spend), 0),
                   sum(ad_spend) / nullif(sum(new_customers), 0)
            from prod.mart_channel_performance group by 1 order by 3 desc""").fetchall()
        answers, ai_meta = ai_panel.collect(con, questions, report)

    revenue, gross_profit, ad_spend, contribution, aov, rpad, last_day = kpi
    passed, total = tests_passed(run_results)
    tiles = [("Net revenue · 12 months", money(revenue)), ("Gross profit", money(gross_profit)), ("Ad spend", money(ad_spend)),
             ("Contribution profit", money(contribution)), ("Average order value", money(aov, 2)), ("Revenue per ad dollar", f"${rpad:.2f}")]
    channel_rows = "".join(
        f"<tr><td>{c}</td><td>{o:,}</td><td>{money(r)}</td><td>{money(s) if s else '—'}</td>"
        f"<td>{f'${x:.2f}' if x else '—'}</td><td class='{'pos' if (p or 0) > 0 else ''}'>{f'${p:.2f}' if p else '—'}</td>"
        f"<td>{money(cpn, 2) if cpn else '—'}</td></tr>"
        for c, o, r, s, x, p, cpn in channels)

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Halden &amp; Co. — business numbers (demo)</title>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono&display=swap" rel="stylesheet">
<style>
:root{{--bg:#050509;--s:#0b0b12;--s2:#10101a;--line:rgba(255,255,255,.08);--t:#ececf3;--t2:#a3a3b8;--t3:#8a8aa0}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.5 Geist,system-ui,sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1080px;margin:0 auto;padding:48px 24px 64px}}
header{{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap;margin-bottom:32px}}
h1{{font-size:34px;letter-spacing:-.03em;margin:0;font-weight:600}}h2{{font-size:18px;margin:0 0 16px;font-weight:600;letter-spacing:-.01em}}
.mono{{font-family:'Geist Mono',monospace;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--t3)}}
.badges{{display:flex;gap:8px;flex-wrap:wrap}}.badge{{font-family:'Geist Mono',monospace;font-size:12px;padding:5px 10px;border-radius:99px;border:1px solid var(--line)}}
.badge.demo{{color:#fbbf24;border-color:rgba(251,191,36,.3);background:rgba(251,191,36,.07)}}.badge.ok{{color:{GREEN};border-color:rgba(52,211,153,.3);background:rgba(52,211,153,.07)}}
.tiles{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:20px}}
.tile,.panel{{background:linear-gradient(180deg,rgba(255,255,255,.035),rgba(255,255,255,.012));border:1px solid var(--line);border-radius:16px}}
.tile{{padding:18px 20px}}.tile b{{display:block;font-size:28px;font-weight:600;letter-spacing:-.03em;margin-top:6px}}
.panel{{padding:24px;margin-bottom:20px}}svg{{width:100%;height:auto;display:block}}svg text{{fill:var(--t3);font:11px 'Geist Mono',monospace}}svg text.lbl{{fill:var(--t2);font:13px Geist,sans-serif}}
.legend{{display:flex;gap:18px;font-size:13px;color:var(--t2);margin:-6px 0 12px}}.legend i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}}
.insight{{border-color:rgba(251,113,133,.35);background:rgba(251,113,133,.06)}}.insight p{{margin:0;font-size:16px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:right;padding:10px 8px;border-bottom:1px solid var(--line)}}th:first-child,td:first-child{{text-align:left}}
th{{font-family:'Geist Mono',monospace;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--t3);font-weight:500}}td.pos{{color:{GREEN}}}
footer{{margin-top:28px;color:var(--t3);font-size:13px}}header .mono a,footer a{{color:#a78bfa;text-decoration:none}}
@media(max-width:720px){{.tiles{{grid-template-columns:1fr 1fr}}h1{{font-size:26px}}}}
{ai_panel.CSS}</style></head><body><div class="wrap">
<header><div><p class="mono"><a href="https://brightvanelabs.github.io/">← Brightvane</a> · demo</p><h1>Halden &amp; Co. — business numbers</h1></div>
<div class="badges"><span class="badge demo">Fictional company · sample data</span><span class="badge ok">✓ {passed} of {total} data tests passed</span><span class="badge">Data through {last_day:%d %b %Y}</span><a class="badge" href="#ask" style="color:#a78bfa;text-decoration:none">Ask your data ↓</a></div></header>
<div class="tiles">{"".join(f'<div class="tile"><span class="mono">{k}</span><b>{v}</b></div>' for k, v in tiles)}</div>
<div class="panel insight"><p class="mono" style="color:{ROSE};margin-bottom:6px">Worth a look</p>
<p><b>{html.escape(worst[0])}</b> brought in {money(worst[1])} but <b>lost {money(-worst[2])}</b> after product cost, shipping, ad spend and refunds ({worst[3]:.0%} of its revenue was refunded).</p></div>
{ai_panel.render(answers, ai_meta)}
<div class="panel"><h2>Revenue and contribution profit by month</h2>
<div class="legend"><span><i style="background:{VIOLET}"></i>Net revenue</span><span><i style="background:{CYAN}"></i>Contribution profit (after ad spend)</span></div>{monthly_chart(months)}</div>
<div class="panel"><h2>Net profit by product · 12 months</h2>{product_chart(products)}</div>
<div class="panel"><h2>Marketing channels · 12 months</h2><table><thead><tr><th>Channel</th><th>Orders</th><th>Net revenue</th><th>Ad spend</th><th>Revenue per $</th><th>Profit per $</th><th>Cost per new customer</th></tr></thead><tbody>{channel_rows}</tbody></table></div>
<footer>Built by <a href="https://brightvanelabs.github.io/">Brightvane</a> with dbt + DuckDB. Every number comes from tested models in the <code>prod</code> schema. Generated {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC.<br>Code: <a href="https://github.com/BrightvaneLabs/demo">github.com/BrightvaneLabs/demo</a> · Want this on your own data? <a href="https://brightvanelabs.github.io/contact.html">Book a free call</a></footer>
</div><script>{ai_panel.JS}</script></body></html>"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warehouse", type=Path, default=Path("data/warehouse.duckdb"))
    parser.add_argument("--out", type=Path, default=Path("dashboard/index.html"))
    parser.add_argument("--run-results", type=Path, default=Path("dbt/target/run_results.json"))
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.yaml"))
    parser.add_argument("--eval-report", type=Path, default=Path("eval/report.json"))
    args = parser.parse_args()
    print(f"wrote {build(args.warehouse, args.out, args.run_results, args.questions, args.eval_report)}")


if __name__ == "__main__":
    main()
