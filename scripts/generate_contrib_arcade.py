import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

USERNAME = "Beluga00x"

# Arctic Cyan -> Electric Violet contribution palette
LEVEL_COLORS = {
    "1": "#0C4A6E",
    "2": "#0284C7",
    "3": "#38BDF8",
    "4": "#A78BFA",
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def compute_month_headers(week_first_dates: dict):
    headers = []
    prev_ym = None
    total_cols = max(week_first_dates.keys(), default=52)
    for col in sorted(week_first_dates.keys()):
        y, m, d = map(int, week_first_dates[col].split("-"))
        if d > 7 and col == 0:
            headers.append((72 + col * 14, MONTH_NAMES[m - 1]))
            prev_ym = (y, m)
            continue
        if d <= 7 and (y, m) != prev_ym:
            if col <= total_cols - 2:
                headers.append((72 + col * 14, MONTH_NAMES[m - 1]))
            prev_ym = (y, m)
    return headers


def fetch_contributions_graphql(token: str):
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

    return active_cells, compute_month_headers(week_first_dates), total_contribs


def fetch_contributions_html():
    url = f"https://github.com/users/{USERNAME}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html_text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")

    tot_m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html_text)
    total_contribs = int(tot_m.group(1).replace(",", "")) if tot_m else 0

    active_cells = []
    week_first_dates = {}
    for tag in re.finditer(r"<td\b[^>]*>", html_text):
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
    return active_cells, compute_month_headers(week_first_dates), total_contribs


def fetch_contributions():
    pat = os.environ.get("GH_STATS_TOKEN", "").strip()
    if pat:
        try:
            return fetch_contributions_graphql(pat)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}), falling back to public HTML...")
    return fetch_contributions_html()


