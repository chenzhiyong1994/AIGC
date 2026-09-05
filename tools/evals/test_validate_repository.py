"""通过命令行验证仓库检查器；临时样本不进入工作树。"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


VALIDATOR = Path(__file__).resolve().parents[1] / "validate_repository.py"


class RepositoryValidationTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.root = Path(self.workspace.name)
        self.write("AGENTS.md", "# 入口\n[图片](skills/image-design/SKILL.md)\n")
        self.write("skills/image-design/SKILL.md", "---\nname: aigc-image-design\ndescription: 图片设计。\n---\n# 图片\n")

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def run_check(self):
        return subprocess.run(
            [sys.executable, str(VALIDATOR), "--root", str(self.root)],
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_missing_required_skill_field_fails_and_valid_alias_passes(self):
        self.write("skills/image-design/SKILL.md", "---\nname: aigc-image-design\n---\n# 图片\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("description", result.stdout)
        self.write("skills/image-design/SKILL.md", "---\nname: aigc-image-design\ndescription: >\n  图片设计。\n---\n# 图片\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_local_links_are_checked_without_loading_history_or_examples(self):
        self.write("README.md", "[指引](docs/standards/%E6%8C%87%E5%BC%95.md#范围)\n```markdown\n[示例](missing-example.md)\n```\n")
        self.write("output/old/README.md", "[历史](missing.md)")
        self.write("docs/plans/old.md", "[历史](missing.md)")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("指引.md", result.stdout)
        self.assertNotIn("missing", result.stdout)
        self.write("docs/standards/指引.md", "# 指引\n## 范围\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_eval_identity_duplicates_and_empty_expectations_fail(self):
        evaluation = {"skill_name": "wrong-skill", "evals": [
            {"id": 1, "prompt": "设计海报", "expected_output": ""},
            {"id": 1, "prompt": "制作封面", "expected_output": "可用提示词"},
        ]}
        self.write("skills/image-design/evals/evals.json", json.dumps(evaluation))
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("skill_name", result.stdout)
        self.assertIn("重复", result.stdout)
        self.assertIn("expected_output", result.stdout)
        evaluation["skill_name"] = "aigc-image-design"
        evaluation["evals"][0]["expected_output"] = "可用提示词"
        evaluation["evals"][1]["id"] = 2
        self.write("skills/image-design/evals/evals.json", json.dumps(evaluation))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_skill_directory_without_entrypoint_fails(self):
        self.write("skills/orphan/references/guide.md", "# 没有入口的参考\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("orphan", result.stdout)
        self.assertIn("SKILL.md", result.stdout)

    def test_empty_untracked_directory_is_not_a_skill(self):
        (self.root / "skills" / "retired" / "references").mkdir(parents=True)
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_tracked_output_fails_but_local_ignored_output_is_preserved(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write(".gitignore", "/output/\n")
        self.write("output/task/prompts.md", "只在本地保存的创作材料\n")
        subprocess.run(["git", "-C", str(self.root), "add", "-f", "--", "output/task/prompts.md"], check=True)
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("output/", result.stdout)
        subprocess.run(["git", "-C", str(self.root), "rm", "--cached", "-q", "--", "output/task/prompts.md"], check=True)
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.root / "output/task/prompts.md").read_text(encoding="utf-8"), "只在本地保存的创作材料\n")


if __name__ == "__main__":
    unittest.main()
