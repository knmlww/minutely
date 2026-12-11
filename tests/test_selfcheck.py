"""지어낸 양식으로 양식 채우기 · 클로바 대조가 깨지지 않았는지 본다(받아쓰기 엔진은 쓰지 않는다).

    python tests/test_selfcheck.py            또는  pytest
    python tests/test_selfcheck.py <폴더>     시험에 쓴 가상 양식과 결과 docx 를 그 폴더에 남긴다
"""

import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from minutely import compare  # noqa: E402
from minutely.docx_form import Form  # noqa: E402
from minutely.transcribe import fmt_time, is_echo, recommend  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"'
TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
BORDERS = "<w:tblBorders>" + "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>"  # fmt: skip
SECT = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'


def tc(width, inner):
    return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>{inner}</w:tc>'


def p(text="", ppr="", rpr=""):
    run = f"<w:r>{rpr}<w:t>{text}</w:t></w:r>" if text else ""
    return f'<w:p w14:paraId="0A0B0C0D" w:rsidR="00112233">{ppr}{run}</w:p>'


BOLD = "<w:rPr><w:b/><w:bCs/></w:rPr>"
IND = '<w:pPr><w:ind w:left="360"/></w:pPr>'
# 지난 회의 내용이 들어 있는 양식 : 제목 / 기본 정보 표 / 줄이 늘어나는 할 일 표 / 구역 나누기 문단
FILLED = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>'
    + p("주간 회의록", '<w:pPr><w:jc w:val="center"/></w:pPr>', BOLD)
    + f'<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/>{BORDERS}</w:tblPr><w:tblGrid><w:gridCol w:w="2000"/><w:gridCol w:w="7000"/></w:tblGrid>'
    + "<w:tr>" + tc(2000, p("일시", rpr=BOLD)) + tc(7000, p("2026년 1월 5일 10:00")) + "</w:tr>"
    + "<w:tr>" + tc(2000, p("내용", rpr=BOLD)) + tc(7000, p("1. 지난 안건", rpr=BOLD) + p("1) 지난 회의의 항목", IND) + p("", IND)) + "</w:tr>"
    + "</w:tbl>"
    + p()
    + f'<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/>{BORDERS}</w:tblPr><w:tblGrid><w:gridCol w:w="1000"/><w:gridCol w:w="6000"/><w:gridCol w:w="2000"/></w:tblGrid>'
    + "<w:tr>" + tc(1000, p("번호", rpr=BOLD)) + tc(6000, p("할 일", rpr=BOLD)) + tc(2000, p("담당", rpr=BOLD)) + "</w:tr>"
    + "<w:tr>" + tc(1000, p("1")) + tc(6000, p("지난 할 일")) + tc(2000, p("지난 담당")) + "</w:tr>"
    + "<w:tr>" + tc(1000, p()) + tc(6000, p()) + tc(2000, p()) + "</w:tr>"
    + "</w:tbl>"
    + f"<w:p><w:pPr>{SECT}</w:pPr></w:p>"
    + f"{SECT}</w:body></w:document>"
)  # fmt: skip
BLANK = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body><w:p/>{SECT}</w:body></w:document>'


def make_docx(path, document_xml):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("word/document.xml", document_xml)


def raises(fn):
    try:
        fn()
    except SystemExit as e:
        return str(e)
    raise AssertionError("오류가 나야 하는데 나지 않았다")


