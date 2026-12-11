import datetime
import json
import os
import urllib.request
from pathlib import Path

# Load sprite & parallax SVG path data from assets/sprites.json (kept separate so script stays clean)
ASSETS_PATH = Path(__file__).resolve().parent / "manuzita_assets.json"


def fetch_contributions(username: str, token: str):
    """Fetch last 365 days of GitHub contributions via official GraphQL API."""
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
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "manuzita-run-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    total = int(cal["totalContributions"])
    all_days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    if not all_days:
        return total, [], datetime.date.today()

    start_date = datetime.date.fromisoformat(all_days[0]["date"])
    end_date = datetime.date.fromisoformat(all_days[-1]["date"])
    span = max(1, (end_date - start_date).days)

    commits = []
    for d in all_days:
        cnt = int(d["contributionCount"])
        if cnt > 0:
            dt = datetime.date.fromisoformat(d["date"])
            frac = (dt - start_date).days / float(span)
            commits.append({
                "day_frac": max(0.0, min(1.0, frac)),
                "count": cnt,
                "label": dt.strftime("%b %d"),
            })
    return total, commits, end_date


def build_month_labels(end_date: datetime.date):
    """Return 13 month labels spanning the 12-month window ending at end_date."""
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    # Start 12 months before end_date's month
    labels = []
    y, m = end_date.year, end_date.month
    for offset in range(-12, 1):
        mm = (m - 1 + offset) % 12
        labels.append(month_names[mm])
    return labels


