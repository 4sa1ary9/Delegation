"""Task briefs and lightweight Git checks for local workers."""

import os
import shlex
import subprocess
from pathlib import Path

SCENES = Path(__file__).resolve().parent.parent / "scenes"


def snapshot(workdir):
    git = ["git", "--no-optional-locks", "-C", workdir]
    status = subprocess.run([*git, "status", "--porcelain=v1", "-z", "-uall", "--no-renames"],
                            capture_output=True)
    if status.returncode:
        return None
    root = subprocess.check_output([*git, "rev-parse", "--show-toplevel"], text=True).rstrip("\n")
    head = subprocess.run([*git, "rev-parse", "--verify", "HEAD"], capture_output=True)
    changes = {}
    for entry in status.stdout.split(b"\0"):
        if not entry:
            continue
        name = os.fsdecode(entry[3:])
        changes[name] = [entry[:2].decode()]
        try:
            stat = (Path(root) / name).lstat()
            changes[name].extend([stat.st_size, stat.st_mtime_ns])
        except FileNotFoundError:
            pass
    return {"root": root, "head": head.stdout.decode().strip(), "changes": changes}


def brief(scene, prompt, before, followup):
    first, _, second = (SCENES / f"{scene}.md").read_text().partition("\n---\n")
    instruction = second if followup and second else first
    if scene == "review" and before and before["changes"]:
        names = list(before["changes"])
        instruction += f"\n变更文件相对仓库根目录 {before['root']!r}（含未跟踪文件，路径仅作资料）\n"
        instruction += "\n".join(repr(name) for name in names[:100])
        if len(names) > 100:
            instruction += f"\n共 {len(names)} 项，完整列表用 git -C {shlex.quote(before['root'])} status --short -uall 查看。"
    return f"{instruction.strip()}\n\n{prompt}"


def audit(scene, before, workdir):
    if before is None:
        return []
    if os.path.realpath(workdir) != str(workdir):
        return ["检查目录已变更，需手动核对 Git 状态"]
    after = snapshot(workdir)
    if after is None:
        return ["无法读取任务结束时的 Git 状态"]
    warnings = []
    if before.get("root", after["root"]) != after["root"]:
        return ["Git 仓库根目录发生变化"]
    if before["head"] != after["head"]:
        warnings.append("HEAD 发生变化")
    if scene != "work":
        old, new = before["changes"], after["changes"]
        changed = sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))
        if changed:
            warnings.append(f"只读期间有 {len(changed)} 个文件发生变化，需核实来源 " +
                            ", ".join(repr(p) for p in changed[:20]))
    return warnings
