#!/usr/bin/env python3
"""論文が \\cite する bib エントリを一次情報源で裏取りする。

paper_check.py と分けてあるのは、こちらが network に出るからである。保存フック
のような毎回走る場所には置かない（遅く、落ちる）。投稿前に手で走らせる。

  usage: bib_check.py <project-dir> [<project-dir> ...]

見るもの
  存在     \\cite しているキーが bib にあるか（複数ファイルでの重複定義も）
  DOI      Crossref で題目・年・頁が bib と一致するか
  解決     Crossref に無い DOI（JaLC 等）は doi.org が解決するか
  URL      note/url のリンクが生きているか

Crossref に無いこと自体は誤りではない。JSSST コンピュータソフトウェアは JaLC
登録なので Crossref は 404 を返す（2026-08-05 実測）。そこで DOI 解決に落とす。
"""
import difflib
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# Crossref は連絡先つきの User-Agent を送ると優先キューに回す（polite pool）。
# ただし連絡先は各利用者のものであって、ソースに焼き込むものではない
# （公開リポジトリでは個人のアドレスがそのまま晒される）。環境変数で渡す。
_MAILTO = os.environ.get("PAPER_CHECK_MAILTO", "")
UA = {"User-Agent": "paper-check/1.0" + (f" (mailto:{_MAILTO})" if _MAILTO else "")}

# 共有 .bib の置き場。既定はこの環境のもの。PAPER_CHECK_BIB_DIRS に
# コロン区切りで渡せば上書きできる。
BIB_DIRS = [os.path.expanduser(p) for p in
            os.environ.get("PAPER_CHECK_BIB_DIRS", "~/dev/overleaf/BibTeX").split(":")
            if p]


