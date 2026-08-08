"""claimlock の単体テスト。

とくに数値の切り出しは、和文原稿で静かに空振りしやすい（2026-08-06 に実際に
「1変数」「ちょうど0回」を取り落としていた）。緑でも走っていないことがあるので、
**取れるべきものが取れること**を明示的に固定する。
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import claimlock as cl  # noqa: E402

NUMS = cl.numbers


# --- 数値の切り出し ---

@pytest.mark.parametrize("text,want", [
    ("1変数可逆言語", ["1"]),                       # 和文に直付け（旧実装は取り落とした）
    ("ちょうど0回または1回", ["0", "1"]),
    ("変数2つを要し", ["2"]),
    ("Rocq（Coq Prover 9.1）", ["9.1"]),
    ("27 年間", ["27"]),                            # 空白つき
    ("全 23,034 本", ["23,034"]),                   # 3 桁区切り
    ("$126a + 106$", ["126", "106"]),
])
def test_numbers_found(text, want):
    assert NUMS(text) == want


@pytest.mark.parametrize("text", [
    "\\setlength{\\tabcolsep}{2pt}",   # 地の文の組版定数は拾わない
    "rc1\\_clean",        # 識別子の一部
    "R2D2",               # 英数字に挟まれた数字
    "x1",
    "\\code{pack}",       # 数字なし
])
def test_numbers_not_found(text):
    assert NUMS(text) == []


def test_coefficient_in_math_is_found():
    """数式の中では $126a$ の 126 を係数として拾う（この原稿の核になる数）。"""
    assert NUMS("$126a + 106$ は $110a + 99$ になり") == ["126", "106", "110", "99"]


def test_version_not_split():
    """9.1 を 9 と 1 に割らない。"""
    assert NUMS("Coq Prover 9.1 の") == ["9.1"]


# --- 段落プロファイル ---

def _prof(tmp_path: pathlib.Path, body: str):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n" + body
                 + "\n\\bibliographystyle{x}\n\\end{document}\n", encoding="utf-8")
    return cl.profiles([f])


def test_reword_does_not_change_profile(tmp_path):
    """文言を変えても数値の並びが同じなら、プロファイルは変わらない。"""
    a = _prof(tmp_path, "最悪ケースが 59 であること．")
    b = _prof(tmp_path, "最悪の場合が 59 であると分かった．")
    assert a == b


def test_value_swap_changes_profile(tmp_path):
    a = _prof(tmp_path, "最悪ケースが 59 であること．")
    b = _prof(tmp_path, "最悪ケースが 55 であること．")
    assert a != b


def test_order_swap_changes_profile(tmp_path):
    """集合は同じでも並びが違えば別のプロファイル（多重集合にしてはいけない）。"""
    a = _prof(tmp_path, "$m$ を 2 から 1 へ戻す．")
    b = _prof(tmp_path, "$m$ を 1 から 2 へ戻す．")
    assert a != b


def test_paragraph_reorder_does_not_change_profile(tmp_path):
    """段落を入れ替えただけなら通る（多重集合として持つため）。"""
    a = _prof(tmp_path, "あ 1 い．\n\nう 2 え．")
    b = _prof(tmp_path, "う 2 え．\n\nあ 1 い．")
    assert a == b


def test_added_number_changes_profile(tmp_path):
    a = _prof(tmp_path, "あ 1 い．")
    b = _prof(tmp_path, "あ 1 い 2 う．")
    assert a != b


def test_paragraph_without_numbers_is_ignored(tmp_path):
    assert _prof(tmp_path, "数値のない段落．") == {}


# --- 本文の切り出し ---

def test_body_excludes_preamble_and_bibliography(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\documentclass{a}\n% 999 コメント\n\\begin{document}\n\\maketitle\n"
                 "本文 42 である．\n\\bibliographystyle{x}\n\\bibliography{y}\n"
                 "\\end{document}\n", encoding="utf-8")
    assert NUMS(cl.body(f)) == ["42"]


def test_refs_and_cites_are_not_numbers(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n表\\ref{tab:3} と \\cite{Jones97} と 7．\n"
                 "\\end{document}\n", encoding="utf-8")
    assert NUMS(cl.body(f)) == ["7"]


# --- 算術検査 ---

def test_arithmetic_catches_wrong_equation(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n$126 - 114 + 98 = 114$．\n"
                 "\\end{document}\n", encoding="utf-8")
    assert cl.arithmetic_errors([f])


def test_arithmetic_accepts_correct_equation(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n$126 - 114 + 98 = 110$ かつ $201+48=249$．\n"
                 "\\end{document}\n", encoding="utf-8")
    assert cl.arithmetic_errors([f]) == []


# --- 承認と照合の往復 ---

def test_accept_then_check_is_clean(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n1変数で 59 を達成する．\n"
                 "\\end{document}\n", encoding="utf-8")
    cl.save(tmp_path, cl.profiles([f]), [f])
    assert cl.check(tmp_path, [f]) == []


def test_check_reports_change_after_accept(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n1変数で 59 を達成する．\n"
                 "\\end{document}\n", encoding="utf-8")
    cl.save(tmp_path, cl.profiles([f]), [f])
    f.write_text("\\begin{document}\n\\maketitle\n2変数で 59 を達成する．\n"
                 "\\end{document}\n", encoding="utf-8")
    msgs = cl.check(tmp_path, [f])
    assert msgs and any("1 番目 1 → 2" in m for m in msgs)


def test_closest_prefers_same_shape_paragraph(tmp_path):
    """「近い段落」に、数値の多い無関係な段落を選ばないこと。

    共通する数値の個数だけで選ぶと、長い段落がいつも勝ってしまう。
    """
    f = tmp_path / "t.tex"
    short = "最良値は 249 から 155 に下がる．"
    long_ = "内訳は 23.5 と 7 と 155 と 249 と 12 と 68 と 42.5 と 154 である．"
    f.write_text("\\begin{document}\n\\maketitle\n" + short + "\n\n" + long_
                 + "\n\\end{document}\n", encoding="utf-8")
    cl.save(tmp_path, cl.profiles([f]), [f])
    f.write_text("\\begin{document}\n\\maketitle\n"
                 + short.replace("249", "232") + "\n\n" + long_
                 + "\n\\end{document}\n", encoding="utf-8")
    msgs = cl.check(tmp_path, [f])
    lost = [m for m in msgs if m.startswith("消えた段落")]
    assert lost and "1 番目 249 → 232" in lost[0], lost


def test_check_without_snapshot_is_reported(tmp_path):
    f = tmp_path / "t.tex"
    f.write_text("\\begin{document}\n\\maketitle\n1 個．\n\\end{document}\n",
                 encoding="utf-8")
    assert cl.check(tmp_path, [f])
