import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

import activity

LOGIN = "octo"


def repo(name, created="2020-01-01T00:00:00Z", release=None, archived=False):
    return {"nameWithOwner": name, "url": "https://github.com/" + name, "createdAt": created, "isArchived": archived,
            "latestRelease": release}


def release(name, tag, published, draft=False, pre=False):
    return {"tagName": tag, "publishedAt": published, "url": f"https://github.com/{name}/releases/tag/{tag}",
            "isDraft": draft, "isPrerelease": pre}


def pr(upstream, number, title, merged, private=False):
    return {"title": title, "url": f"https://github.com/{upstream}/pull/{number}", "mergedAt": merged,
            "repository": {"nameWithOwner": upstream, "isPrivate": private}}


def data(repos=(), prs=()):
    return {"user": {"repositories": {"nodes": list(repos)}}, "search": {"nodes": list(prs)}}


class BuildItems(unittest.TestCase):
    def test_order_and_limit(self):
        repos = [repo(f"octo/r{i}", release=release(f"octo/r{i}", "v1", f"2026-12-{10 + i:02d}T08:00:00Z")) for i in range(5)]
        prs = [pr("up/stream", i, f"change {i}", f"2026-12-{20 + i:02d}T08:00:00Z") for i in range(3)]
        items = activity.build_items(data(repos, prs), LOGIN)
        self.assertEqual(len(items), 6)
        dates = [i["date"] for i in items]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(items[0]["url"], "https://github.com/up/stream/pull/2")

    def test_same_day_orders_by_time(self):
        prs = [pr("up/a", 1, "early", "2026-12-27T07:00:00Z"), pr("up/b", 2, "late", "2026-12-27T19:00:00Z")]
        self.assertEqual([i["title"] for i in activity.build_items(data((), prs), LOGIN)], ["late", "early"])

    def test_release_row(self):
        items = activity.build_items(data([repo("octo/clock", release=release("octo/clock", "v2.0.0", "2026-12-27T10:11:12Z"))]), LOGIN)
        self.assertEqual(items, [{"date": "2026-12-27", "kind": "release", "repo": "octo/clock", "title": "v2.0.0",
                                  "url": "https://github.com/octo/clock/releases/tag/v2.0.0"}])

    def test_pr_row(self):
        items = activity.build_items(data((), [pr("home/core", 7, "Fix the thing", "2026-12-28T11:48:22Z")]), LOGIN)
        self.assertEqual(items, [{"date": "2026-12-28", "kind": "pr", "repo": "home/core", "title": "Fix the thing",
                                  "url": "https://github.com/home/core/pull/7"}])

    def test_skips(self):
        old = "2019-01-01T00:00:00Z"
        repos = [
            repo("octo/draft", old, release("octo/draft", "v1", "2026-12-01T00:00:00Z", draft=True), archived=True),
            repo("octo/pre", old, release("octo/pre", "v1", "2026-12-01T00:00:00Z", pre=True), archived=True),
            repo("octo/octo.github.io", old, release("octo/octo.github.io", "v1", "2026-12-01T00:00:00Z")),
            repo("octo/octo", old, release("octo/octo", "v1", "2026-12-01T00:00:00Z")),
            repo("Octo/Octo.GitHub.io", old),
        ]
        prs = [pr("secret/thing", 1, "hidden", "2026-12-02T00:00:00Z", private=True), {}, None]
        self.assertEqual(activity.build_items(data(repos, prs), LOGIN), [])

    def test_new_repo(self):
        fresh = repo("octo/new", "2026-12-26T09:00:00Z")
        self.assertEqual(activity.build_items(data([fresh]), LOGIN),
                         [{"date": "2026-12-26", "kind": "repo", "repo": "octo/new", "title": "", "url": "https://github.com/octo/new"}])
        released = repo("octo/new", "2026-12-26T09:00:00Z", release("octo/new", "v1.0.0", "2026-12-26T12:00:00Z"))
        self.assertEqual([i["kind"] for i in activity.build_items(data([released]), LOGIN)], ["release"])
        self.assertEqual(activity.build_items(data([repo("octo/old", "2026-12-26T09:00:00Z", archived=True)]), LOGIN), [])

    def test_long_title(self):
        items = activity.build_items(data((), [pr("up/s", 1, "x" * 300, "2026-12-02T00:00:00Z")]), LOGIN)
        self.assertEqual(items[0]["title"], "x" * 199 + "…")
        self.assertEqual(len(items[0]["title"]), 200)

    def test_title_whitespace(self):
        items = activity.build_items(data((), [pr("up/s", 1, "  two\n lines\t here ", "2026-12-02T00:00:00Z")]), LOGIN)
        self.assertEqual(items[0]["title"], "two lines here")

    def test_bad_rows(self):
        prs = [
            {**pr("up/s", 1, "elsewhere", "2026-12-02T00:00:00Z"), "url": "https://example.com/up/s/pull/1"},
            {**pr("up/s", 2, "lookalike", "2026-12-02T00:00:00Z"), "url": "https://github.com.evil.example/x"},
            pr("up/s", 3, "   ", "2026-12-02T00:00:00Z"),
            {**pr("up/s", 4, "no slash", "2026-12-02T00:00:00Z"), "repository": {"nameWithOwner": "norepo", "isPrivate": False}},
            {**pr("up/s", 5, "no time", "2026-12-02T00:00:00Z"), "mergedAt": None},
        ]
        self.assertEqual(activity.build_items(data((), prs), LOGIN), [])


