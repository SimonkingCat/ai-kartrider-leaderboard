"""从人工复核的记录库导出公开字段并同步榜首。"""
import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("官服实跑", "模拟器训练")
# 旧表没有排名列。按原片及用时匹配，避免误收同一 BV 的训练或补报。
REVIEWED = set("""
BV12p1czLEDw 1:35.36
BV1wdyzz5Eo6 1:32.33
BV1pS1pzTEUT 1:32.30
BV1cSkpz4E7X 1:31.98
BV1oekhzBE5H 1:34.21
BV1XykYzzE4v 1:31.96
BV11UCcz6EBh 1:31.88
BV1DDCTzYEgS 1:51.15
BV1UFCgzNEzA 1:31.69
BV1HfCGzYECW 1:31.63
BV1CVCGzPEAS 1:37.39
BV1n7kSzAESY 1:31.53
BV1qwkZzLETS 1:33.10
BV1FJCczhE74 1:31.48
BV1qeCjzKE83 1:31.51
BV1MiCJzaESy 1:31.08
BV1YoCszpEBn 1:30.98
BV19gCFzmEUW 1:47.53
BV155CozGEi6 1:46.89
BV1zXCbzrERN 2:02.20
BV1CkCbzEE1n 1:59.98
BV1aaCgzVEtf 1:48.78
BV15AkZz1ES6 1:47.08
BV12XCqzCETM 1:04.48
BV1DUCtzxEKL 1:41.28
BV182CqzUEww 0:44.28
BV1k3CHz4EUr 0:43.90
BV1ZtkhzkEXG 1:03.53
BV12jCjzmEz2 2:02.40
BV1qQCfz9EaQ 2:00.84
BV1uw1mzjEUU 1:50.84
BV1N3CGziEEV 1:50.83
BV1LRCizWE2e 1:26.94
BV1zrCpzRE4Z 1:53.85
BV17Yk9zBEaD 1:25.85
BV1cQyAz3EZs 2:00.38
BV1jTC1z7EiZ 1:28.16
BV1Kfywz2E1v 1:17.08
BV1VhyNzYEps 1:59.95
BV1hkC2zGEzS 1:21.23
BV1wjyTzDEGo 1:30.67
BV1deC2zmEPk 1:24.57
BV1x8C1zaE7R 1:38.19
BV1upC1zTEaN 1:17.66
BV1csCUzYEiX 1:30.27
BV1cQCQzrEGd 1:29.96
BV1obUFzAEwP 1:48.96
BV1cjUFzGEm7 1:54.92
BV1QgCXztEfn 1:29.36
BV1DcCdzwEKM 1:21.10
BV1zjUuzAEbu 1:04.25
BV1KPUuzGEU4 1:29.98
BV1UpmSz4EfR 1:15.96
BV1s5mDzQEA3 1:57.96
BV1f6mmzTEaa 1:57.32
BV1nLm2zvETy 1:03.63
BV1vLUAzzEfY 1:20.03
BV1ytmozTEUD 1:02.97
BV1cRmZzBEAZ 1:39.08
BV1eKmozHExd 1:38.78
BV1oAmfzwErM 1:27.38
""".strip().splitlines())


def convert(row):
    def field(prefix):
        name, = [n for n in row if n.startswith(prefix)]
        return row[name].strip()

    bv, time = field("BV 号"), field("成绩时间")
    group = field("环境").replace("模拟器/离线回放", GROUPS[1])
    url, source = field("视频链接"), field("数据来源")
    confidence, mid = field("可信度"), field("UP mid")
    if (bv, time) == ("BV1YoCszpEBn", "1:30.98"):
        url = f"https://www.bilibili.com/video/{bv}/?p=1&t=101"
    if not (re.fullmatch(r"BV[0-9a-zA-Z]{10}", bv) and mid.isdecimal()
            and re.fullmatch(r"\d+:[0-5]\d(?:\.\d{1,3})?", time)
            and group in (*GROUPS, "未明确")):
        raise ValueError((bv, time, mid, group))
    if url and not re.fullmatch(
        rf"https://www\.bilibili\.com/video/{bv}/\?(?:p=\d+&)?t=\d+(?:\.\d+)?", url
    ):
        raise ValueError(bv)
    status = row.get("可排名", "").strip()
    if status not in ("", "是", "否"):
        raise ValueError(f"{bv} 可排名须填是或否")
    ranked = status == "是" if status else f"{bv} {time}" in REVIEWED
    if ranked:
        if (group not in GROUPS or not url or confidence == "推断"
                or "画面" not in source or not re.fullmatch(r"\d+:\d\d\.\d\d", time)):
            raise ValueError(f"{bv} 请复核分组、结算与定位")
        note = "常规单车完赛"
        if group == GROUPS[0]:
            note += "，按作者实机说明归组"
        if bv == "BV1YoCszpEBn":
            note += "，101.5 秒榜面显示最终成绩"
    elif bv in ("BV1sMyNzEEMN", "BV1wgCkzUEfR", "BV1Z1C1znE1c"):
        note = "来源报时，无结算画面" + ("，运行环境待核" if confidence == "推断" else "")
    elif bv == "BV1uzmUzoEas":
        note = "P1、P2 仅见完成动画，用时取标题"
    elif bv == "BV1qUmSzzEGt":
        note = "理论用时，原片止于冲线前"
    elif bv in ("BV1e2m1zsEwW","BV1Z9m9zQELc"):
        note = "无限模式，排除在常规组外"
    elif bv == "BV1A5UFzCEo5":
        note = "P2 右侧仅作者报时，左侧结算属于上次成绩"
    elif bv == "BV1w7UFzrEF3":
        note = "同场九车，不作单车计时"
    elif bv == "BV1cKUNzsEvB":
        note = "无限加速，不纳入常规排名"
    elif bv == "BV1RYC2zEEwZ":
        note = "AI 驾驶与运行环境待核"
    elif bv in ("BV1cGCkz7Eub", "BV1RoCmzDE35"):
        note = "复古 L2，不纳入常规排名"
    elif confidence == "推断":
        note = "AI 身份或地图待核"
    elif not url:
        note = "来源报时，未定位独立结算"
    elif group == "未明确":
        note = "运行环境待核"
    elif "训练" in field("备注").split("。")[0] or bv in ("BV13kkbzxEwi", "BV1CVCGzPEAS"):
        note = "训练记录"
    else:
        note = "未纳入常规单车排名"
    return dict(地图=field("地图名"), 游戏版本=field("游戏版本"), 环境=group,
                成绩=time, 车=field("用的车"), AI方法=field("AI 名称"),
                UP昵称=field("UP 主昵称"), UPmid=mid, BV=bv, 成绩链接=url,
                发布日期=field("发布日期"), 可信度=confidence, 来源类型=source,
                说明=("可排名｜" if ranked else "仅存档｜") + note)


