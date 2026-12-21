#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""md2tex_paperB.py -- 论文 B（IEEE T-ASE）的 Markdown -> LaTeX 转换器。

同源移植自 md2tex_paperA.py（2026-12-18 建）。转换规则逐条一致：
  1. ```latex 围栏块   -> 原样输出（投稿正文主体）
  2. Markdown 表格     -> LaTeX tabular（booktabs 风格）
  3. `>` 引用块 / 中文 -> LaTeX 注释（不进正文）

论文 B 与 A 的差异（本文件另加）：
  * 章文件命名 B_01..B_09（没有 A 的 A_10/A_11/A_12）；
  * 图用一行式锚点 `<!-- fig: xxx.png | caption: ... -->`（paperA 没有，
    它直接把 figure 环境写进 latex 块）-> 转成完整 figure 环境；
  * 表格说明行 `*Table VI. ...*` -> 注释（保住题注信息，不丢）；
  * 表列的 style 统一用 `\centering` + `\footnotesize`；
  * `git diff` 对比 不再依赖 R3 分流（论文 B 无篇幅压缩路线），
    `--mode` 只保留 all/main 两档（main == all，去掉不 \input 的内部文件）。

用法：
    python md2tex_paperB.py                     # -> ../latex_paperB/
    python md2tex_paperB.py --out <dir>
    python md2tex_paperB.py --no-width          # 跳过量宽（本机无 pdflatex 时快）
"""
from __future__ import annotations

import argparse
import datetime
import glob
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _auto_write_root():
    """定位「写作区根」= 同时含 小论文正文/ 与 latex_paperA/ 的那一层。"""
    here = HERE
    for cand in (os.path.dirname(here), here):
        if os.path.isdir(os.path.join(cand, "小论文正文")):
            return cand
    cur = here
    for _ in range(4):
        cur = os.path.dirname(cur)
        if os.path.isdir(os.path.join(cur, "小论文正文")):
            return cur
    return r"<WRITE_ROOT>\02_正文与归档"


WRITE_ROOT = _auto_write_root()
SRC_DIR = os.path.join(WRITE_ROOT, "小论文正文", "论文B_第四章")
OUT_DEFAULT = os.path.join(WRITE_ROOT, "latex_paperB")

# 图源：论文 B 的 fig7/8/9 在 02_论文B_TASE/_产物/s2_campaign/figures/
FIG_SRC = r"<PROJECT_ROOT>\_产物\s2_campaign\figures"

# bib：复用写作区的 references.bib（与论文 A 同一份，投稿前各自清理）
BIB_CANDIDATES = [
    os.path.join(HERE, "..", "..", "03_图表与参考文献", "参考文献", "references.bib"),
    os.path.join(HERE, "..", "参考文献", "references.bib"),
]

# md 文件 -> (tex 名, 是否进投稿正文/是否 \input)
FILES = [
    ("B_01_标题_摘要_引言.md",            "sec01_intro",         True),
    ("B_02_Related_Work.md",              "sec02_related",       True),
    ("B_03_问题定义.md",                  "sec03_problem",       True),
    ("B_04_方法.md",                      "sec04_method",        True),
    ("B_05_收敛性分析.md",                "sec05_theory",        True),
    ("B_06_实验.md",                      "sec06_experiments",   True),
    ("B_07_讨论与结论.md",                "sec07_conclusion",    True),
    ("B_09_附录_Theorem1_2完整证明.md",   "appA_proof",          True),
    ("B_08_附录_公式图表审稿人.md",       "appB_internal",       False),
]

APPENDIX_LEAD = "appA_proof"

LATEX_SPECIALS = {
    "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_",
    "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}

CJK = re.compile(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]')

RE_SKIP_TABLE = re.compile(r"<!--\s*md2tex:\s*skip-table\s*-->")
# 锚点：<!-- fig: name.png | caption: ... -->
RE_FIG = re.compile(r"<!--\s*fig:\s*([^\s|]+)\s*(?:\|\s*caption:\s*(.+?))?\s*-->")
# 锚点：<!-- label: tab:X | caption: ... -->
RE_LABEL = re.compile(r"<!--\s*label:\s*([A-Za-z0-9:_\-]+)\s*(?:\|\s*caption:\s*(.+?))?\s*-->")

# 常见非 ASCII -> pdflatex 可编译
UNICODE_MAP = {
    "±": r"$\pm$", "×": r"$\times$", "÷": r"$\div$",
    "≈": r"$\approx$", "≠": r"$\neq$", "≤": r"$\le$", "≥": r"$\ge$",
    "→": r"$\rightarrow$", "←": r"$\leftarrow$", "⇒": r"$\Rightarrow$",
    "↑": r"$\uparrow$", "↓": r"$\downarrow$", "↔": r"$\leftrightarrow$",
    "∞": r"$\infty$", "√": r"$\sqrt{}$",
    "α": r"$\alpha$", "β": r"$\beta$", "γ": r"$\gamma$", "δ": r"$\delta$",
    "ε": r"$\varepsilon$", "θ": r"$\theta$", "λ": r"$\lambda$", "μ": r"$\mu$",
    "σ": r"$\sigma$", "τ": r"$\tau$", "η": r"$\eta$",
    "Δ": r"$\Delta$", "Σ": r"$\Sigma$", "Ω": r"$\Omega$", "Φ": r"$\Phi$",
    "–": "--", "—": "---", "−": "$-$",
    "“": "``", "”": "''", "‘": "`", "’": "'",
    "•": r"\item ", "·": r"$\cdot$",
}


