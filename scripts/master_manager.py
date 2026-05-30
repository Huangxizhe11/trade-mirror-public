#!/usr/bin/env python3
"""
交易镜 · 大师库管理器
Master Library Manager — 索引、搜索、增删、蒸馏入库

Usage:
    python master_manager.py --index              # 生成大师索引
    python master_manager.py --search "游资"       # 搜索大师
    python master_manager.py --add new_master.json # 添加新大师
    python master_manager.py --profile 巴菲特     # 生成单个大师档案
    python master_manager.py --profiles-all        # 生成全部大师档案页面
"""

import json
import os
import sys
import glob
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, os.path.dirname(__file__))
from config import MASTERS_PRESET_DIR as MASTERS_DIR, MASTERS_CUSTOM_DIR as CUSTOM_DIR, MASTERS_INDEX_PATH as INDEX_PATH

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_index() -> Dict:
    """构建大师库索引"""
    index = {
        "updated_at": datetime.now().isoformat(),
        "total": 0,
        "categories": {},
        "masters": [],
    }

    for directory in [MASTERS_DIR, CUSTOM_DIR]:
        if not os.path.isdir(directory):
            continue
        for fpath in sorted(glob.glob(os.path.join(directory, "*.json"))):
            fname = os.path.basename(fpath)
            if fname == "index.json" or "_enriched" in fname:
                continue
            try:
                with open(fpath) as f:
                    data = json.load(f)
            except:
                continue

            name = data.get("name", fname[:-5])
            category = data.get("category", "未分类")
            sub = data.get("sub_category", "")
            tags = data.get("tags", [])
            quotes_count = len(data.get("quotes", []))
            dims = data.get("dimensions", {})
            dim_values = {k: v for k, v in dims.items()}
            source = "preset" if directory == MASTERS_DIR else "custom"

            entry = {
                "id": fname[:-5],
                "name": name,
                "category": category,
                "sub_category": sub,
                "tags": tags,
                "quotes_count": quotes_count,
                "dimensions": dim_values,
                "source": source,
                "file": fpath,
            }

            index["masters"].append(entry)

            if category not in index["categories"]:
                index["categories"][category] = {"count": 0, "masters": []}
            index["categories"][category]["count"] += 1
            index["categories"][category]["masters"].append(name)

    index["total"] = len(index["masters"])

    with open(INDEX_PATH, "w") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    return index


def search_masters(query: str) -> List[Dict]:
    """搜索大师"""
    index = build_index()
    results = []
    q = query.lower()
    for m in index["masters"]:
        if (q in m["name"].lower() or q in m["category"].lower() or
            q in m["sub_category"].lower() or
            any(q in t.lower() for t in m["tags"])):
            results.append(m)
    return results


