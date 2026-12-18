# Seyrix Labs organization profile

The public profile lives in [profile/README.md](profile/README.md). Edit the branding and other prose there, outside the two generated-section markers. The generator only replaces the content between those markers.

## Configuration

Edit `profile-config.json`:

- `organization`: the GitHub organization to discover.
- `featured`: ordered repository names; remaining public projects appear alphabetically.
- `excluded`: repository names to omit (case-insensitive). Private, internal, archived and `.github` repositories are always excluded.
- `descriptions`: optional concise editorial descriptions, keyed by exact repository name; remove an entry to use live GitHub metadata.
- `fallback_descriptions`: descriptions to use only when GitHub has none.

Each project displays its primary language (if GitHub reports one), newest published stable release and newest published prerelease, ordered by publication timestamp. Release links lead to the release page and assets if provided. Git tags without a published release and drafts are not included.

## Refresh

On the default branch, the **Update organization profile** workflow runs at minute 17 of every hour (UTC), or manually from Actions → Update organization profile → Run workflow (select the default branch). It tests the generator, fetches public metadata, and pushes only a changed profile README. Pull requests run tests with read-only permissions and do not refresh or push.

Local commands (Python 3.10+; no pip dependencies):

```sh
python3 -m unittest discover -s tests -v
python3 scripts/update_profile.py
```

The generator calls the public GitHub REST API without authentication. This deliberately avoids cross-repository token scope issues and secret management. Pagination is supported, but the unauthenticated API is rate-limited (normally 60 requests per hour per IP); if any API request fails, the refresh stops without modifying the README. For a much larger organization, authenticated public reads or a different update cadence may be necessary.

GitHub-hosted Actions must be enabled and allow the job's repository-scoped `contents: write` permission. Branch protection or organization policy may block automatic pushes. A simultaneous external push can also reject the update; the next scheduled/manual run refreshes from the latest default branch. GitHub may delay scheduled runs or disable them after 60 days without repository activity; use the Actions UI to re-enable if needed. No forced pushes or heartbeat commits are performed.
