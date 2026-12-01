"""从编排器留档里抽一条真实消息，生成基准用例的输入与基线产出。

用法：
  python make_case.py --cid <群cid> --mid <消息ID> --slug <群slug>
  python make_case.py --cid ... --mid ... --slug ... --force

只读打开 control.sqlite3（mode=ro），不写库、不推进水位。
产出：input.json、baseline.json（当时的抽取结果）、images/、meta.json。
expected.json 不自动生成——真值必须来自人工结论或已确认的规范记录，脚本不冒充。
"""
import argparse
import ast
import json
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_DB = ROOT / "Skill" / "heartbeat-data" / "orchestrator" / "control.sqlite3"
DEFAULT_ART = DEFAULT_DB.parent / "artifacts"
CASES = HERE / "cases"
MAGIC = {b"\xff\xd8\xff": ".jpg", b"\x89PNG": ".png", b"\x89PNG\r\n": ".png"}


def safe(name):
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name).strip("_")[:80]


def connect(db):
    return sqlite3.connect("file:%s?mode=ro" % Path(db).as_posix(), uri=True)


def find_run(con, cid, mid):
    key = "source:%s:%s" % (cid, mid)
    row = con.execute("select id, created, input from runs where trigger_key=?", (key,)).fetchone()
    if not row:
        row = con.execute("select id, created, input from runs where input like ? order by created desc limit 1",
                          ("%" + mid + "%",)).fetchone()
    return row


def stage_result(con, run_id, stage):
    row = con.execute("select result from tasks where run_id=? and stage=?", (run_id, stage)).fetchone()
    if not row or not row[0]:
        return None
    try:
        return json.loads(row[0])
    except json.JSONDecodeError:
        return None


def copy_images(run_id, target, art_root):
    src = Path(art_root) / run_id / "images"
    out = []
    if not src.is_dir():
        return out
    target.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.iterdir()):
        if not f.is_file() or f.stat().st_size == 0:
            continue
        head = f.open("rb").read(8)
        ext = next((e for m, e in MAGIC.items() if head.startswith(m)), ".bin")
        dst = target / (f.name[:16] + ext)
        shutil.copyfile(f, dst)
        out.append({"file": str(dst.relative_to(target.parent)), "sha256": f.name})
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cid", required=True)
    ap.add_argument("--mid", required=True)
    ap.add_argument("--slug", default="", help="不给就取该群配置里的 slug")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--artifacts", default=str(DEFAULT_ART))
    ap.add_argument("--out", default="")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    con = connect(args.db)
    row = find_run(con, args.cid, args.mid)
    if not row:
        print("未找到该消息的 run：%s / %s" % (args.cid, args.mid))
        return 1
    run_id, created, raw = row
    data = json.loads(raw)
    group = data.get("group") or {}
    if not isinstance(group, dict):
        try:
            group = ast.literal_eval(group)
        except (ValueError, SyntaxError):
            group = {}

    slug = args.slug or group.get("slug") or "unknown"
    case_dir = Path(args.out) if args.out else CASES / slug / safe(args.mid)
    if case_dir.exists() and not args.force:
        print("已存在（加 --force 覆盖）：%s" % case_dir)
        return 1
    case_dir.mkdir(parents=True, exist_ok=True)

    images = copy_images(run_id, case_dir / "images", args.artifacts)
    input_doc = {
        "message_id": data.get("message_id") or args.mid,
        "slug": slug,
        "group_name": group.get("name", ""),
        "group_cid": group.get("cid", args.cid),
        "message_time": data.get("message_time", ""),
        "sender": data.get("sender", ""),
        "group_profile": (group.get("profile") or {}),
        "text": data.get("text", ""),
        "own_text": data.get("own_text", ""),
        "quoted_text": data.get("quoted_text", ""),
        "quoted_message_id": data.get("quoted_message_id", ""),
        "media_ids": data.get("parse_media_ids") or data.get("media_ids") or [],
        "images": images,
    }
    (case_dir / "input.json").write_text(json.dumps(input_doc, ensure_ascii=False, indent=1), encoding="utf-8")

    extract = stage_result(con, run_id, "extract")
    if extract:
        (case_dir / "extract.json").write_text(json.dumps(extract, ensure_ascii=False, indent=1), encoding="utf-8")

    has_truth = (case_dir / "expected.json").exists() or (case_dir / "assertions.json").exists()
    meta = {"run_id": run_id, "run_created": created, "source": "control.sqlite3",
            "status": "ready" if has_truth else "needs_truth",
            "images_missing": bool(input_doc["media_ids"]) and not images,
            "note": "extract.json 只是抽取阶段快照（去重、合并、价格分类发生在之后的阶段），不等于最终产品集，也不等于正确结论；验收用的 actual.json 必须由最终产品集导出。"}
    (case_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    print("已生成：%s（图 %d 张，抽取快照 %s）" % (case_dir, len(images), "有" if extract else "无"))
    if meta["images_missing"]:
        print("警告：该消息有图片，但本地留档里没有可用图（0 字节或已清理），需在生产机重新取图后才能跑视觉用例。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