def add_master(json_path: str, source: str = "custom") -> Dict:
    """添加新大师到库"""
    with open(json_path) as f:
        data = json.load(f)

    name = data.get("name", "")
    if not name:
        return {"status": "error", "message": "JSON 缺少 name 字段"}

    # 写入 custom 目录
    safe_name = name.replace("/", "_").replace(" ", "_")
    dest = os.path.join(CUSTOM_DIR, f"{safe_name}.json")
    with open(dest, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 更新索引
    build_index()

    return {"status": "added", "name": name, "path": dest}


def remove_master(name: str) -> Dict:
    """移除大师（仅限 custom）"""
    safe_name = name.replace("/", "_").replace(" ", "_")
    for d in [CUSTOM_DIR, MASTERS_DIR]:
        fpath = os.path.join(d, f"{safe_name}.json")
        if os.path.exists(fpath):
            os.remove(fpath)
            build_index()
            return {"status": "removed", "name": name}
    return {"status": "not_found", "name": name}


def get_master_profile(name: str) -> Optional[Dict]:
    """获取大师完整档案"""
    for d in [MASTERS_DIR, CUSTOM_DIR]:
        for fpath in glob.glob(os.path.join(d, "*.json")):
            if name in os.path.basename(fpath) and "_enriched" not in fpath:
                with open(fpath) as f:
                    data = json.load(f)
                    if data.get("name") == name or name in data.get("name", ""):
                        return data
    return None


def generate_master_profile_html(master: Dict, output_path: str = None) -> str:
    """生成大师可视化档案 HTML"""
    name = master.get("name", "")
    cat = master.get("category", "")
    sub = master.get("sub_category", "")
    phil = master.get("philosophy", "")
    style = master.get("trading_style", "")
    quotes = master.get("quotes", [])
    strengths = master.get("strengths", [])
    weaknesses = master.get("weaknesses", [])
    dims = master.get("dimensions", {})
    famous = master.get("famous_trades", [])
    era = master.get("era", "")
    tags = master.get("tags", [])

    # 维度条
    dim_bars = ""
    label_map = {"追涨倾向": ("🐂", "追涨控制"), "止损纪律": ("🛡️", "止损纪律"),
                 "持仓周期": ("📅", "持仓周期"), "情绪控制": ("🧊", "情绪控制"),
                 "仓位管理": ("🎯", "仓位管理"), "盈亏比不对称": ("⚖️", "盈亏比"),
                 "交易频率": ("⚡", "交易频率"), "回撤容忍度": ("📉", "回撤容忍"),
                 "信息依赖度": ("📡", "独立判断"), "知行合一度": ("🔮", "知行合一")}
    for k, v in dims.items():
        icon, label = label_map.get(k, ("", k))
        color = "#52c41a" if v >= 7 else "#1677ff" if v >= 5 else "#ef9f27"
        bar = "█" * v + "░" * (10 - v)
        dim_bars += f"<div style='display:flex;align-items:center;gap:6px;font-size:11px;margin:2px 0'><span>{icon}</span><span style='min-width:50px'>{label}</span><span style='color:{color};font-family:monospace'>{bar}</span><span style='color:{color};font-weight:500'>{v*10}/100</span></div>\n"

    # 名人名言
    quotes_html = "\n".join(f"<div style='padding:6px 12px;margin:4px 0;border-left:3px solid #534AB7;font-size:12px;background:rgba(83,74,183,0.04)'>&ldquo;{q}&rdquo;</div>" for q in quotes[:4])

    # 优势/劣势
    str_html = " ".join(f"<span style='font-size:11px;padding:2px 8px;border-radius:6px;background:#EAF3DE;color:#3B6D11'>{s}</span>" for s in strengths)
    weak_html = " ".join(f"<span style='font-size:11px;padding:2px 8px;border-radius:6px;background:#FCEBEB;color:#A32D2D'>{w}</span>" for w in weaknesses)

    html = f"""<div style="max-width:680px;margin:0 auto;font-family:-apple-system,'PingFang SC',sans-serif;padding:20px">
<h2 style="font-size:20px;font-weight:500">{name}</h2>
<div style="display:flex;gap:8px;margin:8px 0">{' '.join(f'<span style="font-size:10px;padding:2px 8px;border-radius:8px;border:0.5px solid #ccc">{t}</span>' for t in [cat,sub,era] if t)}</div>

<div style="display:flex;gap:16px;flex-wrap:wrap">
<div style="flex:1;min-width:280px;border:0.5px solid #ddd;border-radius:12px;padding:16px">
<h3 style="font-size:15px;font-weight:500;margin-bottom:8px">📊 交易人格画像</h3>
{dim_bars}
</div>
<div style="flex:1;min-width:280px;border:0.5px solid #ddd;border-radius:12px;padding:16px">
<h3 style="font-size:15px;font-weight:500;margin-bottom:8px">💬 经典语录</h3>
{quotes_html}
</div>
</div>

<div style="border:0.5px solid #ddd;border-radius:12px;padding:16px;margin-top:12px">
<h3 style="font-size:15px;font-weight:500">🧠 交易哲学</h3>
<p style="font-size:13px;line-height:1.7">{phil}</p>
<p style="font-size:12px;color:#666;margin-top:8px"><b>风格</b>: {style}</p>
</div>

<div style="display:flex;gap:12px;margin-top:12px">
<div style="flex:1;border:0.5px solid #ddd;border-radius:12px;padding:12px"><h3 style="font-size:13px;font-weight:500;color:#3B6D11">💪 优势</h3><div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:6px">{str_html}</div></div>
<div style="flex:1;border:0.5px solid #ddd;border-radius:12px;padding:12px"><h3 style="font-size:13px;font-weight:500;color:#A32D2D">⚠️ 劣势</h3><div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:6px">{weak_html}</div></div>
</div>
<p style="text-align:center;font-size:10px;color:#999;margin-top:16px">TradeMirror 大师档案 · 生成于 {datetime.now().strftime('%Y-%m-%d')}</p>
</div>"""

    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            f.write(html)
    return html


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="大师库管理器")
    p.add_argument("--index", action="store_true", help="构建索引")
    p.add_argument("--search", help="搜索大师")
    p.add_argument("--add", help="添加大师 JSON")
    p.add_argument("--remove", help="移除大师")
    p.add_argument("--profile", help="生成单个大师档案")
    p.add_argument("--profiles-all", action="store_true", help="生成全部大师档案")
    p.add_argument("--output-dir", default="/tmp/master_profiles")
    args = p.parse_args()

    if args.index or args.search or args.profiles_all:
        index = build_index()
        if args.index:
            print(f"索引已生成: {index['total']} 位大师")
            for cat, info in sorted(index["categories"].items()):
                print(f"  {cat}: {info['count']} 人 — {', '.join(info['masters'][:3])}...")

        if args.search:
            results = search_masters(args.search)
            print(f"搜索「{args.search}」: {len(results)} 个结果")
            for r in results:
                print(f"  {r['name']} | {r['category']} | {', '.join(r['tags'][:3])}")

        if args.profiles_all:
            os.makedirs(args.output_dir, exist_ok=True)
            for m in index["masters"]:
                data = get_master_profile(m["name"])
                if data:
                    out = os.path.join(args.output_dir, f"{m['name']}.html")
                    generate_master_profile_html(data, out)
            count = len([f for f in os.listdir(args.output_dir) if f.endswith(".html")])
            print(f"已生成 {count} 个大师档案 → {args.output_dir}")

    elif args.add:
        print(json.dumps(add_master(args.add), ensure_ascii=False, indent=2))
    elif args.remove:
        print(json.dumps(remove_master(args.remove), ensure_ascii=False, indent=2))
    elif args.profile:
        data = get_master_profile(args.profile)
        if data:
            out = os.path.join(args.output_dir, f"{args.profile}.html")
            generate_master_profile_html(data, out)
            print(f"档案已生成: {out}")
        else:
            print(f"未找到: {args.profile}")
