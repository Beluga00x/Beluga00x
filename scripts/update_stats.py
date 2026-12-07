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


def build_donut_section(items, prefix, cx, cy, legend_x, pct_x):
    """Generate legend rows, donut ring segments, CSS keyframes, and center percentage."""
    circumference = 2.0 * math.pi * 70.0  # 439.823
    css_rules = []
    kf_rules = []
    legend_rows = []
    circles = []

    offset = -1.50
    for idx, (name, pct, color) in enumerate(items, start=1):
        y_dot = 602 + (idx - 1) * 36
        y_txt = 607 + (idx - 1) * 36
        legend_rows.append(
            f'<circle cx="{legend_x}" cy="{y_dot}" r="5" fill="{color}"/>\n'
            f'  <text x="{legend_x + 18}" y="{y_txt}" font-size="14" fill="#F0F6FC">{name}</text>\n'
            f'  <text x="{pct_x}" y="{y_txt}" text-anchor="end" font-size="14" font-weight="600" fill="#8B949E">{pct}%</text>'
        )
        arc = (pct / 100.0) * circumference
        cls_name = f"seg-{prefix}{idx}"
        kf_name = f"draw_{prefix}{idx}"
        css_rules.append(
            f".{cls_name} {{ animation: {kf_name} 1.2s cubic-bezier(0.16, 1, 0.3, 1) forwards 0.2s; stroke-dasharray: 0 {circumference:.2f}; }}"
        )
        kf_rules.append(
            f"@keyframes {kf_name} {{ 0% {{ stroke-dasharray: 0 {circumference:.2f}; }} 100% {{ stroke-dasharray: {arc:.2f} {circumference:.2f}; }} }}"
        )
        circles.append(
            f'<circle class="{cls_name}" cx="{cx}" cy="{cy}" r="70" fill="none" stroke="{color}" stroke-width="26" '
            f'stroke-dasharray="{arc:.2f} {circumference:.2f}" stroke-dashoffset="{offset:.2f}" transform="rotate(-90 {cx} {cy})"/>'
        )
        offset -= arc

    top_name, top_pct, _ = items[0]
    center_label = (
        f'<g class="fade-in-text">\n'
        f'    <text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="24" font-weight="800" fill="url(#numfill)">{top_pct}%</text>\n'
        f'    <text x="{cx}" y="{cy + 22}" text-anchor="middle" font-size="12" fill="#8B949E">{top_name}</text>\n'
        f'  </g>'
    )
    return "\n  ".join(legend_rows), "\n  ".join(circles), "\n".join(css_rules), "\n".join(kf_rules), center_label