def build_svg(active_cells, month_headers, total_contribs: int) -> str:
    shots = []
    start_t = 0.75
    step_t = 0.68

    for idx, cell in enumerate(active_cells):
        bx = 72 + cell["col"] * 14
        by = 78 + cell["row"] * 14
        tx = bx + 5
        ty = by + 5
        facing_right = bx >= 155
        ship_x = (bx - 88) if facing_right else (bx + 88)
        ship_y = ty
        shots.append({
            "id": idx + 1,
            "date": cell["date"],
            "t_fire": start_t + idx * step_t,
            "ship_pos": (ship_x, ship_y),
            "facing_right": facing_right,
            "tx": tx,
            "ty": ty,
            "bx": bx,
            "by": by,
            "orig_color": cell["color"],
        })

    if shots:
        last_impact = shots[-1]["t_fire"] + 0.10
        t_end = last_impact + 2.40
        total_dur = round(t_end + 0.80, 2)
    else:
        t_end = 15.2
        total_dur = 16.0

    def pct(t: float) -> str:
        return f"{(t / total_dur) * 100:.3f}%"

    css_lines = []

    if shots:
        fx, fy = shots[0]["ship_pos"]
        f_scale = "scale(1, 1)" if shots[0]["facing_right"] else "scale(-1, 1)"
        ship_kf = [f"  0% {{ transform: translate({fx}px, {fy}px) {f_scale}; }}"]
        for s in shots:
            sx, sy = s["ship_pos"]
            sc = "scale(1, 1)" if s["facing_right"] else "scale(-1, 1)"
            tf = s["t_fire"]
            ship_kf.append(
                f"  {pct(tf - 0.16)}, {pct(tf + 0.20)} {{ transform: translate({sx}px, {sy}px) {sc}; }}"
            )
        lx, ly = shots[-1]["ship_pos"]
        l_sc = "scale(1, 1)" if shots[-1]["facing_right"] else "scale(-1, 1)"
        li = shots[-1]["t_fire"] + 0.10
        ship_kf.append(f"  {pct(li + 0.45)} {{ transform: translate({lx}px, {ly}px) {l_sc}; }}")
        ship_kf.append(f"  {pct(li + 1.05)} {{ transform: translate({lx}px, {max(82, ly - 18)}px) {l_sc} rotate(-12deg); }}")
        ship_kf.append(f"  {pct(li + 1.70)} {{ transform: translate({lx}px, {ly}px) {l_sc}; }}")
        ship_kf.append(f"  {pct(t_end)}, 100% {{ transform: translate({fx}px, {fy}px) {f_scale}; }}")
        ship_body = "\n".join(ship_kf)
    else:
        ship_body = "  0%, 100% { transform: translate(440px, 126px); }"

    css_lines.append(f"""
@keyframes shipFlight {{
{ship_body}
}}
.beluga-ship {{ animation: shipFlight {total_dur}s ease-in-out infinite; }}
""")

    css_lines.append("""
@keyframes thrusterFlame {
  0%, 100% { transform: scaleX(0.8); opacity: 0.75; }
  50%      { transform: scaleX(1.25); opacity: 1.0; }
}
.thruster { transform-origin: -14px 0px; animation: thrusterFlame 0.18s ease-in-out infinite; }
""")

    for s in shots:
        sid = s["id"]
        tf = s["t_fire"]
        t_impact = tf + 0.10
        gx = s["ship_pos"][0] + (18 if s["facing_right"] else -18)
        gy = s["ship_pos"][1]
        tx = s["tx"]
        ty = s["ty"]
        orig_c = s["orig_color"]

        css_lines.append(f"""
@keyframes ionBolt{sid} {{
  0%, {pct(tf - 0.01)} {{ opacity: 0; transform: translate({gx}px, {gy}px) scale(0.4); }}
  {pct(tf)} {{ opacity: 1; transform: translate({gx}px, {gy}px) scale(1.0); }}
  {pct(t_impact)} {{ opacity: 1; transform: translate({tx}px, {ty}px) scale(1.1); }}
  {pct(t_impact + 0.03)}, 100% {{ opacity: 0; transform: translate({tx}px, {ty}px); }}
}}
.bolt-{sid} {{ animation: ionBolt{sid} {total_dur}s linear infinite; }}

@keyframes reticleLock{sid} {{
  0%, {pct(tf - 0.16)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(1.5) rotate(0deg); }}
  {pct(tf - 0.04)}, {pct(t_impact)} {{ opacity: 0.95; transform: translate({tx}px, {ty}px) scale(1.0) rotate(45deg); }}
  {pct(t_impact + 0.08)}, 100% {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(0.6) rotate(90deg); }}
}}
.reticle-{sid} {{ animation: reticleLock{sid} {total_dur}s ease-out infinite; }}

@keyframes pulseRing{sid} {{
  0%, {pct(t_impact - 0.01)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(0.2); }}
  {pct(t_impact)} {{ opacity: 1; transform: translate({tx}px, {ty}px) scale(0.5); }}
  {pct(t_impact + 0.22)} {{ opacity: 0; transform: translate({tx}px, {ty}px) scale(2.3); }}
  100% {{ opacity: 0; }}
}}
.ring-{sid} {{ animation: pulseRing{sid} {total_dur}s ease-out infinite; }}

@keyframes cellCharge{sid} {{
  0%, {pct(t_impact)} {{ fill: {orig_c}; stroke: none; }}
  {pct(t_impact + 0.02)} {{ fill: #FFFFFF; stroke: #38BDF8; stroke-width: 1.5; }}
  {pct(t_impact + 0.12)} {{ fill: #34D399; stroke: #A78BFA; stroke-width: 1.0; }}
  {pct(t_impact + 0.35)}, {pct(t_end)} {{ fill: #131B2E; stroke: #263147; stroke-width: 0.5; }}
  {pct(t_end + 0.20)}, 100% {{ fill: {orig_c}; stroke: none; }}
}}
.cell-{sid} {{ animation: cellCharge{sid} {total_dur}s ease-out infinite; }}
""")

    css_lines.append("""
@keyframes sonarScan {
  0%   { transform: translateX(0px); opacity: 0.1; }
  50%  { opacity: 0.55; }
  100% { transform: translateX(800px); opacity: 0.1; }
}
.sonar-scan { animation: sonarScan 6.5s linear infinite; }
""")

    css_str = "\n".join(css_lines)

    target_dict = {(s["bx"], s["by"]): s for s in shots}
    grid_cells = []
    for c in range(53):
        x = 72 + c * 14
        for r in range(7):
            y = 78 + r * 14
            if (x, y) in target_dict:
                s = target_dict[(x, y)]
                grid_cells.append(
                    f'<rect class="cell-{s["id"]}" x="{x}" y="{y}" width="10" height="10" rx="2" fill="{s["orig_color"]}"/>'
                )
            else:
                grid_cells.append(f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="#131B2E"/>')

    grid_markup = "\n    ".join(grid_cells)

    if not month_headers:
        default_cols = [0, 4, 8, 13, 17, 21, 26, 30, 35, 39, 44, 49]
        month_headers = [(72 + c * 14, m) for c, m in zip(default_cols, MONTH_NAMES)]
    month_markup = "\n    ".join(f'<text x="{x}" y="0">{label}</text>' for x, label in month_headers)

    bolts = []
    reticles = []
    rings = []
    for s in shots:
        sid = s["id"]
        bolts.append(f"""
    <g class="bolt-{sid}" filter="url(#ionGlow)">
      <ellipse cx="0" cy="0" rx="7" ry="2.2" fill="#FFFFFF" />
      <ellipse cx="-5" cy="0" rx="9" ry="1.8" fill="#38BDF8" opacity="0.85" />
      <ellipse cx="-11" cy="0" rx="6" ry="1.2" fill="#7C3AED" opacity="0.7" />
    </g>""")
        reticles.append(f"""
    <g class="reticle-{sid}">
      <rect x="-8" y="-8" width="16" height="16" rx="2" fill="none" stroke="#38BDF8" stroke-width="1.2" stroke-dasharray="4 3" />
    </g>""")
        rings.append(f"""
    <circle class="ring-{sid}" cx="0" cy="0" r="10" fill="none" stroke="#34D399" stroke-width="2" />""")

    footer_label = f"SCORE: {total_contribs * 10:,} PTS • {total_contribs:,} CONTRIBUTIONS • {len(shots)} TARGETS"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 245" width="100%" height="245" fill="none">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060913"/>
      <stop offset="50%" stop-color="#0B1120"/>
      <stop offset="100%" stop-color="#080C16"/>
    </linearGradient>
    <linearGradient id="topNeon" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0"/>
      <stop offset="25%" stop-color="#7C3AED" stop-opacity="0.95"/>
      <stop offset="60%" stop-color="#38BDF8" stop-opacity="0.95"/>
      <stop offset="85%" stop-color="#34D399" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="#34D399" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="scanGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0"/>
      <stop offset="50%" stop-color="#38BDF8" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#34D399" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="hullGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38BDF8"/>
      <stop offset="60%" stop-color="#6366F1"/>
      <stop offset="100%" stop-color="#7C3AED"/>
    </linearGradient>
    <filter id="ionGlow" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="3" result="glow"/>
      <feMerge>
        <feMergeNode in="glow"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      {css_str}
    </style>
  </defs>

  <!-- Outer Frame -->
  <rect x="0.5" y="0.5" width="879" height="244" rx="14" fill="url(#bgGrad)" stroke="#263147" stroke-width="1.2"/>
  <line x1="20" y1="1.5" x2="860" y2="1.5" stroke="url(#topNeon)" stroke-width="2.2"/>

  <!-- Top Arcade HUD Header -->
  <g transform="translate(22, 24)" font-family="ui-monospace, SFMono-Regular, monospace">
    <rect width="6" height="12" rx="1" fill="#38BDF8" y="-10" />
    <text x="14" y="0" font-size="10" font-weight="700" fill="#38BDF8">BELUGA-X1 // CONTRIBUTION MATRIX INTERCEPTOR</text>
    <text x="834" y="0" text-anchor="end" font-size="9.5" font-weight="700" fill="#A78BFA">ARCADE MODE [53W LIVE GRID]</text>
  </g>
  <line x1="22" y1="36" x2="858" y2="36" stroke="#1E293B" stroke-width="1"/>

  <!-- Month Headers -->
  <g transform="translate(0, 62)" font-size="10" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" fill="#64748B">
    {month_markup}
  </g>

  <!-- Weekday Labels -->
  <g transform="translate(56, 0)" font-size="9" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" fill="#64748B">
    <text x="0" y="86" text-anchor="end">Mon</text>
    <text x="0" y="114" text-anchor="end">Wed</text>
    <text x="0" y="142" text-anchor="end">Fri</text>
  </g>

  <!-- Sonar Sweep -->
  <rect class="sonar-scan" x="0" y="74" width="68" height="102" rx="4" fill="url(#scanGrad)"/>

  <!-- 53x7 Contribution Grid -->
  <g>
    {grid_markup}
  </g>

  <!-- Targeting Reticles -->
  {"".join(reticles)}

  <!-- Impact Rings -->
  {"".join(rings)}

  <!-- Ion Plasma Bolts -->
  {"".join(bolts)}

  <!-- BELUGA-X1 Cyber Starfighter -->
  <g class="beluga-ship">
    <!-- Twin Ion Thruster Exhaust -->
    <g class="thruster">
      <polygon points="-14,-4 -26,0 -14,4" fill="#38BDF8" opacity="0.85" />
      <polygon points="-14,-2 -21,0 -14,2" fill="#FFFFFF" />
    </g>
    <!-- Swept Wings & Fuselage -->
    <polygon points="-12,-11 2,-4 -4,-2 -10,-6" fill="#7C3AED" stroke="#0F172A" stroke-width="1" />
    <polygon points="-12,11 2,4 -4,2 -10,6" fill="#7C3AED" stroke="#0F172A" stroke-width="1" />
    <polygon points="-14,-5 16,0 -14,5 -9,0" fill="url(#hullGrad)" stroke="#BAE6FD" stroke-width="1" stroke-linejoin="round" />
    <!-- Cockpit Visor -->
    <ellipse cx="2" cy="0" rx="4.5" ry="2.2" fill="#E0F2FE" />
    <!-- Nose Emitter -->
    <circle cx="16" cy="0" r="1.8" fill="#34D399" />
  </g>

  <!-- Bottom Arcade Scoreboard & Legend -->
  <g transform="translate(72, 212)">
    <text x="0" y="8" fill="#94A3B8" font-size="9.5" font-weight="600" font-family="ui-monospace, SFMono-Regular, monospace">{footer_label}</text>
    <g transform="translate(624, 0)">
      <text x="-26" y="8" fill="#64748B" font-size="8.5" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">Less</text>
      <rect x="0" y="0" width="9" height="9" rx="2" fill="#131B2E"/>
      <rect x="13" y="0" width="9" height="9" rx="2" fill="#0C4A6E"/>
      <rect x="26" y="0" width="9" height="9" rx="2" fill="#0284C7"/>
      <rect x="39" y="0" width="9" height="9" rx="2" fill="#38BDF8"/>
      <rect x="52" y="0" width="9" height="9" rx="2" fill="#A78BFA"/>
      <rect x="68" y="0" width="9" height="9" rx="2" fill="#34D399" stroke="#38BDF8" stroke-width="0.8"/>
      <text x="82" y="8" fill="#34D399" font-size="8.5" font-weight="700" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">CHARGED</text>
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

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_path = os.path.join(assets_dir, "beluga-arcade-contributions.svg")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved {out_path} successfully!")


if __name__ == "__main__":
    main()
