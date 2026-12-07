import html
import json
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

DISCORD_ID = "1053178126865276959"
DISPLAY_NAME = "Beluga"
HANDLE = "Beluga00x"
TZ_LK = timezone(timedelta(hours=5, minutes=30))

STATUS_STYLES = {
    "online": ("ONLINE", "#23A55A", "#0E3320", "#39D353"),
    "idle": ("IDLE", "#F0B232", "#332608", "#FACC15"),
    "dnd": ("DO NOT DISTURB", "#F23F43", "#3B0D12", "#F87171"),
    "offline": ("OFFLINE", "#80848E", "#161B22", "#8B949E"),
}


def fetch_lanyard():
    url = f"https://api.lanyard.rest/v1/users/{DISCORD_ID}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        raw = urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
        payload = json.loads(raw)
        if payload.get("success") and isinstance(payload.get("data"), dict):
            return payload["data"], True
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            code = err_body.get("error", {}).get("code", "")
            if code == "user_not_monitored":
                return None, False
        except Exception:
            pass
    except Exception:
        pass
    return None, False


def truncate(text: str, limit: int = 48) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def build_discord_svg(data, monitored: bool) -> str:
    now_lk = datetime.now(TZ_LK).strftime("%Y-%m-%d %H:%M UTC+5:30")

    if monitored and data:
        d_user = data.get("discord_user") or {}
        username = d_user.get("global_name") or d_user.get("username") or DISPLAY_NAME
        raw_handle = d_user.get("username") or HANDLE
        status_key = data.get("discord_status", "offline")
        status_label, ring_color, badge_bg, badge_fg = STATUS_STYLES.get(
            status_key, STATUS_STYLES["offline"]
        )

        activities = data.get("activities") or []
        custom_status = None
        rich_act = None
        for act in activities:
            if act.get("type") == 4:
                custom_status = act.get("state") or act.get("name")
            elif rich_act is None:
                rich_act = act

        spotify = data.get("spotify") if data.get("listening_to_spotify") else None

        if spotify:
            act_kicker = "LISTENING ON SPOTIFY"
            act_title = truncate(spotify.get("song") or "Spotify Track", 42)
            act_sub = truncate(f"by {spotify.get('artist', 'Unknown Artist')}", 48)
            act_accent = "#1DB954"
        elif rich_act:
            atype = rich_act.get("type", 0)
            prefix = {0: "PLAYING", 1: "STREAMING", 2: "LISTENING TO", 3: "WATCHING", 5: "COMPETING IN"}.get(
                atype, "ACTIVE IN"
            )
            act_kicker = f"LIVE PRESENCE // {prefix}"
            act_title = truncate(rich_act.get("name") or "Discord Activity", 42)
            detail_parts = [p for p in [rich_act.get("details"), rich_act.get("state")] if p]
            act_sub = truncate(" • ".join(detail_parts) if detail_parts else "Rich Presence active", 48)
            act_accent = "#22D3EE"
        elif custom_status:
            act_kicker = "CUSTOM STATUS"
            act_title = truncate(custom_status, 42)
            act_sub = "No game or IDE activity currently broadcast"
            act_accent = "#A855F7"
        else:
            act_kicker = "DISCORD TELEMETRY"
            act_title = "Online & Ready" if status_key != "offline" else "Currently Offline"
            act_sub = "Cybersecurity Labs • Systems Dev • Gaming"
            act_accent = ring_color

        platforms = []
        if data.get("active_on_discord_desktop"):
            platforms.append("DESKTOP")
        if data.get("active_on_discord_web"):
            platforms.append("WEB")
        if data.get("active_on_discord_mobile"):
            platforms.append("MOBILE")
        platform_text = " / ".join(platforms) if platforms else "STANDBY"
    else:
        username = DISPLAY_NAME
        raw_handle = HANDLE
        status_label = "UPLINK STANDBY"
        ring_color = "#22D3EE"
        badge_bg = "#0B3D4F"
        badge_fg = "#22D3EE"
        act_kicker = "DISCORD LIVE SYNC // READY TO CONNECT"
        act_title = "Join discord.gg/lanyard to stream live presence"
        act_sub = "Auto-shows Online status, Games, VS Code & Spotify"
        act_accent = "#22D3EE"
        platform_text = "AWAITING LINK"

    u_esc = html.escape(username)
    h_esc = html.escape(f"@{raw_handle}")
    k_esc = html.escape(act_kicker)
    t_esc = html.escape(act_title)
    s_esc = html.escape(act_sub)
    p_esc = html.escape(platform_text)
    st_esc = html.escape(status_label)
    ts_esc = html.escape(now_lk)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 140" width="100%" height="100%" fill="none">
  <defs>
    <style>
      .mono {{ font-family: ui-monospace, SFMono-Regular, "Fira Code", Menlo, monospace; }}
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
      @keyframes pulseLed {{
        0%, 100% {{ opacity: 0.55; }}
        50%      {{ opacity: 1; }}
      }}
      .led-pulse {{ animation: pulseLed 1.8s ease-in-out infinite; }}
      @keyframes eqBar1 {{ 0%, 100% {{ transform: scaleY(0.35); }} 50% {{ transform: scaleY(1); }} }}
      @keyframes eqBar2 {{ 0%, 100% {{ transform: scaleY(0.9); }} 50% {{ transform: scaleY(0.4); }} }}
      @keyframes eqBar3 {{ 0%, 100% {{ transform: scaleY(0.5); }} 50% {{ transform: scaleY(1); }} }}
      .eq1 {{ transform-box: fill-box; transform-origin: 50% 100%; animation: eqBar1 1.1s ease-in-out infinite; }}
      .eq2 {{ transform-box: fill-box; transform-origin: 50% 100%; animation: eqBar2 0.9s ease-in-out infinite; }}
      .eq3 {{ transform-box: fill-box; transform-origin: 50% 100%; animation: eqBar3 1.3s ease-in-out infinite; }}
    </style>
    <linearGradient id="discordAccent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#5865F2"/>
      <stop offset="50%" stop-color="{act_accent}"/>
      <stop offset="100%" stop-color="#22D3EE"/>
    </linearGradient>
    <pattern id="dGrid" width="14" height="14" patternUnits="userSpaceOnUse">
      <path d="M 14 0 L 0 0 0 14" fill="none" stroke="#21262D" stroke-width="0.5" stroke-opacity="0.45"/>
    </pattern>
  </defs>

  <rect x="1.5" y="1.5" width="877" height="137" rx="10" fill="#0D1117" stroke="#30363D" stroke-width="1.3" />
  <rect x="1.5" y="1.5" width="877" height="137" rx="10" fill="url(#dGrid)" />
  <line x1="20" y1="2" x2="860" y2="2" stroke="url(#discordAccent)" stroke-width="2" />

  <!-- Top Strip -->
  <g transform="translate(20, 24)">
    <rect width="6" height="12" rx="1" fill="#5865F2" />
    <text x="14" y="10" class="mono" font-size="10" font-weight="700" fill="#818CF8">DISCORD // LIVE RICH PRESENCE &amp; ACTIVITY TELEMETRY</text>

    <rect x="676" y="-5" width="164" height="20" rx="10" fill="{badge_bg}" stroke="{ring_color}" stroke-width="0.9" />
    <circle cx="690" cy="5" r="3.5" fill="{ring_color}" class="led-pulse" />
    <text x="701" y="8.5" class="mono" font-size="8.5" font-weight="700" fill="{badge_fg}">{st_esc}</text>
  </g>
  <line x1="20" y1="42" x2="860" y2="42" stroke="#21262D" stroke-width="1" />

  <!-- Left Identity Block -->
  <g transform="translate(22, 56)">
    <rect width="230" height="66" rx="8" fill="#161B22" stroke="#30363D" stroke-width="1" />
    <!-- Discord Crest Circle -->
    <circle cx="34" cy="33" r="20" fill="#1E2433" stroke="{ring_color}" stroke-width="2" />
    <path d="M40.8 25.2a12.3 12.3 0 0 0-3-.9l-.4.8a11.3 11.3 0 0 0-3.4 0 11.4 11.4 0 0 0-3.4 0l-.4-.8a12.3 12.3 0 0 0-3 .9c-1.9 2.8-2.4 5.5-2.2 8.2a12.4 12.4 0 0 0 3.7 1.9l.8-1.3a8 8 0 0 1-1.3-.6l.3-.2a8.8 8.8 0 0 0 7.6 0l.3.2a8 8 0 0 1-1.3.6l.8 1.3a12.4 12.4 0 0 0 3.7-1.9c.3-3.1-.5-5.8-2.2-8.2zM31.4 33c-.7 0-1.3-.7-1.3-1.5s.6-1.5 1.3-1.5c.8 0 1.4.7 1.3 1.5 0 .8-.6 1.5-1.3 1.5zm5.2 0c-.7 0-1.3-.7-1.3-1.5s.6-1.5 1.3-1.5c.8 0 1.4.7 1.3 1.5 0 .8-.6 1.5-1.3 1.5z" fill="#818CF8" transform="translate(-0.5, 2.5)" />
    <circle cx="48" cy="47" r="5" fill="#161B22" />
    <circle cx="48" cy="47" r="3.5" fill="{ring_color}" class="led-pulse" />

    <text x="66" y="29" class="sans" font-size="14.5" font-weight="700" fill="#F0F6FC">{u_esc}</text>
    <text x="66" y="45" class="mono" font-size="10.5" fill="#8B949E">{h_esc}</text>
    <text x="66" y="57" class="mono" font-size="8.5" fill="#58A6FF">ID: {DISCORD_ID}</text>
  </g>

  <!-- Center Live Activity Card -->
  <g transform="translate(264, 56)">
    <rect width="406" height="66" rx="8" fill="#161B22" stroke="#30363D" stroke-width="1" />
    <text x="16" y="21" class="mono" font-size="9" font-weight="700" fill="{act_accent}">{k_esc}</text>
    <text x="16" y="40" class="sans" font-size="13.5" font-weight="700" fill="#F0F6FC">{t_esc}</text>
    <text x="16" y="56" class="sans" font-size="11" fill="#8B949E">{s_esc}</text>

    <!-- Animated Equalizer Bars -->
    <g transform="translate(372, 24)">
      <rect class="eq1" x="0" y="0" width="3.5" height="18" rx="1.5" fill="{act_accent}" />
      <rect class="eq2" x="7" y="0" width="3.5" height="18" rx="1.5" fill="#22D3EE" />
      <rect class="eq3" x="14" y="0" width="3.5" height="18" rx="1.5" fill="#5865F2" />
    </g>
  </g>

  <!-- Right Sync Telemetry -->
  <g transform="translate(682, 56)">
    <rect width="176" height="66" rx="8" fill="#161B22" stroke="#30363D" stroke-width="1" />
    <text x="14" y="21" class="mono" font-size="8.5" font-weight="700" fill="#8B949E">CLIENT UPLINK</text>
    <text x="14" y="38" class="mono" font-size="10.5" font-weight="700" fill="#22D3EE">{p_esc}</text>
    <text x="14" y="55" class="mono" font-size="8.5" fill="#8B949E">{ts_esc}</text>
  </g>
</svg>"""
    return svg


def main():
    print(f"Fetching live Discord telemetry for {DISCORD_ID} via Lanyard...")
    data, monitored = fetch_lanyard()
    print("Monitored by Lanyard:", monitored)

    svg = build_discord_svg(data, monitored)
    ET.fromstring(svg)

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_path = os.path.join(assets_dir, "discord-live-status.svg")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved {out_path} successfully!")


if __name__ == "__main__":
    main()
