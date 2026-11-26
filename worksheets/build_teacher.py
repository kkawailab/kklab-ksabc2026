#!/usr/bin/env python3
"""教員用ワークシート（模範解答入り、全5回を1冊にまとめた PDF）を作る。

  python3 worksheets/build_teacher.py          ワークシート5回分
  python3 worksheets/build_teacher.py final    最終課題（エッセイ）

本文は markdown/worksheetNN.md、模範解答は teacher/answers.md から取り、
学生用の回答欄を模範解答に置き換えて teacher/worksheets_teacher.pdf に組む。
最終課題は、本文を markdown/final_essay.md、模範解答を teacher/final_essay_answers.md
から取り、各部の説明のあとに模範解答を置いて teacher/final_essay_teacher.pdf に組む。

teacher/ は Git の管理外（.gitignore）。このリポジトリは公開で、main に push すると
ルートがそのままサイトになるため、模範解答と PDF をコミットしてはいけない。
"""
import re
import sys
from pathlib import Path

import build
from build import COURSE, MD_DIR, NUMS, header_parts, parse, tex_escape, tex_inline, tex_preamble, tex_session

TEACHER_DIR = Path(__file__).resolve().parent / "teacher"
ANSWERS = TEACHER_DIR / "answers.md"
OUTPUT = TEACHER_DIR / "worksheets_teacher.pdf"
DOC_TITLE = "ワークシート 教員用（模範解答入り）"
FACT_CHECKED = "2026年10月31日"

TEACHER_PREAMBLE = r"""
\definecolor{answerbg}{HTML}{FCF0EB}
\definecolor{coraldark}{HTML}{A93E25}
\hypersetup{bookmarksopen=true,bookmarksopenlevel=0,pdfdisplaydoctitle=true}
\fancyhead[R]{\sffamily\scriptsize\bfseries\color{coraldark}教員用・模範解答入り｜学生に配布・共有しないこと}
\newtcolorbox{modelanswer}{enhanced,colback=answerbg,colframe=coral,boxrule=0.6pt,arc=1mm,
  left=2.5mm,right=2.5mm,top=1.2mm,bottom=1.5mm,before skip=1mm,after skip=1.5mm,parbox=false,
  before upper={\setlength{\parskip}{0.8mm}},fontlower=\footnotesize\color{inktwo},
  segmentation style={draw=coral,dashed,line width=0.4pt},middle=1.2mm}
\newcommand\answerlabel[2]{{\sffamily\scriptsize\bfseries\color{coraldark}#1}\hfill{\sffamily\scriptsize\color{grayt}#2}\par}
\newcommand\memolabel{{\sffamily\bfseries\color{coraldark}教員メモ}\quad}
"""


def parse_answers(text):
    """answers.md を {"06": {"問1": {"answer", "links", "memo"}}} にする。"""
    data, num, cur = {}, None, None
    for line in text.split("\n"):
        if m := re.fullmatch(r"## 第(\d+)回", line):
            num, cur = f"{int(m.group(1)):02d}", None
            data[num] = {}
        elif m := re.fullmatch(r"### (問\d+)", line):
            cur = {"answer": "", "links": [], "memo": ""}
            data[num][m.group(1)] = cur
        elif cur is not None and line.startswith("回答："):
            cur["answer"] = line[3:].strip()
        elif cur is not None and line.startswith("リンク："):
            cur["links"].append(line[4:].strip())
        elif cur is not None and line.startswith("メモ："):
            cur["memo"] = line[3:].strip()
    return data


def count_chars(text):
    """Word の「スペースを含めない文字数」と同じ数え方にする。"""
    return len(re.sub(r"\s", "", text))


def within_limit(n, limit):
    """「50〜80字」は範囲どおり、「100字程度」は±15%まで認める。

    「30字程度」までの問は回答の形が決まった穴埋めで、短くなるのは正しいので上限だけ見る。
    """
    nums = [int(x) for x in re.findall(r"\d+", limit)]
    if "〜" in limit:
        return nums[0] <= n <= nums[1]
    if nums[0] <= 30:
        return n <= nums[0] * 1.3
    return nums[0] * 0.85 <= n <= nums[0] * 1.15