def test_fill_filled_form(tmp=None):
    tmp = Path(tmp or tempfile.mkdtemp())
    src, out = tmp / "가상양식.docx", tmp / "가상양식_결과.docx"
    out.unlink(missing_ok=True)
    make_docx(src, FILLED)
    form = Form(src)
    report = form.report()
    assert "T1.R1.C2" in report and "T2.R3.C3" in report and "구역 나누기" in report
    item = form.by_addr["T1.R2.C2"].sub("p")[1].ptype  # 들여쓴 항목 문단의 유형
    head = form.by_addr["T1.R2.C2"].sub("p")[0].ptype
    spec = {
        "fill": {
            "T1.R1.C2": "2026년 3월 4일 14:00 (끝난 시각 확인 필요)",
            "T1.R2.C2": [{"type": head, "text": "1. 새 안건 <가> & 나"}, {"type": item, "text": "1) 첫 항목\n둘째 줄"}, {"type": item, "text": ""}],
        },
        "rows": [{"row": "T2.R2", "through": "T2.R3", "values": [["1", "견적 보내기", "확인 필요"], ["2", "일정 잡기", "김가상"], ["3", "자료 정리"]]}],
        "replace": [{"old": "주간", "new": "월간"}],
    }  # fmt: skip
    left = form.fill(spec, out)
    assert "T1.R1.C1" in left and "T1.R2.C2" not in left and "T2.R2" not in left  # 항목 이름 셀만 '그대로 둔 자리'로 나온다

    done = Form(out)
    assert done.by_addr["B1"].text == "월간 회의록"
    assert done.by_addr["T1.R1.C2"].sub("p")[0].text.startswith("2026년 3월 4일")
    body = done.by_addr["T1.R2.C2"].sub("p")
    assert [x.text for x in body] == ["1. 새 안건 <가> & 나", "1) 첫 항목\n둘째 줄", ""]
    assert [x.ptype for x in body] == [done.by_addr["T1.R2.C1"].sub("p")[0].ptype, body[1].ptype, body[1].ptype]  # 굵은 제목 / 들여쓴 항목
    assert 'w:left="360"' in done.xml[body[1].start : body[1].end]
    rows = done.by_addr["T2"].sub("tr")
    assert len(rows) == 4 and done.cell_text(done.by_addr["T2.R4.C2"]) == "자료 정리" and done.cell_text(done.by_addr["T2.R4.C3"]) == ""
    assert "paraId" not in done.xml[rows[1].start : rows[3].end]  # 복제한 행에 같은 번호가 되풀이되지 않는다

    assert "덮어쓰지" in raises(lambda: form.fill(spec, out))  # 이미 있는 파일
    assert "덮어쓰지" in raises(lambda: form.fill(spec, src))  # 양식 자신
    assert "구역 나누기" in raises(lambda: form.fill({"fill": {"B3": "x"}}, tmp / "x.docx"))
    assert "없는 자리" in raises(lambda: form.fill({"fill": {"T9.R1.C1": "x"}}, tmp / "x.docx"))
    assert "꼭 한 번" in raises(lambda: form.fill({"replace": [{"old": "지난", "new": "x"}]}, tmp / "x.docx"))
    assert "두 번" in raises(lambda: form.fill({"fill": {"T2.R2.C1": "x"}, "rows": [{"row": "T2.R2", "values": []}]}, tmp / "x.docx"))
    assert not (tmp / "x.docx").exists()


def test_fill_blank_page(tmp=None):
    tmp = Path(tmp or tempfile.mkdtemp())
    src, out = tmp / "빈양식.docx", tmp / "빈양식_결과.docx"
    out.unlink(missing_ok=True)
    make_docx(src, BLANK)
    form = Form(src)
    assert "빈 문서" in form.report() and "녹음 종류" in form.report()
    form.fill({"fill": {"B1": [{"text": "회의록", "bold": True, "align": "center"}, "", {"text": "1. 회의 내용 정리", "bold": True}, {"text": "1) 가상 항목", "indent": 360}]}}, out)  # fmt: skip
    done = Form(out)
    ps = done.root.sub("p")
    assert [x.text for x in ps] == ["회의록", "", "1. 회의 내용 정리", "1) 가상 항목"]
    assert '<w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/></w:rPr>' in done.xml
    assert '<w:pPr><w:ind w:left="360"/></w:pPr>' in done.xml


