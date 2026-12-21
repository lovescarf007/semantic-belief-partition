# -*- coding: utf-8 -*-
"""_preflight_latex.py — latex_paperA/ 的投稿前静态预检（本机无 pdflatex 时的替代）。

为什么需要
----------
本机（含 WSL）都没有 TeX 工具链，无法真编译，只能上传 Overleaf 才知道结果。
但**大多数会让 pdflatex 报错/出 ?? 的缺陷是静态可查的**，本脚本覆盖：

  1. \\input{X}          -> X.tex 是否存在
  2. \\includegraphics{X}-> 按 \\graphicspath 能否解析到 X.pdf / X.png
  3. \\bibliography{X}   -> X.bib 是否存在；\\bibliographystyle 是否给了
  4. \\graphicspath{{...}}-> 每个目录是否存在
  5. \\ref{X}            -> 是否有对应 \\label（区分"待人工落标"与"真悬空"）
  6. \\label 重复         -> LaTeX 会报 multiply-defined
  7. \\begin{env}/\\end{env} 配平
  8. 正文（非注释行）残留 CJK -> pdflatex 会炸
  9. `[TODO: ...]` 占位符 -> 编译能过，但 PDF 上会**原样印出** "[TODO: caption]"｜
     "[TODO: title]"｜"[TODO: author]"（**不算 ERROR，单独列 [TODO] 区**）

用法
----
    python code/_preflight_latex.py            # 默认扫 ../latex_paperA
    python code/_preflight_latex.py --dir <path>
退出码：0 = 无 ERROR（WARN / TODO 不算失败）；1 = 有 ERROR。
"""
from __future__ import annotations
import os
import re
import glob
import argparse
import collections

CJK = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
RE_INPUT = re.compile(r"\\input\{([^}]+)\}")
RE_INCL = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
RE_BIB = re.compile(r"\\bibliography\{([^}]+)\}")
RE_BSTYLE = re.compile(r"\\bibliographystyle\{([^}]+)\}")
RE_GPATH = re.compile(r"\\graphicspath\{((?:\{[^}]*\})+)\}")
RE_LABEL = re.compile(r"\\label\{([^}]+)\}")
RE_REF = re.compile(r"\\(?:ref|eqref|autoref)\{([^}]+)\}")
RE_BEG = re.compile(r"\\begin\{([^}]+)\}")
RE_END = re.compile(r"\\end\{([^}]+)\}")
RE_HINT = re.compile(r"%\s*\[md2tex\]\s*人工落标：把 \\label\{([^}]+)\}")
RE_TODO = re.compile(r"\[TODO[^\]]*\]")

# 已知"待人工落标"不算 ERROR（转换器只给提示、不生成 float）
KNOWN_PENDING_IS_WARN = True


def strip_comments(txt):
    return "\n".join(l for l in txt.split("\n") if not l.lstrip().startswith("%"))