def check_answers(answers, sessions):
    """問の過不足と字数を確かめる。問題があれば止める。"""
    errors = []
    for num, blocks in sessions.items():
        questions = {}
        for b in blocks:
            if b["type"] == "h3":
                head, limit = build.split_question(b["text"])
                questions[head.split("　")[0]] = limit
        have = answers.get(num, {})
        for q in sorted(questions.keys() - have.keys()):
            errors.append(f"第{int(num)}回 {q}: 模範解答がありません")
        for q in sorted(have.keys() - questions.keys()):
            errors.append(f"第{int(num)}回 {q}: ワークシートにない問です")
        for q, limit in questions.items():
            if q not in have:
                continue
            n = count_chars(have[q]["answer"])
            if not have[q]["memo"]:
                errors.append(f"第{int(num)}回 {q}: メモがありません")
            if not within_limit(n, limit):
                errors.append(f"第{int(num)}回 {q}: {n}字（目安 {limit}）")
    if errors:
        sys.exit("模範解答を確認してください:\n  " + "\n  ".join(errors))


def answer_tex(num, label, question, limit, entry):
    """回答欄の代わりに置く模範解答の囲み。"""
    key = question.split("　")[0]
    kind = "模範解答" if key == "問1" else "模範解答（例）"
    n = count_chars(entry["answer"])
    out = [rf"\pdfbookmark[1]{{{tex_escape(key)}}}{{s{num}{key}}}",
           r"\begin{modelanswer}",
           rf"\answerlabel{{{kind}}}{{{n}字／目安 {tex_escape(limit)}}}",
           tex_inline(entry["answer"]) + r"\par"]
    out.extend(r"{\footnotesize リンク：" + tex_inline(link) + r"\par}" for link in entry["links"])
    out.append(r"\tcblower")
    out.append(r"\memolabel " + tex_inline(entry["memo"]))
    out.append(r"\end{modelanswer}")
    return "\n".join(out)


def cover_tex(sessions):
    rows = []
    for num, blocks in sessions.items():
        _, label, name, sub, *_ = header_parts(blocks)
        date = sub.split("｜")[-1]
        date = re.sub(r"^2026年", "", re.sub(r"2限.*$", "", date))
        rows.append(rf"\hyperref[s{num}]{{第{int(num)}回}} & {tex_escape(date)} & {tex_escape(name)} & \pageref{{s{num}}}\\\hline")
    return "\n".join([
        r"\begin{tcolorbox}[enhanced,colback=ink,colframe=ink,arc=1.5mm,boxrule=0pt,left=5mm,right=5mm,top=5mm,bottom=5mm,"
        r"before skip=0mm,after skip=4mm,fontupper=\color{white}\sffamily]",
        r"{\small " + COURSE + r"｜第6〜10回}\par\vspace{1.5mm}{\LARGE\bfseries " + DOC_TITLE + "}",
        r"\end{tcolorbox}",
        r"\begin{tcolorbox}[enhanced,colback=answerbg,colframe=coral,boxrule=0.8pt,arc=1mm,left=3.5mm,right=3.5mm,"
        r"top=2mm,bottom=2mm,before skip=0mm,after skip=5mm,parbox=false]",
        r"{\sffamily\bfseries\color{coraldark}学生に配布・共有しないでください。}"
        r"Teams や公開サイトには載せません。この PDF と原稿は、公開リポジトリに入らないよう Git の管理外に置いています。",
        r"\end{tcolorbox}",
        r"\sectionhead{目次}{}",
        r"\begin{center}\small\renewcommand{\arraystretch}{1.3}",
        r"\begin{tabular}{|p{13mm}|p{32mm}|p{102mm}|r|}\arrayrulecolor{rulec}\hline",
        r"\rowcolor{papertwo}\sffamily\bfseries 回 & \sffamily\bfseries 日程 & \sffamily\bfseries テーマ & \sffamily\bfseries 頁\\\hline",
        *rows,
        r"\end{tabular}\end{center}",
        r"\sectionhead{この版の読み方}{}",
        r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]",
        r"\item 本文は学生用ワークシートと同じです。回答欄だけを模範解答に置き換えています。",
        r"\item 問1は答えが決まる問なので「模範解答」、問2以降は書き方や題材で答えが変わるので「模範解答（例）」としています。",
        r"\item 囲みの右上の字数は、スペースを除いて数えた値です。どの解答も、各問の目安に収めています。",
        r"\item 教員メモは、回答を読むときの着眼点の案です。Teams 投稿は参加度として評価するので、例との一致を求めるものではありません。",
        rf"\item 第6回・第7回・第9回の問3に挙げた企業やサービスの事実は、{FACT_CHECKED}に各リンク先で確認しました。"
        r"数字や投稿は変わることがあるので、教室で示すときは確かめ直してください。",
        r"\item 第10回の問3は、説明のために想定した例です。",
        r"\end{itemize}",
    ])