def _esc(s):
    return "".join(LATEX_SPECIALS.get(c, c) for c in s)


_MD_ESCAPES = {r"\_": "_", r"\|": "|", r"\*": "*", r"\#": "#",
               r"\[": "[", r"\]": "]", r"\\": "\\\\"}


def esc_keep_math(s):
    """Markdown 单元格 -> 安全 LaTeX（与 md2tex_paperA.py 同款）。"""
    for k, v in _MD_ESCAPES.items():
        s = s.replace(k, v)
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: r"\textbf{%s}" % m.group(1), s)
    parts = re.split(r"(\$[^$]*\$)", s)
    out = []
    for p in parts:
        if p.startswith("$") and p.endswith("$") and len(p) > 1:
            out.append(p)
            continue
        for k, v in UNICODE_MAP.items():
            p = p.replace(k, v)

        def _prot(m):
            t = (m.group(0).replace("\\", "\x02").replace("{", "\x03")
                 .replace("}", "\x04"))
            return "\x01" + t + "\x01"

        p = re.sub(r"\\[A-Za-z]+\{[^{}]*\}|\\[A-Za-z]+|\\.", _prot, p)
        p = "".join(LATEX_SPECIALS.get(c, c) for c in p)
        p = (p.replace("\x01", "").replace("\x02", "\\")
              .replace("\x03", "{").replace("\x04", "}"))
        out.append(p)
    return "".join(out)


RE_BACKTICK = re.compile(r"`([^`]+)`")


def cell_tex(c):
    s = RE_BACKTICK.sub(lambda m: r"\texttt{%s}" % m.group(1), esc_keep_math(c))
    return "{}" + s if s.startswith("[") else s


def cap_tex(c):
    """caption 走纯文本转义（Unicode 数学符号 -> $...$，\_ -> \_）。

    锚点里的 caption 是英文 Markdown（可能有 ± — − 等 Unicode），不能直接塞进
    LaTeX caption，否则 pdflatex 报 "Missing $ inserted"（B_06 tab:III 的
    "sigma_s=0" 与 ± 就踩过）。这里复用 esc_keep_math：数学段原样透传，
    其余做 Unicode 映射 + 特殊字符转义。
    """
    return esc_keep_math(c)


def md_table_to_tex(lines, label=None, caption=None):
    rows = []
    for ln in lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) < 2:
        return ["% [md2tex] 表格行数不足，跳过"] + ["% " + l for l in lines]
    header, aligns = rows[0], rows[1]
    ncol = len(header)

    def colspec(a):
        a = a.strip()
        if a.startswith(":") and a.endswith(":"):
            return "c"
        if a.endswith(":"):
            return "r"
        return "l"

    spec = "".join(colspec(a) for a in aligns[:ncol]) or "c" * ncol
    # 论文 B 的 Markdown 表一律按「双栏跨栏 table*」出：本稿 8-9 列的宽表居多，
    # 单栏 \columnwidth 放不下（实测 tab:III 449pt vs 252pt）。统一 table* 后
    # 不再依赖「量宽回填」猜档位，也避免 table/table* 两套锚点在量宽里打架。
    out = [r"\begin{table*}[t]", r"\centering", r"\footnotesize"]
    # Table I 等由作者在 latex 块里手写的表不走这里（sec02 的 tab:diff 是手写
    # \begin{table}[t]），另有 apply_table_widths 可回填；md 表一律 table*。
    out.append(r"\caption{%s}" % cap_tex(caption) if caption else r"\caption{[TODO: caption]}")
    if label:
        out.append(r"\label{%s}" % label)
    out += [r"\begin{tabular}{%s}" % spec, r"\toprule"]
    hdr_line = " & ".join(cell_tex(c) for c in header) + r" \\"
    out.append("% " + hdr_line if any(CJK.search(c) for c in header) else hdr_line)
    out.append(r"\midrule")
    for r in rows[2:]:
        r = (r + [""] * ncol)[:ncol]
        line = " & ".join(cell_tex(c) for c in r) + r" \\"
        out.append("% " + line if any(CJK.search(c) for c in r) else line)
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table*}"]
    return out


