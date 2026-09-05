"""离线检查现役 Skill 的必要字段；不读取 output、历史计划或本机配置。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote


def check_output_tracking(root: Path, errors: list[str]) -> None:
    # 支持普通 checkout 的目录及 worktree 的 .git 文件；源码导出无索引可查。
    if not (root / ".git").exists():
        return
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--", "output/"],
            capture_output=True, check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        errors.append(f"{root}: 无法检查 Git 索引中的 output/，不能确认产出隔离")
        return
    count = len([name for name in result.stdout.split(b"\0") if name])
    if count:
        errors.append(f"{root}: Git 索引仍追踪 {count} 个 output/ 文件；任务产出只能本地保存，不能进入提交")


def check_evals(path: Path, name: str | None, errors: list[str]) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError) as exc:
        errors.append(f"{path}: 无法读取 eval JSON: {exc}")
        return
    if not isinstance(data, dict):
        errors.append(f"{path}: eval 顶层必须是对象")
        return
    if data.get("skill_name") != name:
        errors.append(f"{path}: skill_name 必须匹配 frontmatter name {name}")
    cases = data.get("evals")
    if not isinstance(cases, list) or not cases:
        errors.append(f"{path}: evals 必须是非空数组")
        return
    ids = set()
    for number, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            errors.append(f"{path}: 第 {number} 个 eval 必须是对象")
            continue
        identifier = case.get("id")
        if type(identifier) is not int or identifier < 1:
            errors.append(f"{path}: 第 {number} 个 eval id 必须是正整数")
        elif identifier in ids:
            errors.append(f"{path}: 重复 eval id {identifier}")
        else:
            ids.add(identifier)
        for field in ("prompt", "expected_output"):
            if not isinstance(case.get(field), str) or not case[field].strip():
                errors.append(f"{path}: 第 {number} 个 eval 的 {field} 必须是非空文本")


def check_links(path: Path, root: Path, errors: list[str]) -> None:
    fence = None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            if fence is None:
                fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        for match in re.finditer(r"!?\[[^\]\n]*\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+[\"'][^\n]*[\"'])?\s*\)", line):
            target = match[1].strip("<>")
            if re.match(r"[a-zA-Z][\w+.-]*:", target) or target.startswith(("#", "//")):
                continue
            target = unquote(target.split("#", 1)[0].split("?", 1)[0])
            resolved = (root / target.lstrip("/") if target.startswith("/") else path.parent / target).resolve()
            if not resolved.is_relative_to(root):
                errors.append(f"{path}:{number}: 本地链接越出仓库 {target}")
            elif not resolved.exists():
                errors.append(f"{path}:{number}: 本地链接不存在 {target}")


def skill_identity(path: Path, errors: list[str]) -> str | None:
    text = path.read_text(encoding="utf-8-sig")
    match = re.match(r"\A---\s*\n(.*?)\n---(?:\n|$)", text, re.S)
    if not match:
        errors.append(f"{path}: 缺少完整 frontmatter")
        return None
    fields: dict[str, str] = {}
    key = None
    for line in match[1].splitlines():
        field = re.match(r"^([a-z][a-z0-9_-]*):[ \t]*(.*)$", line)
        if field:
            key, value = field.groups()
            if key in fields:
                errors.append(f"{path}: 重复 frontmatter 字段 {key}")
            fields[key] = value.strip()
        elif line[:1].isspace() and key and not line.lstrip().startswith("#"):
            fields[key] += "\n" + line.strip()
    for key in ("name", "description"):
        value = fields.get(key, "")
        if key == "description" and value.split("\n")[0] in (">", ">-", ">+", "|", "|-", "|+"):
            value = "\n".join(value.split("\n")[1:])
        value = value.strip().strip("\"'")
        if not value or value.lower() in ("null", "~") or value.startswith("#"):
            errors.append(f"{path}: {key} 必须是非空文本")
    name = fields.get("name", "").strip("\"'")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) >= 64:
        errors.append(f"{path}: name 必须是少于 64 字符的小写连字符标识符")
    return name


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    check_output_tracking(root, errors)
    skills = sorted((root / "skills").glob("*/SKILL.md"))
    if not skills or not (root / "AGENTS.md").is_file():
        errors.append(f"{root}: 缺少 AGENTS.md 或 skills/*/SKILL.md，请指定项目根目录")
    for directory in sorted((root / "skills").glob("*")):
        if (directory.is_dir() and not (directory / "SKILL.md").is_file()
                and any(p.is_file() for p in directory.rglob("*"))):
            errors.append(f"{directory}: Skill 目录缺少 SKILL.md 入口")
    names = set()
    for path in skills:
        name = skill_identity(path, errors)
        if name in names:
            errors.append(f"{path}: 重复 Skill name {name}")
        names.add(name)
        evaluation = path.parent / "evals" / "evals.json"
        if evaluation.is_file():
            check_evals(evaluation, name, errors)
    documents = list(root.glob("*.md"))
    for directory in ("skills", "references", "docs/standards", "tools"):
        documents.extend(p for p in (root / directory).rglob("*.md") if "evals" not in p.relative_to(root).parts)
    for path in sorted(documents):
        check_links(path, root, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = validate(args.root.resolve())
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"仓库校验失败：{len(errors)} 项")
        return 1
    print("仓库校验通过")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
