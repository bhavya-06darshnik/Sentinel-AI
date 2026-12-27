"""Report exporters: Markdown, full traceable JSON bundle, and standalone printable HTML."""

from __future__ import annotations

import html
import json
import re
from typing import Any


def render_markdown(detail: dict[str, Any]) -> str:
    header = [
        f"# Investigation Report: {detail['question']}",
        "",
        f"- **Investigation ID**: `{detail['id']}`",
        f"- **Status**: `{detail['status']}`",
        f"- **Created**: `{detail['created_at']}`",
        f"- **Iterations**: `{detail.get('iteration_count', 0)}`",
        f"- **Evidence Count**: `{len(detail.get('evidence') or [])}`",
        "",
        "---",
        "",
    ]
    return "\n".join(header) + (detail.get("report_markdown") or "_Report not generated yet._")


def render_json_bundle(detail: dict[str, Any]) -> str:
    return json.dumps(detail, indent=2, default=str)


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(
        r"`([^`]+)`",
        r"<code>\1</code>",
        escaped,
    )
    escaped = re.sub(
        r"\*\*([^*]+)\*\*",
        r"<strong>\1</strong>",
        escaped,
    )
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        escaped,
    )
    escaped = re.sub(
        r"\[(E-\d{3,})\]",
        r'<a class="cite" href="#ev-\1">[\1]</a>',
        escaped,
    )
    return escaped


def render_html(detail: dict[str, Any]) -> str:
    """Render a clean standalone printable HTML report with anchored evidence cards."""
    md = detail.get("report_markdown") or "_Report not generated yet._"
    body_parts: list[str] = []
    in_table = False
    in_list = False

    def _close_blocks() -> None:
        nonlocal in_table, in_list
        if in_table:
            body_parts.append("</tbody></table>")
            in_table = False
        if in_list:
            body_parts.append("</ul>")
            in_list = False

    for raw_line in md.splitlines():
        line = raw_line.strip()
        if not line:
            _close_blocks()
            continue
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= {"-", ":", " "} for c in cells):
                continue
            if not in_table:
                if in_list:
                    body_parts.append("</ul>")
                    in_list = False
                body_parts.append("<table><thead><tr>" + "".join(f"<th>{_inline_md_to_html(c)}</th>" for c in cells) + "</tr></thead><tbody>")
                in_table = True
            else:
                body_parts.append("<tr>" + "".join(f"<td>{_inline_md_to_html(c)}</td>" for c in cells) + "</tr>")
            continue
        if line.startswith("### "):
            _close_blocks()
            body_parts.append(f"<h3>{_inline_md_to_html(line[4:])}</h3>")
        elif line.startswith("## "):
            _close_blocks()
            body_parts.append(f"<h2>{_inline_md_to_html(line[3:])}</h2>")
        elif line.startswith("# "):
            _close_blocks()
            body_parts.append(f"<h1>{_inline_md_to_html(line[2:])}</h1>")
        elif line.startswith("---"):
            _close_blocks()
            body_parts.append("<hr />")
        elif line.startswith(("- ", "* ")):
            if in_table:
                body_parts.append("</tbody></table>")
                in_table = False
            if not in_list:
                body_parts.append("<ul>")
                in_list = True
            body_parts.append(f"<li>{_inline_md_to_html(line[2:])}</li>")
        else:
            _close_blocks()
            body_parts.append(f"<p>{_inline_md_to_html(line)}</p>")
    _close_blocks()

    ev_cards = []
    for ev in detail.get("evidence") or []:
        ev_id = html.escape(ev["id"])
        src_link = (
            f'<a href="{html.escape(ev["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(ev["url"])}</a>'
            if ev.get("url")
            else html.escape(ev.get("source_name", ""))
        )
        ev_cards.append(
            f'<article id="ev-{ev_id}" class="ev-card">'
            f'<div class="ev-head"><span class="cite">{ev_id}</span> '
            f'<strong>{html.escape(ev.get("title", ""))}</strong> '
            f'<span class="meta">{html.escape(ev.get("source_type", ""))} · tier: {html.escape(ev.get("credibility_tier", ""))} · hash: {html.escape((ev.get("content_hash") or "")[:10])}</span></div>'
            f'<p>{html.escape(ev.get("snippet", ""))}</p>'
            f'<div class="ev-src">{src_link}</div>'
            f"</article>"
        )

    title = html.escape(detail["question"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Investigation Report — {title}</title>
<style>
  body {{ font-family: Inter, system-ui, -apple-system, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 32px 16px; line-height: 1.65; }}
  .container {{ max-width: 960px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 40px; box-shadow: 0 4px 24px rgba(15,23,42,.06); }}
  .badge {{ display: inline-block; font-size: 12px; font-weight: 600; background: #eef2ff; color: #3730a3; padding: 3px 10px; border-radius: 999px; margin-right: 8px; }}
  h1 {{ font-size: 1.75rem; margin-top: 12px; }}
  h2 {{ font-size: 1.25rem; margin-top: 2rem; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 0.9rem; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 0.88em; }}
  .cite {{ display: inline-block; background: #dbeafe; color: #1d4ed8; font-weight: 600; font-size: 0.8em; padding: 1px 6px; border-radius: 4px; text-decoration: none; }}
  .ev-card {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; margin: 10px 0; background: #f8fafc; }}
  .ev-head {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 6px; }}
  .meta, .ev-src {{ font-size: 0.8rem; color: #475569; word-break: break-all; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .container {{ border: none; box-shadow: none; padding: 0; }} }}
</style>
</head>
<body>
  <div class="container">
    <div>
      <span class="badge">Agentic Investigation Report</span>
      <span class="badge">{html.escape(detail['id'])}</span>
      <span class="badge">{html.escape(detail['status'])}</span>
    </div>
    <h1>{title}</h1>
    <p class="meta">Created: {html.escape(detail['created_at'])} · Evidence items: {len(detail.get('evidence') or [])} · Iterations: {detail.get('iteration_count', 0)}</p>
    <hr />
    {''.join(body_parts)}
    <h2>Detailed Evidence Cards</h2>
    {''.join(ev_cards) or '<p>No evidence recorded.</p>'}
  </div>
</body>
</html>"""
