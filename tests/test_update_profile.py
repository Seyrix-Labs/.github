import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import update_profile as profile


def repo(name, **overrides):
    return dict(name=name, visibility="public", private=False, archived=False,
                description="A project", language="Rust") | overrides


def release(tag, date="2026-12-01T00:00:00Z", **overrides):
    return dict(tag_name=tag, published_at=date, draft=False,
                prerelease=False) | overrides


CONFIG = {"organization": "Seyrix-Labs", "featured": ["B", "A"],
          "excluded": ["hidden"], "fallback_descriptions": {"Z": "Fallback"}}
TEMPLATE = f"Branding\n{profile.START}\nold\n{profile.END}\nFooter\n"


class ProfileTests(unittest.TestCase):
    def test_filters_public_only(self):
        repos = [repo("A"), repo(".github"), repo("hidden"), repo("private", private=True),
                 repo("internal", visibility="internal"), repo("archived", archived=True),
                 repo("unknown", visibility=None)]
        self.assertEqual([r["name"] for r in profile.eligible(repos, CONFIG)], ["A"])

    def test_featured_order_and_alphabetical_others(self):
        repos = [repo("Z", description=None, language=None), repo("A"), repo("B"), repo("C")]
        result = profile.render(repos, {r["name"]: [] for r in repos}, CONFIG)
        self.assertLess(result.index("[B]"), result.index("[A]"))
        self.assertLess(result.index("[A]"), result.index("## Other projects"))
        self.assertLess(result.index("[C]"), result.index("[Z]"))
        self.assertIn("Fallback", result)
        self.assertIn("No stable release yet", result)

    def test_newest_published_stable_and_pre(self):
        releases = [release("old"), release("stable", "2026-12-04T00:00:00Z"),
                    release("draft", "2026-12-06T00:00:00Z", draft=True),
                    release("pre", "2026-12-05T00:00:00Z", prerelease=True),
                    release("unpublished", None)]
        result = profile.render([repo("A")], {"A": releases}, CONFIG)
        self.assertIn("[stable](https://github.com/Seyrix-Labs/A/releases/tag/stable) (2026-12-04)", result)
        self.assertIn("[pre](https://github.com/Seyrix-Labs/A/releases/tag/pre) (2026-12-05)", result)
        self.assertNotIn("/tag/draft", result)
        self.assertNotIn("/tag/old", result)

    def test_literal_metadata_and_encoded_tags(self):
        unsafe = "a | [bad](https://evil.example)\n<!-- END GENERATED PROJECTS -->"
        result = profile.render([repo("A", description=unsafe)],
                                {"A": [release("v1 / (test)")]}, CONFIG)
        self.assertNotIn(profile.END, result)
        self.assertNotIn("[bad]", result)
        self.assertIn("&#124;", result)
        self.assertIn("/tag/v1%20%2F%20%28test%29", result)
        self.assertEqual(len(result.splitlines()), 7)

    def test_description_override(self):
        config = CONFIG | {"descriptions": {"A": "Curated description"}}
        self.assertIn("Curated description", profile.render([repo("A")], {"A": []}, config))

    def test_empty_catalogue(self):
        self.assertIn("No public projects yet.", profile.render([], {}, CONFIG))

    def test_idempotent_and_branding_preserved(self):
        result = profile.replace_section(TEMPLATE, "new")
        self.assertTrue(result.startswith("Branding\n"))
        self.assertTrue(result.endswith("\nFooter\n"))
        self.assertEqual(profile.replace_section(result, "new"), result)

    def test_invalid_markers(self):
        for bad in ["No markers", TEMPLATE + profile.START, profile.END + profile.START]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                profile.replace_section(bad, "new")

    def test_paginated_api(self):
        first = [{"id": i} for i in range(100)]
        second = [{"id": 100}]
        with patch.object(profile, "urlopen", side_effect=[
            io.BytesIO(json.dumps(first).encode()),
            io.BytesIO(json.dumps(second).encode()),
        ]) as call:
            self.assertEqual(list(profile.pages("/orgs/Seyrix-Labs/repos", type="public")), first + second)
        self.assertIn("page=2", call.call_args.args[0].full_url)

    def test_api_error_preserves_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "profile").mkdir()
            readme = root / "profile" / "README.md"
            readme.write_text(TEMPLATE)
            (root / "profile-config.json").write_text(json.dumps(CONFIG))
            with patch.object(profile, "ROOT", root), patch.object(
                profile, "pages", side_effect=[[repo("A")], OSError("API unavailable")]
            ), self.assertRaises(OSError):
                profile.main()
            self.assertEqual(readme.read_text(), TEMPLATE)

    def test_full_refresh_and_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "profile").mkdir()
            readme = root / "profile" / "README.md"
            readme.write_text(TEMPLATE)
            (root / "profile-config.json").write_text(json.dumps(CONFIG))
            with patch.object(profile, "ROOT", root), patch.object(
                profile, "pages", side_effect=[[repo("A")], [release("v1")]] * 2
            ):
                profile.main()
                first = readme.stat().st_mtime_ns
                profile.main()
            self.assertEqual(readme.stat().st_mtime_ns, first)
            self.assertIn("[v1]", readme.read_text())


if __name__ == "__main__":
    unittest.main()
