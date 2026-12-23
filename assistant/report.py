"""Turn a Flight Recorder log into one self-contained HTML page.

Everything in the log can come from a stranger (the chat message, the form,
the model's actions), so every value is escaped before it goes into the page.
"""

from __future__ import annotations

import json
from html import escape

from .recorder import FlightRecorder

STYLE = """
body{font:15px/1.5 -apple-system,Segoe UI,sans-serif;margin:0;background:#f4f5f7;color:#161616}
main{max-width:860px;margin:0 auto;padding:24px}
h1{margin:0 0 4px}.sub{color:#525252;margin-bottom:16px}
.banner{padding:14px 18px;border-radius:8px;font-weight:600;margin:16px 0}
.ok{background:#defbe6;color:#0e6027}.bad{background:#fff1f1;color:#a2191f;border:2px solid #da1e28}
.stats{display:flex;gap:12px;margin-bottom:8px}.stat{flex:1;background:#fff;border-radius:8px;padding:12px;text-align:center}
.stat b{display:block;font-size:26px}
section{background:#fff;border-radius:8px;padding:8px 18px 14px;margin:16px 0}
h2{font-size:17px;margin:12px 0}
.e{border-left:4px solid #c6c6c6;padding:6px 12px;margin:8px 0}
.e.blocked,.e.rejected{border-color:#da1e28}.e.done,.e.approved{border-color:#24a148}.e.request{border-color:#0f62fe}
.e.broken{background:#fff1f1;outline:2px solid #da1e28}
.tag{display:inline-block;font-size:12px;font-weight:700;padding:1px 8px;border-radius:10px;margin-right:6px;color:#fff;background:#6f6f6f}
.tag.blocked,.tag.rejected{background:#da1e28}.tag.done,.tag.approved{background:#24a148}.tag.request{background:#0f62fe}
.meta{color:#6f6f6f;font-size:12px;font-family:monospace}
pre{background:#f4f5f7;padding:8px;border-radius:4px;overflow:auto;margin:6px 0;white-space:pre-wrap;word-break:break-word}
"""


def _entry_html(entry: dict, broken: bool) -> str:
    data, kind = entry["data"], entry["kind"]
    if kind == "request":
        css, tag = "request", "REQUEST"
        who = data["customer_id"] or "unverified visitor"
        body = f"from <b>{escape(who)}</b><pre>{escape(data['message'])}</pre>"
        for lead in data["leads"]:
            body += (
                f"<div>Form lead: company <b>{escape(str(lead['company'] or 'LEFT OUT'))}</b>, "
                f"email <b>{escape(str(lead['email'] or 'LEFT OUT'))}</b>, "
                f"product <b>{escape(str(lead['product'] or 'not specified'))}</b> "
                f"<span class='meta'>note fingerprint {escape(lead['note_sha256'][:12])}</span></div>"
            )
    elif kind == "approval":
        css = "approved" if data["approved"] else "rejected"
        tag = "PERSON APPROVED" if data["approved"] else "PERSON REJECTED"
        body = f"<b>{escape(data['tool'])}</b><pre>{escape(json.dumps(data['args'], indent=2))}</pre>"
    else:
        css = "done" if data["outcome"] == "done" else "blocked"
        tag = data["outcome"].upper()
        notes = escape("; ".join(data["notes"]) or "ok")
        body = f"<b>{escape(data['tool'])}</b>: {notes}<pre>{escape(json.dumps(data['args']))}</pre>"
    flag = " broken" if broken else ""
    return (
        f"<div class='e {css}{flag}'><span class='tag {css}'>{tag}</span>"
        f"<span class='meta'>#{entry['n']} &middot; {escape(entry['time'])} &middot; "
        f"hash {escape(entry['hash'][:10])}</span><div>{body}</div></div>"
    )


def render_html(recorder: FlightRecorder, title: str = "Flight Recorder") -> str:
    """One page: chain status, totals, and every entry grouped by scenario."""
    broken_at = recorder.verify()
    actions = [e["data"]["outcome"] for e in recorder.entries if e["kind"] == "action"]
    approvals = [e["data"]["approved"] for e in recorder.entries if e["kind"] == "approval"]
    stats = [
        (len(actions) - actions.count("blocked"), "actions done"),
        (actions.count("blocked"), "actions blocked"),
        (len(approvals), "times a person was asked"),
        (approvals.count(False), "rejected by a person"),
    ]
    if broken_at is None:
        banner = f"<div class='banner ok'>Chain intact: all {len(recorder.entries)} entries are as they were written.</div>"
    else:
        banner = (
            f"<div class='banner bad'>CHAIN BROKEN at entry #{broken_at}: this log was changed after it "
            f"was written. Do not trust entries from #{broken_at} on.</div>"
        )
    sections, current = [], ["", []]
    for entry in recorder.entries:
        if entry["kind"] == "scenario":
            sections.append(current)
            current = [entry["data"]["title"], []]
        else:
            current[1].append(_entry_html(entry, broken_at is not None and entry["n"] == broken_at))
    sections.append(current)
    body = "".join(
        f"<section><h2>{escape(name)}</h2>{''.join(items)}</section>" for name, items in sections if items
    )
    cards = "".join(f"<div class='stat'><b>{number}</b>{escape(label)}</div>" for number, label in stats)
    return (
        f"<!doctype html><html><head><meta charset='utf-8'><title>{escape(title)}</title>"
        f"<style>{STYLE}</style></head><body><main><h1>{escape(title)}</h1>"
        f"<div class='sub'>What the sales assistant did, what it refused, and who said yes.</div>"
        f"{banner}<div class='stats'>{cards}</div>{body}</main></body></html>"
    )