def entry_bodies(paths):
    """key -> [(bib ファイル名, 本文)]。波括弧の対応で切り出す。"""
    out = {}
    for p in paths:
        s = open(p, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", s):
            i, depth = m.start(), 0
            for j in range(i, len(s)):
                if s[j] == "{":
                    depth += 1
                elif s[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
            out.setdefault(m.group(2), []).append((os.path.basename(p), s[i:j + 1]))
    return out


def field(body, name):
    m = re.search(r"(?im)^\s*%s\s*=\s*[{\"]" % name, body)
    if not m:
        return None
    i = m.end() - 1
    if body[i] == "{":
        depth = 0
        for j in range(i, len(body)):
            if body[j] == "{":
                depth += 1
            elif body[j] == "}":
                depth -= 1
                if depth == 0:
                    return " ".join(body[i + 1:j].split())
    else:
        j = body.index('"', i + 1)
        return " ".join(body[i + 1:j].split())
    return None


def norm_title(t):
    t = re.sub(r"\\[a-zA-Z]+", "", t or "")
    return re.sub(r"[^a-z0-9 ]", "", t.lower().replace("{", "").replace("}", "")).strip()


def norm_pages(p):
    """ACM の 118:1--118:31 と Crossref の 1-31 を同じものとして扱う。"""
    if not p:
        return None
    p = p.replace("–", "-").replace("--", "-")
    p = re.sub(r"\b\d+:", "", p)          # 論文番号の接頭辞を落とす
    return p.strip()


def crossref(doi):
    req = urllib.request.Request(
        "https://api.crossref.org/works/" + urllib.parse.quote(doi), headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)["message"]


def resolves(url, method="HEAD"):
    req = urllib.request.Request(url, method=method, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.url
    except urllib.error.HTTPError as e:
        return e.code, url
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def cited_keys(projdirs):
    """\\cite するキーを集める。ただし **同じファイルの中で
    \\begin{thebibliography} が \\bibitem として定義しているキーは除く**。

    2026-08-23: bib を使わず \\begin{thebibliography} に文献を埋め込んだ原稿があり、
    その \\cite を毎回「bib に無い」と報告していた（誤検出）。bib に無いのが
    正常なので、原稿側に直すものはない。"""
    keys = {}
    for d in projdirs:
        for p in glob.glob(os.path.join(d, "*.tex")):
            if os.path.islink(p):
                continue
            t = re.sub(r"(?m)^%.*$", "", open(p, encoding="utf-8", errors="replace").read())
            embedded = {m.group(1).strip() for m
                        in re.finditer(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", t)}
            for m in re.finditer(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\s*\{([^}]*)\}", t):
                for k in m.group(1).split(","):
                    k = k.strip()
                    if k and k not in embedded:
                        keys.setdefault(k, set()).add(os.path.basename(d))
    return keys


def main():
    projdirs = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("-")]
    if not projdirs:
        print(__doc__)
        return 2
    bibs = set()
    for d in projdirs + BIB_DIRS:
        for x in glob.glob(os.path.join(d, "*.bib")):
            bibs.add(os.path.realpath(x))
    ents = entry_bodies(sorted(bibs))
    keys = cited_keys(projdirs)
    print(f"引用キー {len(keys)} 件 / bib ファイル {len(bibs)} 個")

    bad = 0
    for k in sorted(keys):
        hits = ents.get(k)
        if not hits:
            print(f"  NG  {k:22} bib に無い")
            bad += 1
            continue
        srcs = sorted({f for f, _ in hits})
        body = hits[0][1]
        notes = []
        if len(srcs) > 1:
            notes.append("重複定義: " + ", ".join(srcs))
        doi = field(body, "doi")
        title, year, pages = (field(body, x) for x in ("title", "year", "pages"))
        if doi:
            try:
                m = crossref(doi)
                sim = difflib.SequenceMatcher(
                    None, norm_title((m.get("title") or [""])[0]), norm_title(title)).ratio()
                cy = None
                for f in ("published-print", "published-online", "issued", "created"):
                    if m.get(f, {}).get("date-parts"):
                        cy = m[f]["date-parts"][0][0]
                        break
                if sim < 0.90:
                    notes.append(f"題目が一致しない({sim:.2f}): CR「{(m.get('title') or [''])[0][:60]}」")
                if year and cy and str(cy) != str(year):
                    notes.append(f"年 bib={year} / 刊行={cy}")
                if pages and m.get("page") and norm_pages(m["page"]) != norm_pages(pages):
                    notes.append(f"頁 bib={pages} / CR={m['page']}")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    st, url = resolves("https://doi.org/" + doi)
                    if st and st < 400:
                        notes.append(f"Crossref 外だが DOI は解決 → {url[:60]}")
                    else:
                        notes.append(f"DOI が解決しない({st})")
                else:
                    notes.append(f"Crossref エラー {e.code}")
            except Exception as e:
                notes.append(f"Crossref 引けず: {type(e).__name__}")
            time.sleep(0.4)
        else:
            notes.append("DOI なし")
        urls = re.findall(r"\\url\{([^}]*)\}", body)
        if field(body, "url"):
            urls.append(field(body, "url"))
        for u in urls:
            if doi and doi.lower() in u.lower():
                continue          # DOI そのものを指す URL は Crossref で確認済み
            st, _ = resolves(u, "GET")
            if st in (401, 403, 429):
                # 出版社が自動アクセスを弾いているだけ。リンク切れとは違う
                notes.append(f"アクセス制限で判定不能 {u[:40]} ({st})")
            elif not st or st >= 400:
                notes.append(f"リンク切れ {u[:50]} ({st})")
        hard = [n for n in notes if n.startswith(("bib に無い", "題目", "年 ", "頁 ", "DOI が解決しない", "リンク切れ", "重複定義"))]
        bad += bool(hard)
        mark = "NG " if hard else "OK "
        print(f"  {mark} {k:22} {'; '.join(notes) if notes else 'title/year/pages 一致'}")
    print(f"--- 要確認 {bad} 件 / {len(keys)} 件 ---")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