class Main(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "activity.json")
        with open(self.path, "wb") as f:
            f.write(b"OLD")
        env = mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY_OWNER": LOGIN})
        env.start()
        self.addCleanup(env.stop)

    def run_main(self, result=None, error=None):
        with mock.patch.object(activity, "fetch", side_effect=error, return_value=result):
            return activity.main(["activity.py", self.path])

    def read(self):
        with open(self.path, "rb") as f:
            return f.read()

    def test_main_empty(self):
        self.assertEqual(self.run_main({"data": data()}), 1)
        self.assertEqual(self.read(), b"OLD")

    def test_main_errors(self):
        good = data((), [pr("up/s", 1, "ok", "2026-12-02T00:00:00Z")])
        self.assertEqual(self.run_main({"data": good, "errors": [{"message": "boom"}]}), 1)
        self.assertEqual(self.read(), b"OLD")

    def test_main_network(self):
        self.assertEqual(self.run_main(error=urllib.error.URLError("down")), 1)
        self.assertEqual(self.read(), b"OLD")

    def test_main_no_token(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}):
            self.assertEqual(self.run_main({"data": data((), [pr("up/s", 1, "ok", "2026-12-02T00:00:00Z")])}), 1)
        self.assertEqual(self.read(), b"OLD")

    def test_main_writes(self):
        good = {"data": data((), [pr("up/s", 1, "ok", "2026-12-02T00:00:00Z")])}
        self.assertEqual(self.run_main(good), 0)
        first = self.read()
        self.assertTrue(first.endswith(b"\n"))
        self.assertNotIn(b"\r", first)
        self.assertEqual(json.loads(first.decode("utf-8"))["items"][0]["title"], "ok")
        self.assertEqual(self.run_main(good), 0)
        self.assertEqual(self.read(), first)

    def test_main_unwritable_text(self):
        # a lone surrogate passes the JSON parser but cannot be written as UTF-8: the old file must survive
        broken = {"data": data((), [pr("up/s", 1, "bad \ud800 title", "2026-12-02T00:00:00Z")])}
        self.assertEqual(self.run_main(broken), 1)
        self.assertEqual(self.read(), b"OLD")
        self.assertEqual(os.listdir(self.dir.name), ["activity.json"])

    def test_unicode_title(self):
        title = "fix: “quotes” 🚀 日本語"
        self.assertEqual(self.run_main({"data": data((), [pr("up/s", 1, title, "2026-12-02T00:00:00Z")])}), 0)
        self.assertEqual(json.loads(self.read().decode("utf-8"))["items"][0]["title"], title)
        self.assertIn(title.encode("utf-8"), self.read())


if __name__ == "__main__":
    unittest.main()