def test_compare():
    clova = "﻿가상 녹음\n2026.03.04 수 오후 2:00 ・ 3분 0초\n홍길동\n\n\n참석자 1 00:01\n견적서는 내일 보내겠습니다.\n\n참석자 2 00:20\n네 알겠습니다.\n\n참석자 1 01:05\n다음 주 화요일에 다시 봅시다.\n"
    header, utts = compare.parse_clova(clova)
    assert header[0] == "가상 녹음" and len(utts) == 3 and utts[2] == {"speaker": "참석자 1", "start": 65, "text": "다음 주 화요일에 다시 봅시다."}
    assert compare.to_sec("1:02:03") == 3723
    whisper = {
        "meta": {"start": 0, "end": 120, "model": "small", "recorded_at": None},
        "segments": [
            {"start": 1.0, "end": 5.0, "text": "견적서는 내일 보내겠습니다", "shaky": False},
            {"start": 20.5, "end": 22.0, "text": "네 알겠습니다", "shaky": False},
            {"start": 65.0, "end": 70.0, "text": "전혀 다른 말이 적혔다", "shaky": True},
        ],
    }
    text = compare.build(whisper, header, utts)
    first, second = text.split("## 01:00 ~ 02:00")
    assert "일치도 1.00" in first and "확인 필요 후보" not in first
    assert "두 전사가 많이 다름" in second and "(?) 전혀 다른 말" in second and "확인 필요 후보 1곳" in second
    assert compare.speaker_share(utts) == [("참석자 1", 2, 0.8), ("참석자 2", 1, 0.2)]  # 글자 수 24 : 6
    assert "화자 2명 · 발화 비율(글자 수) : 참석자 1 80% (2회), 참석자 2 20% (1회)" in text
    assert "클로바 전체" not in text  # 전체를 받아썼으면 같은 줄을 두 번 쓰지 않는다


def test_speaker_share_edges():
    assert compare.speaker_share([]) == []
    assert compare.speaker_share([{"speaker": "참석자 1", "start": 0, "text": "혼자 말합니다"}]) == [("참석자 1", 1, 1.0)]  # 강연
    assert compare.speaker_share([{"speaker": "A", "start": 0, "text": "..."}]) == [("A", 1, 0.0)]  # 글자 0 → 0 으로 나누지 않는다
    whisper = {"meta": {"start": 0, "end": 60, "model": "small", "recorded_at": None}, "segments": []}
    assert "화자 0명" in compare.build(whisper, [], [{"speaker": "A", "start": 600, "text": "구간 밖"}])  # 구간 밖 발화만 있음
    # 구간만 받아썼으면 클로바 전체의 비율도 함께 낸다(녹음 종류는 전체로 정한다)
    part = compare.build(whisper, [], [{"speaker": "A", "start": 10, "text": "가나다"}, {"speaker": "B", "start": 600, "text": "가나다라마바사"}])
    assert "화자 1명 · 발화 비율(글자 수) : A 100% (1회)" in part
    assert "클로바 전체 : 화자 2명 · 발화 비율(글자 수) : B 70% (1회), A 30% (1회)" in part


def test_time_and_recommend():
    assert fmt_time(75) == "01:15" and fmt_time(3723) == "1:02:03" and fmt_time(75, hours=True) == "0:01:15"
    assert recommend(3300, "cpu")["recommended_model"] == "small" and recommend(3300, "cuda")["recommended_model"] == "large-v3"
    hot = ["가나상사", "재고현황"]
    assert is_echo("가나상사, 재고현황, 가나상사", hot) and not is_echo("가나상사에서 재고현황 화면을 요청했다", hot) and not is_echo("네", [])


if __name__ == "__main__":
    keep = sys.argv[1] if len(sys.argv) > 1 else None
    test_fill_filled_form(keep)
    test_fill_blank_page(keep)
    test_compare()
    test_speaker_share_edges()
    test_time_and_recommend()
    print("ok")
