"""회의록 양식(docx)을 분석하고, 지정한 자리를 양식의 문단 서식 그대로 채운다.

    python -m minutely.docx_form inspect <양식.docx> --out 분석.txt
    python -m minutely.docx_form fill <양식.docx> <채울내용.json> <결과.docx> [--report 보고.txt]

자리 주소 : B3 = 표 밖 3번째 문단, T1.R2.C3 = 1번째 표 2행 3번째 셀, T1.R2 = 그 행.
문단 유형 : P1, P2 … = 양식에 실제로 쓰인 문단 서식(들여쓰기 · 글머리표 · 굵기 · 글자 크기 묶음).

채울내용.json
    {
      "fill":    {"T1.R3.C2": "한 줄",
                  "T1.R9.C1": ["기본 유형 문단", {"type": "P6", "text": "1. 제목"}, ""],
                  "B1":       [{"text": "회의록", "bold": true, "align": "center"}]},
      "rows":    [{"row": "T2.R2", "through": "T2.R4", "values": [["1", "할 일", "담당"], ["2", "…", "…"]]}],
      "replace": [{"old": "2026-01-01", "new": "2026-03-04", "part": "word/header1.xml"}]
    }
  fill    : 그 자리의 문단을 모두 지우고 새 문단으로 바꾼다. type 을 안 주면 그 자리 첫 문단의 유형.
            bold(true/false) · indent(왼쪽 들여쓰기, 1/20 pt) · align(left/center/right/both) 로 유형을 조금 바꿀 수 있다.
  rows    : row 를 본으로 삼아 values 한 줄마다 행을 하나씩 만든다(through 까지의 기존 행은 없앤다).
  replace : 글자 한 군데만 바꾼다. old 는 그 문서 조각에 꼭 한 번 나와야 한다.

document.xml 은 문자열로만 다룬다. XML 파서로 다시 쓰면 네임스페이스 접두사가 바뀌어 Word 가 못 여는 일이 있다.
"""

import argparse
import json
import re
import sys
import zipfile
from html import unescape
from pathlib import Path
from xml.sax.saxutils import escape

