#!/usr/bin/env python3
"""claimlock — 原稿の数値を段落単位で凍結し、意図しない変化を検出する。

変異注入実験で複数案を比べて選ばれた方式（実測値は下記）。

考え方
------
段落を「その中に現れる数値の並び（順序つき）」だけで表し、文書全体をその多重集合として
承認済みスナップショット（claims.lock.json）と照合する。**文言は一切見ない**。したがって

  * 言い換え・推敲・段落の並べ替えでは何も起きない（誤検出しない）
  * 値の取り違え・順序の入れ替え・数の増減では必ず落ちる（検出する）
  * 数式中・表中も等しく対象になる

台帳は要らない。数値の典拠を型付きで持つ仕組み（LEDGER 方式）とは直交していて、
両方を入れると「典拠のない数」と「典拠はあるが文脈が違う数」の両方が塞がる。

実測（原稿 1 本・変異 22 件・正当な編集 8 件）:
  台帳のみ    検出 13/22 (59%)  誤検出 0/8
  claimlock   検出 22/22 (100%) 誤検出 1/8  ※1 件は「新しい数の承認要求」で設計どおり

使い方
------
  python3 claimlock.py --project <dir> --accept   # いまの本文を承認して凍結
  python3 claimlock.py --project <dir>            # 検査（違反があれば終了コード 1）

原稿を直して数値が変わったら、値が正しいことを確かめたうえで --accept で承認し直す。
承認が要るのは「数値を含む段落を変えたとき」だけで、推敲では要らない。
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sys

# 数値。3 桁区切りのカンマは含むが、末尾の読点は含まない（「1, 2, 5」を拾わないため）。
# 前後に置かないのは **ASCII の英数字と _ と .** に限る。\w を使うと日本語の文字まで
# 「語の一部」とみなされ、「1変数」「ちょうど0回」のように和文に直付けした数値を
# まるごと取り落とす（2026-08-06 に実測。ある原稿で 10 件中 6 件の見逃しの原因だった）。
NUMBER = re.compile(
    r"(?<![0-9A-Za-z_.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![0-9A-Za-z_.])")

# 数式の中だけは、数字のうしろに英字が続いてもよい（$126a$ は係数 126）。地の文で
# 同じことをすると \tabcolsep{2pt} のような組版の定数まで拾ってしまうので広げない。
NUMBER_MATH = re.compile(
    r"(?<![0-9A-Za-z_.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![0-9.])")

MATH = re.compile(r"\$[^$]*\$")


def numbers(text: str) -> list[str]:
    """本文に現れる数値を、現れる順に返す。数式の中と外で切り出し方を変える。"""
    out, pos = [], 0
    for m in MATH.finditer(text):
        out += [x.group(1) for x in NUMBER.finditer(text, pos, m.start())]
        out += [x.group(1) for x in NUMBER_MATH.finditer(text, m.start(), m.end())]
        pos = m.end()
    out += [x.group(1) for x in NUMBER.finditer(text, pos)]
    return out

# 式番号・引用キー・ラベルの中身は数値として数えない
DROP = re.compile(r"\\(ref|eqref|label|cite[a-z]*|uketsuke|includegraphics)\s*(\[[^\]]*\])?\{[^}]*\}")

SNAPSHOT = "claims.lock.json"

EQ3 = re.compile(r"(\d+)\s*-\s*(\d+)\s*\+\s*(\d+)\s*=\s*(\d+)")
EQ2P = re.compile(r"(?<![\d.])(\d+)\s*\+\s*(\d+)\s*=\s*(\d+)")


def strip_comments(s: str) -> str:
    """LaTeX のコメントを落とす（\\% は残す）。"""
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", ln) for ln in s.splitlines())


def find_tex(project: pathlib.Path) -> list[pathlib.Path]:
    """直下の .tex のうち \\begin{document} を持つものを本文とみなす。"""
    out = []
    for f in sorted(project.glob("*.tex")):
        try:
            if "\\begin{document}" in f.read_text(encoding="utf-8", errors="replace"):
                out.append(f)
        except OSError:
            pass
    return out


def body(path: pathlib.Path) -> str:
    """本文（コメント・プリアンブル・文献リストを除く）。"""
    s = strip_comments(path.read_text(encoding="utf-8"))
    for opener in ("\\maketitle", "\\begin{document}"):
        i = s.find(opener)
        if i >= 0:
            s = s[i + len(opener):]
            break
    for closer in ("\\bibliographystyle", "\\begin{thebibliography}", "\\end{document}"):
        j = s.find(closer)
        if j >= 0:
            s = s[:j]
            break
    return DROP.sub(" ", s)


def profiles(paths: list[pathlib.Path]) -> collections.Counter:
    """(ファイル名, 数値の並び) -> 出現数。"""
    c: collections.Counter = collections.Counter()
    for p in paths:
        for para in re.split(r"\n\s*\n", body(p)):
            nums = tuple(numbers(para))
            if nums:
                c[(p.name, nums)] += 1
    return c


def paragraphs_with(paths: list[pathlib.Path]) -> list[tuple[str, tuple[str, ...], str]]:
    """(ファイル名, 数値の並び, 段落の先頭) の一覧。報告を読みやすくするため。"""
    out = []
    for p in paths:
        for para in re.split(r"\n\s*\n", body(p)):
            nums = tuple(numbers(para))
            if nums:
                head = re.sub(r"\s+", " ", para).strip()[:60]
                out.append((p.name, nums, head))
    return out


def arithmetic_errors(paths: list[pathlib.Path]) -> list[str]:
    """本文に書かれた等式を実際に評価する。"""
    bad = []
    for p in paths:
        t = re.sub(r"\s+", " ", body(p))
        for m in EQ3.finditer(t):
            a, b, c, d = (int(x) for x in m.groups())
            if a - b + c != d:
                bad.append(f"{p.name}: {m.group(0)}（正しくは {a - b + c}）")
        t = EQ3.sub(lambda m: "@" * len(m.group(0)), t)
        for m in EQ2P.finditer(t):
            a, b, c = (int(x) for x in m.groups())
            if a + b != c:
                bad.append(f"{p.name}: {m.group(0)}（正しくは {a + b}）")
    return bad


def load(project: pathlib.Path) -> collections.Counter:
    f = project / SNAPSHOT
    if not f.exists():
        return collections.Counter()
    raw = json.loads(f.read_text(encoding="utf-8"))
    return collections.Counter(
        {(r["file"], tuple(r["nums"])): r["count"] for r in raw["profiles"]})


def save(project: pathlib.Path, c: collections.Counter, paths: list[pathlib.Path]) -> None:
    rows = [{"file": f, "nums": list(n), "count": k} for (f, n), k in sorted(c.items())]
    (project / SNAPSHOT).write_text(json.dumps(
        {"files": [p.name for p in paths], "profiles": rows},
        ensure_ascii=False, indent=1), encoding="utf-8")


def _closest(nums: tuple[str, ...], cands: list[tuple[str, tuple[str, ...], str]],
             fname: str) -> tuple[str, tuple[str, ...], str] | None:
    """消えた段落に最も近い現在の段落を探す（差分を読みやすく見せるため）。

    共通する数値の**個数**で選ぶと、数値をたくさん含む長い段落がいつも勝ってしまい、
    まったく関係のない段落を「近い段落」として見せることになる（2026-08-07 に実測）。
    大きさで正規化した重なり（Jaccard）で選ぶ。
    """
    best, score = None, 0.0
    for c in cands:
        if c[0] != fname:
            continue
        a, b = set(nums), set(c[1])
        if not (a | b):
            continue
        s = len(a & b) / len(a | b)
        if len(c[1]) == len(nums):
            s += 0.5          # 長さが同じなら、値だけが変わった可能性が高い
        if s > score:
            best, score = c, s
    return best if score > 0.2 else None


def check(project: pathlib.Path, paths: list[pathlib.Path]) -> list[str]:
    """違反の一覧を返す。空なら健全。"""
    approved = load(project)
    if not approved:
        return [f"承認済みスナップショットが無い（{SNAPSHOT}）。--accept で作ること"]
    now = profiles(paths)
    here = paragraphs_with(paths)
    msgs = []
    for key, c in sorted(now.items()):
        if approved.get(key, 0) < c:
            f, nums = key
            head = next((h for (g, n, h) in here if g == f and n == nums), "")
            msgs.append(f"未承認の段落 [{f}] 数値 {list(nums)}\n    「{head}…」")
    for key, c in sorted(approved.items()):
        if now.get(key, 0) < c:
            f, nums = key
            near = _closest(nums, here, f)
            if not near:
                msgs.append(f"消えた段落 [{f}] 数値 {list(nums)}")
                continue
            if len(near[1]) == len(nums):
                d = [f"{i + 1} 番目 {a} → {b}"
                     for i, (a, b) in enumerate(zip(nums, near[1])) if a != b]
                where = "、".join(d) if d else "並びは同じ（別の段落と入れ替わった）"
            else:
                where = f"数値の個数 {len(nums)} → {len(near[1])}"
            msgs.append(f"消えた段落 [{f}] {where}\n    「{near[2]}…」")
    msgs += [f"算術の誤り: {e}" for e in arithmetic_errors(paths)]
    return msgs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", type=pathlib.Path, default=pathlib.Path.cwd())
    ap.add_argument("--tex", nargs="*", default=None, help="本文の .tex（既定は自動検出）")
    ap.add_argument("--accept", action="store_true", help="いまの本文を承認して凍結する")
    args = ap.parse_args()

    project = args.project.resolve()
    paths = ([project / t for t in args.tex] if args.tex else find_tex(project))
    if not paths:
        print(f"本文の .tex が見つからない: {project}", file=sys.stderr)
        return 2

    if args.accept:
        c = profiles(paths)
        save(project, c, paths)
        print(f"承認: {project / SNAPSHOT}"
              f"（{', '.join(p.name for p in paths)} / {len(c)} 段落プロファイル）")
        return 0

    msgs = check(project, paths)
    if not msgs:
        n = sum(load(project).values())
        print(f"claimlock: 健全（{n} 段落プロファイルが一致）")
        return 0
    print(f"claimlock: {len(msgs)} 件の違反")
    for m in msgs:
        print(f"  - {m}")
    print("\n値が正しいことを確かめたうえで、承認するなら --accept")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
