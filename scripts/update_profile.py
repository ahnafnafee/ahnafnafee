"""Refresh the sections of the profile README backed by public data."""

import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from textwrap import shorten
from urllib.parse import quote
from urllib.request import Request, urlopen

OWNER = "ahnafnafee"
PROFILE = f"https://github.com/{OWNER}"
SITE = "https://www.ahnafnafee.dev"

# Keep the short descriptions and website links for projects featured on the site.
PROJECT_DETAILS = {
    "songmirror": ("SongMirror", f"Self-hosted playlist sync. [SongMirror demo]({SITE}/portfolio/songmirror)"),
    "local-llm-pdf-ocr": (
        "Local LLM PDF OCR",
        f"Searchable PDFs using local vision models. [OCR write-up]({SITE}/blog/local-llm-pdf-ocr)",
    ),
    "postscript-preview": ("PostScript Preview", "Preview PostScript and EPS files in VS Code."),
}


def fetch(url: str, token: str | None = None) -> bytes:
    request = Request(url, headers={"User-Agent": "profile-readme-refresh"})
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=20) as response:
        return response.read()


def public_repositories() -> list[dict]:
    page = 1
    repositories = []
    while True:
        url = f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}"
        batch = json.loads(fetch(url, os.environ.get("GH_TOKEN")))
        if not isinstance(batch, list):
            raise ValueError("Expected a list of GitHub repositories")
        repositories.extend(repo for repo in batch if not repo["private"] and not repo["fork"])
        if len(batch) < 100:
            return repositories
        page += 1


def markdown_text(text: str) -> str:
    compact = " ".join(text.split())
    return re.sub(r"([\\\x60*_\[\]|~])", r"\\\1", escape(compact, quote=False))


def website_entry(title: str, url: str, published: date, section: str) -> tuple[date, str]:
    if not re.fullmatch(re.escape(f"{SITE}/{section}/") + r"[\w-]+", url):
        raise ValueError(f"Unexpected {section} entry URL")
    display_date = f"{published:%b} {published.day}, {published.year}"
    return published, f"- [{markdown_text(title)}]({url}) · {display_date}"


def research_date(value: str) -> date:
    if "/" in value:
        return datetime.strptime(value, "%m/%d/%Y").date()
    return datetime.fromisoformat(value).date()


def latest_website_content() -> str:
    rss = ET.fromstring(fetch(f"{SITE}/rss.xml"))
    posts = [
        website_entry(
            post.findtext("title", ""),
            post.findtext("link", ""),
            parsedate_to_datetime(post.findtext("pubDate", "")).date(),
            "blog",
        )
        for post in rss.findall("./channel/item")
    ]
    research = [
        website_entry(
            entry["title"],
            entry["url"],
            research_date(entry["published"]),
            "research",
        )
        for entry in json.loads(fetch(f"{SITE}/api/research"))["research"]
    ]
    sections = []
    for heading, entries, count in [
        ("Recent blog posts", posts, 3),
        ("Recent research", research, 2),
    ]:
        if not entries:
            raise ValueError(f"No entries found for {heading.lower()}")
        newest = sorted(entries, key=lambda item: item[0], reverse=True)[:count]
        sections.append(f"### {heading}\n\n" + "\n".join(line for _, line in newest))
    return "\n\n".join(sections)


def header_badge(total_stars: int) -> str:
    label = quote(f"{total_stars:,} repo stars")
    return (
        f'  <a href="{PROFILE}?tab=repositories">'
        f'<img src="https://img.shields.io/badge/{label}-18181B?style=for-the-badge" '
        f'alt="{total_stars:,} stars across Ahnaf An Nafee’s public GitHub repositories" /></a>'
    )


def open_source_section(repositories: list[dict], total_stars: int) -> str:
    lines = [
        f"**{total_stars:,} stars across my public repositories** · "
        f"[GitHub contribution activity ↗]({PROFILE}#js-contribution-activity-description)",
        "",
        "| Most-starred repository | Stars |",
        "| :--- | ---: |",
    ]
    ranked = sorted(repositories, key=lambda repo: (-repo["stargazers_count"], repo["name"].casefold()))
    for repo in ranked[:3]:
        name = repo["name"]
        url = f"{PROFILE}/{quote(name)}"
        title, detail = PROJECT_DETAILS.get(name.casefold(), (name, ""))
        if not detail and repo["description"]:
            detail = markdown_text(shorten(repo["description"], width=105, placeholder="…"))
        project = f"**[{markdown_text(title)}]({url})**"
        if detail:
            project += f"<br>{detail}"
        stars = repo["stargazers_count"]
        lines.append(f"| {project} | [{stars:,}]({url}/stargazers) |")
    return "\n".join(lines)


def replace_section(text: str, name: str, replacement: str) -> str:
    start = f"<!-- profile:{name}:start -->"
    end = f"<!-- profile:{name}:end -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"Expected exactly one pair of README markers for {name}")
    before, section = text.split(start, 1)
    _, after = section.split(end, 1)
    return f"{before}{start}\n{replacement}\n{end}{after}"


def main() -> None:
    readme = Path(__file__).resolve().parents[1] / "README.md"
    original = readme.read_text(encoding="utf-8")
    repositories = public_repositories()
    if not repositories:
        raise ValueError("No public non-fork repositories found")
    total_stars = sum(repo["stargazers_count"] for repo in repositories)
    updated = replace_section(original, "header-stars", header_badge(total_stars))
    updated = replace_section(updated, "open-source", open_source_section(repositories, total_stars))
    updated = replace_section(updated, "website", latest_website_content())
    if updated == original:
        print("Profile data is current.")
        return
    temporary = readme.with_suffix(".tmp")
    temporary.write_text(updated, encoding="utf-8", newline="\n")
    temporary.replace(readme)
    print("Updated the profile README.")


if __name__ == "__main__":
    main()