def _auto_write_root():
    """定位「写作区根」= 含 latex_paperA/ 的那一层（见 md2tex_paperA.py 同款注释）。

    2026-10-01 同源修复：真源 <写作区>/02_正文与归档/code/ 走父目录（相对，搬家跟随）；
    归档 <写作区>/02_仿真工程/code_写作区/ 无正文树，上找后回退绝对锚点。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.dirname(here), here):
        if os.path.isdir(os.path.join(cand, "latex_paperA")):
            return cand
    cur = here
    for _ in range(4):
        cur = os.path.dirname(cur)
        if os.path.isdir(os.path.join(cur, "latex_paperA")):
            return cur
    return r"<WRITE_ROOT>\02_正文与归档"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(_auto_write_root(), "latex_paperA"))
    a = ap.parse_args()
    D = os.path.abspath(a.dir)

    errors, warns = [], []
    todos = []          # (rel, lineno, kind, snippet)
    files = sorted(glob.glob(os.path.join(D, "*.tex")))
    if not files:
        print("[ERROR] %s 下没有 .tex" % D)
        return 1

    gpaths, n_input = [], 0
    labels = collections.Counter()
    refs = collections.Counter()
    hints = set()
    n_incl = 0
    n_bib = 0

    for f in files:
        raw = open(f, encoding="utf-8").read()
        rel = os.path.relpath(f, D)
        body = strip_comments(raw)
        # ⚠️ 只在**非注释行**上找 graphicspath：A_08 的中文说明（会被转成 % 注释）
        # 里就原样引用了 `\graphicspath{{...}}` 字样，在 raw 上扫会产生假 ERROR。
        for m in RE_GPATH.finditer(body):
            for d in re.findall(r"\{([^}]*)\}", m.group(1)):
                gpaths.append(d.strip())
        for line in raw.split("\n"):
            st = line.strip()
            mh = RE_HINT.search(line)
            if mh:
                hints.add(mh.group(1))
                continue
            if st.startswith("%"):
                continue
            for m in RE_INPUT.finditer(line):
                n_input += 1
                if not os.path.isfile(os.path.join(D, m.group(1) + ".tex")):
                    errors.append("%s: \\input{%s} 缺 %s.tex" % (rel, m.group(1), m.group(1)))
            for m in RE_BIB.finditer(line):
                n_bib += 1
                if not os.path.isfile(os.path.join(D, m.group(1) + ".bib")):
                    errors.append("%s: \\bibliography{%s} 缺 %s.bib" % (rel, m.group(1), m.group(1)))
            for m in RE_LABEL.finditer(line):
                labels[m.group(1)] += 1
            for m in RE_REF.finditer(line):
                refs[m.group(1)] += 1
        body = strip_comments(raw)
        for m in RE_INCL.finditer(body):
            n_incl += 1
            name = m.group(1)
            cands = [os.path.join(D, g, name + ext) for g in (gpaths or [""])
                     for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps")]
            cands += [os.path.join(D, name + ext) for ext in (".pdf", ".png")]
            if not any(os.path.isfile(c) for c in cands):
                errors.append("%s: \\includegraphics{%s} 找不到文件（试过 %d 个路径）"
                              % (rel, name, len(cands)))
        # 环境配平
        bc = collections.Counter(RE_BEG.findall(body))
        ec = collections.Counter(RE_END.findall(body))
        for env in sorted(set(bc) | set(ec)):
            if bc[env] != ec[env]:
                errors.append("%s: \\begin{%s}x%d 与 \\end{%s}x%d 不配平"
                              % (rel, env, bc[env], env, ec[env]))
        # 正文 CJK
        for i, line in enumerate(raw.split("\n"), 1):
            if line.lstrip().startswith("%"):
                continue
            if CJK.search(line):
                warns.append("%s:%d 正文非注释行含 CJK: %s" % (rel, i, line.strip()[:80]))
        # TODO 占位符（编译能过，但会原样印在 PDF 上 ⇒ 单独归类，不参与退出码）
        for i, line in enumerate(raw.split("\n"), 1):
            if line.lstrip().startswith("%"):
                continue
            m = RE_TODO.search(line)
            if not m:
                continue
            if "\\caption" in line:
                kind = "表格/图 caption"
            elif re.search(r"\\author\b", line):
                kind = "封面：作者"
            elif re.search(r"\\(title|markboth)\b", line):
                kind = "封面：标题"
            elif re.search(r"abstract|IEEEkeywords|Index Terms", line, re.I):
                kind = "封面：摘要/关键词"
            else:
                kind = "其它占位"
            todos.append((rel, i, kind, m.group(0)))

    # 顶层结构：投稿域每个 sec*.tex 必须有 \section（2026-10-03 新增）
    # 背景：此前全稿 8 节只有 §V 有 \section，PDF 里 I./II./… 章标题**全部缺失**，
    # 且 \ref{sec:v2u4real} 之类会解析到上一章的章号（静态预检当时查不到这类问题）。
    sec_order = []
    for f in files:
        rel = os.path.relpath(f, D)
        if not re.match(r"sec0\d_", rel):
            continue
        titles = []
        for ln in open(f, encoding="utf-8"):
            st = ln.strip()
            if st.startswith("%"):
                continue
            m = re.match(r"^\\section\{(.*)\}$", st)
            if m:
                titles.append(m.group(1))
        if not titles:
            warns.append("%s 无 \\section ⇒ 本节在 PDF 里没有章标题，且 \\ref{sec:*} 会沿用上一章的章号" % rel)
        sec_order.extend(titles)

    # graphicspath 目录
    if not gpaths:
        warns.append("未声明 \\graphicspath（\\includegraphics 将按当前目录解析）")
    for g in gpaths:
        if not os.path.isdir(os.path.join(D, g)):
            errors.append("\\graphicspath 目录不存在: %s" % g)

    # 悬空引用 / 重复标签
    for r in sorted(refs):
        if r in labels:
            continue
        if r in hints:
            if KNOWN_PENDING_IS_WARN:
                warns.append("\\ref{%s} 待人工落标（转换器已留 %% [md2tex] 提示）x%d" % (r, refs[r]))
        else:
            errors.append("\\ref{%s} 真悬空：无 \\label 也无落标提示" % r)
    for l, c in sorted(labels.items()):
        if c > 1:
            errors.append("\\label{%s} 重复 %d 次（multiply-defined）" % (l, c))
    # 入口文件：主稿 main.tex，或补充材料 main_supp.tex（R3，2026-10-08）
    MAIN_NAME = "main.tex"
    if not os.path.isfile(os.path.join(D, MAIN_NAME)):
        for _cand in ("main_supp.tex", "main_*.tex"):
            _hits = sorted(glob.glob(os.path.join(D, _cand)))
            if _hits:
                MAIN_NAME = os.path.basename(_hits[0])
                break

    if not RE_BSTYLE.search(open(os.path.join(D, MAIN_NAME), encoding="utf-8").read()):
        warns.append("%s 未见 \\bibliographystyle" % MAIN_NAME)

    # ---- TODO 占位符：区分「投稿件内」与「内部稿」----
    main_p = os.path.join(D, MAIN_NAME)
    reach = set()
    if os.path.isfile(main_p):
        reach = {MAIN_NAME} | {m.group(1) + ".tex" for m in
                               RE_INPUT.finditer(strip_comments(
                                   open(main_p, encoding="utf-8").read()))}
    todo_in = [t for t in todos if t[0] in reach]
    todo_out = [t for t in todos if t[0] not in reach]
    by_file = collections.Counter(t[0] for t in todo_in)
    cover = [t for t in todo_in if t[2].startswith("封面")]

    print("=" * 68)
    print("预检目录: %s" % D)
    print("  .tex 文件 %d 个 | \\input %d | \\includegraphics %d | \\bibliography %d"
          % (len(files), n_input, n_incl, n_bib))
    print("  \\label %d 个（去重 %d）| \\ref 去重 %d | 待落标提示 %d"
          % (sum(labels.values()), len(labels), len(refs), len(hints)))
    print("  投稿正文 \\section %d 个：%s"
          % (len(sec_order), " | ".join("%s. %s" % (i, t) for i, t in enumerate(sec_order, 1))))
    print("=" * 68)
    if errors:
        print("\n[ERROR] %d 条（会直接让 pdflatex 报错或出 ??）：" % len(errors))
        for e in errors:
            print("  ✗ " + e)
    else:
        print("\n[ERROR] 无 ✅")
    if warns:
        print("\n[WARN] %d 条（不一定报错，投稿前应确认）：" % len(warns))
        for w in warns:
            print("  ! " + w)
    if todos:
        print("\n[TODO] %d 条占位符（编译**能过**，但 PDF 上会原样印出 \"[TODO: ...]\"）："
              % len(todos))
        print("  投稿件内 %d 条 / 内部稿（不进 main.tex）%d 条"
              % (len(todo_in), len(todo_out)))
        for f, c in sorted(by_file.items(), key=lambda x: -x[1]):
            print("    %3d  %s" % (c, f))
        if cover:
            print("  ⚠️ 封面级占位（最优先，读者第一眼就看到）：")
            for rel, ln, kind, tok in cover:
                print("    %s:%d  %s  %s" % (rel, ln, kind, tok))
        print("  → 表格/图 caption 需**人工写英文**（md2tex 不自造 caption，用 <!-- label: X | caption: ... --> 锚点注入）；"
              "封面 title/abstract/keywords 已于 2026-10-03 由 md2tex 自动注入"
              "（title←A_01「主推」行，author←code/paperA_author.txt / paperB_author.txt），"
              "此处若仍报封面项，说明 author 尚未填或注入失败。")
    print("\n结论：%s" % ("❌ 有 ERROR，先修再上传 Overleaf" if errors
                          else "✅ 静态预检通过（仍需 Overleaf 实编译确认）"))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