def duration(row):
    minutes, seconds = row["成绩"].split(":")
    return int(minutes) * 6000 + int(seconds.replace(".", ""))


def reference(info):
    if not info['最快']:
        return info['状态']
    return '<br>'.join(f'{x["口径"]} [{x["车手"]} {x["成绩"]}]({x["出处"]}) · {x["车辆"]} · {x["可信度"]}' for x in info['最快'])


def leaders(rows, humans):
    groups = {}
    for row in rows:
        if row["说明"].startswith("可排名｜"):
            groups.setdefault((row["地图"], row["环境"]), []).append(row)
    lines = ["| 地图 | 环境 | 用时 ↗ | UP 主 | 赛车 | 人类最快 · 同组 |", "|---|---|---:|---|---|---|"]
    for track, env in sorted(groups):
        runs = groups[track, env]
        best = min(map(duration, runs))
        for r in runs:
            if duration(r) == best:
                human = reference(humans[track]) if env == GROUPS[0] else "暂无同组样本"
                lines.append(f'| {track} | {env} | [{r["成绩"]}]({r["成绩链接"]}) '
                             f'| {r["UP昵称"]} | {r["车"] or "未注明"} | {human} |')
    print(len(rows), "条记录", len(groups), "组", sum(map(len, groups.values())), "趟参排")
    lines.extend(["", "## 人类最快（不分车）", "",
                  "无官方公开榜，取自原始录像结算画面。限定为本次能公开逐图查询的端游计时榜。其他版本、区服、比赛形式分列，单源含转载。点击用时查看出处。模拟器组缺同环境的人类实测，全部暂不计算差值。", "",
                  "| 地图 | 人类最快 · 按版本、区服和测法分列 | 官服实跑对照 | 模拟器训练对照 |",
                  "|---|---|---|---|"])
    for track, item in humans.items():
        lines.append(f'| {track} | {reference(item)} | {item["官服"]} | 暂无同组样本 |')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--as-of", required=True, help="北京时间 YYYY-MM-DD HH:MM")
    args = parser.parse_args()
    stamp = datetime.strptime(args.as_of, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")
    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        rows = [convert(row) for row in csv.DictReader(f)]
    if not rows:
        raise ValueError("空记录库")
    readme = ROOT / "README.md"
    before, rest = readme.read_text(encoding="utf-8").split("<!-- board -->")
    _, after = rest.split("<!-- end -->")
    human_file = ROOT / "data/humans.json"
    humans = json.loads(human_file.read_text(encoding="utf-8"))
    for track in dict.fromkeys(r["地图"] for r in rows):
        humans.setdefault(track, dict(最快=[], 状态="待核", 官服="待核", 模拟器="待核"))
    for row in rows:
        item = humans[row["地图"]]
        row["人类最快"] = " ｜ ".join(f'{x["口径"]} {x["车手"]} {x["成绩"]} {x["车辆"]} {x["出处"]}' for x in item["最快"]) or item["状态"]
    (ROOT / "docs/humans.json").write_bytes((json.dumps(humans, ensure_ascii=False, indent=2) + "\n").encode())
    board = f"数据截至 {stamp}（北京时间）\n\n{leaders(rows, humans)}"
    html = ROOT / "docs/index.html"
    page = html.read_text(encoding="utf-8")
    page = re.sub(r"<time>.*?</time>", f"<time>{stamp}</time>", page)
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    with (data / "records.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    payload = (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode()
    for folder in (data, ROOT / "docs"):
        (folder / "records.json").write_bytes(payload)
    readme.write_bytes(f"{before}<!-- board -->\n{board}\n<!-- end -->{after}".encode())
    html.write_bytes(page.encode())


if __name__ == "__main__":
    main()
