"""闸门回归：验证依赖闸 / 目录闸 / 磁盘闸 / 人闸都真的会触发。

这些闸门平时不响，所以必须主动激一下，否则等于没装。
用法：python tests/check_gates.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fileguard import cli, core

PASS, FAIL = "\u2713", "\u2717"
STATE: dict[str, int] = {"fails": 0}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {PASS if ok else FAIL} {name}{('  ' + detail) if detail else ''}")
    if not ok:
        STATE["fails"] += 1


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="fg_gate_"))
    print("闸门回归\n")

    # ---- 目录闸 ----
    print("[目录闸] 三道硬拦")
    home = Path.home()
    for target, expect_word in [
        (Path("/"), "盘根"),
        (home, "主目录"),
        (home / "Desktop", "Desktop"),
    ]:
        msg = cli._gate_output_dir(target)
        check(f"{target} → 拦", bool(msg) and expect_word in (msg or ""), msg or "(未拦！)")
    check("正常目录 → 放行", cli._gate_output_dir(tmp) is None)
    check("源目录=输出目录 → 拦", cli._gate_output_dir(tmp, tmp) is not None)

    # ---- 磁盘闸 ----
    print("\n[磁盘闸] 水位 = 需要 / 可用")
    usage = shutil.disk_usage(tmp)
    check("需 95% 可用空间 → 拦", cli._gate_disk(tmp, int(usage.free * 0.95)) is not None)
    check("需 10% 可用空间 → 放行", cli._gate_disk(tmp, int(usage.free * 0.1)) is None)

    # ---- 人闸：连续失败即停 ----
    print("\n[人闸] 连续失败 2 次即停")
    # 故意造 4 个"PNG 内容 + .jpg 名字"的文件，确保它们真的需要处理
    for i in range(4):
        (tmp / f"f{i}.jpg").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40)
    findings = [core.inspect(tmp / f"f{i}.jpg") for i in range(4)]
    todo = [f for f in findings if f.needs_fix]
    assert len(todo) == 4, f"样本没造好，只有 {len(todo)} 个需要处理"

    class Boom:
        """把改名打成必然失败，模拟权限/占用这类系统性问题。"""
        calls = 0

        def __call__(self, target):
            Boom.calls += 1
            raise PermissionError("比喻：目标目录只读")

    origin = Path.rename
    try:
        Path.rename = Boom()  # type: ignore[assignment]
        outcome = core.apply_fixes(todo, mode="rename")
    finally:
        Path.rename = origin  # type: ignore[assignment]

    check("失败 2 次后停手", bool(outcome.stopped))
    check("只尝试了 2 次", Boom.calls == core.MAX_CONSECUTIVE_FAILURES, f"实际 {Boom.calls} 次")
    check("停手说明含报错原文", "只读" in (outcome.stopped or ""))
    check("停手说明含两条备选", "两条备选" in (outcome.stopped or ""))

    # ---- 正常通路仍要能跑 ----
    print("\n[正常通路] 另存副本")
    out = tmp / "ok_out"
    outcome = core.apply_fixes(todo, mode="copy", copy_to=str(out))
    check("全部成功", outcome.failed == [] and outcome.ok_count == len(todo), f"{outcome.ok_count} 个")

    shutil.rmtree(tmp, ignore_errors=True)
    failed = STATE["fails"]
    print(f"\n结论：{'全部闸门正常' if not failed else f'{failed} 项不合格'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