DOC = "word/document.xml"
TAG = re.compile(r"<(/?)w:(tbl|tr|tc|p)(?=[\s/>])[^>]*?(/?)>")
TEXT = re.compile(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>|<w:(tab|br|cr)(?:\s[^>]*)?/>")
NOISE = re.compile(r'\s(?:w:rsid\w*|w14:paraId|w14:textId)="[^"]*"')
# pPr 안에서 ind · jc 보다 뒤에 와야 하는 요소(스키마 순서)
AFTER_IND = "contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange".split()  # fmt: skip
AFTER_JC = AFTER_IND[4:]
ALIGN = {"left": "왼쪽", "center": "가운데", "right": "오른쪽", "both": "양쪽", "distribute": "균등"}


def die(msg):
    raise SystemExit("오류: " + msg)


class Node:
    def __init__(self, kind, start, open_end):
        self.kind, self.start, self.open_end, self.end = kind, start, open_end, open_end
        self.kids, self.addr, self.ptype = [], None, None

    def sub(self, kind):
        return [k for k in self.kids if k.kind == kind]


def parse(xml):
    """표 · 행 · 셀 · 문단의 위치만 뽑아 나무로 만든다(중첩 표, 글상자 속 문단은 부모 아래에 달린다)."""
    root = Node("body", 0, 0)
    stack = [root]
    for m in TAG.finditer(xml):
        closing, kind, selfclose = m.groups()
        if closing:
            node = stack.pop()
            if node.kind != kind:
                die("문서 구조를 읽지 못했습니다(태그 짝이 맞지 않음).")
            node.end = m.end()
        else:
            node = Node(kind, m.start(), m.end())
            stack[-1].kids.append(node)
            if not selfclose:
                stack.append(node)
    if len(stack) != 1:
        die("문서 구조를 읽지 못했습니다(닫히지 않은 태그).")
    return root


def element_end(xml, start, name):
    """start 에서 시작하는 <w:name …> 요소가 끝나는 위치(같은 이름이 안에 또 있어도 짝을 맞춘다)."""
    depth = 0
    for m in re.compile(rf"<(/?)w:{name}(?=[\s/>])[^>]*?(/?)>").finditer(xml, start):
        if m.group(1):
            depth -= 1
        elif not m.group(2):
            depth += 1
        if depth == 0:
            return m.end()
    die(f"<w:{name}> 이 닫히지 않았습니다.")


def text_of(frag):
    return "".join(
        unescape(m.group(1)) if m.group(2) is None else ("\t" if m.group(2) == "tab" else "\n")
        for m in TEXT.finditer(frag)
    )


def clean(s):
    """복제할 때 떼어 낼 것 : 편집 이력 번호, 변경 추적, 구역 나누기, 쪽 나눔 흔적."""
    s = NOISE.sub("", s)
    s = re.sub(r"<w:(pPrChange|rPrChange|sectPr)\b[^>]*(?<!/)>.*?</w:\1>", "", s, flags=re.S)
    return s.replace("<w:lastRenderedPageBreak/>", "")


def mark_rpr(ppr):
    i = ppr.find("<w:rPr")
    return ppr[i : element_end(ppr, i, "rPr")] if i >= 0 else ""


def para_parts(xml, p):
    """문단의 (pPr, 첫 run 의 rPr, 글자)."""
    inner = xml[p.open_end : p.end]
    ppr = inner[: element_end(inner, 0, "pPr")] if inner.startswith("<w:pPr") else ""
    rpr = ""
    m = re.search(r"<w:r(?=[\s>])[^>]*>", inner)
    if m and inner.startswith("<w:rPr", m.end()):
        rpr = inner[m.end() : element_end(inner, m.end(), "rPr")]
    return ppr, rpr, text_of(inner[len(ppr) :])


def put(container, name, new, after):
    """<w:pPr>…</w:pPr> 안의 <w:name/> 을 new 로 바꾼다. 없으면 스키마 순서에 맞는 자리에 넣는다."""
    container = re.sub(rf"<w:{name}\b[^>]*/>", "", container)
    hits = [i for i in (container.find(f"<w:{n}") for n in after) if i >= 0]
    pos = min(hits) if hits else container.rfind("</w:")
    return container[:pos] + new + container[pos:]


def open_form(s, name):
    """빈 요소(<w:pPr/> 나 '')를 여닫는 꼴로 바꾼다."""
    return f"<w:{name}></w:{name}>" if s in ("", f"<w:{name}/>") else s


class PType:
    def __init__(self, pid, ppr, rpr):
        self.id, self.ppr, self.rpr, self.count, self.samples = pid, ppr, rpr, 0, []


class Form:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.suffix.lower() != ".docx":
            die(f"docx 파일만 다룹니다: {self.path.name} — Word 에서 '다른 이름으로 저장 → Word 문서(.docx)' 로 바꿔 주세요.")
        try:
            with zipfile.ZipFile(self.path) as z:
                self.names = [i.filename for i in z.infolist() if not i.is_dir()]
                self.parts = {n: z.read(n).decode("utf-8") for n in self.names if n.endswith(".xml")}
        except (zipfile.BadZipFile, FileNotFoundError) as e:
            die(f"양식을 열지 못했습니다: {self.path} ({e})")
        if DOC not in self.parts:
            die("word/document.xml 이 없습니다. Word 문서가 맞는지 확인해 주세요.")
        self.xml = self.parts[DOC]
        self.root = parse(self.xml)
        self.types, self.by_id, self.by_addr = {}, {}, {}
        self._index()

    # ───────── 읽기 ─────────
    def _index(self):
        b = t = 0
        for n in self.root.kids:
            if n.kind == "p":
                b += 1
                n.addr = f"B{b}"
                self._register(n)
            elif n.kind == "tbl":
                t += 1
                n.addr = f"T{t}"
                for r, row in enumerate(n.sub("tr"), 1):
                    row.addr = f"T{t}.R{r}"
                    self.by_addr[row.addr] = row
                    for c, cell in enumerate(row.sub("tc"), 1):
                        cell.addr = f"T{t}.R{r}.C{c}"
                        self.by_addr[cell.addr] = cell
                        for p in cell.sub("p"):
                            self._register(p)
            self.by_addr[n.addr] = n

    def _register(self, p):
        ppr, rpr, text = para_parts(self.xml, p)
        mark = mark_rpr(ppr)
        key = clean(ppr.replace(mark, "", 1)) + "|" + clean(rpr or mark)
        key = re.sub(r'\sw:hint="[^"]*"|<w:lang\b[^>]*/>', "", key)  # 눈에 안 보이는 차이는 같은 유형으로
        key = re.sub(r"<w:[pr]Pr>\s*</w:[pr]Pr>|<w:[pr]Pr/>", "", key)
        if key not in self.types:
            pt = PType(f"P{len(self.types) + 1}", clean(ppr), clean(rpr or mark))
            self.types[key] = self.by_id[pt.id] = pt
        pt = self.types[key]
        pt.count += 1
        if text.strip() and len(pt.samples) < 2:
            pt.samples.append(text.strip()[:30])
        p.ptype, p.text = pt.id, text

    def cell_text(self, cell):
        return " / ".join(p.text for p in cell.sub("p"))

    def cell_content(self, cell):
        """셀 속성(tcPr) 뒤부터 </w:tc> 앞까지."""
        start = cell.open_end
        if self.xml.startswith("<w:tcPr", start):
            start = element_end(self.xml, start, "tcPr")
        return start, cell.end - len("</w:tc>")

    def first_type(self, cell):
        ps = cell.sub("p")
        return ps[0].ptype if ps else "P1"

    def list_kind(self, num_id, ilvl):
        xml = self.parts.get("word/numbering.xml", "")
        m = re.search(rf'<w:num\b[^>]*w:numId="{num_id}"[^>]*>.*?<w:abstractNumId w:val="(\d+)"', xml, re.S)
        a = m and re.search(rf'<w:abstractNum\b[^>]*w:abstractNumId="{m.group(1)}"[^>]*>(.*?)</w:abstractNum>', xml, re.S)  # fmt: skip
        lvl = a and re.search(rf'<w:lvl\b[^>]*w:ilvl="{ilvl}"[^>]*>(.*?)</w:lvl>', a.group(1), re.S)
        fmt = lvl and re.search(r'<w:numFmt w:val="([^"]*)"', lvl.group(1))
        if not fmt:
            return "목록(기호 자동)"
        if fmt.group(1) == "bullet":
            return "글머리표(기호 자동 — 글자로 적지 말 것)"
        txt = re.search(r'<w:lvlText w:val="([^"]*)"', lvl.group(1))
        return f"자동 번호 {txt.group(1) if txt else ''}(번호 자동 — 글자로 적지 말 것)"

    def describe(self, pt):
        bits = []
        m = re.search(r'<w:pStyle w:val="([^"]*)"', pt.ppr)
        if m:
            names = dict(re.findall(r'<w:style\b[^>]*w:styleId="([^"]*)"[^>]*>\s*<w:name w:val="([^"]*)"', self.parts.get("word/styles.xml", "")))  # fmt: skip
            bits.append(f"스타일 {names.get(m.group(1), m.group(1))}")
        m = re.search(r'<w:numPr>.*?<w:ilvl w:val="(\d+)"/>.*?<w:numId w:val="(\d+)"/>', pt.ppr, re.S)
        if m:
            bits.append(self.list_kind(m.group(2), m.group(1)))
        m = re.search(r'<w:jc w:val="([^"]*)"', pt.ppr)
        if m:
            bits.append(ALIGN.get(m.group(1), m.group(1)) + " 정렬")
        m = re.search(r"<w:ind\b([^>]*)/>", pt.ppr)
        if m:
            bits.append("들여쓰기 " + " ".join(f"{k}={v}" for k, v in re.findall(r'w:(\w+)="([^"]*)"', m.group(1))))
        if re.search(r'<w:b(?:\s+w:val="(?:1|true|on)")?/>', pt.rpr):
            bits.append("굵게")
        m = re.search(r'<w:sz w:val="(\d+)"', pt.rpr)
        if m:
            bits.append(f"{int(m.group(1)) / 2:g}pt")
        m = re.search(r'<w:color w:val="([^"]*)"', pt.rpr)
        if m and m.group(1) not in ("auto", "000000"):
            bits.append(f"글자색 {m.group(1)}")
        m = re.search(r'<w:rFonts\b[^>]*w:eastAsia="([^"]*)"', pt.rpr)
        if m:
            bits.append(m.group(1))
        known = {"pPr", "rPr", "pStyle", "numPr", "ilvl", "numId", "jc", "ind", "b", "sz", "szCs", "color", "rFonts"}
        rest = sorted(set(re.findall(r"<w:(\w+)", pt.ppr + pt.rpr)) - known)
        if rest:  # 위에서 풀어 쓰지 못한 속성 — 설명이 같은 유형끼리 무엇이 다른지 보이게 이름만 적는다
            bits.append("그 밖: " + " ".join(rest))
        return ", ".join(bits) or "기본 서식"

    def report(self):
        out = [f"# 양식 분석 : {self.path.name}", ""]
        tables = self.root.sub("tbl")
        if not tables and not any(p.text.strip() for p in self.root.sub("p")):
            out += ["※ 표도 글자도 없는 빈 문서입니다. 기본 구성(회의 내용 정리 · 추후 협의사항 · 상대 요구사항)으로 작성하세요.", ""]
        out.append("## 문단 유형 (양식에 실제로 쓰인 서식)")
        for pt in self.by_id.values():
            eg = " / ".join(f"“{s}”" for s in pt.samples) or "(글자 없는 문단뿐)"
            out.append(f"  {pt.id:<4} {pt.count:>3}개  {self.describe(pt)}   예: {eg}")
        out += ["", "## 문서 순서 (주소 · 문단 유형 · 지금 들어 있는 글자)"]
        for n in self.root.kids:
            if n.kind == "p":
                out.append(f"  {n.addr:<12} ({n.ptype}) “{n.text}”" + ("  ※ 구역 나누기 포함 — 바꿀 수 없음" if self._has_sect(n) else ""))
                continue
            rows = n.sub("tr")
            out.append(f"  {n.addr} 표 — {len(rows)}행")
            for row in rows:
                for cell in row.sub("tc"):
                    out += self._cell_lines(cell)
        extra = [(n, text_of(x).strip()) for n, x in self.parts.items() if re.match(r"word/(header|footer)\d*\.xml", n)]
        if any(t for _, t in extra):
            out += ["", "## 머리글 · 바닥글 (fill 로는 못 바꾸고 replace 로만 바꾼다)"]
            out += [f"  {n}: “{t}”" for n, t in extra if t]
        return "\n".join(out) + "\n"

    def _has_sect(self, p):
        return "<w:sectPr" in self.xml[p.start : p.end]

    def _cell_lines(self, cell):
        head = self.xml[cell.open_end : self.cell_content(cell)[0]]
        notes = []
        m = re.search(r'<w:gridSpan w:val="(\d+)"', head)
        if m:
            notes.append(f"가로 {m.group(1)}칸 병합")
        m = re.search(r"<w:vMerge\b([^>]*)/>", head)
        if m:
            notes.append("세로 병합 시작" if "restart" in m.group(1) else "세로 병합 이어짐 — 채우지 말 것")
        if cell.sub("tbl"):
            notes.append("안에 표가 있음 — 채울 수 없음")
        note = f" [{', '.join(notes)}]" if notes else ""
        ps = cell.sub("p")
        if len(ps) <= 1:
            p = ps[0] if ps else None
            return [f"    {cell.addr:<10}{note} ({p.ptype if p else '-'}) “{p.text if p else ''}”"]
        lines = [f"    {cell.addr:<10}{note} 문단 {len(ps)}개"]
        lines += [f"        {i:>3} ({p.ptype}) “{p.text[:100]}”" for i, p in enumerate(ps, 1)]
        return lines

    # ───────── 쓰기 ─────────
    def make_par(self, spec, default_type):
        pid = spec.get("type") or default_type
        if pid not in self.by_id:
            die(f"없는 문단 유형입니다: {pid} (있는 유형: {', '.join(self.by_id)})")
        ppr, rpr = self.by_id[pid].ppr, self.by_id[pid].rpr
        if "indent" in spec:
            ppr = put(open_form(ppr, "pPr"), "ind", f'<w:ind w:left="{int(spec["indent"])}"/>', AFTER_IND)
        if "align" in spec:
            if spec["align"] not in ALIGN:
                die(f"align 은 {', '.join(ALIGN)} 중 하나여야 합니다: {spec['align']}")
            ppr = put(open_form(ppr, "pPr"), "jc", f'<w:jc w:val="{spec["align"]}"/>', AFTER_JC)
        if "bold" in spec:
            rpr = re.sub(r"<w:bCs?\b[^>]*/>", "", open_form(rpr, "rPr"))
            if spec["bold"]:  # rPr 안 순서 : rStyle, rFonts, b, bCs, …
                pos = max([m.end() for m in re.finditer(r"<w:(?:rStyle|rFonts)\b[^>]*/>", rpr)], default=len("<w:rPr>"))
                rpr = rpr[:pos] + "<w:b/><w:bCs/>" + rpr[pos:]
        text = str(spec.get("text", ""))
        if not text:
            return f"<w:p>{ppr}</w:p>"
        body = "".join(
            {"\n": "<w:br/>", "\t": "<w:tab/>"}.get(piece) or f'<w:t xml:space="preserve">{escape(piece)}</w:t>'
            for piece in re.split(r"(\n|\t)", text)
            if piece
        )
        return f"<w:p>{ppr}<w:r>{rpr}{body}</w:r></w:p>"

    def make_pars(self, value, default_type):
        if isinstance(value, (str, dict)):
            value = [value]
        specs = [{"text": v} if isinstance(v, str) else v for v in value] or [{"text": ""}]  # 셀에는 문단이 하나는 있어야 한다
        return "".join(self.make_par(s, default_type) for s in specs)

    def find(self, addr, kind):
        node = self.by_addr.get(addr)
        if node is None or node.kind not in kind:
            die(f"양식에 없는 자리입니다: {addr} — 분석 결과의 주소를 그대로 쓰세요.")
        return node

    def clone_row(self, row, values):
        cells = row.sub("tc")
        if len(values) > len(cells):
            die(f"{row.addr} 는 셀이 {len(cells)}개인데 값이 {len(values)}개입니다.")
        xml = self.xml[row.start : row.end]
        for i in reversed(range(len(cells))):
            a, b = self.cell_content(cells[i])
            new = self.make_pars(values[i] if i < len(values) else "", self.first_type(cells[i]))
            xml = xml[: a - row.start] + new + xml[b - row.start :]
        return clean(xml)

    def fill(self, spec, out_path):
        out_path = Path(out_path)
        if out_path.resolve() == self.path.resolve():
            die("결과 파일이 양식과 같습니다. 양식은 덮어쓰지 않습니다.")
        edits, touched = [], set()  # (시작, 끝, 새 XML, 주소)
        for addr, value in spec.get("fill", {}).items():
            node = self.find(addr, ("tc", "p"))
            if node.kind == "tc":
                if node.sub("tbl"):
                    die(f"{addr} 안에 표가 있어 통째로 바꿀 수 없습니다.")
                a, b = self.cell_content(node)
                edits.append((a, b, self.make_pars(value, self.first_type(node)), addr))
            else:
                if self._has_sect(node):
                    die(f"{addr} 는 구역 나누기를 담은 문단이라 바꿀 수 없습니다. 앞 문단을 쓰세요.")
                edits.append((node.start, node.end, self.make_pars(value, node.ptype), addr))
            touched.add(addr)
        for r in spec.get("rows", []):
            row, last = self.find(r["row"], ("tr",)), self.find(r.get("through", r["row"]), ("tr",))
            if row.addr.split(".")[0] != last.addr.split(".")[0] or last.start < row.start:
                die(f"rows 의 through 는 같은 표에서 row 보다 아래 행이어야 합니다: {row.addr} ~ {last.addr}")
            new = "".join(self.clone_row(row, v) for v in r["values"]) or self.clone_row(row, [])
            edits.append((row.start, last.end, new, row.addr))
            touched.update(a for a, n in self.by_addr.items() if row.start <= n.start < last.end)
        edits.sort()
        for (_, e1, _, a1), (s2, _, _, a2) in zip(edits, edits[1:]):
            if s2 < e1:
                die(f"같은 자리를 두 번 바꾸려 했습니다: {a1}, {a2}")
        xml = self.xml
        for a, b, new, _ in reversed(edits):
            xml = xml[:a] + new + xml[b:]
        changed = {DOC: xml}
        for r in spec.get("replace", []):
            part = r.get("part", DOC)
            if part not in self.parts:
                die(f"문서에 없는 조각입니다: {part}")
            changed[part] = replace_once(changed.get(part, self.parts[part]), r["old"], r["new"], part)
        parse(changed[DOC])  # 태그 짝이 맞는지 다시 확인
        try:
            with zipfile.ZipFile(self.path) as zin, zipfile.ZipFile(out_path, "x", zipfile.ZIP_DEFLATED) as zout:
                for name in self.names:  # 양식의 파일 순서 그대로, 바뀐 조각만 교체
                    zout.writestr(name, changed[name].encode("utf-8") if name in changed else zin.read(name))
        except FileExistsError:
            die(f"이미 있는 파일입니다: {out_path} — 기존 회의록은 덮어쓰지 않습니다. 다른 이름을 쓰세요.")
        left = [f"  {a:<12} “{self.cell_text(n) if n.kind == 'tc' else n.text}”"[:140]
                for a, n in self.by_addr.items()
                if n.kind in ("tc", "p") and a not in touched and (self.cell_text(n) if n.kind == "tc" else n.text).strip()]  # fmt: skip
        lines = [f"만든 파일 : {out_path}", f"바꾼 자리 {len(edits)}곳, 글자 바꾸기 {len(spec.get('replace', []))}건", ""]
        lines += ["양식 글자를 그대로 둔 자리 (항목 이름이면 정상, 지난 회의 내용이 남았으면 채울 것)"] + (left or ["  (없음)"])
        return "\n".join(lines) + "\n"


def replace_once(xml, old, new, part):
    hits = [m for m in re.finditer(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", xml) if old in unescape(m.group(1))]
    n = sum(unescape(m.group(1)).count(old) for m in hits)
    if n != 1:
        why = "글자가 여러 조각으로 나뉘어 저장돼 있을 수 있습니다 — fill 로 그 자리를 통째로 바꾸세요." if n == 0 else "더 길게 적어 한 군데만 잡히게 하세요."  # fmt: skip
        die(f"{part} 에서 “{old}” 가 {n}번 나옵니다(꼭 한 번이어야 함). {why}")
    m = hits[0]
    text = escape(unescape(m.group(1)).replace(old, new))
    return xml[: m.start()] + f'<w:t xml:space="preserve">{text}</w:t>' + xml[m.end() :]


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="minutely.docx_form", description="회의록 양식 분석 · 채우기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("inspect", help="양식의 자리 주소와 문단 유형을 뽑는다")
    a.add_argument("docx")
    a.add_argument("--out", help="결과를 쓸 UTF-8 파일(없으면 화면)")
    a = sub.add_parser("fill", help="채울내용.json 대로 새 docx 를 만든다")
    a.add_argument("docx")
    a.add_argument("spec")
    a.add_argument("out_docx")
    a.add_argument("--report", help="결과 보고를 쓸 UTF-8 파일(없으면 화면)")
    args = ap.parse_args(argv)

    form = Form(args.docx)
    if args.cmd == "inspect":
        text, dest = form.report(), args.out
    else:
        try:
            spec = json.loads(Path(args.spec).read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as e:
            die(f"채울내용 파일을 읽지 못했습니다: {e}")
        text, dest = form.fill(spec, args.out_docx), args.report
    if dest:
        Path(dest).write_text(text, encoding="utf-8")
        print(f"written {dest}")
    else:
        print(text)


if __name__ == "__main__":
    main()