def generate_svg(total_commits: int, commits: list, end_date: datetime.date) -> str:
    assets = json.loads(ASSETS_PATH.read_text(encoding="utf-8"))
    f1, f2, f3, f4 = assets["f1"], assets["f2"], assets["f3"], assets["f4"]
    bg_far, bg_mid, bg_near, bg_palms = assets["bg_far"], assets["bg_mid"], assets["bg_near"], assets["bg_palms"]

    W = 880
    H = 225
    GROUND_Y = 152
    DURATION = 15.0
    timeline_x0 = 40
    timeline_w = 800
    timeline_y = 184

    # Cluster nearby commit days so jumps never overlap awkwardly
    hit_times = []
    for c in commits:
        t_hit = 0.07 + c["day_frac"] * 0.86
        if hit_times and (t_hit - hit_times[-1]["t"]) < 0.058:
            hit_times[-1]["count"] += c["count"]
            hit_times[-1]["stacks"] = min(3, hit_times[-1]["stacks"] + 1)
        else:
            stacks = 1 if c["count"] <= 3 else (2 if c["count"] <= 8 else 3)
            hit_times.append({"t": t_hit, "count": c["count"], "stacks": stacks})

    # Start animation ~1.8s before the first commit cube arrives so visitors see action immediately!
    if hit_times:
        first_hit_sec = hit_times[0]["t"] * DURATION
        start_delay = -(max(0.0, first_hit_sec - 1.8))
    else:
        start_delay = 0.0

    jump_kf = ["0% { transform: translateY(0px); }"]
    jump_vis_kf = ["0% { opacity: 0; }"]
    run_vis_kf = ["0% { opacity: 1; }"]

    for h in hit_times:
        t = h["t"] * 100.0
        t_start = max(0.2, t - 2.3)
        t_peak = t
        t_end = min(99.5, t + 2.3)

        jump_kf.append(f"{t_start:.2f}% {{ transform: translateY(0px); animation-timing-function: ease-out; }}")
        jump_kf.append(f"{t_peak:.2f}% {{ transform: translateY(-38px); animation-timing-function: ease-in; }}")
        jump_kf.append(f"{t_end:.2f}% {{ transform: translateY(0px); }}")

        jump_vis_kf.append(f"{t_start-0.05:.2f}% {{ opacity: 0; }}")
        jump_vis_kf.append(f"{t_start:.2f}%, {t_end:.2f}% {{ opacity: 1; }}")
        jump_vis_kf.append(f"{t_end+0.05:.2f}% {{ opacity: 0; }}")

        run_vis_kf.append(f"{t_start-0.05:.2f}% {{ opacity: 1; }}")
        run_vis_kf.append(f"{t_start:.2f}%, {t_end:.2f}% {{ opacity: 0; }}")
        run_vis_kf.append(f"{t_end+0.05:.2f}% {{ opacity: 1; }}")

    jump_kf.append("100% { transform: translateY(0px); }")
    jump_vis_kf.append("100% { opacity: 0; }")
    run_vis_kf.append("100% { opacity: 1; }")

    TRAVEL_PCT = 16.25
    cube_css = []
    cube_els = []

    for idx, h in enumerate(hit_times):
        t_hit = h["t"] * 100.0
        t_enter = t_hit - TRAVEL_PCT
        t_pop = min(99.5, t_hit + 1.4)
        t_gone = min(99.8, t_hit + 2.2)
        t_enter_clamped = max(0.0, t_enter)
        start_x = 900.0 if t_enter >= 0 else 900.0 - ((-t_enter) / TRAVEL_PCT) * (900.0 - 114.0)

        cube_css.append(
            f"@keyframes cubeMove{idx} {{"
            f" 0%, {max(0.0, t_enter_clamped - 0.05):.2f}% {{ transform: translate({start_x:.1f}px, 0px); opacity: 0; }}"
            f" {t_enter_clamped:.2f}% {{ transform: translate({start_x:.1f}px, 0px); opacity: 1; }}"
            f" {t_hit:.2f}% {{ transform: translate(114px, 0px); opacity: 1; }}"
            f" {t_pop:.2f}% {{ transform: translate(98px, -24px) scale(1.25); opacity: 0.9; }}"
            f" {t_gone:.2f}%, 100% {{ transform: translate(88px, -38px) scale(0.2); opacity: 0; }}"
            f" }}"
            f" .cube-{idx} {{ animation: cubeMove{idx} {DURATION}s linear {start_delay:.2f}s infinite; transform-box: fill-box; transform-origin: center; }}"
            f" @keyframes burst{idx} {{"
            f" 0%, {t_hit - 0.05:.2f}% {{ opacity: 0; transform: translate(114px, 56px) scale(0.3); }}"
            f" {t_hit + 0.1:.2f}% {{ opacity: 1; transform: translate(114px, 50px) scale(1.1); }}"
            f" {min(99.8, t_hit + 2.5):.2f}%, 100% {{ opacity: 0; transform: translate(104px, 28px) scale(1.8); }}"
            f" }}"
            f" .burst-{idx} {{ animation: burst{idx} {DURATION}s ease-out {start_delay:.2f}s infinite; transform-box: fill-box; transform-origin: center; }}"
        )

        blocks_svg = []
        for s in range(h["stacks"]):
            by = 62 - s * 17
            blocks_svg.append(
                f'<g transform="translate(0,{by})">'
                '<rect x="0" y="0" width="16" height="16" rx="2" fill="#D94BFF"/>'
                '<rect x="2" y="2" width="12" height="3" fill="#f5a8ff"/>'
                '<rect x="2" y="2" width="3" height="10" fill="#e980ff"/>'
                '<rect x="2" y="13" width="12" height="2" fill="#8e1fb8"/>'
                '<rect x="13" y="3" width="2" height="12" fill="#8e1fb8"/>'
                '</g>'
            )
        cube_els.append(f'<g class="cube-{idx}">{"".join(blocks_svg)}</g>')
        cube_els.append(
            f'<g class="burst-{idx}">'
            '<rect x="-10" y="-6" width="4" height="4" fill="#D94BFF"/>'
            '<rect x="18" y="-10" width="4" height="4" fill="#f5a8ff"/>'
            '<rect x="22" y="6" width="3" height="3" fill="#D94BFF"/>'
            '<rect x="-12" y="8" width="3" height="3" fill="#f5a8ff"/>'
            '<rect x="6" y="-14" width="4" height="4" fill="#ffffff"/>'
            f'<text x="8" y="-18" text-anchor="middle" fill="#ffffff" stroke="#1e1136" stroke-width="2" paint-order="stroke" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="12" font-weight="700">+{h["count"]}</text>'
            '</g>'
        )

    months = build_month_labels(end_date)
    month_els = []
    for i, m in enumerate(months):
        mx = timeline_x0 + (i / 12.0) * timeline_w
        month_els.append(f'<line x1="{mx:.1f}" y1="{timeline_y - 4}" x2="{mx:.1f}" y2="{timeline_y + 4}" stroke="#4e3278" stroke-width="1"/>')
        month_els.append(f'<text x="{mx:.1f}" y="{timeline_y + 20}" text-anchor="middle" fill="#b99cd9" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="12">{m}</text>')

    slot_els = [
        f'<rect x="{timeline_x0 + (w_idx / 52.0) * timeline_w:.1f}" y="{timeline_y - 10}" width="11" height="6" rx="1" fill="#271742"/>'
        for w_idx in range(52)
    ]
    marker_els = []
    for c in commits:
        cx = timeline_x0 + c["day_frac"] * timeline_w
        mh = min(14, 5 + c["count"])
        marker_els.append(f'<rect x="{cx - 4:.1f}" y="{timeline_y - 4 - mh}" width="8" height="{mh}" rx="1.5" fill="#D94BFF"/>')

    return f'''<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">
  <defs>
    <clipPath id="stageClip"><rect x="0" y="0" width="{W}" height="{H}" rx="10"/></clipPath>
    <filter id="neonGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <g id="bg-clouds">
      <rect x="60" y="48" width="60" height="4" fill="#7747a3"/><rect x="68" y="44" width="44" height="4" fill="#8b56b8"/><rect x="76" y="40" width="22" height="4" fill="#9d68c9"/>
      <rect x="245" y="28" width="56" height="4" fill="#7747a3"/><rect x="252" y="24" width="42" height="4" fill="#8b56b8"/><rect x="260" y="20" width="20" height="4" fill="#9d68c9"/>
      <rect x="420" y="54" width="44" height="3" fill="#7747a3"/><rect x="428" y="51" width="28" height="3" fill="#8b56b8"/>
      <rect x="675" y="42" width="68" height="4" fill="#7747a3"/><rect x="683" y="38" width="52" height="4" fill="#8b56b8"/><rect x="692" y="34" width="26" height="4" fill="#9d68c9"/><rect x="718" y="36" width="14" height="4" fill="#9d68c9"/>
      <rect x="805" y="56" width="40" height="3" fill="#7747a3"/><rect x="812" y="53" width="26" height="3" fill="#8b56b8"/>
    </g>
    <path id="bg-far" fill="#9d60c7" d="{bg_far}"/>
    <path id="bg-mid" fill="#5d328a" d="{bg_mid}"/>
    <path id="bg-near" fill="#3c1e61" d="{bg_near}"/>
    <path id="bg-palms" fill="#231240" d="{bg_palms}"/>
  </defs>

  <style>
    @keyframes groundScroll {{ 0% {{ transform: translateX(0px); }} 100% {{ transform: translateX(-{W}px); }} }}
    @keyframes walkF1 {{ 0%, 24.9% {{ opacity: 1; }} 25%, 100% {{ opacity: 0; }} }}
    @keyframes walkF2 {{ 0%, 24.9% {{ opacity: 0; }} 25%, 49.9% {{ opacity: 1; }} 50%, 74.9% {{ opacity: 0; }} 75%, 100% {{ opacity: 1; }} }}
    @keyframes walkF3 {{ 0%, 49.9% {{ opacity: 0; }} 50%, 74.9% {{ opacity: 1; }} 75%, 100% {{ opacity: 0; }} }}
    @keyframes charJump {{ {" ".join(jump_kf)} }}
    @keyframes showJumpPose {{ {" ".join(jump_vis_kf)} }}
    @keyframes showRunPose {{ {" ".join(run_vis_kf)} }}
    @keyframes timelineSweep {{ 0% {{ transform: translateX(0px); }} 100% {{ transform: translateX({timeline_w}px); }} }}
    @keyframes progressFill {{ 0% {{ transform: scaleX(0); }} 100% {{ transform: scaleX(1); }} }}

    .ground-track {{ animation: groundScroll 3.0s linear infinite; }}
    .p-clouds {{ animation: groundScroll 36s linear infinite; }}
    .p-far {{ animation: groundScroll 24s linear infinite; }}
    .p-mid {{ animation: groundScroll 13s linear infinite; }}
    .p-near {{ animation: groundScroll 8.5s linear infinite; }}
    .p-palms {{ animation: groundScroll 4.8s linear infinite; }}
    .char-jump {{ animation: charJump {DURATION}s linear {start_delay:.2f}s infinite; }}
    .pose-run {{ animation: showRunPose {DURATION}s steps(1) {start_delay:.2f}s infinite; }}
    .pose-jump {{ animation: showJumpPose {DURATION}s steps(1) {start_delay:.2f}s infinite; }}
    .wf-1 {{ animation: walkF1 0.44s steps(1) infinite; }}
    .wf-2 {{ animation: walkF2 0.44s steps(1) infinite; }}
    .wf-3 {{ animation: walkF3 0.44s steps(1) infinite; }}
    .playhead {{ animation: timelineSweep {DURATION}s linear {start_delay:.2f}s infinite; }}
    .progress-bar {{ transform-origin: {timeline_x0}px {timeline_y}px; animation: progressFill {DURATION}s linear {start_delay:.2f}s infinite; }}
    {" ".join(cube_css)}
  </style>

  <g clip-path="url(#stageClip)">
    <rect x="0" y="0" width="880" height="22" fill="#2b1d57"/>
    <rect x="0" y="22" width="880" height="22" fill="#3a256e"/>
    <rect x="0" y="44" width="880" height="22" fill="#513087"/>
    <rect x="0" y="66" width="880" height="22" fill="#703fa3"/>
    <rect x="0" y="88" width="880" height="22" fill="#9757bf"/>
    <rect x="0" y="110" width="880" height="22" fill="#bc77d9"/>
    <rect x="0" y="132" width="880" height="22" fill="#d292e8"/>
    <rect x="0" y="20" width="880" height="2" fill="#3a256e" opacity="0.45"/>
    <rect x="0" y="42" width="880" height="2" fill="#513087" opacity="0.45"/>
    <rect x="0" y="64" width="880" height="2" fill="#703fa3" opacity="0.45"/>
    <rect x="0" y="86" width="880" height="2" fill="#9757bf" opacity="0.45"/>
    <rect x="0" y="108" width="880" height="2" fill="#bc77d9" opacity="0.45"/>
    <rect x="0" y="130" width="880" height="2" fill="#d292e8" opacity="0.45"/>

    <rect x="95" y="18" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="185" y="28" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="310" y="14" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="445" y="24" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="540" y="16" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="710" y="20" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="795" y="30" width="2" height="2" fill="#e5c7ff" opacity="0.7"/><rect x="850" y="15" width="2" height="2" fill="#e5c7ff" opacity="0.7"/>
    <g transform="translate(620, 24)"><path fill="#d4a4f0" d="M12 0h8v2h4v2h2v4h2v8h-2v4h-2v2h-4v2h-8v-2h-4v-2h-2v-2h4v2h6v-2h4v-2h2v-4h2v-6h-2v-4h-2v-2h-4v-2h-6v2h-2v-2h4z"/></g>

    <g class="p-clouds"><use href="#bg-clouds" x="0"/><use href="#bg-clouds" x="880"/></g>
    <g class="p-far"><use href="#bg-far" x="0"/><use href="#bg-far" x="880"/></g>
    <g class="p-mid"><use href="#bg-mid" x="0"/><use href="#bg-mid" x="880"/></g>
    <g class="p-near"><use href="#bg-near" x="0"/><use href="#bg-near" x="880"/></g>
    <g class="p-palms"><use href="#bg-palms" x="0"/><use href="#bg-palms" x="880"/></g>

    <text x="18" y="21" fill="#f3e8ff" stroke="#1e1136" stroke-width="2.5" paint-order="stroke" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="12" font-weight="700" letter-spacing="1">MANUZITA_RUN // YEARLY COMMITS</text>
    <text x="862" y="21" text-anchor="end" fill="#f3e8ff" stroke="#1e1136" stroke-width="2.5" paint-order="stroke" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="12" font-weight="700">HI <tspan fill="#D94BFF">{total_commits:05d}</tspan>  ·  YEAR {end_date.year}</text>

    <rect x="0" y="152" width="880" height="73" fill="#180d2e"/>
    <rect x="0" y="152" width="880" height="2" fill="#3a2161"/>
    <g class="ground-track"><rect x="30" y="158" width="10" height="2" fill="#3a2161"/><rect x="910" y="158" width="10" height="2" fill="#3a2161"/><rect x="110" y="162" width="6" height="2" fill="#3a2161"/><rect x="990" y="162" width="6" height="2" fill="#3a2161"/><rect x="190" y="157" width="14" height="2" fill="#3a2161"/><rect x="1070" y="157" width="14" height="2" fill="#3a2161"/><rect x="275" y="163" width="7" height="2" fill="#3a2161"/><rect x="1155" y="163" width="7" height="2" fill="#3a2161"/><rect x="360" y="158" width="9" height="2" fill="#3a2161"/><rect x="1240" y="158" width="9" height="2" fill="#3a2161"/><rect x="445" y="161" width="12" height="2" fill="#3a2161"/><rect x="1325" y="161" width="12" height="2" fill="#3a2161"/><rect x="530" y="157" width="6" height="2" fill="#3a2161"/><rect x="1410" y="157" width="6" height="2" fill="#3a2161"/><rect x="615" y="163" width="11" height="2" fill="#3a2161"/><rect x="1495" y="163" width="11" height="2" fill="#3a2161"/><rect x="700" y="158" width="8" height="2" fill="#3a2161"/><rect x="1580" y="158" width="8" height="2" fill="#3a2161"/><rect x="795" y="161" width="13" height="2" fill="#3a2161"/><rect x="1675" y="161" width="13" height="2" fill="#3a2161"/></g>

    <g filter="url(#neonGlow)">{"".join(cube_els)}</g>

    <g transform="translate(64, 72) scale(1.22)">
      <g class="char-jump">
        <g class="pose-run">
          <g class="wf-1">{f1}</g>
          <g class="wf-2">{f2}</g>
          <g class="wf-3">{f3}</g>
        </g>
        <g class="pose-jump">{f4}</g>
      </g>
    </g>

    <g>
      {"".join(slot_els)}
      <rect x="40" y="{timeline_y - 1}" width="800" height="2" fill="#352059"/>
      <rect class="progress-bar" x="40" y="{timeline_y - 1}" width="800" height="2" fill="#D94BFF" opacity="0.8"/>
      {"".join(marker_els)}
      {"".join(month_els)}
      <g class="playhead">
        <rect x="38" y="{timeline_y - 12}" width="4" height="16" rx="1" fill="#ffffff"/>
        <rect x="37" y="{timeline_y - 14}" width="6" height="4" rx="1" fill="#D94BFF"/>
      </g>
    </g>
    <rect x="0.5" y="0.5" width="879" height="224" rx="10" fill="none" stroke="#3c2263" stroke-width="1"/>
  </g>
</svg>'''


def main():
    username = os.environ.get("GITHUB_USER", "MManuZa")
    token = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Missing GITHUB_TOKEN or GH_PAT environment variable")

    total, commits, end_date = fetch_contributions(username, token)
    svg = generate_svg(total, commits, end_date)
    out_dir = Path("dist")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "manuzita-run.svg"
    out_file.write_text(svg, encoding="utf-8")
    print(f"Generated {out_file} ({len(svg)} bytes) — {total} contributions, {len(commits)} active days.")


if __name__ == "__main__":
    main()