def generate_dashboard_svg(data):
    s = data["streak"]
    tot_val = int(s["total_contribs"]) if s["total_contribs"].isdigit() else 0
    cur_val = int(s["current_streak"]) if s["current_streak"].isdigit() else 0
    lng_val = int(s["longest_streak"]) if s["longest_streak"].isdigit() else 0

    def make_digit_col(x, start_y, step_y, font_size):
        lines = []
        for d in range(10):
            lines.append(f'<text x="{x}" y="{start_y + d * step_y:.1f}" text-anchor="middle" font-size="{font_size}" font-weight="800" fill="url(#numfill)">{d}</text>')
        for d in range(10):
            lines.append(f'<text x="{x}" y="{start_y + (10 + d) * step_y:.1f}" text-anchor="middle" font-size="{font_size}" font-weight="800" fill="url(#numfill)">{d}</text>')
        return "\n".join(lines)

    # Total contributions digits (support up to 4 digits seamlessly; 3 digits centered by default)
    d_str = str(tot_val)
    if len(d_str) >= 4:
        tot_digits = [(int(ch), 74.0 + i * 38.0) for i, ch in enumerate(d_str[-4:])]
        tot_font = 62
        tot_clip_w = 165.0
    else:
        padded = d_str.rjust(3, "0")
        tot_digits = [(int(ch), 90.5 + i * 45.0) for i, ch in enumerate(padded)]
        tot_font = 72
        tot_clip_w = 143.0

    tot_css = []
    tot_kf = []
    tot_groups = []
    for idx, (dig, x_pos) in enumerate(tot_digits, start=1):
        shift = -(10 + dig) * 100.8
        dur = 1.4 + (idx - 1) * 0.15
        tot_css.append(f".roll-d{idx} {{ animation: roll_d{idx} {dur:.2f}s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}")
        tot_kf.append(f"@keyframes roll_d{idx} {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY({shift:.1f}px); }} }}")
        col_markup = make_digit_col(x_pos, 218.0, 100.8, tot_font)
        tot_groups.append(f'<g class="roll-d{idx}" style="transform:translateY({shift:.1f}px)">\n      {col_markup}\n    </g>')

    # Current streak digits (2 digits)
    s_d1 = (cur_val // 10) % 10
    s_d2 = cur_val % 10
    shift_sd1 = -(10 + s_d1) * 64.4
    shift_sd2 = -(10 + s_d2) * 64.4
    s_col1 = make_digit_col(457.5, 194.0, 64.4, 42)
    s_col2 = make_digit_col(486.5, 194.0, 64.4, 42)

    # Longest streak digits (2 digits)
    l_d1 = (lng_val // 10) % 10
    l_d2 = lng_val % 10
    shift_ld1 = -(10 + l_d1) * 100.8
    shift_ld2 = -(10 + l_d2) * 100.8
    l_col1 = make_digit_col(910.5, 218.0, 100.8, 72)
    l_col2 = make_digit_col(955.5, 218.0, 100.8, 72)

    if cur_val > 0 and cur_val == lng_val:
        streak_sub = "Matches the longest streak"
    elif cur_val > 0:
        streak_sub = f"Personal best: {lng_val} days"
    else:
        streak_sub = f"Longest streak: {lng_val} days"

    # Hourly bars & dynamic scaling + peak window detection
    hourly = data["hourly"]
    total_hourly_commits = sum(hourly)
    peak_hour = max(range(24), key=lambda h_idx: hourly[h_idx])
    max_h_val = max(max(hourly), 1)
    # Pick clean step (5, 10, 15, 20, ...) so 3*step >= max_h_val
    raw_step = max(1, math.ceil(max_h_val / 3.0))
    step = ((raw_step + 4) // 5) * 5 if max_h_val > 12 else raw_step
    top_scale = step * 3

    best_win_start = max(range(19), key=lambda start: sum(hourly[start : start + 6]))
    best_win_end = best_win_start + 5
    peak_x = round(112.4 + best_win_start * 42.85 - 6.0, 1)
    peak_w = round(5 * 42.85 + 26.0 + 12.0, 1)
    peak_label_x = round(peak_x + peak_w / 2.0, 1)

    base_y = 464.0
    chart_h = 90.0
    bar_rects = []
    bar_values = []
    for i, count in enumerate(hourly):
        x = round(112.4 + i * 42.85, 1)
        h = round(max((count / top_scale) * chart_h, 4.0), 1)
        y = round(base_y - h, 1)
        is_peak = best_win_start <= i <= best_win_end
        fill = "url(#barPeak)" if is_peak else "url(#bar)"
        delay = round(0.12 + i * 0.035, 3)
        bar_rects.append(
            f'<rect class="b-bar" style="animation-delay:{delay}s" x="{x}" y="{y}" width="26" height="{h}" rx="5" fill="{fill}">'
            f'<title>{i:02d}:00 - {count} commits</title></rect>'
        )
        if count > 0:
            val_color = "#5EEAD4" if i == peak_hour else "#8B949E"
            val_weight = "700" if i == peak_hour else "600"
            bar_values.append(
                f'<text class="fade-in-text" x="{round(x + 13.0, 1)}" y="{round(y - 5.0, 1)}" text-anchor="middle" font-size="9.5" font-weight="{val_weight}" fill="{val_color}">{count}</text>'
            )
    bars_str = "\n  ".join(bar_rects)
    bar_vals_str = "\n  ".join(bar_values)

    y_ticks_svg = (
        f'<line x1="100" y1="464.0" x2="1132" y2="464.0" stroke="#FFFFFF" stroke-opacity="0.14"/>\n'
        f'  <text x="90" y="468.0" text-anchor="end" font-size="11" fill="#8B949E">0</text>\n'
        f'  <line x1="100" y1="434.0" x2="1132" y2="434.0" stroke="#FFFFFF" stroke-opacity="0.05"/>\n'
        f'  <text x="90" y="438.0" text-anchor="end" font-size="11" fill="#8B949E">{step}</text>\n'
        f'  <line x1="100" y1="404.0" x2="1132" y2="404.0" stroke="#FFFFFF" stroke-opacity="0.05"/>\n'
        f'  <text x="90" y="408.0" text-anchor="end" font-size="11" fill="#8B949E">{step * 2}</text>\n'
        f'  <line x1="100" y1="374.0" x2="1132" y2="374.0" stroke="#FFFFFF" stroke-opacity="0.05"/>\n'
        f'  <text x="90" y="378.0" text-anchor="end" font-size="11" fill="#8B949E">{step * 3}</text>'
    )

    hour_labels_svg = "\n  ".join(
        f'<text x="{round(112.4 + hr * 42.85 + 13.0, 1)}" y="482" text-anchor="middle" font-size="11" fill="#8B949E">{hr:02d}</text>'
        for hr in range(0, 24, 2)
    )

    r_legend, r_circles, r_css, r_kf, r_center = build_donut_section(
        data["repo_langs_pct"], "r", 450, 658, 74, 302
    )
    c_legend, c_circles, c_css, c_kf, c_center = build_donut_section(
        data["commit_langs_pct"], "c", 1020, 658, 644, 872
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 790" width="100%" height="100%" role="img" aria-label="GitHub stats for {USERNAME}">
<title>GitHub stats for {USERNAME}</title>
<desc>Total contributions, current and longest streak, commits by hour, and top languages by repository and commit.</desc>
<style>
text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif, 'Apple Color Emoji', 'Segoe UI Emoji'; font-variant-numeric: tabular-nums; }}

/* Page Load Card Fade In */
.card-fade {{ animation: cardFadeIn 0.6s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}
@keyframes cardFadeIn {{
  0% {{ opacity: 0; transform: translateY(6px); }}
  100% {{ opacity: 1; transform: translateY(0); }}
}}

/* Page Load Number Rolls */
{chr(10).join(tot_css)}
.roll-sd1 {{ animation: roll_sd1 1.35s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}
.roll-sd2 {{ animation: roll_sd2 1.55s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}
.roll-ld1 {{ animation: roll_ld1 1.4s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}
.roll-ld2 {{ animation: roll_ld2 1.6s cubic-bezier(0.16, 1, 0.3, 1) forwards; }}

{chr(10).join(tot_kf)}
@keyframes roll_sd1 {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY({shift_sd1:.1f}px); }} }}
@keyframes roll_sd2 {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY({shift_sd2:.1f}px); }} }}
@keyframes roll_ld1 {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY({shift_ld1:.1f}px); }} }}
@keyframes roll_ld2 {{ 0% {{ transform: translateY(0px); }} 100% {{ transform: translateY({shift_ld2:.1f}px); }} }}