def fig_env(figname, caption):
    """一行锚点 -> 完整 figure 环境（\\columnwidth 单栏）。

    \\includegraphics 必须**不带扩展名**：带 `.png` 时 pdflatex 只在
    \\graphicspath 里原样找该文件名，若目录只有 pdf 版本就会报找不到文件
    （paperA 的预检脚本据此判 ERROR）。不带扩展名则由 graphicx 按
    pdf/png/jpg 优先序自动挑。
    """
    stem = re.sub(r"\.[A-Za-z]+$", "", figname)
    out = [r"\begin{figure}[t]", r"\centering",
           r"\includegraphics[width=\columnwidth]{%s}" % stem]
    out.append(r"\caption{%s}" % cap_tex(caption) if caption else r"\caption{[TODO: caption]}")
    out.append(r"\label{fig:%s}" % stem)
    out.append(r"\end{figure}")
    return out


def convert_md(src):
    """返回 (tex 正文, 统计)。"""
    lines = src.split("\n")
    out = []
    stats = {"latex_blocks": 0, "tables": 0, "notes": 0, "labels": 0,
             "figs": 0, "tables_skipped": 0}
    pending_label = None
    pending_caption = None
    i, n = 0, len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()

        # 1) ```latex 围栏块
        if s.startswith("```latex"):
            stats["latex_blocks"] += 1
            pending_label, pending_caption = None, None
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                raw = lines[i]
                st = raw.strip()
                if st.startswith(">"):
                    stats["notes"] += 1
                    out.append("% " + st.lstrip(">").strip())
                elif CJK.search(st) and not st.startswith("%"):
                    out.append("% " + st)
                else:
                    out.append(raw)
                i += 1
            i += 1
            continue
        if s.startswith("```"):
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                out.append("% [code] " + lines[i] if lines[i].strip() else "%")
                i += 1
            i += 1
            continue

        # 2) 图锚点（一行式）
        mf = RE_FIG.search(ln)
        if mf:
            fname, cap = mf.group(1), (mf.group(2) or "").strip() or None
            stats["figs"] += 1
            out += fig_env(fname, cap)
            pending_label, pending_caption = None, None
            i += 1
            continue

        # 3) Markdown 表格
        if s.startswith("|") and i + 1 < n and \
                re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            blk = [ln, lines[i + 1]]
            j = i + 2
            while j < n and lines[j].strip().startswith("|"):
                blk.append(lines[j])
                j += 1
            ctx = "\n".join(lines[max(0, i - 3):i])
            # 抑制标记既可写在表前，也可写在紧邻表后的 3 行内（B_06 Table VI 用后置）
            ctx += "\n" + "\n".join(lines[j:min(len(lines), j + 3)])
            if RE_SKIP_TABLE.search(ctx):
                stats["tables_skipped"] += 1
                out.append("% [md2tex] 该 Markdown 表被 `md2tex:skip-table` 显式抑制，不进 LaTeX")
                out += ["% " + b.strip() for b in blk]
                pending_label, pending_caption = None, None
                i = j
                continue
            stats["tables"] += 1
            if pending_label:
                out.append("%% ---- Markdown 表格 -> tabular（caption/label 由锚点注入：%s）----"
                           % pending_label)
            else:
                out.append("% ---- Markdown 表格 -> tabular（caption/label 需人工补）----")
            out += md_table_to_tex(blk, label=pending_label, caption=pending_caption)
            if pending_label:
                stats["labels_injected"] = stats.get("labels_injected", 0) + 1
            pending_label, pending_caption = None, None
            i = j
            continue

        # 4) label 锚点
        m = RE_LABEL.search(ln)
        if m:
            lab, cap = m.group(1), (m.group(2) or "").strip() or None
            stats["labels"] += 1
            if cap:
                pending_label, pending_caption = lab, cap
                # ★ 锚点之后 3 行内若确实没有 md 表格（其后是正文/说明/分隔线），
                #   该锚点是「裸标签」= 只是声明 Table 编号用，后面没有表可挂。
                #   这种不能 pending 到后面某张别的表（否则会张冠李戴把 A 的
                #   caption 安到 B 的表上）—— 直接落成注释提示，交给人工。
                # 向后找 md 表格起始行（允许中间夹 1-3 行说明）；只要先遇到表格
                # 且中间没有别的锚点/围栏，就算有效。
                blk_ahead = False
                for k in range(i + 1, min(n, i + 6)):
                    st_k = lines[k].strip()
                    if st_k.startswith("|"):
                        blk_ahead = True
                        break
                    if st_k.startswith("```") or "<!-- label:" in st_k:
                        break
                if not blk_ahead:
                    out.append("%% [md2tex] 锚点 label: %s 之后 5 行内没有 md 表格 ——"
                               " 裸标签（不落 caption）；如需落标请把锚点紧贴表格" % lab)
                    pending_label, pending_caption = None, None
                    i += 1
                    continue
            else:
                out.append("%% [md2tex] 人工落标：把 \\label{%s} 放进紧邻的 table/figure 环境内" % lab)
            i += 1
            continue

        # 5) `>` 引用块 = 撰写说明 -> 注释
        if s.startswith(">"):
            stats["notes"] += 1
            body = s.lstrip(">").strip()
            out.append(("% " + body) if body else "%")
            i += 1
            continue

        # 6) Markdown 标题 -> 注释（★ 2026-12-21：若紧随其后的第一个 ```latex 块
        #   里已经写了 \section/\subsection，则不再把标题落成注释——否则 md 标题
        #   与真节标题重复，且 `# ====` 注释会和 \subsection 撞在一起）
        if s.startswith("#"):
            h = s.lstrip("#").strip()
            # 向后看第一个 latex 围栏块
            nxt_sub = False
            for k in range(i + 1, min(n, i + 12)):
                st_k = lines[k].strip()
                if st_k.startswith("```latex"):
                    for j in range(k + 1, min(n, k + 40)):
                        sj = lines[j].strip()
                        if sj.startswith("```"):
                            break
                        if sj.startswith("\\subsection{") or sj.startswith("\\section{"):
                            nxt_sub = True
                            break
                    break
                if st_k.startswith("#"):
                    break
            if nxt_sub:
                out.append("% ==== " + h + " ==== (\\subsection 由下文 latex 块给出)")
            else:
                out.append("% ==== " + h + " ====")
            i += 1
            continue

        # 7) 其余普通行 -> 注释
        if s:
            out.append("% " + s)
        i += 1

    # 后处理：提示行去重（若同文件已真落标）
    hint_re = re.compile(r"^%\s*\[md2tex\]\s*人工落标：把 \\label\{([^}]+)\}")
    non_hint = [ln for ln in out if not hint_re.match(ln)]
    placed = set(re.findall(r"\\label\{([^}]+)\}", "\n".join(non_hint)))
    if placed:
        kept = []
        for ln in out:
            mm = hint_re.match(ln)
            if mm and mm.group(1) in placed:
                stats["labels_done"] = stats.get("labels_done", 0) + 1
                continue
            kept.append(ln)
        out = kept
    return "\n".join(out), stats


