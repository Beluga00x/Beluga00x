import json
import math
import os
import re
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

USERNAME = "Beluga00x"
TIMEZONE = "Asia/Colombo"

LANG_COLORS = {
    "Python": "#4F8EF7",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "C": "#F43F5E",
    "C++": "#F43F5E",
    "C / C++": "#F43F5E",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Shell": "#22C55E",
    "PowerShell": "#38BDF8",
    "Go": "#00ADD8",
    "C#": "#A855F7",
    "Rust": "#DEA584",
    "Batchfile": "#C1F12E",
    "Other": "#2DD4BF",
}
FALLBACK_PALETTE = ["#4F8EF7", "#F1E05A", "#2DD4BF", "#F43F5E", "#A855F7"]


def get_auth_token():
    """Return PAT (GH_STATS_TOKEN), GITHUB_TOKEN, or gh CLI token if available."""
    for env_key in ("GH_STATS_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val, env_key == "GH_STATS_TOKEN"
    try:
        tok = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=3).strip()
        if tok:
            return tok, True
    except Exception:
        pass
    return None, False


def compute_streaks_from_days(days_list):
    """Compute current streak, longest streak, and ranges from sorted [(date_str, count_or_level)]."""
    if not days_list:
        return {
            "current_streak": "0",
            "current_range": "No recent activity",
            "longest_streak": "0",
            "longest_range": "No streaks yet",
        }

    def fmt_short(d_str):
        dt = datetime.strptime(d_str, "%Y-%m-%d")
        return dt.strftime("%b ") + str(dt.day)

    # Longest streak across the calendar
    best_len = 0
    best_start = best_end = None
    cur_len = 0
    cur_start = None

    for d_str, val in days_list:
        if val > 0:
            if cur_len == 0:
                cur_start = d_str
            cur_len += 1
            if cur_len >= best_len:
                best_len = cur_len
                best_start, best_end = cur_start, d_str
        else:
            cur_len = 0
            cur_start = None

    # Current streak ending today (or yesterday if today hasn't had a commit yet)
    idx = len(days_list) - 1
    if days_list[idx][1] == 0 and idx > 0 and days_list[idx - 1][1] > 0:
        idx -= 1

    active_cur = 0
    cur_end_s = days_list[idx][0] if idx >= 0 and days_list[idx][1] > 0 else None
    cur_start_s = cur_end_s
    while idx >= 0 and days_list[idx][1] > 0:
        cur_start_s = days_list[idx][0]
        active_cur += 1
        idx -= 1

    return {
        "current_streak": str(active_cur),
        "current_range": (f"{fmt_short(cur_start_s)} to {fmt_short(cur_end_s)}" if active_cur > 0 else "No active streak"),
        "longest_streak": str(best_len),
        "longest_range": (f"{fmt_short(best_start)} to {fmt_short(best_end)}" if best_len > 0 else "No streaks yet"),
    }


