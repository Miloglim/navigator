"""Remove reviewed ambiguous or cross-entity port aliases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import manualdb
import postgresdb


PORT_UPDATES = {
    "Aboa": {"aliases": "Aboa"},
    "Auckland": {"name_cn": "奥克兰（新西兰）", "aliases": "奥克兰（新西兰）,Auckland,NZAKL"},
    "Oakland": {"name_cn": "奥克兰（美国）", "aliases": "奥克兰（美国）,Oakland,USOAK"},
    "Bintulu, Sarawak": {"aliases": "Bintulu,MYBTU"},
    "Limbang, Sarawak": {"aliases": "Limbang,MYLMN"},
    "Miri, Sarawak": {"aliases": "Miri,MYMYY"},
    "Caldera(CL)": {"name_en": "Caldera(CL)", "name_cn": "卡尔德拉（智利）",
                    "aliases": "卡尔德拉（智利）,Caldera(CL),CLCLD"},
    "Caldera(CR)": {"name_en": "Caldera(CR)", "name_cn": "卡尔德拉（哥斯达黎加）",
                    "aliases": "卡尔德拉（哥斯达黎加）,Caldera(CR),CRCAL"},
    "Puerto Caldera": {"name_cn": "卡尔德拉港（哥斯达黎加）",
                       "aliases": "卡尔德拉港（哥斯达黎加）,Puerto Caldera,PUERTO CALDERA"},
    "Cartagena(CO)": {"name_en": "Cartagena(CO)", "name_cn": "卡塔赫纳（哥伦比亚）",
                      "aliases": "卡塔赫纳（哥伦比亚）,Cartagena de Indias,Cartagena(CO),COCTG"},
    "Cartagena(ES)": {"name_en": "Cartagena(ES)", "name_cn": "卡塔赫纳（西班牙）",
                      "aliases": "卡塔赫纳（西班牙）,Cartagena(ES),ESCAR"},
    "Chiwan": {"aliases": "赤湾,CNCWN,Chiwan,Chiwan Pt,深圳赤湾,chiwan"},
    "Shekou": {"aliases": "蛇口,CNSHK,Shekou,Shekou Pt,深圳蛇口,shekou"},
    "Dachanwan": {"aliases": "大铲湾,Dachan,Dachanwan,深圳大铲湾,dachanwan"},
    "Yantian": {"aliases": "盐田,CNYTN,Yantian,Yantian Pt,深圳盐田,yantian"},
    "Christiansted, Saint Croix": {"aliases": "Christiansted,VICTD"},
    "Frederiksted, Saint Croix": {"aliases": "Frederiksted,VIFRD"},
    "Cristóbal": {"aliases": "克里斯托瓦尔,Cristobal,Cristóbal,PACTB,Cristobal Colon,Colon Free Zone"},
    "Fos": {"name_cn": "福斯（简写）"},
    "Fos-sur-Mer": {"name_cn": "滨海福斯", "aliases": "滨海福斯,Fos-sur-Mer,FRFOS"},
    "Huangpu": {"aliases": "黄埔,CNHUA,Huangpu,Huangpu Pt,广州黄埔,huangpu"},
    "Nansha": {"aliases": "南沙,CNNSA,Nansha,Nansha Pt,广州南沙,nansha"},
    "London": {"aliases": "London,伦敦"},
    "Longkou": {"aliases": "龙口,CNLKU,Longkou Pt,龙口港,Longkou,longkou"},
    "Manzanillo(PA)": {"aliases": "曼萨尼约（巴拿马）,Manzanillo Panama,MANZANILLO(PAMIT),PAMIT"},
    "Malta": {"aliases": "马耳他,Malta"},
    "Port Elizabeth(US)": {"name_en": "Port Elizabeth(US)", "aliases": "伊丽莎白,Elizabeth,USPEB"},
    "Port Elizabeth(ZA)": {"name_en": "Port Elizabeth(ZA)", "aliases": "伊丽莎白港,ZAPLZ"},
    "Ravenna": {"aliases": "拉文纳,Ravenna,ITRAN,RAVENNA"},
    "Venezia": {"aliases": "威尼斯,Venice,Venezia,ITVCE,VENICE"},
    "Steenodde, Amrum": {"aliases": "Steenodde,DESDD"},
    "Taicang": {"aliases": "太仓,CNTAC,Taicang,Taicang Pt,太仓港,taicang"},
    "Zhangjiagang": {"aliases": "张家港,CNZJG,Zhangjiagang,zhangjiagang"},
}


def apply_changes(connection) -> dict:
    changed = []
    for name, fields in PORT_UPDATES.items():
        row = connection.execute("SELECT name FROM ports WHERE name=?", (name,)).fetchone()
        if not row:
            raise ValueError("港口不存在：" + name)
        result = manualdb.master_save(connection, "ports", {"name": name, **fields})
        changed.append({"name": name, "action": result["action"]})
    # Shenzhen is a city-level POL group; individual Shenzhen terminals no longer own that alias.
    group = connection.execute("SELECT aliases FROM port_groups WHERE name='深圳'").fetchone()
    if not group:
        raise ValueError("深圳港群不存在")
    aliases = [value.strip() for value in str(group["aliases"] or "").split(",") if value.strip()]
    if "Shenzhen" not in aliases:
        aliases.append("Shenzhen")
    manualdb.master_save(connection, "port_groups", {
        "name": "深圳", "label": "深圳", "kind": "pol", "aliases": ",".join(aliases),
    })
    return {"changed_ports": changed, "group_alias_updated": "深圳"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    connection = postgresdb.connect()
    try:
        summary = {"planned_ports": len(PORT_UPDATES), "apply": args.apply}
        if args.apply:
            summary["result"] = apply_changes(connection)
        else:
            connection.rollback()
        print(json.dumps({"ok": True, **summary}, ensure_ascii=False, indent=2 if args.json else None))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