def build_teacher_tex(answers, sessions):
    out = [tex_preamble(), TEACHER_PREAMBLE]
    out.append(r"\newcommand*\wslabel{教員用}")
    out.append(r"\hypersetup{pdftitle={" + COURSE + "　" + DOC_TITLE + r"},pdfauthor={河合 勝彦},pdfsubject={" + COURSE + "}}")
    out.append(r"\begin{document}")
    out.append(r"\pdfbookmark[0]{表紙と目次}{cover}")
    out.append(cover_tex(sessions))
    for num, blocks in sessions.items():
        _, label, name, *_ = header_parts(blocks)
        out.append(r"\clearpage")
        out.append(r"\renewcommand*\wslabel{" + tex_escape(label) + "}")
        out.append(rf"\pdfbookmark[0]{{第{int(num)}回　{tex_escape(name)}}}{{s{num}}}\label{{s{num}}}")

        def on_answer(question, limit, num=num, label=label):
            return answer_tex(num, label, question, limit, answers[num][question.split("　")[0]])

        out.extend(tex_session(blocks, on_answer))
    out.append(r"\end{document}")
    return "\n".join(out)


# ------------------------------------------------------------
# 最終課題（エッセイ）
# ------------------------------------------------------------
FINAL_ANSWERS = TEACHER_DIR / "final_essay_answers.md"
FINAL_OUTPUT = TEACHER_DIR / "final_essay_teacher.pdf"
FINAL_TITLE = "最終課題 教員用（模範解答入り）"
FINAL_FACT_CHECKED = "2026年11月26日"
FINAL_TOTAL = (1800, 2200)  # 課題シートに書いた本文の字数の範囲

FINAL_PREAMBLE = r"""
\newtcolorbox{essayanswer}{enhanced,breakable,colback=answerbg,colframe=coral,boxrule=0.6pt,arc=1mm,
  left=2.5mm,right=2.5mm,top=1.2mm,bottom=1.5mm,before skip=1mm,after skip=1.5mm,parbox=false,
  before upper={\setlength{\parskip}{1.2mm}},fontlower=\footnotesize\color{inktwo},
  segmentation style={draw=coral,dashed,line width=0.4pt},middle=1.2mm}
"""


def parse_final_answers(text):
    """final_essay_answers.md を (対象企業, {"第1部": {"answer": [段落], "memo"}}, {節: [行]}) にする。"""
    company, parts, extra, cur, section = "", {}, {}, None, None
    for line in text.split("\n"):
        if m := re.fullmatch(r"### (第\d+部)", line):
            cur, section = {"answer": [], "memo": ""}, None
            parts[m.group(1)] = cur
        elif m := re.fullmatch(r"## (.+)", line):
            cur, section = None, m.group(1)
            extra[section] = []
        elif line.startswith("対象企業："):
            company = line[5:].strip()
        elif cur is not None and line.startswith("回答："):
            cur["answer"].append(line[3:].strip())
        elif cur is not None and line.startswith("メモ："):
            cur["memo"] = line[3:].strip()
        elif section and line.strip():
            extra[section].append(line.strip())
    return company, parts, extra


def final_limit(limit):
    """「約1,000字」を 1000 にする。"""
    return int(re.sub(r"\D", "", limit))


def final_blocks():
    """課題シートを読み、各部の説明の終わりに模範解答を置く場所を作る。"""
    out, open_part = [], False
    for b in parse((MD_DIR / "final_essay.md").read_text(encoding="utf-8")):
        if b["type"] in ("h2", "h3") and open_part:
            out.append({"type": "answer"})
            open_part = False
        if b["type"] == "h3":
            open_part = True
        out.append(b)
    return out


