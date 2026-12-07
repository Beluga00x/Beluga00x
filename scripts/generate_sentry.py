import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

USERNAME = "Beluga00x"

LEVEL_COLORS = {
    "1": "#0e4429",
    "2": "#006d32",
    "3": "#26a641",
    "4": "#39d353",
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fetch_contributions_graphql(token: str):
    """Fetch exact public + private rolling 53-week contributions via GitHub GraphQL API."""
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                weekday
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": "0",
        "FIRST_QUARTILE": "1",
        "SECOND_QUARTILE": "2",
        "THIRD_QUARTILE": "3",
        "FOURTH_QUARTILE": "4",
    }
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
    res = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
    cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    total_contribs = int(cal["totalContributions"])
    weeks = cal["weeks"][-53:]

    active_cells = []
    week_first_dates = {}
    for col, wk in enumerate(weeks):
        days = wk.get("contributionDays", [])
        if days:
            week_first_dates[col] = days[0]["date"]
        for d in days:
            lvl = level_map.get(d.get("contributionLevel", "NONE"), "0")
            if lvl != "0" and d.get("contributionCount", 0) > 0:
                active_cells.append({
                    "date": d["date"],
                    "row": int(d["weekday"]),
                    "col": col,
                    "level": lvl,
                    "color": LEVEL_COLORS[lvl],
                })

    month_headers = compute_month_headers(week_first_dates)
    return active_cells, month_headers, total_contribs


def compute_month_headers(week_first_dates: dict):
    """Place month headers along the top of the 53-week grid without right-edge overlap."""
    headers = []
    prev_ym = None
    total_cols = max(week_first_dates.keys(), default=52)
    for col in sorted(week_first_dates.keys()):
        y, m, d = map(int, week_first_dates[col].split("-"))
        # Match GitHub's label placement: label the column where a month's first full week begins
        if d > 7 and col == 0:
            # First partial week of rolling graph: label current month at col 0 if >= 2 columns exist
            headers.append((72 + col * 14, MONTH_NAMES[m - 1]))
            prev_ym = (y, m)
            continue
        if d <= 7 and (y, m) != prev_ym:
            # Avoid clipping a 1-column trailing month label at the far right edge (col 52)
            if col <= total_cols - 2:
                headers.append((72 + col * 14, MONTH_NAMES[m - 1]))
            prev_ym = (y, m)
    return headers


def fetch_contributions_html():
    """Fetch rolling last-year contribution calendar from GitHub's public contributions endpoint."""
    url = f"https://github.com/users/{USERNAME}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")

    tot_m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    total_contribs = int(tot_m.group(1).replace(",", "")) if tot_m else 0

    active_cells = []
    week_first_dates = {}

    for tag in re.finditer(r"<td\b[^>]*>", html):
        t = tag.group(0)
        id_m = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', t)
        date_m = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', t)
        lvl_m = re.search(r'data-level="([0-4])"', t)
        if not (id_m and date_m and lvl_m):
            continue
        row = int(id_m.group(1))
        col = int(id_m.group(2))
        date_str = date_m.group(1)
        level_s = lvl_m.group(1)

        if row == 0 or col not in week_first_dates:
            week_first_dates[col] = date_str

        if level_s != "0":
            active_cells.append({
                "date": date_str,
                "row": row,
                "col": col,
                "level": level_s,
                "color": LEVEL_COLORS[level_s],
            })

    active_cells.sort(key=lambda c: (c["col"], c["row"]))
    month_headers = compute_month_headers(week_first_dates)
    return active_cells, month_headers, total_contribs


def fetch_contributions():
    """Prefer authenticated GraphQL (includes private contributions if PAT is set), else public HTML."""
    pat = os.environ.get("GH_STATS_TOKEN", "").strip()
    if pat:
        try:
            return fetch_contributions_graphql(pat)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}), falling back to public HTML...")
    return fetch_contributions_html()


