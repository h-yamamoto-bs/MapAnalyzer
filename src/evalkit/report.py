"""Summarize the frozen evaluation series without mixing in development results."""

import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2] / "docs"
TITLES = {
    "a-solid": "A 実線",
    "a-pencil": "A 1 px細線",
    "a-colour": "A 色線",
    "a-faint": "A 薄い線",
    "a-same-weight": "A 設備枠と同じ線",
    "a-break": "A 欠損あり",
    "b-base": "B 実線",
    "b-photocopy": "B 複写汚れ",
    "b-dash": "B 破線",
    "b-dual": "B 2系統の色線",
    "b-mixed": "B 混合幅と記号",
    "b-gaps": "B 欠損あり",
    "b-equipment": "B 設備との重なり",
    "c-shaded": "C 明暗むら",
    "c-narrow": "C 細線",
    "c-colour": "C 色線",
    "c-lowcontrast": "C 薄い線",
    "c-overprint": "C 設備との重なり",
    "c-broken": "C 欠損あり",
}
METHODS = {
    "pixel": "連続ピクセル",
    "width": "線幅フィルタ",
    "hybrid": "多方向フィルタ",
    "contrast": "高濃度の連結線",
    "adaptive": "局所二値化",
    "hough": "直線検出",
    "repeats": "反復矩形の除去",
    "dashes": "破線補完",
    "color": "色抽出",
}
metrics = ("precision", "recall", "f1", "junction_f1", "reachable_pairs")


def percentage(rows, key):
    return f"{mean(float(r[key]) for r in rows):.2%}"


def complete(rows):
    return sum(r["cycles"] == r["reference_cycles"] and r["parts"] == r["reference_parts"] for r in rows)


def table(groups):
    print(
        "| 条件 | 中心線の適合率 | 再現率 | 中心線F1 | 分岐・交点F1 | 端点間の到達率 | 網数・閉路数とも一致 |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for label, rows in groups:
        print(
            "| "
            + label
            + " | "
            + " | ".join(percentage(rows, k) for k in metrics)
            + f" | {complete(rows)}/{len(rows)} |"
        )


def inputs(name):
    with (ROOT / name).open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["case"].startswith("audit-")]


def main():
    rows = inputs("accuracy.csv")
    initial = [r for r in rows if r["initial"] == "1"]
    by_case = defaultdict(list)
    by_method = defaultdict(list)
    for r in initial:
        by_case[r["case"][6:].rsplit("-", 1)[0]].append(r)
    for r in rows:
        by_method[r["method"]].append(r)
    assert set(by_case) == set(TITLES) and all(len(group) == 20 for group in by_case.values())
    assert len({r["case"] for r in initial}) == len(initial)
    table([(name, by_case[k]) for k, name in TITLES.items()] + [("全体", initial)])
    print("\n### 全画像で同じ手法を使った場合\n")
    table([("初期選択", initial)] + [(name, by_method[k]) for k, name in METHODS.items()])
    print()
    for k in METHODS:
        assert len(by_method[k]) == len(initial)
    print(
        "各行は該当する線種がない図面や抽出ゼロの図面を含みます。専門の手法を対象外の図面にも適用した成績です。格子蓋の中心線とPDFベクターは条件付きで出る手法のため、固定手法の表に含めません。"
    )
    repairs = inputs("accuracy-repairs.csv")
    assert {r["case"] for r in repairs} == {r["case"] for r in initial}
    assert all(r["before_reach"] == orig["reachable_pairs"] for r, orig in zip(repairs, initial, strict=True))
    modified = [r for r in repairs if int(r["added"])]
    gains = sum(float(r["after_reach"]) > float(r["before_reach"]) for r in repairs)
    print("\n### 断線候補の試験\n")
    print(
        "初期選択の断線候補のうち、既に開通経路がある組と同じ端点を再利用する組を除き、残りを順に接続しました。採用判断に正解線は使いません。Ｔ字延長と人による選別も含めていません。アプリでは利用者が1件ずつ確認します。"
    )
    print(
        f"\n対象{len(repairs)}枚中{len(modified)}枚に計{sum(int(r['added']) for r in repairs)}件を接続し、{gains}枚で到達率が改善しました。全体平均は{percentage(repairs, 'before_reach')}から{percentage(repairs, 'after_reach')}、接続を加えた画像の平均は{percentage(modified, 'before_reach')}から{percentage(modified, 'after_reach')}でした。[入力別の結果](accuracy-repairs.csv)を掲載しています。"
    )
    print(
        f"\n正解で別系統の端点ペアは延べ{sum(int(r['separate_pairs']) for r in repairs):,}組です。抽出した網で誤ってつながった組は接続前{sum(int(r['before_incorrect']) for r in repairs)}組、接続後{sum(int(r['after_incorrect']) for r in repairs)}組でした。接続候補があった図面の別系統ペア数は{sum(int(r['separate_pairs']) for r in modified)}組です。この試験だけでは誤接続の危険性を十分に評価できません。"
    )
    print("\n### 成績が低かった入力\n")
    for k, title in (
        ("f1", "中心線F1"),
        ("junction_f1", "分岐・交点F1"),
        ("reachable_pairs", "端点間の到達率"),
    ):
        worst = min(initial, key=lambda r: float(r[k]))
        print(
            f"- {title}の最小値は `{worst['case']}` の{percentage([worst], k)}です。初期手法は{METHODS.get(worst['method'], worst['method'])}でした。"
        )


if __name__ == "__main__":
    main()