MAIN_TMPL = r"""%% !TeX program = pdflatex
%% 论文 B（IEEE T-ASE）-- 由 md2tex_paperB.py 生成的骨架
%% 生成时间：__STAMP__
%%
%% 目录自包含：figures/（fig7/8/9）与 references.bib 已拷入，整包上传即可编译。
\documentclass[journal]{IEEEtran}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{multirow}
\usepackage{array}
\usepackage{longtable}
\usepackage{algorithm}
\usepackage{algorithmic}
\usepackage[colorlinks=true,citecolor=blue,linkcolor=black,urlcolor=blue]{hyperref}

\newtheorem{definition}{Definition}
\newtheorem{proposition}{Proposition}
\newtheorem{theorem}{Theorem}
\newtheorem{lemma}{Lemma}
\newtheorem{corollary}{Corollary}
\newtheorem{assumption}{Assumption}
\newtheorem{remark}{Remark}
\newenvironment{proof}[1][Proof]{\par\noindent{\itshape #1: }}{\hspace*{\fill}\nobreakspace$\square$\par}

\graphicspath{{figures/}}

\begin{document}

__TITLE__
__AUTHOR__

\maketitle

__FRONT__

__INPUTS__

\bibliographystyle{IEEEtran}
\bibliography{references}

\end{document}
"""


