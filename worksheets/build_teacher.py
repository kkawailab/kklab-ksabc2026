#!/usr/bin/env python3
"""教員用ワークシート（模範解答入り、全5回を1冊にまとめた PDF）を作る。

  python3 worksheets/build_teacher.py          ワークシート5回分
  python3 worksheets/build_teacher.py final    最終課題（エッセイ）

本文は markdown/worksheetNN.md、模範解答は teacher/answers.md から取り、
学生用の回答欄を模範解答に置き換えて teacher/worksheets_teacher.pdf に組む。
最終課題は、学生に配る「模範解答（例）入り」（build.py example）と同じ本文と模範解答に、
teacher/final_essay_answers.md の教員メモと採点の目安を加えて teacher/final_essay_teacher.pdf に組む。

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


count_chars = build.count_chars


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


def final_extra_tex(lines):
    """「- 」で始まる行は箇条書き、それ以外は段落にする。"""
    out, items = [], []

    def flush():
        if items:
            out.append(r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]")
            out.extend(r"\item " + tex_inline(i) for i in items)
            out.append(r"\end{itemize}")
            items.clear()

    for line in lines:
        if line.startswith("- "):
            items.append(line[2:])
        else:
            flush()
            out.append(tex_inline(line) + r"\par\vspace{1mm}")
    flush()
    return out


def final_cover_tex(examples):
    rows = "\n".join(
        rf"\item {tex_escape(ex['label'])}：{tex_escape(ex['company'])}（本文 {ex['total']:,}字）"
        for ex in examples)
    files = "、".join(ex["path"].stem.replace("_", r"\_") + ".pdf" for ex in examples)
    return "\n".join([
        r"\begin{tcolorbox}[enhanced,colback=ink,colframe=ink,arc=1.5mm,boxrule=0pt,left=5mm,right=5mm,top=5mm,bottom=5mm,"
        r"before skip=0mm,after skip=4mm,fontupper=\color{white}\sffamily]",
        r"{\small " + COURSE + r"｜第6〜10回のまとめ}\par\vspace{1.5mm}{\LARGE\bfseries " + FINAL_TITLE + "}",
        r"\end{tcolorbox}",
        r"\begin{tcolorbox}[enhanced,colback=answerbg,colframe=coral,boxrule=0.8pt,arc=1mm,left=3.5mm,right=3.5mm,"
        r"top=2mm,bottom=2mm,before skip=0mm,after skip=5mm,parbox=false]",
        r"{\sffamily\bfseries\color{coraldark}学生に配布・共有しないでください。}"
        r"Teams や公開サイトには載せません。この PDF と教員メモの原稿は、公開リポジトリに入らないよう Git の管理外に置いています。"
        rf"学生に配るのは、教員メモのない「模範解答（例）入り」の版（pdf/ の {files}）です。",
        r"\end{tcolorbox}",
        r"\sectionhead{模範解答（例）の一覧}{}",
        r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]",
        rows,
        r"\end{itemize}",
        r"\sectionhead{この版の読み方}{}",
        r"\begin{itemize}[leftmargin=1.2em,itemsep=1mm]",
        r"\item 例ごとに、学生に配る「模範解答（例）入り」の版と同じ本文と模範解答を載せ、各部に教員メモを加えています。課題シートの本文は、例の数だけ繰り返します。",
        r"\item 学生は、例で取り上げた企業を選べません（「きまり」の2つ目）。",
        r"\item 各部の字数は目安の前後15\%に収めています。字数は、スペースと出典の一覧を除いて数えた値です。",
        r"\item 題材や視点の選び方で答えは変わります。例との一致ではなく、末尾の「採点の目安」に沿って読んでください。",
        rf"\item 模範解答に挙げた事実は、{FINAL_FACT_CHECKED}に各出典のページで確認しました。"
        r"数字や企業の方針は変わることがあるので、教室で示すときは確かめ直してください。",
        r"\item 各例の第5部の振り返りは、架空の受講生の投稿を想定した例です。",
        r"\end{itemize}",
    ])


def parse_final_memos(text):
    """教員用の原稿を ({例の番号: {"第1部": メモ}}, 採点の目安の行) にする。例は「## その1」で区切る。"""
    chunks = re.split(r"^## その(\d+)\s*$", text, flags=re.M)
    memos, rubric = {}, []
    for i in range(1, len(chunks), 2):
        _, parts, extra = build.parse_example(chunks[i + 1])
        memos[int(chunks[i])] = {key: entry["memo"] for key, entry in parts.items()}
        rubric = extra.get("採点の目安", rubric)
    return memos, rubric


def main_final():
    if not FINAL_ANSWERS.exists():
        sys.exit(f"{FINAL_ANSWERS} がありません。教員メモの原稿は Git の管理外なので、この端末に置いてください。")
    memos, rubric = parse_final_memos(FINAL_ANSWERS.read_text(encoding="utf-8"))
    examples = build.load_examples()
    if not rubric:
        sys.exit("教員用の原稿に「採点の目安」の節がありません")
    for n in sorted(memos.keys() - {ex["n"] for ex in examples}):
        sys.exit(f"その{n}: 教員メモはありますが、模範解答の原稿がありません")
    for ex in examples:
        for key, entry in ex["parts"].items():
            entry["memo"] = memos.get(ex["n"], {}).get(key, "")
    build.check_examples(examples, memo=True)

    out = [tex_preamble(), TEACHER_PREAMBLE, build.EXAMPLE_PREAMBLE]
    out.append(r"\newcommand*\wslabel{最終課題　教員用}")
    out.append(r"\hypersetup{pdftitle={" + COURSE + "　" + FINAL_TITLE + r"},pdfauthor={河合 勝彦},pdfsubject={" + COURSE + "}}")
    out.append(r"\begin{document}")
    out.append(r"\pdfbookmark[0]{表紙}{cover}")
    out.append(final_cover_tex(examples))
    for ex in examples:
        out.append(r"\clearpage")
        out.append(r"\renewcommand*\wslabel{最終課題　教員用　" + tex_escape(ex["label"]) + "}")
        out.append(rf"\pdfbookmark[0]{{{tex_escape(ex['label'])}　{tex_escape(ex['company'])}}}{{ex{ex['n']}}}")
        out.extend(build.example_session(ex, memo_label=r"\memolabel"))
    out.append(r"\clearpage")
    out.append(r"\renewcommand*\wslabel{最終課題　教員用}")
    out.append(r"\pdfbookmark[0]{採点の目安}{notes}")
    out.append(r"\sectionhead{採点の目安}{20点満点}")
    out.extend(final_extra_tex(rubric))
    out.append(r"\end{document}")
    build.compile_tex("\n".join(out), "final_essay_teacher", FINAL_OUTPUT, "最終課題の教員用", passes=3)
    for ex in examples:
        print(f"  {ex['label']}（{ex['company']}）: 本文 {ex['total']}字")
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
