#!/usr/bin/env python3
"""Automatically sync Top 3 External Contributions, Recent Writing, and Sponsors."""

from __future__ import annotations

import email.utils
import html
import json
import os
import pathlib
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
README_PATH = ROOT / "README.md"
ASSETS_DIR = ROOT / "assets"

GITHUB_USER = "mizorewww"
TOP_CONTRIBS_COUNT = 3

FEED_EN_URL = "https://mizore.blog/en/feed.xml"
FEED_ZH_URL = "https://mizore.blog/feed.xml"
MAX_POSTS = 6

THEMES = {
    "light": {
        "bg": "#FFF9FB",
        "border": "#F6DCE4",
        "title": "#D86C8E",
        "text": "#4A4246",
        "icon": "#EC8CA9",
    },
    "dark": {
        "bg": "#161316",
        "border": "#36272E",
        "title": "#F4A8C0",
        "text": "#E6DCE0",
        "icon": "#F4A8C0",
    },
}

LANGUAGE_COLORS = {
    "Rust": "#dea584",
    "Python": "#3572A5",
    "Swift": "#F05138",
    "Go": "#00ADD8",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "C++": "#f34b7d",
    "C": "#555555",
    "Shell": "#89e051",
    "Zig": "#ec915c",
    "Lua": "#000080",
    "Java": "#b07219",
    "Kotlin": "#A97BFF",
    "Ruby": "#701516",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "Dart": "#00B4AB",
    "TeX": "#3D6117",
}

REPO_OCTICON_PATH = (
    "M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5"
    "a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 "
    "2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8z"
    "M5 12.25v3.25a.25.25 0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 "
    "00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 0 00-.25.25z"
)
STAR_OCTICON_PATH = (
    "M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 "
    "2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-"
    ".79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 "
    "018 .25zm0 2.445L6.615 5.5a.75.75 0 01-.564.41l-3.097.45 2.24 2.184a.75.75 0 "
    "01.216.664l-.528 3.084 2.769-1.456a.75.75 0 01.698 0l2.77 1.456-.53-3.084a.75"
    ".75 0 01.216-.664l2.24-2.183-3.096-.45a.75.75 0 01-.564-.41L8 2.694v.001z"
)
FORK_OCTICON_PATH = (
    "M5 3.25a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm0 2.122a2.25 2.25 0 10-1.5 0v.878"
    "A2.25 2.25 0 005.75 8.5h1.5v2.128a2.251 2.251 0 101.5 0V8.5h1.5a2.25 2.25 0 "
    "002.25-2.25v-.878a2.25 2.25 0 10-1.5 0v.878a.75.75 0 01-.75.75h-4.5A.75.75 0 "
    "015 6.25v-.878zm3.75 7.378a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm3-8.75a.75.75 "
    "0 100-1.5.75.75 0 000 1.5z"
)
COMMIT_OCTICON_PATH = (
    "M10.5 7.75a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0zm1.43.75a4.002 4.002 0 01-7.86 "
    "0H.75a.75.75 0 110-1.5h3.32a4.001 4.001 0 017.86 0h3.32a.75.75 0 110 1.5h-3.32z"
)


