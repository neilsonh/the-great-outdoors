import os
import subprocess

from great_outdoors.camping.catalog import REPO

PAGES = ("docs/permits.md", "docs/camping.md", "parks")
MESSAGE = "Refresh the permits and park pages from the booking sites"


def publish(repo=REPO):
    def git(*args):
        done = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, env=os.environ | {"GIT_TERMINAL_PROMPT": "0"}
        )
        if done.returncode:
            raise IOError(f"git {args[0]}: {done.stderr.strip()[:200]}")
        return done.stdout.strip()

    if git("branch", "--show-current") != "main":
        return "skipped: not on main"
    git("fetch", "--quiet", "origin", "main")
    if git("rev-list", "HEAD..origin/main"):
        return "skipped: GitHub has newer work"
    if set(git("log", "--format=%s", "origin/main..HEAD").splitlines()) - {MESSAGE}:
        return "skipped: other commits here are not pushed yet"
    if git("status", "--porcelain", "--", *PAGES):
        git("add", "--", *PAGES)
        git("commit", "--quiet", "-m", MESSAGE, "--", *PAGES)
    if not git("rev-list", "origin/main..HEAD"):
        return "nothing changed"
    git("push", "--quiet", "origin", "main")
    return "pushed"