def fetch_streak_and_contribs(token, has_pat):
    """Fetch total contributions, current streak, and longest streak from live GitHub sources."""
    # 1. If PAT is available, GraphQL gives exact public + private contributions
    if token and has_pat:
        try:
            query = """
            query($login: String!) {
              user(login: $login) {
                contributionsCollection {
                  contributionCalendar {
                    totalContributions
                    weeks {
                      contributionDays {
                        date
                        contributionCount
                      }
                    }
                  }
                }
              }
            }
            """
            payload = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0",
                },
            )
            res = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8"))
            cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
            days_list = []
            for wk in cal["weeks"]:
                for d in wk["contributionDays"]:
                    days_list.append((d["date"], int(d["contributionCount"])))
            days_list.sort(key=lambda x: x[0])
            streaks = compute_streaks_from_days(days_list)
            first_dt = datetime.strptime(days_list[0][0], "%Y-%m-%d")
            streaks["total_contribs"] = str(int(cal["totalContributions"]))
            streaks["total_range"] = f"{first_dt.strftime('%b')} {first_dt.day}, {first_dt.year} - Present"
            return streaks
        except Exception:
            pass

    # 2. Primary live public source: streak-stats.demolab.com
    try:
        u_streak = f"https://streak-stats.demolab.com/?user={USERNAME}&timezone={TIMEZONE}"
        req_streak = urllib.request.Request(u_streak, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req_streak, timeout=12).read().decode("utf-8")
        texts = [s.strip() for s in re.findall(r"<text[^>]*>([^<]+)</text>", raw) if s.strip()]
        if len(texts) >= 9 and texts[0].replace(",", "").isdigit():
            return {
                "total_contribs": texts[0].replace(",", ""),
                "total_range": texts[2],
                "current_streak": texts[5].replace(",", ""),
                "current_range": texts[4].replace(" - ", " to "),
                "longest_streak": texts[6].replace(",", ""),
                "longest_range": texts[8].replace(" - ", " to "),
            }
    except Exception:
        pass

    # 3. Direct GitHub public contributions HTML fallback
    try:
        u_html = f"https://github.com/users/{USERNAME}/contributions"
        html = urllib.request.urlopen(urllib.request.Request(u_html, headers={"User-Agent": "Mozilla/5.0"}), timeout=12).read().decode("utf-8")
        tot_m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
        days_list = []
        for tag in re.finditer(r"<td\b[^>]*>", html):
            t = tag.group(0)
            dm = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', t)
            lm = re.search(r'data-level="([0-4])"', t)
            if dm and lm:
                days_list.append((dm.group(1), int(lm.group(1))))
        days_list.sort(key=lambda x: x[0])
        streaks = compute_streaks_from_days(days_list)
        streaks["total_contribs"] = tot_m.group(1).replace(",", "") if tot_m else "0"
        streaks["total_range"] = "Last 12 Months"
        return streaks
    except Exception:
        pass

    return {
        "total_contribs": "0",
        "total_range": "Last 12 Months",
        "current_streak": "0",
        "current_range": "No active streak",
        "longest_streak": "0",
        "longest_range": "No streaks yet",
    }


def normalize_percentages(items_dict, max_items=5):
    """Return ordered [(name, pct_int, color)] summing to 100%."""
    cleaned = {k: v for k, v in items_dict.items() if v > 0}
    if not cleaned:
        return [("Python", 100, LANG_COLORS["Python"])]

    sorted_items = sorted(cleaned.items(), key=lambda kv: kv[1], reverse=True)
    if len(sorted_items) > max_items:
        top = sorted_items[: max_items - 1]
        other_sum = sum(v for _, v in sorted_items[max_items - 1 :])
        # Merge if "Other" already exists in top
        top_dict = dict(top)
        top_dict["Other"] = top_dict.get("Other", 0) + other_sum
        sorted_items = sorted(top_dict.items(), key=lambda kv: kv[1], reverse=True)

    total = sum(v for _, v in sorted_items)
    raw_pcts = [(name, (val / total) * 100.0) for name, val in sorted_items]
    floored = [(name, int(math.floor(p)), p - math.floor(p)) for name, p in raw_pcts]
    remainder = 100 - sum(p for _, p, _ in floored)
    # Distribute remainder to largest fractional parts
    by_frac = sorted(range(len(floored)), key=lambda i: floored[i][2], reverse=True)
    pcts = [p for _, p, _ in floored]
    for i in range(remainder):
        pcts[by_frac[i]] += 1

    result = []
    for idx, (name, _) in enumerate(sorted_items):
        if pcts[idx] <= 0:
            continue
        color = LANG_COLORS.get(name, FALLBACK_PALETTE[idx % len(FALLBACK_PALETTE)])
        result.append((name, pcts[idx], color))
    return result