def http_get(url: str, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {
        "User-Agent": "mizorewww-profile-sync/1.0 (+https://github.com/mizorewww)",
        **(headers or {}),
    }
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read()


def github_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_sponsors(username: str) -> list[dict[str, str]]:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        return []
    query = json.dumps(
        {
            "query": """
            query($login: String!) {
              user(login: $login) {
                sponsors(first: 100) {
                  nodes {
                    ... on User { login name avatarUrl }
                    ... on Organization { login name avatarUrl }
                  }
                }
              }
            }
            """,
            "variables": {"login": username},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=query,
        headers={
            "User-Agent": "mizorewww-profile-sync/1.0 (+https://github.com/mizorewww)",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    nodes = (
        (((payload.get("data") or {}).get("user") or {}).get("sponsors") or {}).get(
            "nodes"
        )
        or []
    )
    return [n for n in nodes if n and n.get("login")]


def build_sponsors_markdown(sponsors: list[dict[str, str]]) -> str:
    if not sponsors:
        return ""
    avatars = " ".join(
        f'<a href="https://github.com/{s["login"]}" title="{html.escape(s.get("name") or s["login"])}">'
        f'<img src="{html.escape(s["avatarUrl"])}&s=72" width="36" height="36" alt="@{html.escape(s["login"])}" />'
        f"</a>"
        for s in sponsors
    )
    return f'\n#### Sponsors\n\n<p align="left">\n  {avatars}\n</p>\n'


def fetch_commit_count(username: str, full_name: str, fallback_prs: int) -> int:
    headers = github_headers()
    query = urllib.parse.quote(f"author:{username} repo:{full_name}")
    url = f"https://api.github.com/search/commits?q={query}&per_page=1"
    try:
        data = json.loads(http_get(url, headers=headers).decode("utf-8"))
        count = int(data.get("total_count", 0))
        if count > 0:
            return count
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    try:
        rest_url = (
            f"https://api.github.com/repos/{full_name}/commits"
            f"?author={username}&per_page=100"
        )
        items = json.loads(http_get(rest_url, headers=headers).decode("utf-8"))
        if isinstance(items, list) and len(items) > 0:
            return len(items)
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    return max(fallback_prs, 1)


def fetch_language_color(full_name: str, lang_name: str | None) -> str:
    if not lang_name:
        return "#EC8CA9"
    if lang_name in LANGUAGE_COLORS:
        return LANGUAGE_COLORS[lang_name]
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token or "/" not in full_name:
        return "#EC8CA9"
    owner, name = full_name.split("/", 1)
    query = json.dumps(
        {
            "query": """
            query($owner: String!, $name: String!) {
              repository(owner: $owner, name: $name) {
                primaryLanguage { color }
              }
            }
            """,
            "variables": {"owner": owner, "name": name},
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=query,
            headers={
                "User-Agent": "mizorewww-profile-sync/1.0 (+https://github.com/mizorewww)",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        color = (
            (((payload.get("data") or {}).get("repository") or {}).get("primaryLanguage"))
            or {}
        ).get("color")
        if color:
            return color
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass
    return "#EC8CA9"


def fetch_top_contributions(username: str, limit: int) -> list[dict]:
    headers = github_headers()
    merged_pr_counts: dict[str, int] = {}

    for page in range(1, 6):
        query = urllib.parse.quote(
            f"author:{username} type:pr is:merged -user:{username} is:public"
        )
        search_url = (
            f"https://api.github.com/search/issues?q={query}&per_page=100&page={page}"
        )
        data = json.loads(http_get(search_url, headers=headers).decode("utf-8"))
        items = data.get("items") or []
        for item in items:
            repo_url = item.get("repository_url")
            if repo_url:
                merged_pr_counts[repo_url] = merged_pr_counts.get(repo_url, 0) + 1
        if len(items) < 100:
            break

    repos: list[dict] = []
    for repo_url, pr_count in sorted(merged_pr_counts.items()):
        try:
            repo = json.loads(http_get(repo_url, headers=headers).decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError):
            continue
        if repo.get("private") or repo.get("fork") or repo.get("archived"):
            continue
        repo["_merged_prs"] = pr_count
        repos.append(repo)

    repos.sort(key=lambda r: int(r.get("stargazers_count", 0)), reverse=True)
    top = repos[:limit]
    for repo in top:
        repo["_commits"] = fetch_commit_count(
            username, repo["full_name"], repo["_merged_prs"]
        )
        repo["_lang_color"] = fetch_language_color(
            repo["full_name"], repo.get("language")
        )
    return top


def format_compact_count(count: int) -> str:
    if count < 1000:
        return str(count)
    formatted = f"{count / 1000:.1f}k"
    return formatted.replace(".0k", "k")


def estimate_text_width(text: str, font_px: float) -> float:
    total = 0.0
    for ch in text:
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            total += font_px * 1.02
        elif ch in "ilI.,:;'!| ":
            total += font_px * 0.34
        elif ch in "mwMW@%":
            total += font_px * 0.82
        else:
            total += font_px * 0.56
    return total


def truncate_description(desc: str, max_px: float = 676.0) -> str:
    cleaned = re.sub(r"\s+", " ", (desc or "").strip())
    if not cleaned:
        return "No description provided."
    if estimate_text_width(cleaned, 13.0) <= max_px:
        return cleaned

    acc: list[str] = []
    width = 0.0
    budget = max_px - estimate_text_width("...", 13.0)
    for ch in cleaned:
        ch_w = estimate_text_width(ch, 13.0)
        if width + ch_w > budget:
            break
        acc.append(ch)
        width += ch_w

    truncated = "".join(acc).rstrip()
    # Prefer breaking cleanly on the last space if the tail is ASCII prose
    if " " in truncated and all(ord(c) < 128 for c in truncated[-12:]):
        last_space = truncated.rfind(" ")
        if last_space > len(truncated) - 14:
            truncated = truncated[:last_space].rstrip(" ,;:-")
    return f"{truncated}..."


def render_contrib_svg(repo: dict, mode: str) -> str:
    palette = THEMES[mode]
    full_name = html.escape(repo["full_name"])
    description = html.escape(truncate_description(repo.get("description") or ""))
    lang = repo.get("language")
    lang_color = repo.get("_lang_color") or "#EC8CA9"
    stars = int(repo.get("stargazers_count", 0))
    forks = int(repo.get("forks_count", 0))
    commits = int(repo.get("_commits", 1))
    commit_label = f"{commits:,} commit" if commits == 1 else f"{commits:,} commits"

    meta_groups: list[str] = []
    cursor_x = 0.0

    if lang:
        escaped_lang = html.escape(lang)
        meta_groups.append(
            f'<g transform="translate({cursor_x:.1f}, 0)">'
            f'<g data-testid="primary-lang">'
            f'<circle data-testid="lang-color" cx="0" cy="-5" r="6" fill="{lang_color}" />'
            f'<text data-testid="lang-name" class="gray" x="15">{escaped_lang}</text>'
            f"</g>"
            f"</g>"
        )
        cursor_x += 15.0 + estimate_text_width(lang, 12.0) + 18.0

    if stars > 0:
        stars_str = format_compact_count(stars)
        meta_groups.append(
            f'<g transform="translate({cursor_x:.1f}, 0)">'
            f'<svg class="icon" y="-12" viewBox="0 0 16 16" version="1.1" width="16" height="16">'
            f'<path fill-rule="evenodd" d="{STAR_OCTICON_PATH}"/>'
            f"</svg>"
            f'<g transform="translate(20, 0)">'
            f'<text data-testid="stargazers" class="gray">{stars_str}</text>'
            f"</g>"
            f"</g>"
        )
        cursor_x += 20.0 + estimate_text_width(stars_str, 12.0) + 18.0

    if forks > 0:
        forks_str = format_compact_count(forks)
        meta_groups.append(
            f'<g transform="translate({cursor_x:.1f}, 0)">'
            f'<svg class="icon" y="-12" viewBox="0 0 16 16" version="1.1" width="16" height="16">'
            f'<path fill-rule="evenodd" d="{FORK_OCTICON_PATH}"/>'
            f"</svg>"
            f'<g transform="translate(20, 0)">'
            f'<text data-testid="forkcount" class="gray">{forks_str}</text>'
            f"</g>"
            f"</g>"
        )
        cursor_x += 20.0 + estimate_text_width(forks_str, 12.0) + 18.0

    meta_groups.append(
        f'<g transform="translate({cursor_x:.1f}, 0)">'
        f'<svg class="icon" y="-12" viewBox="0 0 16 16" version="1.1" width="16" height="16">'
        f'<path fill-rule="evenodd" d="{COMMIT_OCTICON_PATH}"/>'
        f"</svg>"
        f'<g transform="translate(20, 0)">'
        f'<text data-testid="commitcount" class="gray">{commit_label}</text>'
        f"</g>"
        f"</g>"
    )

    meta_svg = "\n      ".join(meta_groups)
    title_desc = f"{full_name} — {stars:,} stars, {commits:,} commits contributed"

    return f"""<svg width="738" height="120" viewBox="0 0 738 120" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title_desc}">
  <title>{full_name}</title>
  <style>
    .header {{
      font: 600 18px 'Segoe UI', Ubuntu, -apple-system, BlinkMacSystemFont, Sans-Serif;
      fill: {palette['title']};
    }}
    @supports(-moz-appearance: auto) {{
      .header {{ font-size: 15.5px; }}
    }}
    .description {{
      font: 400 13px 'Segoe UI', Ubuntu, -apple-system, BlinkMacSystemFont, Sans-Serif;
      fill: {palette['text']};
    }}
    .gray {{
      font: 400 12px 'Segoe UI', Ubuntu, -apple-system, BlinkMacSystemFont, Sans-Serif;
      fill: {palette['text']};
    }}
    .icon {{
      fill: {palette['icon']};
      display: block;
    }}
  </style>
  <rect x="0.5" y="0.5" rx="12" width="737" height="119" fill="{palette['bg']}" stroke="{palette['border']}" stroke-opacity="1" />
  <g transform="translate(25, 35)">
    <svg class="icon" x="0" y="-13" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill-rule="evenodd" d="{REPO_OCTICON_PATH}"/>
    </svg>
    <g transform="translate(25, 0)">
      <text x="0" y="0" class="header">{full_name}</text>
    </g>
  </g>
  <g transform="translate(0, 55)">
    <text class="description" x="25" y="-5">
      <tspan dy="1.2em" x="25">{description}</tspan>
    </text>
    <g transform="translate(30, 45)">
      {meta_svg}
    </g>
  </g>
</svg>
"""


def generate_contribution_cards(top_repos: list[dict]) -> str:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for old_svg in ASSETS_DIR.glob("contrib-*.svg"):
        if not any(
            old_svg.name.startswith(f"contrib-{idx}-")
            for idx in range(1, len(top_repos) + 1)
        ):
            old_svg.unlink()

    rows: list[str] = []
    for idx, repo in enumerate(top_repos, start=1):
        full_name = repo["full_name"]
        commits = int(repo["_commits"])
        commit_word = "commit" if commits == 1 else "commits"
        for mode in ("light", "dark"):
            svg_content = render_contrib_svg(repo, mode)
            (ASSETS_DIR / f"contrib-{idx}-{mode}.svg").write_text(
                svg_content, encoding="utf-8"
            )

        repo_url = f"https://github.com/{full_name}"
        rows.append(
            f'<p align="left">\n'
            f'  <a href="{repo_url}">'
            f"<picture>"
            f'<source media="(prefers-color-scheme: dark)" srcset="./assets/contrib-{idx}-dark.svg" />'
            f'<source media="(prefers-color-scheme: light)" srcset="./assets/contrib-{idx}-light.svg" />'
            f'<img align="center" alt="{html.escape(full_name)} ({commits} {commit_word})" src="./assets/contrib-{idx}-light.svg" />'
            f"</picture>"
            f"</a>\n"
            f"</p>"
        )
    return "\n".join(rows)


def extract_slug(url: str) -> str:
    match = re.search(r"/posts/([^/?#]+)/?", url)
    return match.group(1) if match else ""


def parse_rss_items(xml_bytes: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, str]] = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        if not title or not link:
            continue
        date_str = ""
        if pub_raw:
            dt = email.utils.parsedate_to_datetime(pub_raw)
            date_str = dt.strftime("%Y-%m-%d")
        items.append(
            {
                "title": title,
                "link": link,
                "date": date_str,
                "slug": extract_slug(link),
            }
        )
    return items


def build_writing_markdown(
    en_items: list[dict[str, str]], zh_by_slug: dict[str, str]
) -> str:
    lines: list[str] = []
    for post in en_items[:MAX_POSTS]:
        date_prefix = f"<samp>{post['date']}</samp> — " if post["date"] else ""
        zh_link = zh_by_slug.get(post["slug"])
        zh_suffix = f" · [<samp>ZH</samp>]({zh_link})" if zh_link else ""
        lines.append(f"- {date_prefix}[{post['title']}]({post['link']}){zh_suffix}")
    lines.append("")
    lines.append(
        '<samp><a href="https://mizore.blog/en/">All posts →</a> · '
        '<a href="https://mizore.blog">中文</a> · '
        '<a href="https://mizore.blog/en/feed.xml">RSS</a></samp>'
    )
    return "\n".join(lines)


def replace_section(content: str, marker: str, body: str) -> str:
    pattern = re.compile(
        rf"(<!-- {re.escape(marker)}:START -->).*?(<!-- {re.escape(marker)}:END -->)",
        re.DOTALL,
    )
    replacement = f"<!-- {marker}:START -->\n{body}\n<!-- {marker}:END -->"
    new_content, count = pattern.subn(lambda _: replacement, content)
    if count == 0:
        raise RuntimeError(f"Marker {marker} not found in README.md")
    return new_content


def main() -> int:
    readme = README_PATH.read_text(encoding="utf-8")

    try:
        top_contribs = fetch_top_contributions(GITHUB_USER, TOP_CONTRIBS_COUNT)
        if top_contribs:
            readme = replace_section(
                readme, "CONTRIBUTIONS", generate_contribution_cards(top_contribs)
            )
            summary = ", ".join(
                f"{r['full_name']} ({r['stargazers_count']} ★, {r['_commits']} commits)"
                for r in top_contribs
            )
            print(f"Synced top {len(top_contribs)} contributions: {summary}")
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
        print(
            f"Warning: failed to fetch top contributions ({exc}); keeping existing section.",
            file=sys.stderr,
        )

    try:
        en_items = parse_rss_items(http_get(FEED_EN_URL))
        zh_items = parse_rss_items(http_get(FEED_ZH_URL))
        if en_items:
            zh_by_slug = {item["slug"]: item["link"] for item in zh_items if item["slug"]}
            readme = replace_section(
                readme, "WRITING", build_writing_markdown(en_items, zh_by_slug)
            )
            print(f"Synced {min(len(en_items), MAX_POSTS)} English posts from mizore.blog.")
    except (urllib.error.URLError, TimeoutError, ET.ParseError) as exc:
        print(
            f"Warning: failed to fetch RSS feeds ({exc}); keeping existing section.",
            file=sys.stderr,
        )

    try:
        sponsors = fetch_sponsors(GITHUB_USER)
        readme = replace_section(
            readme, "SPONSORS", build_sponsors_markdown(sponsors)
        )
        print(f"Synced {len(sponsors)} GitHub sponsors.")
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
        print(
            f"Warning: failed to fetch sponsors ({exc}); keeping existing section.",
            file=sys.stderr,
        )

    README_PATH.write_text(readme, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