def check_final(company, parts, extra, blocks):
    errors, total = [], 0
    limits = {}
    for b in blocks:
        if b["type"] == "h3":
            head, limit = build.split_question(b["text"])
            limits[head.split("　")[0]] = limit
    if not company:
        errors.append("対象企業がありません")
    for key in sorted(limits.keys() - parts.keys()):
        errors.append(f"{key}: 模範解答がありません")
    for key in sorted(parts.keys() - limits.keys()):
        errors.append(f"{key}: 課題シートにない部です")
    for key, limit in limits.items():
        if key not in parts:
            continue
        n = count_chars("".join(parts[key]["answer"]))
        total += n
        target = final_limit(limit)
        if not parts[key]["memo"]:
            errors.append(f"{key}: メモがありません")
        if not target * 0.85 <= n <= target * 1.15:
            errors.append(f"{key}: {n}字（目安 {limit}）")
    if not FINAL_TOTAL[0] <= total <= FINAL_TOTAL[1]:
        errors.append(f"本文の合計: {total}字（{FINAL_TOTAL[0]}〜{FINAL_TOTAL[1]}字に収める）")
    for name in ("出典", "生成AIの利用", "採点の目安"):
        if not extra.get(name):
            errors.append(f"「{name}」の節がありません")
    cited = set(re.findall(r"［(\d+)］", "".join("".join(p["answer"]) for p in parts.values())))
    listed = set(re.findall(r"［(\d+)］", "".join(extra.get("出典", []))))
    if cited != listed:
        errors.append(f"本文の出典番号 {sorted(cited)} と出典の一覧 {sorted(listed)} が合いません")
    if errors:
        sys.exit("最終課題の模範解答を確認してください:\n  " + "\n  ".join(errors))
    return total


def final_answer_tex(question, limit, entry):
    key = question.split("　")[0]
    n = count_chars("".join(entry["answer"]))
    out = [rf"\pdfbookmark[1]{{{tex_escape(question)}}}{{final{key}}}",
           r"\begin{essayanswer}",
           rf"\answerlabel{{模範解答（例）}}{{{n}字／目安 {tex_escape(limit)}}}"]
    out.extend(tex_inline(par) + r"\par" for par in entry["answer"])
    out.append(r"\tcblower")
    out.append(r"\memolabel " + tex_inline(entry["memo"]))
    out.append(r"\end{essayanswer}")
    return "\n".join(out)


def final_extra_tex(lines, small=False):
    """「- 」で始まる行は箇条書き、それ以外は段落にする。"""
    out, items = [], []

    def flush():
        if items:
            size = r"\footnotesize" if small else ""
            out.append("{" + size + r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]")
            out.extend(r"\item " + tex_inline(i) for i in items)
            out.append(r"\end{itemize}}")
            items.clear()

    for line in lines:
        if line.startswith("- "):
            items.append(line[2:])
        else:
            flush()
            out.append(tex_inline(line) + r"\par\vspace{1mm}")
    flush()
    return out


def final_cover_tex(company, total):
    return "\n".join([
        r"\begin{tcolorbox}[enhanced,colback=ink,colframe=ink,arc=1.5mm,boxrule=0pt,left=5mm,right=5mm,top=5mm,bottom=5mm,"
        r"before skip=0mm,after skip=4mm,fontupper=\color{white}\sffamily]",
        r"{\small " + COURSE + r"｜第6〜10回のまとめ}\par\vspace{1.5mm}{\LARGE\bfseries " + FINAL_TITLE + "}",
        r"\end{tcolorbox}",
        r"\begin{tcolorbox}[enhanced,colback=answerbg,colframe=coral,boxrule=0.8pt,arc=1mm,left=3.5mm,right=3.5mm,"
        r"top=2mm,bottom=2mm,before skip=0mm,after skip=5mm,parbox=false]",
        r"{\sffamily\bfseries\color{coraldark}学生に配布・共有しないでください。}"
        r"Teams や公開サイトには載せません。この PDF と原稿は、公開リポジトリに入らないよう Git の管理外に置いています。",
        r"\end{tcolorbox}",
        r"\sectionhead{この版の読み方}{}",
        r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]",
        r"\item 本文は学生用の課題シートと同じです。第1部から第5部の説明のあとに、模範解答（例）と教員メモを加えています。",
        rf"\item 模範解答の対象企業は{tex_escape(company)}です。本文は{total:,}字で、各部とも目安の前後15\%に収めています。"
        r"字数は、スペースと出典の一覧を除いて数えた値です。",
        r"\item 題材や視点の選び方で答えは変わります。例との一致ではなく、末尾の「採点の目安」に沿って読んでください。",
        rf"\item 模範解答に挙げた事実は、{FINAL_FACT_CHECKED}に各出典のページで確認しました。"
        r"数字や企業の方針は変わることがあるので、教室で示すときは確かめ直してください。",
        r"\item 第5部の振り返りは、架空の受講生の投稿を想定した例です。",
        r"\item 出典、生成AIの利用、採点の目安は、課題シートのあとにまとめています。",
        r"\end{itemize}",
    ])


