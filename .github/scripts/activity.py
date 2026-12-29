"""Write the page's activity feed: the owner's latest releases, merged pull requests in other people's
repositories and new repositories, newest first.

    GITHUB_TOKEN=... GITHUB_REPOSITORY_OWNER=<login> python activity.py activity.json

On any failure, and when nothing is found, the output file is left as it is and the exit status is 1.
"""
import json
import os
import re
import sys
import urllib.request

API = "https://api.github.com/graphql"
QUERY = """
query($login: String!, $q: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes { nameWithOwner url createdAt isArchived latestRelease { tagName publishedAt url isDraft isPrerelease } }
    }
  }
  search(query: $q, type: ISSUE, first: 20) {
    nodes { ... on PullRequest { title url mergedAt repository { nameWithOwner isPrivate } } }
  }
}
"""
LIMIT = 6
MAX_TEXT = 200
REPO = re.compile(r"[\w.-]+/[\w.-]+")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def search_query(login):
    return f"is:pr is:merged author:{login} -user:{login} sort:updated-desc"


def _row(stamp, kind, repo, title, url):
    """One feed item with its sort key, or None when a value is not fit to publish."""
    if not all(isinstance(v, str) for v in (stamp, repo, title, url)):
        return None
    title = " ".join(title.split())
    if len(title) > MAX_TEXT:
        title = title[:MAX_TEXT - 1] + "…"
    if not STAMP.fullmatch(stamp) or not REPO.fullmatch(repo) or len(repo) > MAX_TEXT:
        return None
    if not url.startswith("https://github.com/") or len(url) > 500 or (kind != "repo" and not title):
        return None
    return stamp, {"date": stamp[:10], "kind": kind, "repo": repo, "title": title, "url": url}


def build_items(data, login, limit=LIMIT):
    """The feed items from the GraphQL `data` object."""
    own = {f"{login}/{login}.github.io".lower(), f"{login}/{login}".lower()}   # the site itself and the profile page
    rows = []
    for r in (data.get("user") or {}).get("repositories", {}).get("nodes") or []:
        if not r or str(r.get("nameWithOwner", "")).lower() in own:
            continue
        rel = r.get("latestRelease")
        if rel and not rel.get("isDraft") and not rel.get("isPrerelease"):
            rows.append(_row(rel.get("publishedAt"), "release", r.get("nameWithOwner"), rel.get("tagName"), rel.get("url")))
        elif not rel and not r.get("isArchived"):
            rows.append(_row(r.get("createdAt"), "repo", r.get("nameWithOwner"), "", r.get("url")))
    for p in (data.get("search") or {}).get("nodes") or []:
        up = (p or {}).get("repository") or {}
        if p and not up.get("isPrivate", True):
            rows.append(_row(p.get("mergedAt"), "pr", up.get("nameWithOwner"), p.get("title"), p.get("url")))
    rows = sorted((r for r in rows if r), key=lambda r: r[1]["url"])
    rows.sort(key=lambda r: r[0], reverse=True)   # newest first; the sort is stable, so equal times stay ordered by url
    return [item for _, item in rows[:limit]]


def fetch(token, login):
    body = json.dumps({"query": QUERY, "variables": {"login": login, "q": search_query(login)}}).encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "activity-feed"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main(argv):
    token, login = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY_OWNER")
    if len(argv) != 2 or not token or not login:
        print("usage: GITHUB_TOKEN=... GITHUB_REPOSITORY_OWNER=<login> activity.py <output file>", file=sys.stderr)
        return 1
    try:
        answer = fetch(token, login)
    except (OSError, ValueError) as e:   # network, HTTP status, not JSON
        print(f"request failed: {e}", file=sys.stderr)
        return 1
    if not isinstance(answer, dict) or answer.get("errors") or not isinstance(answer.get("data"), dict):
        print(f"bad answer: {str(answer)[:500]}", file=sys.stderr)
        return 1
    items = build_items(answer["data"], login)
    if not items:
        print("no items found; the file is left as it is", file=sys.stderr)
        return 1
    try:   # the whole text first, then one replace: a failure never leaves a cut or empty file
        text = (json.dumps({"items": items}, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    except UnicodeEncodeError as e:
        print(f"the list cannot be written as UTF-8: {e}", file=sys.stderr)
        return 1
    tmp = argv[1] + ".tmp"
    with open(tmp, "wb") as f:
        f.write(text)
    os.replace(tmp, argv[1])
    print(f"{len(items)} items")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
