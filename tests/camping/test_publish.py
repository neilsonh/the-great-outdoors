import subprocess
import tempfile
import unittest
from pathlib import Path

from great_outdoors.camping.publish import MESSAGE, publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.remote, self.repo = root / "remote.git", root / "repo"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=root)
        self.git("clone", "-q", str(self.remote), str(self.repo), cwd=root)
        for key, value in (("user.name", "T"), ("user.email", "t@x.test")):
            self.git("config", key, value)
        self.git("checkout", "-q", "-B", "main")
        for name in ("docs/permits.md", "docs/camping.md", "parks/utah.md", "code.py"):
            self.write(name, "old")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "start")
        self.git("push", "-q", "origin", "main")

    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", *args], cwd=cwd or self.repo, check=True, capture_output=True, text=True
        ).stdout.strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)

    def test_only_the_pages_are_pushed_and_work_in_progress_is_left_alone(self):
        self.write("parks/utah.md", "new")
        self.write("parks/ohio.md", "new")
        self.write("code.py", "half done")
        self.git("add", "code.py")
        self.assertEqual(publish(self.repo), "pushed")
        self.assertEqual(self.git("log", "-1", "--format=%s", "origin/main"), MESSAGE)
        sent = self.git("diff", "--name-only", "HEAD~1", "HEAD").split()
        self.assertEqual(sent, ["parks/ohio.md", "parks/utah.md"])
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "code.py")
        self.assertEqual(publish(self.repo), "nothing changed")

    def test_someone_elses_unpushed_commit_is_never_sent(self):
        self.write("code.py", "new")
        self.git("commit", "-q", "-am", "my work")
        self.write("docs/permits.md", "new")
        self.assertIn("not pushed yet", publish(self.repo))
        self.assertNotIn("my work", self.git("log", "--format=%s", "origin/main"))

    def test_another_branch_is_left_alone(self):
        self.git("checkout", "-q", "-b", "idea")
        self.assertIn("not on main", publish(self.repo))


if __name__ == "__main__":
    unittest.main()
