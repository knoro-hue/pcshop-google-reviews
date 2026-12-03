#!/usr/bin/env python3
"""data/reviews.csv から REPORT.md（GitHub上で見るビューアー）を生成する。"""
import collections
import csv
import pathlib

REVIEWS = pathlib.Path("data/reviews.csv")
OUT = pathlib.Path("REPORT.md")
CHAINS = ["ドスパラ", "パソコン工房", "アプライド", "ソフマップ", "ツクモ"]


def load():
    rows = []
    with REVIEWS.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["rating"] and r["user_rating_count"]:
                r["rating"] = float(r["rating"])
                r["user_rating_count"] = int(r["user_rating_count"])
                rows.append(r)
    return rows


def summarize(rows):
    """{date: {chain: (店舗数, 平均★, 加重★, 口コミ計)}}"""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        by[r["date"]][r["chain"]].append(r)
    out = {}
    for d, chains in sorted(by.items()):
        out[d] = {}
        for c, v in chains.items():
            n = sum(x["user_rating_count"] for x in v)
            avg = sum(x["rating"] for x in v) / len(v)
            w = sum(x["rating"] * x["user_rating_count"] for x in v) / n if n else 0
            out[d][c] = (len(v), avg, w, n)
    return out


def diff(cur, prev, fmt):
    if prev is None:
        return "-"
    d = cur - prev
    return ("+" if d > 0 else "") + fmt.format(d) if d else "±0"


def chart(title, dates, values, ymin=None, ymax=None):
    lo = ymin if ymin is not None else int(min(values) * 0.98)
    hi = ymax if ymax is not None else int(max(values) * 1.02) + 1
    xs = ", ".join(f'"{d[5:]}"' for d in dates)
    ys = ", ".join(f"{v:.2f}" if isinstance(v, float) else str(v) for v in values)
    return (f"```mermaid\nxychart-beta\n  title \"{title}\"\n  x-axis [{xs}]\n"
            f"  y-axis {lo} --> {hi}\n  line [{ys}]\n```\n")


def main():
    rows = load()
    s = summarize(rows)
    dates = sorted(s)
    latest = dates[-1]
    prev = dates[-2] if len(dates) > 1 else None
    L = [f"# Google口コミ レポート\n\n最終取得日: **{latest}**　/　取得回数: {len(dates)}回"
         f"{'　/　比較対象: ' + prev if prev else ''}\n\n"
         "※ `data/reviews.csv` から自動生成。毎週月曜に更新。\n"]

    # 1. チェーン別サマリー
    L.append("## チェーン別サマリー\n")
    L.append("| チェーン | 店舗数 | 平均★ | 加重★ | 前回比★ | 口コミ計 | 前回比件数 | 1店平均 |")
    L.append("|---|--:|--:|--:|--:|--:|--:|--:|")
    for c in sorted(s[latest], key=lambda c: -s[latest][c][3]):
        n, avg, w, cnt = s[latest][c]
        p = s[prev].get(c) if prev else None
        L.append(f"| {c} | {n} | {avg:.2f} | {w:.2f} | {diff(w, p and p[2], '{:.2f}')} | "
                 f"{cnt:,} | {diff(cnt, p and p[3], '{:,}')} | {cnt / n:,.0f} |")
    L.append("\n加重★ = 口コミ件数で重み付けした平均★\n")

    # 2. 推移
    L.append("## 推移\n")
    L.append("### 口コミ件数（チェーン計）\n")
    L.append("| 日付 | " + " | ".join(CHAINS) + " |")
    L.append("|---|" + "--:|" * len(CHAINS))
    for d in reversed(dates):
        L.append(f"| {d} | " + " | ".join(f"{s[d][c][3]:,}" if c in s[d] else "-" for c in CHAINS) + " |")
    L.append("\n### 加重★（チェーン別）\n")
    L.append("| 日付 | " + " | ".join(CHAINS) + " |")
    L.append("|---|" + "--:|" * len(CHAINS))
    for d in reversed(dates):
        L.append(f"| {d} | " + " | ".join(f"{s[d][c][2]:.2f}" if c in s[d] else "-" for c in CHAINS) + " |")
    L.append("")
    if len(dates) >= 2:
        L.append("### グラフ（直近26回）\n")
        recent = dates[-26:]
        for c in CHAINS:
            ds = [d for d in recent if c in s[d]]
            if len(ds) < 2:
                continue
            L.append(f"#### {c}\n")
            L.append(chart(f"{c} 口コミ件数", ds, [s[d][c][3] for d in ds]))
            L.append(chart(f"{c} 加重★", ds, [round(s[d][c][2], 2) for d in ds], 3, 5))
    else:
        L.append("※ グラフは2回目の取得以降に表示されます。\n")

    # 3. 店舗別
    cur = {r["place_id"]: r for r in rows if r["date"] == latest}
    old = {r["place_id"]: r for r in rows if r["date"] == prev} if prev else {}
    L.append("## 店舗別（最新）\n")
    if old:
        inc = sorted(cur.values(), key=lambda r: -(r["user_rating_count"]
                     - old.get(r["place_id"], r)["user_rating_count"]))[:10]
        L.append("### 前回から口コミが増えた店舗 TOP10\n")
        L.append("| 店舗 | ★ | 口コミ | 増加 |")
        L.append("|---|--:|--:|--:|")
        for r in inc:
            o = old.get(r["place_id"])
            L.append(f"| {r['name']} | {r['rating']} | {r['user_rating_count']:,} | "
                     f"{diff(r['user_rating_count'], o and o['user_rating_count'], '{:,}')} |")
        L.append("")
    for c in CHAINS:
        v = sorted((r for r in cur.values() if r["chain"] == c), key=lambda r: -r["user_rating_count"])
        if not v:
            continue
        L.append(f"<details><summary><b>{c}</b>（{len(v)}店）</summary>\n")
        L.append("| 店舗 | ★ | 前回比★ | 口コミ | 前回比件数 | 地図 |")
        L.append("|---|--:|--:|--:|--:|---|")
        for r in v:
            o = old.get(r["place_id"])
            url = f"https://www.google.com/maps/place/?q=place_id:{r['place_id']}"
            L.append(f"| {r['name']} | {r['rating']} | {diff(r['rating'], o and o['rating'], '{:.1f}')} | "
                     f"{r['user_rating_count']:,} | {diff(r['user_rating_count'], o and o['user_rating_count'], '{:,}')} | "
                     f"[開く]({url}) |")
        L.append("\n</details>\n")
    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {OUT} ({latest})")


if __name__ == "__main__":
    main()
