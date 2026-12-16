import json
import math
import os
import urllib.request

TOKEN = os.environ["GH_TOKEN"]
USERNAME = os.environ["USERNAME"]
OUT_PATH = "profile-3d-contrib/profile-3d-custom.svg"

os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)


def graphql(query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "github-profile-3d-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


# 1. Fetch contribution calendar (includes private contributions when token has access)
contrib_query = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

# 2. Fetch all owned/affiliated non-fork repositories (public + private) and their languages
lang_query = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        name
        isPrivate
        languages(first: 25, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""

contrib_data = graphql(contrib_query, {"login": USERNAME})
weeks = (
    contrib_data.get("data", {})
    .get("user", {})
    .get("contributionsCollection", {})
    .get("contributionCalendar", {})
    .get("weeks", [])
)[-26:]  # Last ~6 months (26 weeks) for a crisp isometric grid

totals = {}
lang_colors = {}
cursor = None

while True:
    res = graphql(lang_query, {"login": USERNAME, "cursor": cursor})
    repos_block = res.get("data", {}).get("user", {}).get("repositories", {})
    for repo in repos_block.get("nodes", []):
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            size = edge["size"]
            totals[name] = totals.get(name, 0) + size
            if edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]
    page = repos_block.get("pageInfo", {})
    if page.get("hasNextPage") and page.get("endCursor"):
        cursor = page["endCursor"]
    else:
        break

# Fallback colors in teal/purple/accent tones if a language has no GitHub hex color
palette_fallback = [
    "#2dd4bf", "#a855f7", "#14b8a6", "#8b5cf6",
    "#06b6d4", "#c084fc", "#0d9488", "#7c3aed",
    "#38bdf8", "#e879f9", "#10b981", "#6366f1",
]

sorted_langs = sorted(totals.items(), key=lambda item: item[1], reverse=True)
total_bytes = sum(v for _, v in sorted_langs) or 1

for idx, (lang, _) in enumerate(sorted_langs):
    if lang not in lang_colors:
        lang_colors[lang] = palette_fallback[idx % len(palette_fallback)]

# Isometric projection helper
ORIGIN_X = 450
ORIGIN_Y = 120
TILE_W = 14
TILE_H = 7.5
MAX_BAR_H = 72


def iso_pt(col: int, row: int, z: float = 0.0):
    x = ORIGIN_X + (col - row) * TILE_W
    y = ORIGIN_Y + (col + row) * TILE_H - z
    return x, y


max_count = max(
    (day["contributionCount"] for w in weeks for day in w.get("contributionDays", [])),
    default=1,
)
max_count = max(max_count, 1)

tiles_svg = []
bars_svg = []

for c_idx, week in enumerate(weeks):
    days = week.get("contributionDays", [])
    for r_idx, day in enumerate(days):
        cnt = day.get("contributionCount", 0)
        p0 = iso_pt(c_idx, r_idx, 0)
        p1 = iso_pt(c_idx + 1, r_idx, 0)
        p2 = iso_pt(c_idx + 1, r_idx + 1, 0)
        p3 = iso_pt(c_idx, r_idx + 1, 0)

        base_fill = "#131c26" if cnt == 0 else ("#0f766e" if cnt <= max_count * 0.4 else "#6d28d9")
        tiles_svg.append(
            f'<polygon points="{p0[0]:.1f},{p0[1]:.1f} {p1[0]:.1f},{p1[1]:.1f} '
            f'{p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}" '
            f'fill="{base_fill}" stroke="#1f2937" stroke-width="0.6"/>'
        )

        if cnt > 0:
            norm = math.sqrt(cnt / max_count)
            h = max(8.0, norm * MAX_BAR_H)
            top_color = "#2dd4bf" if cnt <= max_count * 0.5 else "#c084fc"
            left_color = "#0d9488" if cnt <= max_count * 0.5 else "#7c3aed"
            right_color = "#115e59" if cnt <= max_count * 0.5 else "#5b21b6"

            t0 = iso_pt(c_idx, r_idx, h)
            t1 = iso_pt(c_idx + 1, r_idx, h)
            t2 = iso_pt(c_idx + 1, r_idx + 1, h)
            t3 = iso_pt(c_idx, r_idx + 1, h)

            delay = round(((c_idx * 7 + r_idx) % 24) * 0.12, 2)

            # Left face, right face, top face animated in a continuous loop
            bars_svg.append(
                f'<g class="bar-anim" style="animation-delay: -{delay}s;">'
                f'<polygon points="{p3[0]:.1f},{p3[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} '
                f'{t2[0]:.1f},{t2[1]:.1f} {t3[0]:.1f},{t3[1]:.1f}" fill="{left_color}"/>'
                f'<polygon points="{p2[0]:.1f},{p2[1]:.1f} {p1[0]:.1f},{p1[1]:.1f} '
                f'{t1[0]:.1f},{t1[1]:.1f} {t2[0]:.1f},{t2[1]:.1f}" fill="{right_color}"/>'
                f'<polygon points="{t0[0]:.1f},{t0[1]:.1f} {t1[0]:.1f},{t1[1]:.1f} '
                f'{t2[0]:.1f},{t2[1]:.1f} {t3[0]:.1f},{t3[1]:.1f}" fill="{top_color}"/>'
                f'</g>'
            )

# Build multi-column legend containing ALL detected languages
legend_items = []
cols = 3
col_width = 285
row_height = 24
legend_start_x = 36
legend_start_y = 395

for idx, (lang, byte_size) in enumerate(sorted_langs):
    col = idx % cols
    row = idx // cols
    lx = legend_start_x + col * col_width
    ly = legend_start_y + row * row_height
    pct = (byte_size / total_bytes) * 100
    color = lang_colors[lang]
    safe_lang = (
        lang.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    legend_items.append(
        f'<g transform="translate({lx}, {ly})">'
        f'<circle cx="6" cy="0" r="5" fill="{color}"/>'
        f'<text x="18" y="4" fill="#e6edf3" font-size="12.5" '
        f'font-family="JetBrains Mono, monospace, sans-serif">'
        f'{safe_lang} <tspan fill="#94a3b8">({pct:.1f}%)</tspan></text>'
        f'</g>'
    )

legend_rows = max(1, math.ceil(len(sorted_langs) / cols))
svg_height = max(460, legend_start_y + legend_rows * row_height + 28)

svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {svg_height}" width="100%">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="55%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#130f26"/>
    </linearGradient>
    <style>
      .bar-anim {{
        transform-box: fill-box;
        transform-origin: bottom center;
        animation: pulseHeight 3.2s ease-in-out infinite;
      }}
      @keyframes pulseHeight {{
        0%, 100% {{
          transform: scaleY(0.88);
          opacity: 0.9;
        }}
        50% {{
          transform: scaleY(1.06);
          opacity: 1;
        }}
      }}
    </style>
  </defs>

  <rect width="900" height="{svg_height}" rx="14" fill="url(#bgGrad)" stroke="#263244" stroke-width="1.2"/>

  <text x="36" y="36" fill="#2dd4bf" font-size="16" font-weight="700" font-family="JetBrains Mono, monospace, sans-serif">
    3D CONTRIBUTION MATRIX &amp; ALL LANGUAGES
  </text>
  <text x="36" y="55" fill="#94a3b8" font-size="11.5" font-family="JetBrains Mono, monospace, sans-serif">
    {USERNAME} · {len(sorted_langs)} LANGUAGES DETECTED (PUBLIC + PRIVATE REPOS)
  </text>

  <g id="iso-base">
    {"".join(tiles_svg)}
  </g>
  <g id="iso-bars">
    {"".join(bars_svg)}
  </g>

  <line x1="36" y1="{legend_start_y - 22}" x2="864" y2="{legend_start_y - 22}" stroke="#1e293b" stroke-width="1"/>
  <text x="36" y="{legend_start_y - 30}" fill="#a855f7" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace, sans-serif">
    ALL DETECTED LANGUAGES ({len(sorted_langs)})
  </text>

  <g id="all-languages-legend">
    {"".join(legend_items)}
  </g>
</svg>
"""

with open(OUT_PATH, "w", encoding="utf-8") as f:
    f.write(svg_content)
