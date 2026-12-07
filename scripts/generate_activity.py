import html
import json
import os
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

USERNAME = "Beluga00x"
TZ_LK = timezone(timedelta(hours=5, minutes=30))


def get_token():
    for key in ("GH_STATS_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    try:
        tok = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=3).strip()
        if tok:
            return tok
    except Exception:
        pass
    return None


def gh_get(url: str, token: str = None):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    return json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))


def truncate(text: str, limit: int) -> str:
    text = (text or "").replace("\r", " ").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def format_lk_time(iso_ts: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(TZ_LK)
        return dt.strftime("%b %d • %H:%M")
    except Exception:
        return iso_ts[:16]


def fetch_recent_events(limit: int = 4):
    token = get_token()
    try:
        events = gh_get(f"https://api.github.com/users/{USERNAME}/events/public?per_page=30", token)
    except Exception:
        events = []

    events.sort(key=lambda e: e.get("created_at", ""), reverse=True)

    rows = []
    commit_cache = {}
    for ev in events:
        etype = ev.get("type", "")
        repo = (ev.get("repo") or {}).get("name", "")
        payload = ev.get("payload") or {}
        created_at = ev.get("created_at", "")
        time_str = format_lk_time(created_at)
        short_repo = repo.split("/", 1)[-1] if "/" in repo else repo

        if etype == "PushEvent":
            head_sha = payload.get("head", "")
            ref = (payload.get("ref") or "refs/heads/main").split("/")[-1]
            msg = ""
            if head_sha and repo:
                cache_key = f"{repo}@{head_sha}"
                if cache_key not in commit_cache:
                    try:
                        c_data = gh_get(f"https://api.github.com/repos/{repo}/commits/{head_sha}", token)
                        commit_cache[cache_key] = (c_data.get("commit") or {}).get("message", "")
                    except Exception:
                        commit_cache[cache_key] = ""
                msg = commit_cache[cache_key]

            # Skip automated bot telemetry commits so real work stays highlighted
            if "[skip ci]" in msg or "auto-update live GitHub telemetry" in msg:
                continue

            badge = "PUSH"
            color = "#22D3EE"
            desc = truncate(msg.splitlines()[0], 46) if msg else f"Pushed to {ref} ({head_sha[:7]})"
            target = f"{short_repo} ({ref})"

        elif etype == "ReleaseEvent":
            rel = payload.get("release") or {}
            tag = rel.get("tag_name") or "release"
            rname = rel.get("name") or tag
            badge = "RELEASE"
            color = "#39D353"
            target = f"{short_repo} [{tag}]"
            desc = truncate(rname, 46)

        elif etype == "CreateEvent":
            ref_type = payload.get("ref_type") or "repo"
            ref_name = payload.get("ref") or ""
            badge = "CREATE"
            color = "#A855F7"
            target = short_repo
            desc = f"Created {ref_type}" + (f" ({truncate(ref_name, 26)})" if ref_name else "")

        elif etype == "PullRequestEvent":
            action = payload.get("action") or "updated"
            pr = payload.get("pull_request") or {}
            badge = "PR"
            color = "#38BDF8"
            target = f"{short_repo} #{pr.get('number', '')}"
            desc = truncate(f"{action.title()}: {pr.get('title', 'Pull Request')}", 46)

        elif etype == "IssuesEvent":
            action = payload.get("action") or "updated"
            issue = payload.get("issue") or {}
            badge = "ISSUE"
            color = "#F59E0B"
            target = f"{short_repo} #{issue.get('number', '')}"
            desc = truncate(f"{action.title()}: {issue.get('title', 'Issue')}", 46)

        elif etype == "ForkEvent":
            badge = "FORK"
            color = "#DEA584"
            target = short_repo
            desc = f"Forked repository {repo}"

        elif etype == "WatchEvent":
            badge = "STAR"
            color = "#F1E05A"
            target = short_repo
            desc = f"Starred repository {repo}"

        else:
            continue

        rows.append({
            "badge": badge,
            "color": color,
            "target": truncate(target, 34),
            "desc": truncate(desc, 44),
            "time": time_str,
        })
        if len(rows) >= limit:
            break

    if not rows:
        rows = [{
            "badge": "ACTIVE",
            "color": "#22D3EE",
            "target": USERNAME,
            "desc": "Monitoring repositories for next push event",
            "time": "UTC+5:30",
        }]
    return rows


def build_svg(rows) -> str:
    row_items = []
    for idx, r in enumerate(rows):
        y = 58 + idx * 36
        b = html.escape(r["badge"])
        c = r["color"]
        tgt = html.escape(r["target"])
        dsc = html.escape(r["desc"])
        tm = html.escape(r["time"])
        delay = round(idx * 0.4, 2)

        row_items.append(f"""
  <g transform="translate(20, {y})">
    <rect width="840" height="30" rx="6" fill="#161B22" stroke="#262C36" stroke-width="0.9" />
    <circle cx="14" cy="15" r="3" fill="{c}" class="pulse-dot" style="animation-delay:{delay}s" />
    <rect x="26" y="6" width="64" height="18" rx="4" fill="#0D1117" stroke="{c}" stroke-width="0.8" />
    <text x="58" y="18.5" text-anchor="middle" class="mono" font-size="8.5" font-weight="700" fill="{c}">{b}</text>
    <text x="102" y="19" class="mono" font-size="10" font-weight="700" fill="#F0F6FC">{tgt}</text>
    <text x="346" y="19" class="sans" font-size="11.5" fill="#C9D1D9">{dsc}</text>
    <text x="826" y="19" text-anchor="end" class="mono" font-size="9.5" fill="#8B949E">{tm}</text>
  </g>""")

    rows_svg = "\n".join(row_items)
    latest_time = html.escape(rows[0]["time"]) if rows else "LIVE"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 214" width="100%" height="100%" fill="none">
  <defs>
    <style>
      .mono {{ font-family: ui-monospace, SFMono-Regular, "Fira Code", Menlo, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
      @keyframes pulseLed {{
        0%, 100% {{ opacity: 0.45; }}
        50%      {{ opacity: 1; }}
      }}
      .pulse-dot {{ animation: pulseLed 2s ease-in-out infinite; }}
    </style>
    <linearGradient id="feedAccent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED"/>
      <stop offset="50%" stop-color="#38BDF8"/>
      <stop offset="100%" stop-color="#34D399"/>
    </linearGradient>
    <pattern id="feedGrid" width="14" height="14" patternUnits="userSpaceOnUse">
      <path d="M 14 0 L 0 0 0 14" fill="none" stroke="#1E293B" stroke-width="0.5" stroke-opacity="0.45"/>
    </pattern>
  </defs>

  <rect x="1.5" y="1.5" width="877" height="211" rx="12" fill="#080C16" stroke="#263147" stroke-width="1.3" />
  <rect x="1.5" y="1.5" width="877" height="211" rx="12" fill="url(#feedGrid)" />
  <line x1="20" y1="2" x2="860" y2="2" stroke="url(#feedAccent)" stroke-width="2" />

  <!-- Top Header -->
  <g transform="translate(20, 24)">
    <rect width="6" height="12" rx="1" fill="#38BDF8" />
    <text x="14" y="10" class="mono" font-size="10" font-weight="700" fill="#38BDF8">GITHUB // REAL-TIME ACTIVITY &amp; COMMIT STREAM</text>

    <rect x="618" y="-5" width="222" height="20" rx="10" fill="#0F172A" stroke="#38BDF8" stroke-opacity="0.5" stroke-width="0.8" />
    <circle cx="631" cy="5" r="3" fill="#34D399" class="pulse-dot" />
    <text x="641" y="8.5" class="mono" font-size="8.5" font-weight="700" fill="#38BDF8">LATEST: {latest_time} (UTC+5:30)</text>
  </g>
  <line x1="20" y1="43" x2="860" y2="43" stroke="#1E293B" stroke-width="1" />

  <!-- Live Event Rows -->
  {rows_svg}
</svg>"""
    return svg


def main():
    print(f"Fetching live GitHub activity events for {USERNAME}...")
    rows = fetch_recent_events(limit=4)
    svg = build_svg(rows)
    ET.fromstring(svg)

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_path = os.path.join(assets_dir, "github-live-activity.svg")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved {out_path} with {len(rows)} live events!")


if __name__ == "__main__":
    main()
