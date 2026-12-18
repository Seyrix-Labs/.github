"""Generate the organization's public project and release catalogue."""
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- BEGIN GENERATED PROJECTS -->"
END = "<!-- END GENERATED PROJECTS -->"
API = "https://api.github.com"
SLUG = re.compile(r"[A-Za-z0-9_.-]+")


def slug(value):
    if not isinstance(value, str) or not SLUG.fullmatch(value) or value in (".", ".."):
        raise ValueError("Invalid GitHub slug")
    return value


def cell(value):
    """Treat API text as literal single-line Markdown, never markup."""
    value = " ".join(str(value).split())
    return "".join(
        f"&#{ord(char)};" if char in r"\|[]()*_~`!#@"
        else html.escape(char, quote=True)
        for char in value
    )


def pages(path, **params):
    """Public REST API only; fail rather than publish partial API results."""
    page = 1
    while True:
        url = f"{API}{path}?{urlencode(dict(params, per_page=100, page=page))}"
        request = Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Seyrix-Labs-profile-generator",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urlopen(request, timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError("Expected a list from GitHub")
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def eligible(repositories, config):
    excluded = {".github", *(name.casefold() for name in config.get("excluded", []))}
    return [
        repo for repo in repositories
        if repo.get("visibility") == "public"
        and repo.get("private") is False
        and repo.get("archived") is False
        and slug(repo["name"]).casefold() not in excluded
    ]


def published(releases, prerelease):
    """Return newest published release by published_at, not Git tag order."""
    candidates = [
        release for release in releases
        if release.get("draft") is False
        and release.get("prerelease") is prerelease
        and release.get("published_at")
    ]
    return max(candidates, key=lambda r: (
        datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")),
        r["tag_name"],
    ), default=None)


def release_cell(repo_url, release):
    if release is None:
        return "—"
    tag = release["tag_name"]
    date = datetime.fromisoformat(release["published_at"].replace("Z", "+00:00")).date()
    # Generate canonical links from validated repository slugs and quoted tags.
    url = f"{repo_url}/releases/tag/{quote(tag, safe='')}"
    return f"[{cell(tag)}]({url}) ({date})"


def render(repositories, releases_by_name, config):
    org = slug(config["organization"])
    repos = eligible(repositories, config)
    featured = {name: index for index, name in enumerate(
        dict.fromkeys(name.casefold() for name in config.get("featured", []))
    )}
    fallback = config.get("fallback_descriptions", {})
    descriptions = config.get("descriptions", {})
    repos.sort(key=lambda repo: (
        featured.get(repo["name"].casefold(), len(featured)),
        repo["name"].casefold(), repo["name"],
    ))
    lines = []
    for heading, group in (
        ("Featured projects", [r for r in repos if r["name"].casefold() in featured]),
        ("Other projects", [r for r in repos if r["name"].casefold() not in featured]),
    ):
        if not group:
            continue
        lines.extend([
            f"## {heading}", "",
            "| Project | About | Language | Latest release | Latest prerelease |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for repo in group:
            name = repo["name"]
            url = f"https://github.com/{org}/{slug(name)}"
            description = (descriptions.get(name) or repo.get("description")
                           or fallback.get(name) or "No description yet.")
            releases = releases_by_name[name]
            stable = published(releases, False)
            pre = published(releases, True)
            stable_text = release_cell(url, stable) if stable else "No stable release yet"
            lines.append(
                f"| [{cell(name)}]({url}) | {cell(description)} | "
                f"{cell(repo.get('language') or '—')} | {stable_text} | "
                f"{release_cell(url, pre)} |"
            )
        lines.append("")
    if not lines:
        lines.extend(["## Projects", "", "No public projects yet.", ""])
    lines.append("*Releases are ordered by publication date. Release links open the release notes and downloads; drafts and standalone tags are excluded.*")
    return "\n".join(lines)


def replace_section(readme, generated):
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("Expected one pair of generation markers")
    before, remainder = readme.split(START)
    if END in before:
        raise ValueError("Generation markers are out of order")
    _, after = remainder.split(END)
    return before + START + "\n\n" + generated + "\n\n" + END + after


def main():
    config = json.loads((ROOT / "profile-config.json").read_text(encoding="utf-8"))
    org = slug(config["organization"])
    path = ROOT / "profile" / "README.md"
    original = path.read_text(encoding="utf-8")
    repos = eligible(pages(f"/orgs/{org}/repos", type="public"), config)
    releases = {
        repo["name"]: list(pages(f"/repos/{org}/{slug(repo['name'])}/releases"))
        for repo in repos
    }
    updated = replace_section(original, render(repos, releases, config))
    if updated != original:
        path.write_text(updated, encoding="utf-8")
        print("Profile updated.")
    else:
        print("Profile already up to date.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Profile refresh failed: {error}", file=sys.stderr)
        sys.exit(1)