def materialize_assets(outdir):
    """把 figures/ 与 references.bib 拷进 outdir。"""
    fdst = os.path.join(outdir, "figures")
    os.makedirs(fdst, exist_ok=True)
    n = 0
    if os.path.isdir(FIG_SRC):
        for pat in ("*.png", "*.pdf"):
            for src in sorted(glob.glob(os.path.join(FIG_SRC, pat))):
                base = os.path.basename(src)
                if "backup" in base.lower():
                    continue
                shutil.copy2(src, os.path.join(fdst, base))
                n += 1
    nb = 0
    dst_bib = os.path.join(outdir, "references.bib")
    # 不覆盖：outdir 里的 references.bib 是"论文 B 专属版"（paperA 的那些条目 +
    # 论文 B 补的 10 条 TODO-verify 条目）。无条件 copy2 会把 B 自己的补充冲掉
    # （2026-12-18 实测：追加的 10 条在 md2tex 重跑后消失 -> bibtex undefined）。
    if os.path.isfile(dst_bib):
        print("[assets] 保留 outdir 现有 references.bib（不覆盖）")
        nb = 1
    else:
        for c in BIB_CANDIDATES:
            if os.path.isfile(c):
                shutil.copy2(c, dst_bib)
                nb = 1
                break
    print("[assets] figures/ %d 文件 + references.bib %d -> %s" % (n, nb, outdir))
    return n, nb


def extract_title(src_dir):
    p = os.path.join(src_dir, "B_01_标题_摘要_引言.md")
    try:
        txt = open(p, encoding="utf-8").read()
    except OSError:
        return None
    # 取编号 1 的标题（第一行 1. **...**）
    m = re.search(r"^1\.\s*\*\*(.+?)\*\*", txt, re.M)
    if m:
        return m.group(1).strip()
    return None


def load_author(script_dir):
    for fn in ("paperB_author.txt", "paperA_author.txt"):
        p = os.path.join(script_dir, fn)
        try:
            s = open(p, encoding="utf-8").read().strip()
        except OSError:
            continue
        s = "\n".join(ln for ln in s.splitlines()
                      if not ln.lstrip().startswith("%")).strip()
        if s:
            return s
    return None


def extract_terms(src_dir):
    """从 B_01 里抓 Index Terms 行（`**Index Terms**（6 个）：`...`）。"""
    p = os.path.join(src_dir, "B_01_标题_摘要_引言.md")
    try:
        txt = open(p, encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"Index Terms[^\n:]*[:：]\s*`([^`]+)`", txt)
    return m.group(1).strip() if m else None


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
         "XI", "XII", "XIII", "XIV", "XV", "XVI"]


def renumber_tables(texts):
    """按 **投稿件里 table 环境的真实出现顺序** 把 \\label{tab:...} 与正文的
    "Table N" 对齐到 PDF 实际编号。

    为什么需要：md 里的表号（Table III/IV/...）是写作时的叙述编号，LaTeX 是
    按 \\begin{table*} 出现顺序自动编号的；表一多两套编号必然错位（论文 B 实测
    7 张表全错位）。这里只处理 tab: 前缀的 label，figure 的 fig: 编号不动
    （md 中按图出现顺序编号本来就是对的）。
    """
    BS = "\\"
    order = []          # [(texname, label, caption_head)]
    for texname, (tex, st, fname, in_sub) in texts.items():
        if not in_sub:
            continue
        for m in re.finditer(re.escape(BS) + r"label\{(tab:[^}]+)\}", tex):
            lb = m.group(1)
            tail = tex[:m.start()]
            cpos = tail.rfind(BS + "caption{")
            head = ""
            if cpos >= 0:
                head = tex[cpos + len(BS) + len("caption{"):][:120].split("}")[0]
            order.append((texname, lb, head))

    if len(order) <= 1:
        return 0
    # 真实编号 = 该 label 在第几张表（去重后按首次出现）
    seen, real = {}, []
    for _, lb, _p in order:
        if lb not in seen:
            seen[lb] = len(real)
            real.append(lb)

    # 目标：把 "Table X" 映射到真号。先取每张表「原来的表号」= label 自带的数字
    # （如 tab:III -> III ; tab:numbering / tab:proofmap / tab:diff 非数字 -> 不映射）
    def to_roman(idx):
        return ROMAN[idx] if idx < len(ROMAN) else str(idx + 1)

    old2new = {}
    for idx, lb in enumerate(real):
        suffix = lb.split(":", 1)[1]
        if suffix in ROMAN:   # 只处理罗马数字本位的表号
            old2new[suffix] = to_roman(idx)

    # 1) label 重命名（带 @ 占位，避免连锁）
    for texname, lb, _p in order:
        suffix = lb.split(":", 1)[1]
        if suffix in old2new:
            tex, st, fname, in_sub = texts[texname]
            tex = tex.replace(BS + "label{tab:%s}" % suffix,
                              BS + "label{tab:@%s@}" % old2new[suffix])
            texts[texname] = (tex, st, fname, in_sub)
    for texname, (tex, st, fname, in_sub) in list(texts.items()):
        if "@" in tex:
            tex = re.sub(r"tab:@([IVX]+)@", r"tab:\1", tex)
            texts[texname] = (tex, st, fname, in_sub)

    # 2) 正文 "Table X" -> "Table~<新号>"（只改投稿件；~ 和空格两种写法都认）
    #    2026-12-21：旧实现一趟就地替换，映射含链（VI→VII 而 VII→VIII）时
    #    前一次替换的结果会被后一次再替换，正文里手写的"旧号"全错位。
    #    改为「先全扫一遍记下 (区间, 新号)，再从右往左一次性回填」。
    if not old2new:
        return 0
    pat = re.compile(r"Table[~ ]([XVI]+)\b")

    changed = 0
    for texname, (tex, st, fname, in_sub) in list(texts.items()):
        if not in_sub:
            continue
        hits = []
        for m in pat.finditer(tex):
            n = old2new.get(m.group(1))
            if n and n != m.group(1):
                hits.append((m.start(), m.end(), "Table~" + n))
        for a, b, rep in reversed(hits):
            tex = tex[:a] + rep + tex[b:]
        changed += len(hits)
        texts[texname] = (tex, st, fname, in_sub)
    return changed