def build_svg(active_cells, month_headers, total_contribs: int) -> str:
    shots = []
    start_t = 0.8
    step_t = 0.72

    for idx, cell in enumerate(active_cells):
        bx = 72 + cell["col"] * 14
        by = 62 + cell["row"] * 14
        tx = bx + 5
        ty = by + 5
        facing_right = bx >= 150
        im_x = (bx - 85) if facing_right else (bx + 85)
        im_y = ty
        shots.append({
            "id": idx + 1,
            "date": cell["date"],
            "t_fire": start_t + idx * step_t,
            "im_pos": (im_x, im_y),
            "facing_right": facing_right,
            "tx": tx,
            "ty": ty,
            "bx": bx,
            "by": by,
            "orig_color": cell["color"],
        })

    if shots:
        last_impact = shots[-1]["t_fire"] + 0.10
        t_end = last_impact + 2.80
        total_dur = round(t_end + 0.80, 2)
    else:
        t_end = 17.2
        total_dur = 18.0

    def pct(t: float) -> str:
        return f"{(t / total_dur) * 100:.3f}%"

    css_lines = []

    if shots:
        first_x, first_y = shots[0]["im_pos"]
        first_scale = "scale(1, 1)" if shots[0]["facing_right"] else "scale(-1, 1)"
        patrol_kf = [f"  0% {{ transform: translate({first_x}px, {first_y}px) {first_scale}; }}"]
        for s in shots:
            ix, iy = s["im_pos"]
            sc = "scale(1, 1)" if s["facing_right"] else "scale(-1, 1)"
            tf = s["t_fire"]
            patrol_kf.append(
                f"  {pct(tf - 0.18)}, {pct(tf + 0.22)} {{ transform: translate({ix}px, {iy}px) {sc}; }}"
            )
        last_x, last_y = shots[-1]["im_pos"]
        last_sc = "scale(1, 1)" if shots[-1]["facing_right"] else "scale(-1, 1)"
        li = shots[-1]["t_fire"] + 0.10
        patrol_kf.append(f"  {pct(li + 0.60)} {{ transform: translate({last_x}px, {last_y}px) {last_sc}; }}")
        patrol_kf.append(f"  {pct(li + 1.00)} {{ transform: translate({last_x}px, {max(65, last_y - 20)}px) {last_sc} rotate(-10deg); }}")
        patrol_kf.append(f"  {pct(li + 1.45)} {{ transform: translate({last_x}px, {max(60, last_y - 26)}px) {last_sc} rotate(360deg); }}")
        patrol_kf.append(f"  {pct(li + 2.00)} {{ transform: translate({last_x}px, {last_y}px) {last_sc}; }}")
        patrol_kf.append(f"  {pct(t_end)}, 100% {{ transform: translate({first_x}px, {first_y}px) {first_scale}; }}")
        patrol_body = "\n".join(patrol_kf)
    else:
        patrol_body = "  0%, 100% { transform: translate(530px, 137px); }"

    css_lines.append(f"""
@keyframes impostorPatrolPath {{
{patrol_body}
}}
.impostor-patrol {{ animation: impostorPatrolPath {total_dur}s ease-in-out infinite; }}
""")

    css_lines.append("""
@keyframes impostorWalkLegs {
  0%, 100% { transform: rotate(0deg); }
  50%      { transform: rotate(3deg) translateY(-0.5px); }
}
.waddling-legs { animation: impostorWalkLegs 0.25s ease-in-out infinite; }
""")

    recoil_kf = ["0% { transform: translate(6px, 0px) rotate(0deg); }"]
    for s in shots:
        tf = s["t_fire"]
        recoil_kf.append(f"{pct(tf - 0.04)} {{ transform: translate(6px, 0px) rotate(0deg); }}")
        recoil_kf.append(f"{pct(tf)} {{ transform: translate(2px, 0px) rotate(-6deg); }}")
        recoil_kf.append(f"{pct(tf + 0.10)} {{ transform: translate(6px, 0px) rotate(0deg); }}")
    recoil_kf.append("100% { transform: translate(6px, 0px) rotate(0deg); }")
    css_lines.append(
        f"@keyframes gunRecoilSeq {{ {' '.join(recoil_kf)} }}\n"
        f".impostor-blaster {{ animation: gunRecoilSeq {total_dur}s ease-out infinite; }}"
    )

    for s in shots:
        sid = s["id"]
        tf = s["t_fire"]
        t_impact = tf + 0.10
        gx = s["im_pos"][0] + (18 if s["facing_right"] else -18)
        gy = s["im_pos"][1]
        tx = s["tx"]
        ty = s["ty"]
        orig_c = s["orig_color"]

        css_lines.append(f"""
@keyframes flyBullet{sid} {{
  0%, {pct(tf - 0.01)} {{ opacity: 0; transform: translate({gx}px, {gy}px) scale(0.4); }}
  {pct(tf)} {{ opacity: 1; transform: translate({gx}px, {gy}px) scale(1.0); }}
  {pct(t_impact)} {{ opacity: 1; transform: translate({tx}px, {ty}px) scale(1.1); }}
  {pct(t_impact + 0.03)}, 100% {{ opacity: 0; transform: translate({tx}px, {ty}px); }}
}}
.bullet-{sid} {{ animation: flyBullet{sid} {total_dur}s linear infinite; }}

@keyframes shockwave{sid} {{
  0%, {pct(t_impact - 0.01)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(0.2); }}
  {pct(t_impact)} {{ opacity: 1; transform: translate({tx}px, {ty}px) scale(0.5); }}
  {pct(t_impact + 0.22)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(2.2); }}
  100% {{ opacity: 0; }}
}}
.shockwave-{sid} {{ animation: shockwave{sid} {total_dur}s ease-out infinite; }}

@keyframes sparkExplosion{sid} {{
  0%, {pct(t_impact - 0.01)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(0); }}
  {pct(t_impact)} {{ opacity: 1; transform: translate({tx}px, {ty}px) scale(1.0); }}
  {pct(t_impact + 0.20)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(1.8) rotate(35deg); }}
  100% {{ opacity: 0; }}
}}
.detonation-{sid} {{ animation: sparkExplosion{sid} {total_dur}s ease-out infinite; }}

@keyframes targetBurn{sid} {{
  0%, {pct(t_impact)} {{ fill: {orig_c}; stroke: none; }}
  {pct(t_impact + 0.02)} {{ fill: #ffffff; stroke: #ffea00; stroke-width: 1.5; }}
  {pct(t_impact + 0.08)} {{ fill: #ff4500; stroke: #ff8c00; stroke-width: 1.0; }}
  {pct(t_impact + 0.35)} {{ fill: #7f1d1d; stroke: none; }}
  {pct(t_impact + 0.55)}, {pct(t_end)} {{ fill: #161b22; stroke: none; }}
  {pct(t_end + 0.20)}, 100% {{ fill: {orig_c}; stroke: none; }}
}}
.target-block-{sid} {{ animation: targetBurn{sid} {total_dur}s ease-out infinite; }}
""")

    css_lines.append("""
@keyframes radarSweep {
  0%   { transform: translateX(0px); opacity: 0.1; }
  50%  { opacity: 0.6; }
  100% { transform: translateX(810px); opacity: 0.1; }
}
.radar-scan { animation: radarSweep 7.0s linear infinite; }
""")

    css_str = "\n".join(css_lines)

    target_dict = {(s["bx"], s["by"]): s for s in shots}
    grid_cells = []
    for c in range(53):
        x = 72 + c * 14
        for r in range(7):
            y = 62 + r * 14
            if (x, y) in target_dict:
                s = target_dict[(x, y)]
                grid_cells.append(
                    f'<rect class="target-block-{s["id"]}" x="{x}" y="{y}" width="10" height="10" rx="2" fill="{s["orig_color"]}"/>'
                )
            else:
                grid_cells.append(f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="#161b22"/>')

    grid_markup = "\n    ".join(grid_cells)

    if not month_headers:
        default_cols = [0, 4, 8, 13, 17, 21, 26, 30, 35, 39, 44, 49]
        month_headers = [(72 + c * 14, m) for c, m in zip(default_cols, MONTH_NAMES)]
    month_markup = "\n    ".join(f'<text x="{x}" y="0">{label}</text>' for x, label in month_headers)

    bullets = []
    shockwaves = []
    explosions = []
    for s in shots:
        sid = s["id"]
        bullets.append(f"""
    <!-- Plasma Bullet {sid} ({s['date']}) -->
    <g class="bullet-{sid}" filter="url(#bulletGlow)">
      <ellipse cx="0" cy="0" rx="6" ry="2.2" fill="#ffffff" />
      <ellipse cx="-4" cy="0" rx="8" ry="1.8" fill="#22d3ee" opacity="0.8" />
      <ellipse cx="-10" cy="0" rx="6" ry="1.2" fill="#ff4500" opacity="0.6" />
    </g>""")
        shockwaves.append(f"""
    <!-- Shockwave Ring {sid} -->
    <circle class="shockwave-{sid}" cx="0" cy="0" r="10" fill="none" stroke="#22d3ee" stroke-width="2" />""")
        explosions.append(f"""
    <!-- Debris Sparks {sid} -->
    <g class="detonation-{sid}" filter="url(#bulletGlow)">
      <polygon points="0,-12 3,-3 12,0 3,3 0,12 -3,3 -12,0 -3,-3" fill="#ffffff"/>
      <polygon points="-7,-7 0,-2 7,-7 2,0 7,7 0,2 -7,7 -2,0" fill="#ffea00"/>
      <circle cx="-6" cy="-6" r="1.8" fill="#ff4500"/>
      <circle cx="6" cy="-6" r="1.8" fill="#ff4500"/>
      <circle cx="-6" cy="6" r="1.8" fill="#ff4500"/>
      <circle cx="6" cy="6" r="1.8" fill="#ff4500"/>
    </g>""")

    bullet_str = "\n".join(bullets)
    shockwave_str = "\n".join(shockwaves)
    explosion_str = "\n".join(explosions)

    footer_label = f"{total_contribs:,} CONTRIBUTIONS IN THE LAST YEAR • {len(shots)} ACTIVE DAYS"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 230" width="100%" height="230" fill="none">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0a0f1d"/>
      <stop offset="50%" stop-color="#0d1117"/>
      <stop offset="100%" stop-color="#060911"/>
    </linearGradient>
    <linearGradient id="topCyberGlow" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ef4444" stop-opacity="0"/>
      <stop offset="25%" stop-color="#ef4444" stop-opacity="0.9"/>
      <stop offset="70%" stop-color="#f97316" stop-opacity="0.9"/>
      <stop offset="90%" stop-color="#22d3ee" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="radarGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0"/>
      <stop offset="50%" stop-color="#22d3ee" stop-opacity="0.25"/>
      <stop offset="100%" stop-color="#39d353" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="impostorRedGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#ef4444"/>
      <stop offset="70%" stop-color="#dc2626"/>
      <stop offset="100%" stop-color="#991b1b"/>
    </linearGradient>
    <linearGradient id="visorGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#cffafe"/>
      <stop offset="35%" stop-color="#67e8f9"/>
      <stop offset="100%" stop-color="#0891b2"/>
    </linearGradient>
    <filter id="bulletGlow" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="3.5" result="glow"/>
      <feMerge>
        <feMergeNode in="glow"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      {css_str}
    </style>
  </defs>

  <!-- Container Box -->
  <rect x="0.5" y="0.5" width="879" height="229" rx="14" fill="url(#bgGrad)" stroke="#30363d" stroke-width="1.2"/>
  <!-- Top Neon Cyber Accent Line -->
  <line x1="15" y1="1" x2="865" y2="1" stroke="url(#topCyberGlow)" stroke-width="2.2"/>

  <!-- Month Headers (Rolling 53-Week Live GitHub Contributions) -->
  <g transform="translate(0, 48)" font-size="10" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" fill="#7d8590">
    {month_markup}
  </g>

  <!-- Weekday Labels -->
  <g transform="translate(56, 0)" font-size="9" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" fill="#7d8590">
    <text x="0" y="70" text-anchor="end">Mon</text>
    <text x="0" y="98" text-anchor="end">Wed</text>
    <text x="0" y="126" text-anchor="end">Fri</text>
  </g>

  <!-- Radar Scanning Beam (Sweeps across the grid) -->
  <rect class="radar-scan" x="0" y="58" width="70" height="102" rx="4" fill="url(#radarGrad)"/>

  <!-- Contribution Grid Cells ({len(shots)} Active Cells Targeted) -->
  <g>
    {grid_markup}
  </g>

  <!-- Shockwaves -->
  {shockwave_str}

  <!-- Flying Plasma Bullets -->
  {bullet_str}

  <!-- Debris Spark Explosions -->
  {explosion_str}

  <!-- Animated Impostor Sentry Character -->
  <g class="impostor-patrol">
    <g class="waddling-legs">
      <!-- Backpack -->
      <rect x="-9" y="-6" width="4.5" height="13" rx="2" fill="#991b1b" stroke="#450a0a" stroke-width="1.5"/>
      <!-- Body -->
      <path d="M -5 -9 C -5 -13, 5 -13, 5 -9 L 5 6 C 5 8, 4 8.5, 3 8.5 L 3 11 C 3 12.5, 1 12.5, 1 11 L 1 8 L -1 8 L -1 11 C -1 12.5, -3 12.5, -3 11 L -3 8.5 C -4 8.5, -5 8, -5 6 Z" fill="url(#impostorRedGrad)" stroke="#450a0a" stroke-width="1.8" stroke-linejoin="round"/>
      <!-- Visor -->
      <rect x="-1" y="-7.5" width="8.5" height="6.5" rx="3.2" fill="url(#visorGrad)" stroke="#450a0a" stroke-width="1.4"/>
      <ellipse cx="3.2" cy="-5.5" rx="2.2" ry="1.1" fill="#ffffff" opacity="0.85" transform="rotate(-10 3.2 -5.5)"/>

      <!-- Blaster Plasma Cannon -->
      <g class="impostor-blaster">
        <rect x="0" y="-3.5" width="13" height="7" rx="1.5" fill="#1e293b" stroke="#0f172a" stroke-width="1.4"/>
        <rect x="13" y="-4" width="5" height="8" rx="1" fill="#475569" stroke="#0f172a" stroke-width="1.2"/>
        <line x1="8" y1="-3.5" x2="8" y2="3.5" stroke="#f97316" stroke-width="2"/>
        <circle cx="5" cy="0" r="1.8" fill="#22d3ee"/>
      </g>
    </g>
  </g>

  <!-- Bottom Footer Telemetry Bar -->
  <g transform="translate(72, 196)">
    <!-- Active Target Counter -->
    <text x="0" y="8" fill="#7d8590" font-size="9" font-family="ui-monospace, SFMono-Regular, monospace">{footer_label}</text>
    <!-- Legend -->
    <g transform="translate(630, 0)">
      <text x="-26" y="8" fill="#7d8590" font-size="8.5" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">Less</text>
      <rect x="0" y="0" width="9" height="9" rx="2" fill="#161b22"/>
      <rect x="13" y="0" width="9" height="9" rx="2" fill="#0e4429"/>
      <rect x="26" y="0" width="9" height="9" rx="2" fill="#006d32"/>
      <rect x="39" y="0" width="9" height="9" rx="2" fill="#26a641"/>
      <rect x="52" y="0" width="9" height="9" rx="2" fill="#39d353"/>
      <rect x="68" y="0" width="9" height="9" rx="2" fill="#ff4500" stroke="#ff8c00" stroke-width="0.8"/>
      <text x="82" y="8" fill="#ff4500" font-size="8.5" font-weight="700" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">VAPORIZED &#128293;</text>
    </g>
  </g>
</svg>"""
    return svg


def main():
    print(f"Fetching live rolling contributions for {USERNAME}...")
    active_cells, month_headers, total_contribs = fetch_contributions()
    print(f"Found {total_contribs} contributions across {len(active_cells)} active days.")

    svg = build_svg(active_cells, month_headers, total_contribs)
    ET.fromstring(svg)
    print("SVG validated as 100% well-formed XML!")

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_path = os.path.join(assets_dir, "among-us-sentry-fire.svg")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved synchronized {out_path}!")


if __name__ == "__main__":
    main()
