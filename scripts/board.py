"""从 data/records.csv 重算榜首表、网站数据和页面时间（12-27 起的维护入口）。

records.csv 已含「车型」列，「说明」以 可排名｜/待核｜/仅存档｜ 开头。
待核成绩只在页面列出，不占名次，也不进榜首表。
用法：python scripts/board.py --as-of "2026-12-27 10:45"
"""
import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENVS = (("官服实跑", "官服实跑"), ("模拟器训练", "模拟器训练"), ("未明确", "环境未明确"))


def duration(row):
    minutes, seconds = row["成绩"].split(":")
    return int(minutes) * 6000 + int(seconds.replace(".", ""))


def reference(info):
    if not info["最快"]:
        return info["状态"]
    return "<br>".join(f'{x["口径"]} [{x["车手"]} {x["成绩"]}]({x["出处"]}) · {x["车辆"]} · {x["可信度"]}'
                       for x in info["最快"])


def table(rows, humans, kart_only):
    groups = {}
    for row in rows:
        if row["说明"].startswith("可排名｜") and (not kart_only or row["车型"] == "卡丁车"):
            groups.setdefault((row["地图"], row["环境"]), []).append(row)
    order = [e for e, _ in ENVS]
    title = dict(ENVS)
    lines = ["| 地图 | 环境 | 用时 ↗ | UP 主 | 车型 | 赛车 | 人类最快 · 同组 |",
             "|---|---|---:|---|---|---|---|"]
    for track, env in sorted(groups, key=lambda k: (k[0], order.index(k[1]))):
        runs = groups[track, env]
        best = min(map(duration, runs))
        for r in runs:
            if duration(r) == best:
                human = reference(humans[track]) if env == "官服实跑" else "暂无同组样本"
                lines.append(f'| {track} | {title[env]} | [{r["成绩"]}]({r["成绩链接"]}) | {r["UP昵称"]} '
                             f'| {r["车型"]} | {r["车"] or "未注明"} | {human} |')
    return lines, len(groups)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", required=True, help="北京时间 YYYY-MM-DD HH:MM")
    stamp = datetime.strptime(parser.parse_args().as_of, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")
    with (ROOT / "data/records.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if row["说明"].split("｜")[0] not in ("可排名", "待核", "仅存档"):
            raise ValueError(row["BV"])
        if row["车型"] not in ("卡丁车", "摩托", "未注明") or row["环境"] not in dict(ENVS):
            raise ValueError(row["BV"])
        if not re.fullmatch(r"\d+:[0-5]\d(?:\.\d{1,3})?", row["成绩"]):
            raise ValueError(row["BV"])
    humans = json.loads((ROOT / "data/humans.json").read_text(encoding="utf-8"))
    for row in rows:
        humans.setdefault(row["地图"], dict(最快=[], 状态="待核", 官服="待核", 模拟器="待核"))
    total, n_all = table(rows, humans, False)
    kart, n_kart = table(rows, humans, True)
    pending = sum(r["说明"].startswith("待核｜") for r in rows)
    print(len(rows), "条记录", n_all, "组有榜首（总榜）", n_kart, "组（卡丁车榜）", pending, "条待核")
    board = "\n".join([f"数据截至 {stamp}（北京时间）", "", "### 总榜（摩托和卡丁车合排）", "", *total, "",
                       "### 卡丁车榜（不含摩托，车型未注明的不排）", "", *kart, "",
                       f"另有 {pending} 趟只见标题、结算画面待核，网页上列在名次后面，不占名次。", "",
                       "## 人类最快（不分车）", "",
                       "无官方公开榜，取自原始录像结算画面。限定为本次能公开逐图查询的端游计时榜。其他版本、区服、比赛形式分列，单源含转载。点击用时查看出处。模拟器组缺同环境的人类实测，全部暂不计算差值。", "",
                       "| 地图 | 人类最快 · 按版本、区服和测法分列 | 官服实跑对照 | 模拟器训练对照 |",
                       "|---|---|---|---|",
                       *(f'| {t} | {reference(i)} | {i["官服"]} | 暂无同组样本 |' for t, i in humans.items())])
    readme = ROOT / "README.md"
    before, rest = readme.read_text(encoding="utf-8").split("<!-- board -->")
    _, after = rest.split("<!-- end -->")
    readme.write_bytes(f"{before}<!-- board -->\n{board}\n<!-- end -->{after}".encode())
    payload = (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode()
    for folder in (ROOT / "data", ROOT / "docs"):
        (folder / "records.json").write_bytes(payload)
        (folder / "humans.json").write_bytes((json.dumps(humans, ensure_ascii=False, indent=2) + "\n").encode())
    html = ROOT / "docs/index.html"
    html.write_bytes(re.sub(r"<time>.*?</time>", f"<time>{stamp}</time>", html.read_text(encoding="utf-8")).encode())


if __name__ == "__main__":
    main()
