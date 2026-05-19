#!/usr/bin/env python3
"""
Fetch Jira child stories (with 'automation' in summary) for given epics & sprint,
compute total work-log per story, and generate CSV + HTML reports.

Usage:
    python jira_report.py --sprint "Sprint 42" --epics PROJ-100 PROJ-200
"""

import argparse, csv, html, os
from androidJiraDashborad.auth import session, JIRA_URL

API = f"{JIRA_URL}/rest/api/3"


def jql_search(jql, fields=("summary", "worklog", "assignee")):
    """Return all issues matching a JQL query (handles nextPageToken pagination)."""
    issues, token = [], None
    while True:
        body = {"jql": jql, "maxResults": 100, "fields": list(fields)}
        if token:
            body["nextPageToken"] = token
        resp = session.post(f"{API}/search/jql", json=body).json()
        issues.extend(resp.get("issues", []))
        if resp.get("isLast", True):
            break
        token = resp.get("nextPageToken")
        if not token:
            break
    return issues


def get_full_worklog(issue_key):
    """Fetch complete worklog for an issue (paginates if > 20 entries)."""
    worklogs, start = [], 0
    while True:
        data = session.get(
            f"{API}/issue/{issue_key}/worklog", params={"startAt": start, "maxResults": 100}
        ).json()
        worklogs.extend(data.get("worklogs", []))
        if start + data.get("maxResults", 100) >= data.get("total", 0):
            break
        start += data.get("maxResults", 100)
    return worklogs


def seconds_to_friendly(total_secs):
    """Convert seconds → '3d 2h 30m' string."""
    days, rem = divmod(total_secs, 8 * 3600)  # Jira default: 8h/day
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    return " ".join(parts) or "0m"


def get_total_worklog_secs(issue_key):
    """Sum worklog seconds for an issue AND all its subtasks."""
    total = sum(w.get("timeSpentSeconds", 0) for w in get_full_worklog(issue_key))
    # fetch subtasks and add their worklogs
    subtasks = jql_search(f'parent = {issue_key}', fields=("summary",))
    for sub in subtasks:
        total += sum(w.get("timeSpentSeconds", 0) for w in get_full_worklog(sub["key"]))
    return total


def fetch_automation_stories(sprint, epics):
    """Return list of dicts {epic, key, summary, worklog_seconds, worklog_friendly}."""
    rows = []
    for epic in epics:
        jql = (
            f'"Epic Link" = {epic} AND sprint = "{sprint}" '
            f'AND summary ~ "Regression"'
        )
        issues = jql_search(jql)
        for issue in issues:
            key = issue["key"]
            summary = issue["fields"]["summary"]
            assignee = issue["fields"].get("assignee")
            assignee_name = assignee["displayName"] if assignee else "Unassigned"
            total_secs = get_total_worklog_secs(key)
            rows.append(
                {
                    "Epic ID": epic,
                    "Story Key": key,
                    "Summary": summary,
                    "Assignee": assignee_name,
                    "Work Log (seconds)": total_secs,
                    "Work Log": seconds_to_friendly(total_secs),
                    })
    return rows


# ── Report generators ────────────────────────────────────────────────────────

def write_csv(rows, path="report.csv"):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"CSV  → {os.path.abspath(path)}")


def write_html(rows, path="report.html"):
    if not rows:
        return
    cols = list(rows[0].keys())
    th = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    trs = "\n".join(
        "<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in cols) + "</tr>"
        for r in rows
    )
    page = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Automation Work-Log Report</title>
<style>
  body {{font-family:Arial,sans-serif;margin:40px}}
  table {{border-collapse:collapse;width:100%}}
  th,td {{border:1px solid #ccc;padding:8px 12px;text-align:left}}
  th {{background:#0052cc;color:#fff}}
  tr:nth-child(even) {{background:#f4f5f7}}
</style></head>
<body>
<h2>Automation Work-Log Report</h2>
<table><thead><tr>{th}</tr></thead><tbody>
{trs}
</tbody></table></body></html>"""
    with open(path, "w") as f:
        f.write(page)
    print(f"HTML → {os.path.abspath(path)}")


# ── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jira Automation Work-Log Reporter")
    parser.add_argument("--sprint", required=True, help="Sprint name (e.g. 'Sprint 42')")
    parser.add_argument("--epics", required=True, nargs="+", help="One or more Epic keys (e.g. PROJ-100)")
    args = parser.parse_args()

    print(f"Fetching stories for sprint='{args.sprint}', epics={args.epics} …")
    data = fetch_automation_stories(args.sprint, args.epics)

    if not data:
        print("No matching stories found.")
    else:
        print(f"Found {len(data)} stories.")
        write_csv(data)
        write_html(data)