def build_sources(outdir, mode, measure=True):
    os.makedirs(outdir, exist_ok=True)
    inputs = []
    grand = {"latex_blocks": 0, "tables": 0, "notes": 0, "labels": 0, "figs": 0}
    written = []
    texts = {}
    for fname, texname, in_submission in FILES:
        p = os.path.join(SRC_DIR, fname)
        if not os.path.exists(p):
            print("[skip] 缺文件", fname)
            continue
        raw = open(p, encoding="utf-8").read()
        tex, st = convert_md(raw)
        texts[texname] = (tex, st, fname, in_submission)

    n_moved = renumber_tables(texts)
    if n_moved:
        print("[tables] 表号按真实出现顺序对齐：改写 Table N 引用 %d 处" % n_moved)

    # 量宽 -> 回填（无 pdflatex 则原样单栏）
    plan = {}   # 统一 table* 后不再量宽（见 md_table_to_tex 注释）

    for texname, (tex, st, fname, in_submission) in texts.items():
        tex = apply_table_widths(tex, plan.get(texname, {}))
        header = "%% ===== 投稿正文 =====\n" if in_submission \
            else "%% ===== 内部参考（不 \\input 进投稿件）=====\n"
        dst = os.path.join(outdir, texname + ".tex")
        open(dst, "w", encoding="utf-8", newline="\n").write(header + tex + "\n")
        tag = "" if in_submission else "  (内部)"
        print("[ok] %-44s -> %s.tex%s  latex块=%d 表=%d 图=%d 锚点=%d"
              % (fname, texname, tag, st["latex_blocks"], st["tables"],
                 st.get("figs", 0), st["labels"]))
        written.append(texname)
        if in_submission:
            if texname == APPENDIX_LEAD:
                inputs.append(r"\appendices")
            inputs.append(r"\input{" + texname + "}")
        for k in grand:
            grand[k] += st.get(k, 0)
    return inputs, grand, written



# ---------------------------------------------------------------------------
# 宽表自适应（同源 md2tex_paperA.py 的 fit_table_widths，2026-12-18）
#   Markdown 表按单栏 table + \footnotesize 渲染；含 6+ 列的宽表在 IEEEtran
#   双栏会冲出 \columnwidth（实测 sec06 有 197pt 溢出）。
#   w <= \columnwidth -> 原样；<= \textwidth -> table*；> \textwidth -> table* + resizebox。
# ---------------------------------------------------------------------------
def _instrument_table_widths(t):
    """给每个 table 环境里的 tabular 套 \\setbox 量宽并 typeout 打点。

    只对 table（不是 figure）打点：figure 里的 tabular 不存在；若误把
    figure 的 \includegraphics 也包进 lrbox 会污染宽度读数。
    """
    BS = "\\"
    opens = [m.start() for m in re.finditer(re.escape(BS + "begin{tabular}"), t)]
    if not opens:
        return t
    pieces, last = [], 0
    for o in opens:
        e = t.find(BS + "end{tabular}", o)
        if e < 0:
            continue
        e_end = e + len(BS + "end{tabular}")
        # 只对 table 环境里的 tabular 打点（figure 里的 includegraphics 不参与量宽）
        seg_before = t[max(0, o - 4000):o]
        # 注意：第一趟 convert_md 后模板仍是 `\begin{table}[t]`（还没被
        # apply_table_widths 改成 table*），但量宽稿是在已回填的 tex 上做的
        # （sec06 的 tab:III 已经是 `\begin{table*}[t]`）⇒ 两种都要认。
        bl = max(seg_before.rfind(BS + "begin{table}"),
                 seg_before.rfind(BS + "begin{table*}"))
        el = max(seg_before.rfind(BS + "end{table}"),
                 seg_before.rfind(BS + "end{table*}"))
        if bl < 0 or el > bl:
            continue
        seg = t[last:o]
        # 只认「table 块内」的 \label —— 用最近的一个 \begin{table(*) 到 tabular
        # 之间来找（跨 table 边界找会误抓上一张表的 label）。
        lab = None
        blk = seg.replace(BS + "begin{table*}", BS + "begin{table}")
        ib = blk.rfind(BS + "begin{table}")
        if ib >= 0:
            tail = blk[ib:]
            ls = [x for x in re.findall(re.escape(BS + "label{") + r"([^}]+)\}", tail)
                  if x.startswith("tab:")]
            lab = ls[-1] if ls else None
        pieces.append(t[last:o])
        pieces.append(BS + "begin{lrbox}{" + BS + "mybox}" + BS + "begin{tabular}")
        # ★ 只包 tabular 本体（列格式 + 表体），不把 `{llll}` 之类的列格式吞掉：
        #   t[o:o+len("begin{tabular}")] 之后紧跟的列规格必须原样跟在 tabular 后面。
        pieces.append(t[o + len(BS + "begin{tabular}"):e])
        pieces.append(BS + "end{tabular}" + BS + "end{lrbox}")
        if lab:
            pieces.append(BS + "typeout{[[TW::" + str(lab) + "::" + BS + "the" + BS + "wd" + BS + "mybox]]}")
        last = e_end
    pieces.append(t[last:])
    return "".join(pieces)