def build_final_tex(company, parts, extra, blocks, total):
    title, label, *_ = header_parts(blocks)
    out = [tex_preamble(), TEACHER_PREAMBLE, FINAL_PREAMBLE]
    out.append(r"\newcommand*\wslabel{最終課題　教員用}")
    out.append(r"\hypersetup{pdftitle={" + COURSE + "　" + FINAL_TITLE + r"},pdfauthor={河合 勝彦},pdfsubject={" + COURSE + "}}")
    out.append(r"\begin{document}")
    out.append(r"\pdfbookmark[0]{表紙}{cover}")
    out.append(final_cover_tex(company, total))
    out.append(r"\clearpage")
    out.append(r"\pdfbookmark[0]{課題シートと模範解答}{sheet}")
    out.extend(tex_session(blocks, lambda question, limit: final_answer_tex(question, limit, parts[question.split("　")[0]])))
    out.append(r"\clearpage")
    out.append(r"\pdfbookmark[0]{出典と採点の目安}{notes}")
    out.append(r"\sectionhead{模範解答の出典}{" + tex_escape(company) + "}")
    out.extend(final_extra_tex(extra["出典"], small=True))
    out.append(r"\sectionhead{生成AIの利用}{}")
    out.extend(final_extra_tex(extra["生成AIの利用"]))
    out.append(r"\sectionhead{採点の目安}{20点満点}")
    out.extend(final_extra_tex(extra["採点の目安"]))
    out.append(r"\end{document}")
    return "\n".join(out)


def main_final():
    if not FINAL_ANSWERS.exists():
        sys.exit(f"{FINAL_ANSWERS} がありません。模範解答の原稿は Git の管理外なので、この端末に置いてください。")
    company, parts, extra = parse_final_answers(FINAL_ANSWERS.read_text(encoding="utf-8"))
    blocks = final_blocks()
    total = check_final(company, parts, extra, blocks)
    build.compile_tex(build_final_tex(company, parts, extra, blocks, total), "final_essay_teacher", FINAL_OUTPUT, "最終課題の教員用", passes=3)
    for key, entry in parts.items():
        print(f"  {key}: {count_chars(''.join(entry['answer']))}字")
    print(f"  合計: {total}字")
    print(f"{FINAL_OUTPUT.relative_to(Path.cwd()) if FINAL_OUTPUT.is_relative_to(Path.cwd()) else FINAL_OUTPUT}")


def main():
    if sys.argv[1:] == [build.FINAL]:
        return main_final()
    if not ANSWERS.exists():
        sys.exit(f"{ANSWERS} がありません。模範解答の原稿は Git の管理外なので、この端末に置いてください。")
    answers = parse_answers(ANSWERS.read_text(encoding="utf-8"))
    sessions = {n: parse((MD_DIR / f"worksheet{n}.md").read_text(encoding="utf-8")) for n in NUMS}
    check_answers(answers, sessions)
    build.compile_tex(build_teacher_tex(answers, sessions), "worksheets_teacher", OUTPUT, "教員用", passes=3)
    print(f"{OUTPUT.relative_to(Path.cwd()) if OUTPUT.is_relative_to(Path.cwd()) else OUTPUT}")


if __name__ == "__main__":
    main()
