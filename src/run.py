"""Run the access control audit on data/ and write output/findings.csv and output/report.html.

Usage: python src/run.py [data_dir] [output_dir] [as_of YYYY-MM-DD]
"""
from __future__ import annotations

import html
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COLORS = {"High": "#b42318", "Medium": "#b54708", "Low": "#475467"}


def hourly_svg(events) -> str:
    counts = Counter(e.ts.hour for e in events if e.event == audit.GRANTED)
    peak = max(counts.values()) if counts else 1
    w, h, bw = 560, 120, 560 / 24
    bars = []
    for hr in range(24):
        c = counts.get(hr, 0)
        bh = (h - 20) * (c / peak) ** 0.5 if c else 0  # square-root scale so small after-hours counts still show
        bh = max(bh, 3) if c else 0
        color = "#7a5af8" if audit.is_after_hours(audit.datetime(2026, 12, 2, hr)) else "#2e90fa"
        bars.append(f'<rect x="{hr * bw + 1:.1f}" y="{h - 16 - bh:.1f}" width="{bw - 2:.1f}" height="{bh:.1f}" fill="{color}" rx="2"/>')
        if hr % 3 == 0:
            bars.append(f'<text x="{hr * bw + 2:.1f}" y="{h - 3}" font-size="10" fill="#475467">{hr:02d}</text>')
    return f'<svg width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Arial">{"".join(bars)}</svg>'


def write_report(path: Path, events, holders, findings, issues, as_of: date) -> None:
    sev = Counter(f.severity for f in findings)
    rules = Counter((f.severity, f.rule) for f in findings)
    first, last = events[0].ts.date(), events[-1].ts.date()
    cards = [("Events reviewed", f"{len(events):,}"), ("Cardholders", len(holders)), ("High", sev.get("High", 0)),
             ("Medium", sev.get("Medium", 0)), ("Low", sev.get("Low", 0))]
    card_html = "".join(f'<div class="card"><div class="k">{k}</div><div class="v" style="color:{COLORS.get(k, "#101828")}">{v}</div></div>' for k, v in cards)
    rule_rows = "".join(f'<tr><td><span class="pill" style="background:{COLORS[s]}">{s}</span></td><td>{html.escape(r)}</td><td>{n}</td></tr>'
                        for (s, r), n in sorted(rules.items(), key=lambda kv: (audit.SEVERITY_ORDER[kv[0][0]], -kv[1])))
    top = [f for f in findings if f.severity in ("High", "Medium")][:11]
    f_rows = "".join(f'<tr><td><span class="pill" style="background:{COLORS[f.severity]}">{f.severity}</span></td><td>{html.escape(f.rule)}</td>'
                     f'<td>{html.escape(f.when[:16])}</td><td>{html.escape((f.site + " / " + f.door).strip(" /"))}</td><td>{html.escape(f.name)}</td>'
                     f'<td>{html.escape(f.detail)}</td></tr>' for f in top)
    css = (ROOT / "src" / "report.css").read_text()
    note = f"{len(issues)} input rows skipped" if issues else "All input rows read"
    path.write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Access control audit</title><style>{css}</style></head><body>
<header><h1>Access Control Audit</h1><p>Door events {first} to {last} across 3 sites, checked against cardholder status and door zones. As of {as_of}. {note}. Sample data only.</p></header>
<main><div class="cards">{card_html}</div>
<section><h2>High and medium findings</h2><table><thead><tr><th>Severity</th><th>Rule</th><th>When</th><th>Site / door</th><th>Cardholder</th><th>Detail</th></tr></thead><tbody>{f_rows}</tbody></table></section>
<div class="grid"><section><h2>Findings by rule</h2><table><tbody>{rule_rows}</tbody></table></section>
<section><h2>Badge entries by hour of day</h2>{hourly_svg(events)}<p class="note">Purple bars fall in after-hours (20:00 to 06:00). Square-root scale so small counts show.</p></section></div>
</main></body></html>""", encoding="utf-8")


def main(data: Path, out: Path, as_of: date) -> list:
    events, holders, doors, issues = audit.load(data)
    findings = audit.run_all(events, holders, doors, as_of)
    out.mkdir(parents=True, exist_ok=True)
    audit.write_findings(out / "findings.csv", findings)
    write_report(out / "report.html", events, holders, findings, issues, as_of)
    (out / "input_issues.txt").write_text("\n".join(issues) + ("\n" if issues else ""))
    return findings


if __name__ == "__main__":
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "output"
    as_of = date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3 else date(2026, 12, 15)
    f = main(data, out, as_of)
    print(Counter(x.severity for x in f))
