#!/usr/bin/env bash
# 原稿リポジトリに pre-commit フックを設置する。
#
# なぜ要るか（2026-08-07）:
#   検査は Claude Code の保存フック（PostToolUse）からしか走っていなかった。
#   つまり Overleaf の Web UI での編集・共著者の編集・`git pull` で降ってきた
#   変更は、どれも一度も検査されないままコミットされる。検査を「エージェント」
#   ではなく「成果物」に結びつけるため、コミットの側に置く。
#
# 使い方:
#   ./install-precommit.sh <project-dir> ...     # 設置
#   ./install-precommit.sh --list                # 設置済みの一覧
#   ./install-precommit.sh --uninstall <dir> ... # 撤去
#
# 設置先は .git/hooks/pre-commit。Overleaf とは同期されない（.git 配下のため）。
# いま緑でない原稿に入れると初日から邪魔になるので、設置前に --fast を走らせ、
# 落ちる原稿には入れない（--force で上書きできる）。
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
# The checker this installs.  Defaults to the one sitting next to this script;
# override with PAPER_CHECK_SCRIPT to install a different one.  The public
# distribution of this repository does **not** ship `paper_check.py` (its
# configuration table names manuscripts under submission), so anyone using this
# script from a clone has to point it at their own checker.
CHECK="${PAPER_CHECK_SCRIPT:-$HERE/paper_check.py}"
if [ ! -f "$CHECK" ]; then
  echo "検査器が見つかりません: $CHECK" >&2
  echo "PAPER_CHECK_SCRIPT に検査器のパスを指定してください。" >&2
  echo "  例: PAPER_CHECK_SCRIPT=/path/to/your_check.py $0 <原稿dir>" >&2
  echo "（公開版はプロジェクト固有の paper_check.py を同梱していません）" >&2
  exit 2
fi
MARK="# paper-check pre-commit v1"

usage() { sed -n '2,20p' "$0"; exit 2; }

hook_body() {
  cat <<EOF
#!/bin/sh
$MARK
# 設置: $HERE/install-precommit.sh
# 外すには: $HERE/install-precommit.sh --uninstall <このリポジトリ>
CHECK="$CHECK"
root=\$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
if [ ! -f "\$CHECK" ]; then
  echo "paper_check.py が見つかりません (\$CHECK)。検査を確認できないためコミットを中止します。" >&2
  echo "道具を移したのなら install-precommit.sh を入れ直してください。" >&2
  exit 1
fi
out=\$(python3 "\$CHECK" "\$root" --fast 2>&1)
rc=\$?
[ "\$rc" -eq 1 ] || exit 0     # 0=通過, 2=検査対象外（.tex が無い）
echo "\$out" >&2
cat >&2 <<'MSG'
--- 原稿の不変条件に違反があるためコミットを中止しました ---
  数値を意図して変えたのなら: python3 claimlock.py --project . --accept
  どうしても通したいとき    : git commit --no-verify
MSG
exit 1
EOF
}

# `--list` walks a directory of manuscript checkouts.  The default is this
# environment's; set PAPER_CHECK_PROJECT_ROOT to point it elsewhere.
PROJECT_ROOT="${PAPER_CHECK_PROJECT_ROOT:-$HOME/dev/overleaf}"

list() {
  for d in "$PROJECT_ROOT"/*/; do
    h="$d.git/hooks/pre-commit"
    [ -f "$h" ] && grep -q "$MARK" "$h" 2>/dev/null && echo "${d%/}"
  done
}

[ $# -gt 0 ] || usage
case "$1" in
  --list) list; exit 0 ;;
  --uninstall)
    shift
    for d in "$@"; do
      h="$d/.git/hooks/pre-commit"
      if [ -f "$h" ] && grep -q "$MARK" "$h"; then rm "$h"; echo "撤去: $d"
      else echo "対象外（うちのフックではない）: $d"; fi
    done
    exit 0 ;;
  -h | --help) usage ;;
esac

force=0
[ "$1" = "--force" ] && { force=1; shift; }

rc_all=0
for d in "$@"; do
  d=${d%/}
  name=$(basename "$d")
  if [ ! -d "$d/.git" ]; then
    printf '%-40s skip  git リポジトリではない\n' "$name"; continue
  fi
  h="$d/.git/hooks/pre-commit"
  if [ -f "$h" ] && ! grep -q "$MARK" "$h"; then
    printf '%-40s skip  別の pre-commit が既にある（手で統合すること）\n' "$name"
    rc_all=1; continue
  fi
  out=$(python3 "$CHECK" "$d" --fast 2>&1); rc=$?
  if [ "$rc" -eq 2 ]; then
    printf '%-40s skip  検査対象外（.tex が無い）\n' "$name"; continue
  fi
  if [ "$rc" -ne 0 ] && [ "$force" -eq 0 ]; then
    printf '%-40s skip  いま検査に落ちている（--force で設置可）:\n' "$name"
    printf '%s\n' "$out" | grep '^  NG' | sed 's/^/      /'
    rc_all=1; continue
  fi
  hook_body >"$h" && chmod +x "$h"
  printf '%-40s 設置\n' "$name"
done
exit $rc_all