def fit_table_widths(outdir, texnames, texts):
    import subprocess, tempfile
    tmp = tempfile.mkdtemp(prefix="md2texB_measure_")
    for fn in ("figures", "references.bib"):
        src = os.path.join(outdir, fn)
        dst = os.path.join(tmp, fn)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
    for n in texnames:
        t = _instrument_table_widths(texts[n][0])
        open(os.path.join(tmp, n + ".tex"), "w", encoding="utf-8",
             newline="\n").write(t + "\n")
    pre = ("\\newsavebox\\mybox\n"
           "\\newtheorem{definition}{Definition}\\newtheorem{proposition}{Proposition}"
           "\\newtheorem{theorem}{Theorem}\\newtheorem{lemma}{Lemma}"
           "\\newtheorem{corollary}{Corollary}\\newtheorem{assumption}{Assumption}"
           "\\newtheorem{remark}{Remark}\n"
           "\\newenvironment{proof}[1][Proof]{\\par\\noindent{\\itshape #1: }}"
           "{\\hspace*{\\fill}\\nobreakspace$\\square$\\par}\n"
           "\\graphicspath{{figures/}}\n")
    doc = ("\\documentclass[journal]{IEEEtran}\n"
           "\\usepackage{amsmath,amssymb,amsfonts,graphicx,booktabs,multirow,array}\n"
           "\\usepackage{algorithm,algorithmic}\n" + pre +
           "\\begin{document}\n" +
           "\n".join("\\input{%s}" % n for n in texnames if n in texts) +
           "\n\\end{document}\n")
    open(os.path.join(tmp, "main.tex"), "w", encoding="utf-8", newline="\n").write(doc)
    pdf = None
    for c in (r"<HOME>\AppData\Local\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe",
              "pdflatex"):
        if os.path.isfile(c) or shutil.which(c):
            pdf = c
            break
    widths = {}
    if pdf:
        try:
            subprocess.run([pdf, "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
                           cwd=tmp, capture_output=True, timeout=240)
        except Exception as e:
            print("[width] pdflatex 调用失败:", e)
        lp = os.path.join(tmp, "main.log")
        if os.path.isfile(lp):
            log = open(lp, encoding="utf-8", errors="replace").read()
            for mm in re.finditer(r"\[\[TW::([^\]]+?)::([0-9.]+)pt\]\]", log):
                widths[mm.group(1)] = float(mm.group(2))
    shutil.rmtree(tmp, ignore_errors=True)
    T1, T2 = 252.4, 516.6
    plan = {}
    for n in texnames:
        if n not in texts:
            continue
        rows = {}
        for lab, w in widths.items():
            if lab not in texts[n][0]:
                continue
            if w <= T1 + 0.5:
                continue
            rows[lab] = (1, w) if w <= T2 + 0.5 else (2, w)
        if rows:
            plan[n] = rows
            print("[width] %-18s %s" % (n, ", ".join(
                "%s q=%.0fpt fit%d" % (k, v[1], v[0]) for k, v in sorted(rows.items()))))
    return plan


def apply_table_widths(tex, fits):
    if not fits:
        return tex
    BS = "\\"
    for lab, (fit, _w) in fits.items():
        if fit < 1 or lab not in tex:
            continue
        lab_pos = tex.find(BS + "label{%s}" % lab)
        if lab_pos < 0:
            continue
        b0 = tex.rfind(BS + "begin{table}[t]", 0, lab_pos)
        e0 = tex.find(BS + "end{table}", lab_pos)
        if b0 < 0 or e0 < 0:
            continue
        block = tex[b0:e0 + len(BS + "end{table}")]
        nb = block.replace(BS + "begin{table}[t]", BS + "begin{table*}[t]", 1)
        nb = nb.replace(BS + "end{table}", BS + "end{table*}", 1)
        if fit >= 2:
            cap_end = nb.find(BS + "label{%s}" % lab)
            if cap_end < 0:
                cap_end = nb.find(BS + "caption{")
            tab_start = nb.find(BS + "begin{tabular}", cap_end)
            if cap_end >= 0 and tab_start >= 0:
                tab_end = nb.rfind(BS + "end{tabular}")
                if tab_end > tab_start:
                    inner = nb[tab_start:tab_end + len(BS + "end{tabular}")]
                    nb = (nb[:tab_start] + BS + "resizebox{" + BS + "textwidth}{!}{%\n" +
                          inner + "\n}" + nb[tab_end + len(BS + "end{tabular}"):])
        tex = tex[:b0] + nb + tex[e0 + len(BS + "end{table}"):]
    return tex

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--no-width", action="store_true")
    a = ap.parse_args()
    outdir = os.path.abspath(a.out)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    title = extract_title(SRC_DIR)
    author = load_author(HERE)
    terms = extract_terms(SRC_DIR)

    print("=" * 70)
    print("BUILD %s" % outdir)
    print("=" * 70)
    inputs, grand, written = build_sources(outdir, "all", measure=not a.no_width)

    title_line = ("\\title{%s}" % title) if title else r"\title{[TODO: title -- see B\_01]}"
    author_line = ("\\author{%s}%%" % author) if author \
        else r"\author{[TODO: author -- name, affiliation, e-mail]}%"

    # 摘要：sec01 的 latex 块里已有 abstract；Index Terms 在 B_01 是正文行（非 latex 块）
    # => 若 sec01 没给出 IEEEkeywords，就在 main.tex 补一段（IEEEtran 只允许一个 abstract）。
    _sec01 = os.path.join(outdir, "sec01_intro.tex")
    _has_abs = os.path.exists(_sec01) and \
        r"\begin{abstract}" in open(_sec01, encoding="utf-8").read()
    front = ""
    if not _has_abs:
        front = ("\\begin{abstract}\n[TODO: abstract -- sec01\\_intro.tex has none; see B\\_01]\n"
                 "\\end{abstract}\n\n")
    if terms:
        front += "\\begin{IEEEkeywords}\n%s\n\\end{IEEEkeywords}" % terms
    else:
        front += "\\begin{IEEEkeywords}\n[TODO: Index Terms -- see B\\_01]\n\\end{IEEEkeywords}"
    print("[cover] title=%s  author=%s  abstract=%s  terms=%s"
          % ("B_01" if title else "TODO", "author" if author else "TODO",
             "sec01" if _has_abs else "TODO", "B_01" if terms else "TODO"))

    out_tex = (MAIN_TMPL
               .replace("__STAMP__", stamp)
               .replace("__TITLE__", title_line)
               .replace("__AUTHOR__", author_line)
               .replace("__FRONT__", front)
               .replace("__INPUTS__", "\n\n".join(inputs)))
    out_tex = re.sub(r"\n{3,}", "\n\n", out_tex)
    mp = os.path.join(outdir, "main.tex")
    open(mp, "w", encoding="utf-8", newline="\n").write(out_tex)
    print("\n[out] %s" % mp)
    print("[合计] latex块=%d 表=%d 图=%d 锚点=%d"
          % (grand["latex_blocks"], grand["tables"], grand["figs"],
             grand["labels"]))
    materialize_assets(outdir)

    # 悬空 \ref 检测
    labels, refs = set(), []
    for n in written:
        tp = os.path.join(outdir, n + ".tex")
        if not os.path.isfile(tp):
            continue
        t = re.sub(r"(?m)^\s*%.*$", "", open(tp, encoding="utf-8").read())
        labels |= set(re.findall(r"\\label\{([^}]+)\}", t))
        refs += re.findall(r"\\(?:ref|eqref)\{([^}]+)\}", t)
    dang = sorted(set(r for r in refs if r not in labels))
    if dang:
        print("[warn] 悬空 \\ref %d 处: %s" % (len(dang), ", ".join(dang)))
    else:
        print("[ok] 无悬空 \\ref")
    print("[labels] %d 个; [refs] %d 处" % (len(labels), len(refs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