def fetch_data():
    token, has_pat = get_auth_token()
    headers = {"User-Agent": "Mozilla/5.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    streak_data = fetch_streak_and_contribs(token, has_pat)

    hourly_counts = [0] * 24
    repo_lang_counts = {}
    commit_lang_counts = {}
    tz_lk = timezone(timedelta(hours=5, minutes=30))

    try:
        req_repos = urllib.request.Request(
            f"https://api.github.com/users/{USERNAME}/repos?sort=pushed&per_page=100",
            headers=headers,
        )
        all_repos = json.loads(urllib.request.urlopen(req_repos, timeout=12).read().decode("utf-8"))
        repos = [r for r in all_repos if not r.get("fork")]

        for r in repos:
            primary_lang = r.get("language") or "Other"
            repo_lang_counts[primary_lang] = repo_lang_counts.get(primary_lang, 0) + 1

        # Count real user commits (excluding bots) per language and per hour across non-fork repos
        for r in repos[:25]:
            r_name = r["full_name"]
            p_lang = r.get("language") or "Other"
            user_commits = 0
            try:
                for page in range(1, 4):
                    c_req = urllib.request.Request(
                        f"https://api.github.com/repos/{r_name}/commits?per_page=100&page={page}",
                        headers=headers,
                    )
                    commits = json.loads(urllib.request.urlopen(c_req, timeout=6).read().decode("utf-8"))
                    if not commits:
                        break
                    for c in commits:
                        author_login = (c.get("author") or {}).get("login", "")
                        commit_author = (c.get("commit", {}).get("author") or {}).get("name", "")
                        if "bot" in author_login.lower() or "github-actions" in commit_author.lower():
                            continue
                        user_commits += 1
                        date_str = c["commit"]["author"]["date"]
                        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                        dt_lk = dt.astimezone(tz_lk)
                        hourly_counts[dt_lk.hour] += 1
                    if len(commits) < 100:
                        break
            except Exception:
                pass
            if user_commits > 0:
                commit_lang_counts[p_lang] = commit_lang_counts.get(p_lang, 0) + user_commits
    except Exception:
        pass

    if sum(hourly_counts) == 0:
        hourly_counts = [9, 8, 25, 3, 2, 1, 3, 1, 1, 4, 6, 8, 8, 9, 4, 5, 13, 12, 16, 32, 29, 20, 5, 10]
    if not repo_lang_counts:
        repo_lang_counts = {"Rust": 1, "JavaScript": 1, "C#": 1, "Python": 1, "Other": 1}
    if not commit_lang_counts:
        commit_lang_counts = {"Rust": 10, "JavaScript": 5, "C#": 3, "Python": 3, "Other": 2}

    return {
        "hourly": hourly_counts,
        "repo_langs_pct": normalize_percentages(repo_lang_counts, max_items=5),
        "commit_langs_pct": normalize_percentages(commit_lang_counts, max_items=5),
        "streak": streak_data,
    }


def build_language_matrix(items, prefix, x_left, y_top, panel_w):
    """Build a segmented proportion bar + animated horizontal progress meters."""
    inner_w = panel_w - 56
    seg_x = x_left + 28
    seg_y = y_top + 56
    clip_id = f"segclip_{prefix}"

    segments = []
    cur_x = seg_x
    for idx, (name, pct, color) in enumerate(items):
        seg_w = (pct / 100.0) * inner_w
        if idx == len(items) - 1:
            seg_w = (seg_x + inner_w) - cur_x
        segments.append(
            f'<rect x="{cur_x:.1f}" y="{seg_y}" width="{max(seg_w, 2.0):.1f}" height="12" fill="{color}"/>'
        )
        cur_x += seg_w

    rows = []
    css_rules = []
    kf_rules = []
    bar_max_w = inner_w - 170
    for idx, (name, pct, color) in enumerate(items, start=1):
        ry = y_top + 98 + (idx - 1) * 36
        bw = max((pct / 100.0) * bar_max_w, 6.0)
        cls_name = f"langbar-{prefix}{idx}"
        kf_name = f"grow_{prefix}{idx}"
        css_rules.append(
            f".{cls_name} {{ animation: {kf_name} 1.1s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}"
        )
        kf_rules.append(
            f"@keyframes {kf_name} {{ 0% {{ width: 0px; }} 100% {{ width: {bw:.1f}px; }} }}"
        )
        rows.append(
            f'<circle cx="{seg_x + 6}" cy="{ry - 4}" r="4.5" fill="{color}"/>\n'
            f'  <text x="{seg_x + 20}" y="{ry}" font-size="13.5" font-weight="600" fill="#E2E8F0">{name}</text>\n'
            f'  <rect x="{seg_x + 122}" y="{ry - 10}" width="{bar_max_w:.1f}" height="9" rx="4.5" fill="#131B2E"/>\n'
            f'  <rect class="{cls_name}" x="{seg_x + 122}" y="{ry - 10}" width="{bw:.1f}" height="9" rx="4.5" fill="{color}"/>\n'
            f'  <text x="{seg_x + inner_w}" y="{ry}" text-anchor="end" font-size="13" font-weight="700" fill="{color}">{pct}%</text>'
        )

    seg_markup = (
        f'<clipPath id="{clip_id}"><rect x="{seg_x}" y="{seg_y}" width="{inner_w}" height="12" rx="6"/></clipPath>\n'
        f'  <g clip-path="url(#{clip_id})">\n    ' + "\n    ".join(segments) + "\n  </g>"
    )
    return seg_markup, "\n  ".join(rows), "\n".join(css_rules), "\n".join(kf_rules)


def build_smooth_waveform(points, y_base):
    """Build smooth quadratic midpoint Bezier stroke path and closed area path."""
    if not points:
        return "", ""
    if len(points) == 1:
        x, y = points[0]
        return f"M {x:.1f},{y:.1f}", f"M {x:.1f},{y_base:.1f} L {x:.1f},{y:.1f} L {x:.1f},{y_base:.1f} Z"

    stroke_parts = [f"M {points[0][0]:.1f},{points[0][1]:.1f}"]
    for i in range(1, len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        mx = (x0 + x1) / 2.0
        my = (y0 + y1) / 2.0
        stroke_parts.append(f"Q {x0:.1f},{y0:.1f} {mx:.1f},{my:.1f}")
    last_x, last_y = points[-1]
    stroke_parts.append(f"T {last_x:.1f},{last_y:.1f}")
    stroke_d = " ".join(stroke_parts)
    area_d = f"{stroke_d} L {last_x:.1f},{y_base:.1f} L {points[0][0]:.1f},{y_base:.1f} Z"
    return stroke_d, area_d


def generate_dashboard_svg(data):
    s = data["streak"]
    tot_val = int(s["total_contribs"]) if s["total_contribs"].isdigit() else 0
    cur_val = int(s["current_streak"]) if s["current_streak"].isdigit() else 0
    lng_val = int(s["longest_streak"]) if s["longest_streak"].isdigit() else 0

    hourly = data["hourly"]
    total_hourly_commits = sum(hourly)
    peak_hour = max(range(24), key=lambda h_idx: hourly[h_idx])
    max_h_val = max(max(hourly), 1)
    raw_step = max(1, math.ceil(max_h_val / 3.0))
    step = ((raw_step + 4) // 5) * 5 if max_h_val > 12 else raw_step
    top_scale = step * 3

    best_win_start = max(range(19), key=lambda start: sum(hourly[start : start + 6]))
    best_win_end = best_win_start + 5

    # Waveform coordinates inside Right Panel (x=512, w=652)
    x_start = 562.0
    x_step = 568.0 / 23.0
    y_base = 330.0
    chart_h = 132.0

    pts = []
    stems = []
    nodes = []
    for i, count in enumerate(hourly):
        px = round(x_start + i * x_step, 1)
        py = round(y_base - (count / top_scale) * chart_h, 1)
        pts.append((px, py))
        if count > 0:
            stems.append(
                f'<line x1="{px}" y1="{y_base}" x2="{px}" y2="{py}" stroke="#38BDF8" stroke-opacity="0.22" stroke-width="1.5"/>'
            )
            is_peak = i == peak_hour
            node_r = "4.5" if is_peak else "2.8"
            node_c = "#34D399" if is_peak else "#38BDF8"
            nodes.append(
                f'<circle cx="{px}" cy="{py}" r="{node_r}" fill="{node_c}" stroke="#080C16" stroke-width="1.2">'
                f'<title>{i:02d}:00 - {count} commits</title></circle>'
            )
            if is_peak or count >= max_h_val * 0.6:
                nodes.append(
                    f'<text x="{px}" y="{round(py - 9, 1)}" text-anchor="middle" font-size="10" font-weight="700" fill="{node_c}">{count}</text>'
                )

    wave_stroke_d, wave_area_d = build_smooth_waveform(pts, y_base)
    peak_x = round(x_start + best_win_start * x_step - 8.0, 1)
    peak_w = round(5 * x_step + 16.0, 1)
    peak_label_x = round(peak_x + peak_w / 2.0, 1)

    y_ticks_svg = "\n  ".join([
        f'<line x1="554" y1="{y_base - k * (chart_h / 3.0):.1f}" x2="1138" y2="{y_base - k * (chart_h / 3.0):.1f}" stroke="#1E293B" stroke-width="1" stroke-dasharray="3,4"/>\n'
        f'  <text x="546" y="{y_base - k * (chart_h / 3.0) + 4:.1f}" text-anchor="end" font-size="10.5" fill="#64748B">{step * k}</text>'
        for k in range(4)
    ])

    hour_labels_svg = "\n  ".join(
        f'<text x="{round(x_start + hr * x_step, 1)}" y="352" text-anchor="middle" font-size="10.5" fill="#64748B">{hr:02d}</text>'
        for hr in range(0, 24, 2)
    )

    r_seg, r_rows, r_css, r_kf = build_language_matrix(data["repo_langs_pct"], "r", 36, 400, 554)
    c_seg, c_rows, c_css, c_kf = build_language_matrix(data["commit_langs_pct"], "c", 610, 400, 554)

    max_langs = max(len(data["repo_langs_pct"]), len(data["commit_langs_pct"]), 1)
    lang_panel_h = max(206, 114 + max_langs * 36)
    svg_h = 400 + lang_panel_h + 26

    top_r_name, top_r_pct, top_r_col = data["repo_langs_pct"][0]
    top_c_name, top_c_pct, top_c_col = data["commit_langs_pct"][0]

    # Streak arcs for concentric dual gauge (centered at 152, 238)
    outer_circ = 2.0 * math.pi * 74.0  # 464.96
    inner_circ = 2.0 * math.pi * 54.0  # 339.29
    cur_ratio = min(cur_val / max(lng_val, 1), 1.0) if lng_val > 0 else 0.15
    inner_dash = max(cur_ratio * inner_circ, 40.0)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {svg_h}" width="100%" height="100%" role="img" aria-label="GitHub telemetry for {USERNAME}">
<title>GitHub telemetry for {USERNAME}</title>
<desc>Beluga00x Bento Telemetry Command Grid: contributions, streaks, 24h commit waveform, and language footprint.</desc>
<style>
  text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif; font-variant-numeric: tabular-nums; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, 'Fira Code', Menlo, monospace; }}

  .card-fade {{ animation: cardFadeIn 0.65s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}
  @keyframes cardFadeIn {{ 0% {{ opacity: 0; transform: translateY(6px); }} 100% {{ opacity: 1; transform: translateY(0); }} }}

  .arc-outer {{
    stroke-dasharray: {outer_circ:.2f};
    stroke-dashoffset: {outer_circ:.2f};
    animation: drawOuter 1.3s cubic-bezier(0.16, 1, 0.3, 1) forwards;
  }}
  @keyframes drawOuter {{ 0% {{ stroke-dashoffset: {outer_circ:.2f}; }} 100% {{ stroke-dashoffset: 0; }} }}

  .arc-inner {{
    stroke-dasharray: {inner_dash:.2f} {inner_circ:.2f};
    stroke-dashoffset: {inner_dash:.2f};
    animation: drawInner 1.4s cubic-bezier(0.16, 1, 0.3, 1) forwards 0.15s;
  }}
  @keyframes drawInner {{ 0% {{ stroke-dashoffset: {inner_dash:.2f}; }} 100% {{ stroke-dashoffset: 0; }} }}

  .wave-line {{
    stroke-dasharray: 1400;
    stroke-dashoffset: 1400;
    animation: drawWave 1.4s ease-out forwards;
  }}
  @keyframes drawWave {{ 0% {{ stroke-dashoffset: 1400; }} 100% {{ stroke-dashoffset: 0; }} }}

  {r_css}
  {c_css}
  {r_kf}
  {c_kf}

  @keyframes ledPulse {{ 0%, 100% {{ opacity: 0.5; }} 50% {{ opacity: 1; }} }}
  .led-live {{ animation: ledPulse 1.8s ease-in-out infinite; }}

  @keyframes peakBand {{ 0%, 100% {{ fill-opacity: 0.08; stroke-opacity: 0.25; }} 50% {{ fill-opacity: 0.15; stroke-opacity: 0.5; }} }}
  .peak-band {{ animation: peakBand 3s ease-in-out infinite; }}

  @media (prefers-reduced-motion: reduce) {{
    * {{ animation: none !important; }}
  }}
</style>

<defs>
  <linearGradient id="topLaser" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#7C3AED"/>
    <stop offset="0.5" stop-color="#38BDF8"/>
    <stop offset="1" stop-color="#34D399"/>
  </linearGradient>
  <linearGradient id="outerArcGrad" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#7C3AED"/>
    <stop offset="1" stop-color="#A78BFA"/>
  </linearGradient>
  <linearGradient id="innerArcGrad" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#38BDF8"/>
    <stop offset="1" stop-color="#34D399"/>
  </linearGradient>
  <linearGradient id="waveArea" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#38BDF8" stop-opacity="0.35"/>
    <stop offset="0.7" stop-color="#7C3AED" stop-opacity="0.10"/>
    <stop offset="1" stop-color="#080C16" stop-opacity="0"/>
  </linearGradient>
  <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="3" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <pattern id="bentoGrid" width="20" height="20" patternUnits="userSpaceOnUse">
    <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#1E293B" stroke-width="0.5" stroke-opacity="0.35"/>
  </pattern>
</defs>

<!-- Main Telemetry Command Shell -->
<rect x="1.5" y="1.5" width="1197" height="{svg_h - 3}" rx="18" fill="#060913" stroke="#263147" stroke-width="1.3"/>
<rect x="1.5" y="1.5" width="1197" height="{svg_h - 3}" rx="18" fill="url(#bentoGrid)"/>
<line x1="28" y1="2" x2="1172" y2="2" stroke="url(#topLaser)" stroke-width="2.4"/>

<!-- Header Strip -->
<rect x="36" y="22" width="6" height="18" rx="1.5" fill="#38BDF8"/>
<text x="52" y="37" class="mono" font-size="14" font-weight="700" fill="#F8FAFC">BELUGA00X // DEVELOPER TELEMETRY COMMAND GRID</text>
<rect x="974" y="18" width="190" height="26" rx="13" fill="#0F172A" stroke="#263147" stroke-width="1"/>
<circle cx="991" cy="31" r="4" fill="#34D399" class="led-live"/>
<text x="1003" y="35" class="mono" font-size="10.5" font-weight="700" fill="#38BDF8">LIVE SYNC • UTC+5:30</text>

<!-- ==================== PANEL 01: CONTRIBUTIONS & STREAK CORE ==================== -->
<rect class="card-fade" x="36" y="70" width="456" height="308" rx="16" fill="#0B1120" fill-opacity="0.88" stroke="#263147" stroke-width="1.2"/>
<text x="62" y="102" class="mono" font-size="11.5" font-weight="700" fill="#A78BFA">01 // CONTRIBUTIONS &amp; STREAK CORE</text>
<line x1="62" y1="114" x2="466" y2="114" stroke="#1E293B" stroke-width="1"/>

<!-- Concentric Dual Gauge -->
<circle cx="152" cy="242" r="74" fill="none" stroke="#1E293B" stroke-width="9"/>
<circle class="arc-outer" cx="152" cy="242" r="74" fill="none" stroke="url(#outerArcGrad)" stroke-width="9" stroke-linecap="round" transform="rotate(-90 152 242)"/>
<circle cx="152" cy="242" r="54" fill="none" stroke="#1E293B" stroke-width="9"/>
<circle class="arc-inner" cx="152" cy="242" r="54" fill="none" stroke="url(#innerArcGrad)" stroke-width="9" stroke-linecap="round" transform="rotate(-90 152 242)" filter="url(#glow)"/>
<circle r="3.8" fill="#FFFFFF" filter="url(#glow)">
  <animateMotion dur="5s" repeatCount="indefinite" path="M 152,188 A 54,54 0 1,1 151.99,188"/>
</circle>
<text x="152" y="246" text-anchor="middle" font-size="36" font-weight="800" fill="#F8FAFC">{cur_val:02d}</text>
<text x="152" y="266" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="#38BDF8">DAYS STREAK</text>

<!-- Right KPI Stack inside Panel 01 -->
<g transform="translate(254, 134)">
  <rect width="214" height="68" rx="10" fill="#080C16" stroke="#1E293B" stroke-width="1"/>
  <rect x="0" y="12" width="3" height="44" rx="1.5" fill="#38BDF8"/>
  <text x="16" y="24" class="mono" font-size="9.5" font-weight="700" fill="#94A3B8">TOTAL CONTRIBUTIONS</text>
  <text x="16" y="48" font-size="24" font-weight="800" fill="#F8FAFC">{tot_val:,}</text>
  <text x="16" y="61" class="mono" font-size="9" fill="#38BDF8">{s['total_range']}</text>
</g>
<g transform="translate(254, 212)">
  <rect width="214" height="68" rx="10" fill="#080C16" stroke="#1E293B" stroke-width="1"/>
  <rect x="0" y="12" width="3" height="44" rx="1.5" fill="#34D399"/>
  <text x="16" y="24" class="mono" font-size="9.5" font-weight="700" fill="#94A3B8">CURRENT STREAK</text>
  <text x="16" y="48" font-size="22" font-weight="800" fill="#F8FAFC">{cur_val} days</text>
  <text x="16" y="61" class="mono" font-size="9" fill="#34D399">{s['current_range']}</text>
</g>
<g transform="translate(254, 290)">
  <rect width="214" height="68" rx="10" fill="#080C16" stroke="#1E293B" stroke-width="1"/>
  <rect x="0" y="12" width="3" height="44" rx="1.5" fill="#A78BFA"/>
  <text x="16" y="24" class="mono" font-size="9.5" font-weight="700" fill="#94A3B8">LONGEST STREAK</text>
  <text x="16" y="48" font-size="22" font-weight="800" fill="#F8FAFC">{lng_val} days</text>
  <text x="16" y="61" class="mono" font-size="9" fill="#A78BFA">{s['longest_range']}</text>
</g>

<!-- ==================== PANEL 02: 24H COMMIT WAVEFORM ==================== -->
<rect class="card-fade" x="512" y="70" width="652" height="308" rx="16" fill="#0B1120" fill-opacity="0.88" stroke="#263147" stroke-width="1.2"/>
<text x="538" y="102" class="mono" font-size="11.5" font-weight="700" fill="#38BDF8">02 // 24H COMMIT VELOCITY WAVEFORM</text>
<text x="1138" y="102" text-anchor="end" class="mono" font-size="11" font-weight="600" fill="#94A3B8">{total_hourly_commits} commits &#8226; Peak <tspan fill="#34D399" font-weight="700">{peak_hour:02d}:00</tspan></text>
<line x1="538" y1="114" x2="1138" y2="114" stroke="#1E293B" stroke-width="1"/>

{y_ticks_svg}

<!-- Peak Window Highlight -->
<rect class="peak-band" x="{peak_x}" y="138" width="{peak_w}" height="192" rx="10" fill="#38BDF8" stroke="#38BDF8" stroke-width="1"/>
<text x="{peak_label_x}" y="155" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="#38BDF8">PEAK WINDOW ({best_win_start:02d}:00–{best_win_end:02d}:59)</text>

<!-- Waveform Area + Stems + Smooth Spline + Data Nodes -->
<path d="{wave_area_d}" fill="url(#waveArea)"/>
{" ".join(stems)}
<path class="wave-line" d="{wave_stroke_d}" fill="none" stroke="#38BDF8" stroke-width="2.6" stroke-linecap="round" filter="url(#glow)"/>
{" ".join(nodes)}
{hour_labels_svg}

<!-- ==================== PANEL 03: REPOSITORY LANGUAGE MATRIX ==================== -->
<rect class="card-fade" x="36" y="400" width="554" height="{lang_panel_h}" rx="16" fill="#0B1120" fill-opacity="0.88" stroke="#263147" stroke-width="1.2"/>
<text x="64" y="434" class="mono" font-size="11.5" font-weight="700" fill="#DEA584">03 // REPOSITORY LANGUAGE MATRIX</text>
<text x="562" y="434" text-anchor="end" class="mono" font-size="11" font-weight="700" fill="{top_r_col}">TOP: {top_r_name.upper()} ({top_r_pct}%)</text>
{r_seg}
{r_rows}

<!-- ==================== PANEL 04: COMMIT WEIGHT BY LANGUAGE ==================== -->
<rect class="card-fade" x="610" y="400" width="554" height="{lang_panel_h}" rx="16" fill="#0B1120" fill-opacity="0.88" stroke="#263147" stroke-width="1.2"/>
<text x="638" y="434" class="mono" font-size="11.5" font-weight="700" fill="#34D399">04 // COMMIT WEIGHT BY LANGUAGE</text>
<text x="1136" y="434" text-anchor="end" class="mono" font-size="11" font-weight="700" fill="{top_c_col}">TOP: {top_c_name.upper()} ({top_c_pct}%)</text>
{c_seg}
{c_rows}
</svg>"""
    return svg


def main():
    print("Fetching live telemetry for", USERNAME)
    data = fetch_data()
    print("Telemetry:", data["streak"], "Repo langs:", data["repo_langs_pct"], "Commit langs:", data["commit_langs_pct"])

    dashboard_svg = generate_dashboard_svg(data)
    ET.fromstring(dashboard_svg)
    print("Dashboard SVG validated as 100% well-formed XML!")

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    out_path = os.path.join(assets_dir, "github-stats-dashboard.svg")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(dashboard_svg)

    print(f"Saved upgraded dashboard to {out_path} successfully!")

    # Also regenerate the Among Us sentry contribution SVG in the same workflow run
    import sys
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import generate_contrib_arcade
    generate_contrib_arcade.main()

    import generate_activity
    generate_activity.main()


if __name__ == "__main__":
    main()