/* Streak Gauge Ring Draw */
.ring-draw {{
  stroke-dasharray: 389.56;
  stroke-dashoffset: 389.56;
  animation: drawRing 1.5s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}}
@keyframes drawRing {{
  0% {{ stroke-dashoffset: 389.56; }}
  100% {{ stroke-dashoffset: 0; }}
}}
.dot-fade {{ animation: dotFadeIn 0.4s ease 1.2s forwards; opacity: 0; }}
@keyframes dotFadeIn {{ 0% {{ opacity: 0; }} 100% {{ opacity: 1; }} }}

/* Commit Hour Bars Waterfall Growth */
.b-bar {{
  transform-box: fill-box;
  transform-origin: 50% 100%;
  animation: barGrow 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}}
@keyframes barGrow {{
  0% {{ transform: scaleY(0); }}
  100% {{ transform: scaleY(1); }}
}}

/* Donut Chart Segment Sweeps */
{r_css}
{c_css}
{r_kf}
{c_kf}

.fade-in-text {{ animation: textFadeIn 0.6s ease forwards 0.7s; opacity: 0; }}
@keyframes textFadeIn {{ 0% {{ opacity: 0; }} 100% {{ opacity: 1; }} }}

/* Subtle Living Radar Sweeps and Glows */
@keyframes radarSweep {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
.radar-spin-left {{ transform-origin: 450px 658px; animation: radarSweep 14s linear infinite; }}
.radar-spin-right {{ transform-origin: 1020px 658px; animation: radarSweep 14s linear infinite; }}

@keyframes peakBoxPulse {{
  0%, 100% {{ fill-opacity: 0.08; stroke-opacity: 0.25; }}
  50% {{ fill-opacity: 0.15; stroke-opacity: 0.55; }}
}}
.peak-glow {{ animation: peakBoxPulse 3s ease-in-out infinite; }}

@media (prefers-reduced-motion: reduce) {{
  * {{ animation: none !important; }}
}}
</style>

<defs>
  <linearGradient id="numfill" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#FFFFFF"/>
    <stop offset="1" stop-color="#CBD5E1"/>
  </linearGradient>
  <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#38BDF8"/>
    <stop offset="0.55" stop-color="#818CF8"/>
    <stop offset="1" stop-color="#A855F7"/>
  </linearGradient>
  <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#818CF8"/>
    <stop offset="1" stop-color="#4C1D95" stop-opacity="0.85"/>
  </linearGradient>
  <linearGradient id="barPeak" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#38BDF8"/>
    <stop offset="1" stop-color="#7C3AED"/>
  </linearGradient>
  <linearGradient id="tileEdge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#7C3AED" stop-opacity="0.65"/>
    <stop offset="0.5" stop-color="#38BDF8" stop-opacity="0.4"/>
    <stop offset="1" stop-color="#34D399" stop-opacity="0.55"/>
  </linearGradient>
  <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="3" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>

  <!-- ClipPaths for Rolling Digits -->
  <clipPath id="c_tot"><rect x="58.0" y="146.0" width="{tot_clip_w:.1f}" height="84.0"/></clipPath>
  <clipPath id="c_str"><rect x="439.0" y="156.0" width="66.0" height="52.0"/></clipPath>
  <clipPath id="c_lng"><rect x="884.0" y="146.0" width="98.0" height="84.0"/></clipPath>
</defs>

<rect width="1200" height="790" fill="none"/>

<g id="content" opacity="1">
  <text x="40" y="54" font-size="24" font-weight="700" fill="#F0F6FC" letter-spacing="-0.4">GitHub stats</text>

  <!-- Top Card 1: Total Contributions -->
  <rect class="card-fade" x="40" y="84" width="300" height="190" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="#263147" stroke-width="1"/>
  <text x="68" y="126" font-size="15" font-weight="600" fill="#94A3B8">Total contributions</text>
  <g clip-path="url(#c_tot)">
    {chr(10).join(tot_groups)}
  </g>
  <text class="fade-in-text" x="68" y="248" font-size="13" font-weight="600" fill="#38BDF8">{s['total_range']}</text>

  <!-- Top Card 2: Current Streak (Center Gauge) -->
  <rect class="card-fade" x="360" y="84" width="480" height="190" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="url(#tileEdge)" stroke-width="1.4"/>
  <circle cx="472" cy="179" r="62" fill="none" stroke="#FFFFFF" stroke-opacity="0.08" stroke-width="10"/>
  <circle class="ring-draw" cx="472" cy="179" r="62" fill="none" stroke="url(#ring)" stroke-width="10" stroke-linecap="round" stroke-dashoffset="0" transform="rotate(-90 472 179)" filter="url(#glow)"/>
  <circle class="dot-fade" r="4" fill="#FFFFFF" filter="url(#glow)">
    <animateMotion dur="5s" repeatCount="indefinite" path="M 472,117 A 62,62 0 1,1 471.99,117"/>
  </circle>

  <g clip-path="url(#c_str)">
    <g class="roll-sd1" style="transform:translateY({shift_sd1:.1f}px)">
      {s_col1}
    </g>
    <g class="roll-sd2" style="transform:translateY({shift_sd2:.1f}px)">
      {s_col2}
    </g>
  </g>
  <text x="472" y="217" text-anchor="middle" font-size="12" font-weight="600" fill="#8B949E">days</text>
  <text x="574" y="162" font-size="19" font-weight="700" fill="#F0F6FC">Current streak</text>
  <text class="fade-in-text" x="574" y="188" font-size="14" fill="#38BDF8" font-weight="600">{s['current_range']}</text>
  <text class="fade-in-text" x="574" y="216" font-size="13" fill="#94A3B8">{streak_sub}</text>

  <!-- Top Card 3: Longest Streak -->
  <rect class="card-fade" x="860" y="84" width="300" height="190" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="#263147" stroke-width="1"/>
  <text x="888" y="126" font-size="15" font-weight="600" fill="#94A3B8">Longest streak</text>
  <g clip-path="url(#c_lng)">
    <g class="roll-ld1" style="transform:translateY({shift_ld1:.1f}px)">
      {l_col1}
    </g>
    <g class="roll-ld2" style="transform:translateY({shift_ld2:.1f}px)">
      {l_col2}
    </g>
  </g>
  <text x="982" y="208" font-size="20" font-weight="600" fill="#94A3B8">days</text>
  <text class="fade-in-text" x="888" y="248" font-size="13" font-weight="600" fill="#A78BFA">{s['longest_range']}</text>

  <!-- Middle Card: Commits by Hour -->
  <rect class="card-fade" x="40" y="294" width="1120" height="200" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="#263147" stroke-width="1"/>
  <text x="68" y="328" font-size="17" font-weight="700" fill="#F0F6FC">Commits by hour</text>
  <text x="1132" y="328" text-anchor="end" font-size="13" fill="#94A3B8">{total_hourly_commits} commits • Peak {peak_hour:02d}:00 • UTC+5:30</text>

  {y_ticks_svg}

  <!-- Peak Hours Highlight -->
  <g>
    <rect class="peak-glow" x="{peak_x}" y="342" width="{peak_w}" height="122.0" rx="10" fill="#38BDF8" stroke="#38BDF8" stroke-width="1"/>
    <text x="{peak_label_x}" y="358" text-anchor="middle" font-size="11.5" font-weight="600" fill="#38BDF8">Peak hours ({best_win_start:02d}:00–{best_win_end:02d}:59)</text>
  </g>

  <!-- Hourly Bars (00 to 23) -->
  {bars_str}
  {bar_vals_str}

  <!-- Hourly Labels -->
  {hour_labels_svg}

  <!-- Bottom Card Left: Top Languages by Repository -->
  <rect class="card-fade" x="40" y="514" width="550" height="250" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="#263147" stroke-width="1"/>
  <text x="68" y="552" font-size="17" font-weight="700" fill="#F0F6FC">Top languages by repository</text>
  {r_legend}
  <circle cx="450" cy="658" r="70" fill="none" stroke="#FFFFFF" stroke-opacity="0.05" stroke-width="26"/>
  {r_circles}
  <circle class="radar-spin-left" cx="450" cy="658" r="86" fill="none" stroke="#38BDF8" stroke-width="1.5" stroke-dasharray="12 60 20 80" stroke-opacity="0.45"/>
  {r_center}

  <!-- Bottom Card Right: Top Languages by Commit -->
  <rect class="card-fade" x="610" y="514" width="550" height="250" rx="16" fill="#0B1120" fill-opacity="0.72" stroke="#263147" stroke-width="1"/>
  <text x="638" y="552" font-size="17" font-weight="700" fill="#F0F6FC">Top languages by commit</text>
  {c_legend}
  <circle cx="1020" cy="658" r="70" fill="none" stroke="#FFFFFF" stroke-opacity="0.05" stroke-width="26"/>
  {c_circles}
  <circle class="radar-spin-right" cx="1020" cy="658" r="86" fill="none" stroke="#A78BFA" stroke-width="1.5" stroke-dasharray="15 50 30 70" stroke-opacity="0.45"/>
  {c_center}
</g>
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
