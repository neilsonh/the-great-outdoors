import importlib
import re
import unittest
from pathlib import Path

from great_outdoors import activities

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "src" / "great_outdoors"
SHARED = {"core", "layers"}
TOP_MODULES = {"__init__.py", "__main__.py", "activities.py", "cli.py"}
IMPORT = re.compile(r"^\s*from great_outdoors\.(\w+)", re.M)


def refine(activity):
    return importlib.import_module(f"great_outdoors.{activity}.refine")


def imported_packages(folder):
    found = set()
    for path in (PACKAGE / folder).rglob("*.py"):
        found |= set(IMPORT.findall(path.read_text()))
    return found


class LayoutTests(unittest.TestCase):
    def test_the_package_holds_only_activities_and_shared_folders(self):
        folders = {p.name for p in PACKAGE.iterdir() if p.is_dir() and p.name != "__pycache__"}
        self.assertEqual(folders, set(activities.ACTIVITIES) | SHARED)
        self.assertEqual({p.name for p in PACKAGE.glob("*.py")}, TOP_MODULES)

    def test_every_activity_has_rules_tests_and_a_docs_page(self):
        for activity in activities.ACTIVITIES:
            with self.subTest(activity):
                self.assertTrue(callable(refine(activity).build))
                self.assertTrue((REPO / "tests" / activity / "test_refine.py").exists())
                page = f"docs/{activity.replace('_', '-')}.md"
                self.assertTrue((REPO / page).exists())
                self.assertIn(page, (REPO / "README.md").read_text())

    def test_every_kind_and_prefix_is_used_once_and_documented(self):
        kinds = [kind for activity in activities.ACTIVITIES for kind in refine(activity).KINDS]
        names = [kind[0] for kind in kinds]
        prefixes = [kind[1] for kind in kinds]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(prefixes), len(set(prefixes)))
        documented = (REPO / "docs" / "data-model.md").read_text()
        for _, prefix, label, _ in kinds:
            self.assertIn(f"| {label} | `{prefix}` |", documented)

    def test_every_load_names_a_real_function(self):
        for source, (module, function) in activities.loaders().items():
            with self.subTest(source):
                self.assertTrue(callable(getattr(importlib.import_module(module), function)))

    def test_activities_do_not_import_each_other_and_shared_code_imports_no_activity(self):
        for activity in activities.ACTIVITIES:
            others = set(activities.ACTIVITIES) - {activity}
            self.assertEqual(imported_packages(activity) & others, set(), activity)
        for folder in SHARED:
            self.assertEqual(imported_packages(folder) & set(activities.ACTIVITIES), set(), folder)

    def test_tests_sit_in_the_folder_of_the_code_they_test(self):
        folders = {
            p.name for p in (REPO / "tests").iterdir() if p.is_dir() and p.name not in ("__pycache__", "fixtures")
        }
        self.assertEqual(folders, set(activities.ACTIVITIES) | SHARED)
