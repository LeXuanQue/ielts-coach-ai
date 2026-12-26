# ruff: noqa: E501
"""Build the Word report from docs/REPORT.md in the format of the HCMIU CSE report template.

Usage (Windows with Microsoft Word, which fills in the contents and the lists of figures/tables):
    uv run python docs/tools/build_report_docx.py

Format: Letter paper, Times New Roman 12, double spacing, left margin 1.5 in and 1 in elsewhere,
roman page numbers before chapter 1, figure titles below and table titles above.
Source: https://it.hcmiu.edu.vn/wp-content/uploads/2024/03/M01_Intern-report-template.docx

The Markdown above ``<!-- contents -->`` becomes the cover page. ``[[...]]`` marks a detail that is
still missing; it is highlighted in yellow and reported.
"""

import argparse
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

DOCS_DIR = Path(__file__).resolve().parents[1]
EMU_PER_INCH = 914400
TEXT_WIDTH_DXA = 8640  # 8.5 in paper - 1.5 in left - 1 in right
TEXT_WIDTH_EMU = 6 * EMU_PER_INCH
MAX_IMAGE_HEIGHT_EMU = 7 * EMU_PER_INCH
LOGO_EMU = int(1.5 * EMU_PER_INCH)
DOUBLE, SINGLE = 480, 240  # line spacing: 240 is one line
BODY, SMALL = 24, 20  # font sizes in half points

CONTENTS_MARK = re.compile(r"<!-- contents\b.*?-->", re.DOTALL)
PLACEHOLDER = re.compile(r"\[\[(.+?)\]\]")
COVER_FIELD = re.compile(r"^\*\*(.+?):\*\*\s*(.+?)\s*$")
IMAGE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")
TABLE_RULE = re.compile(r"^\|[\s:|-]+\|$")
ORDERED = re.compile(r"^(\d+\.)\s+(.*)$")
REFERENCE = re.compile(r"^(\[\d+\])\s+(.*)$")
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
CENTRE = '<w:jc w:val="center"/>'


def _style(style_id: str, name: str, ppr: str = "", rpr: str = "") -> str:
    return (
        f'<w:style w:type="paragraph" w:styleId="{style_id}"><w:name w:val="{name}"/>'
        f'<w:basedOn w:val="Normal"/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>'
    )


def _spacing(before: int = 0, after: int = 0, line: int = SINGLE) -> str:
    rule = "exact" if line == DOUBLE else "auto"  # exactly 24 pt is two lines of 12 pt text
    return f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="{rule}"/>'


def _size(half_points: int) -> str:
    return f'<w:sz w:val="{half_points}"/><w:szCs w:val="{half_points}"/>'


DOTTED_TAB = f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{TEXT_WIDTH_DXA}"/></w:tabs>'
STYLES_XML = (
    f"{XML}<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>"
    '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/>'
    f'{_size(BODY)}<w:lang w:val="en-GB"/></w:rPr></w:rPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    + _style(
        "BodyText",
        "Body Text",
        f'{_spacing(line=DOUBLE)}<w:ind w:firstLine="720"/>',
    )
    + _style(
        "ListItem",
        "List Item",
        f'{_spacing(line=DOUBLE)}<w:ind w:left="720" w:hanging="360"/>',
    )
    + _style(
        "Reference", "Reference", f'{_spacing(after=160)}<w:ind w:left="600" w:hanging="600"/>'
    )
    + _style(
        "Heading1",
        "heading 1",
        f'<w:keepNext/><w:pageBreakBefore/>{_spacing(after=360)}{CENTRE}<w:outlineLvl w:val="0"/>',
        f"<w:b/>{_size(28)}",
    )
    + _style(
        "Heading2",
        "heading 2",
        f'<w:keepNext/>{_spacing(before=240, after=120)}<w:outlineLvl w:val="1"/>',
        "<w:b/>",
    )
    + _style(
        "FrontHeading",
        "Front Heading",
        f"<w:keepNext/>{_spacing(after=300)}{CENTRE}",
        f"<w:b/>{_size(28)}",
    )
    + _style("FigureTitle", "Figure Title", f"{_spacing(before=80, after=280)}{CENTRE}")
    + _style("TableTitle", "Table Title", f"<w:keepNext/>{_spacing(before=200, after=100)}{CENTRE}")
    + _style("TOC1", "toc 1", f"{DOTTED_TAB}{_spacing(before=120, after=40)}", "<w:b/>")
    + _style("TOC2", "toc 2", f'{DOTTED_TAB}{_spacing(after=40)}<w:ind w:left="360"/>')
    + _style("TableofFigures", "table of figures", f"{DOTTED_TAB}{_spacing(after=120)}")
    + "</w:styles>"
)
SETTINGS_XML = (
    f"{XML}<w:settings {W}><w:doNotAutoCompressPictures/><w:compat>"
    '<w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
    "</w:compat></w:settings>"
)
FOOTER_XML = f'{XML}<w:ftr {W}><w:p><w:pPr>{CENTRE}</w:pPr><w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>'


def _curly(text: str) -> str:
    """Typographic quotation marks and apostrophes."""
    text = re.sub(r'(^|[\s(\[])"', r"\1“", text).replace('"', "”")
    return re.sub(r"(^|[\s(\[])'", r"\1‘", text).replace("'", "’")


def _run(
    text: str,
    *,
    size: int = 0,
    bold: bool = False,
    italic: bool = False,
    code: bool = False,
    mark: bool = False,
) -> str:
    text = text if code else _curly(text)
    rpr = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>' if code else ""
    rpr += ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "")
    if code:
        rpr += _size((size or BODY) - 3)
    elif size:
        rpr += _size(size)
    rpr += '<w:highlight w:val="yellow"/>' if mark else ""
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _with_missing(text: str, *, size: int, bold: bool = False) -> str:
    """Plain text in which every ``[[missing detail]]`` is highlighted."""
    parts = enumerate(PLACEHOLDER.split(text))
    return "".join(
        _run(f"[{t}]" if n % 2 else t, size=size, bold=bold, mark=bool(n % 2))
        for n, t in parts
        if t
    )


def _inline(text: str, *, size: int = 0, bold: bool = False) -> str:
    """Runs for Markdown text with **bold**, *italic* and `code`."""
    out = []
    for token in INLINE.split(text):
        if not token:
            continue
        if token.startswith("`"):
            out.append(_run(token[1:-1], size=size, bold=bold, code=True))
        elif token.startswith("**"):
            parts = enumerate(token[2:-2].split("`"))
            out += [_run(t, size=size, bold=True, code=bool(n % 2)) for n, t in parts if t]
        elif token.startswith("*") and len(token) > 2:
            out.append(_run(token[1:-1], size=size, bold=bold, italic=True))
        else:
            out.append(_run(token, size=size, bold=bold))
    return "".join(out)


def _p(runs: str, style: str = "Normal", ppr: str = "") -> str:
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{ppr}</w:pPr>{runs}</w:p>'


def _field(instruction: str) -> str:
    return (
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r><w:instrText xml:space="preserve"> {instruction} </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Press F9 to update.</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
    )


def _title(text: str, kind: str) -> str:
    """A figure or table title; its number is a SEQ field, which the lists of figures/tables collect."""
    label, _, rest = text.partition(" – ")
    chapter, _, number = label.rpartition(".")
    counted = f'<w:fldSimple w:instr=" SEQ {kind} \\r {number} ">{_run(number)}</w:fldSimple>'
    return _p(_run(f"{chapter}.") + counted + _run(" – ") + _inline(rest), f"{kind}Title")


def _section(page_numbers: str, *, footer: bool) -> str:
    link = (
        f'<w:footerReference w:type="default" r:id="rIdFooter" xmlns:r="{OFFICE}"/>'
        if footer
        else ""
    )
    return (
        f'<w:sectPr>{link}<w:type w:val="nextPage"/><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="2160" w:header="720" w:footer="720" w:gutter="0"/>'
        f"{page_numbers}</w:sectPr>"
    )


def _rows(lines: list[str]) -> list[list[str]]:
    """Cells of a Markdown table, without the rule under its header."""
    kept = (line.strip() for line in lines if line.strip().startswith("|"))
    return [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in kept
        if not TABLE_RULE.match(line)
    ]


def _column_widths(rows: list[list[str]]) -> list[int]:
    """Share the page width by how much text each column holds, within limits."""
    weights = [
        min(max(max(len(row[c]) for row in rows) ** 0.6, 4.2), 9.5) for c in range(len(rows[0]))
    ]
    return [int(TEXT_WIDTH_DXA * weight / sum(weights)) for weight in weights]


def _table(rows: list[list[str]], *, widths: list[int] | None = None, size: int = SMALL) -> str:
    widths = widths or _column_widths(rows)
    sides = ("top", "left", "bottom", "right", "insideH", "insideV")
    borders = "".join(
        f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for side in sides
    )
    out = [
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/>{CENTRE}<w:tblBorders>{borders}</w:tblBorders>'
        '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="90" w:type="dxa"/><w:right w:w="90" w:type="dxa"/></w:tblCellMar></w:tblPr>',
        "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>",
    ]
    for n, row in enumerate(rows):
        header = n == 0
        shade = '<w:shd w:val="clear" w:color="auto" w:fill="E7E6E6"/>' if header else ""
        ppr = (
            ("<w:keepNext/>" if n < len(rows) - 1 else "")
            + _spacing(50, 50)
            + (CENTRE if header else "")
        )
        out.append(
            "<w:tr><w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if header else "") + "</w:trPr>"
        )
        for cell, width in zip(row, widths, strict=True):
            render = _with_missing if PLACEHOLDER.search(cell) else _inline
            runs = render(cell, size=size, bold=header)
            out.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}<w:vAlign w:val="center"/></w:tcPr>{_p(runs, ppr=ppr)}</w:tc>'
            )
        out.append("</w:tr>")
    return "".join(out) + "</w:tbl>"


@dataclass
class Report:
    """Collects the document body and the pictures it uses."""

    root: Path
    body: list[str] = field(default_factory=list)
    pictures: list[Path] = field(default_factory=list)

    def picture(self, source: str, width: int = TEXT_WIDTH_EMU) -> str:
        path = self.root / source
        data = path.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError(f"{path} is not a PNG file")
        px_w, px_h = struct.unpack(">II", data[16:24])
        cx, cy = width, width * px_h // px_w
        if cy > MAX_IMAGE_HEIGHT_EMU:
            cx, cy = cx * MAX_IMAGE_HEIGHT_EMU // cy, MAX_IMAGE_HEIGHT_EMU
        self.pictures.append(path)
        n = len(self.pictures)
        drawing = "http://schemas.openxmlformats.org/drawingml/2006"
        run = (
            f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0" xmlns:wp="{drawing}/wordprocessingDrawing">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="{escape(path.name)}"/>'
            f'<a:graphic xmlns:a="{drawing}/main"><a:graphicData uri="{drawing}/picture"><pic:pic xmlns:pic="{drawing}/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="{escape(path.name)}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="rIdImage{n}" xmlns:r="{OFFICE}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
        )
        return _p(run, ppr=f"<w:keepNext/>{_spacing(before=160)}{CENTRE}")

    def _cover_line(
        self, text: str, size: int = BODY, *, before: int = 0, after: int = 100, bold: bool = False
    ) -> None:
        text = re.sub(r"<(https?://[^>]+)>", r"\1", text)
        self.body.append(
            _p(_with_missing(text, size=size, bold=bold), ppr=_spacing(before, after) + CENTRE)
        )

    def add_cover(self, markdown: str) -> None:
        lines = [line.strip() for line in markdown.splitlines() if line.strip()]
        title = next(line[2:] for line in lines if line.startswith("# "))
        logo = next(m[2] for line in lines if (m := IMAGE.match(line)))
        info = {m[1]: m[2] for line in lines if (m := COVER_FIELD.match(line))}
        parent, university = (part.strip().upper() for part in info.pop("University").split("–"))
        place = info.pop("Place and date")
        self._cover_line(parent, 26)
        self._cover_line(university, 28, bold=True)
        self._cover_line(info.pop("School").upper(), 26, bold=True)
        self.body.append(self.picture(logo, LOGO_EMU))
        self._cover_line(info.pop("Document").upper(), 32, before=360, after=240, bold=True)
        self._cover_line(title, 32, after=240, bold=True)
        self._cover_line(f"Course: {info.pop('Module')}", 26, after=360)
        self._cover_line("by", after=160)
        self.body.append(_table(_rows(lines), widths=[800, 4400, 2400], size=BODY))
        for n, (name, value) in enumerate(info.items()):
            self._cover_line(f"{name}: {value}", before=360 if n == 0 else 0)
        self._cover_line(place, before=480, after=0, bold=True)
        self.body.append(_p("", ppr=_section("", footer=False)))

    def add_front_matter(self, abbreviations: str) -> None:
        lists = (
            ("TABLE OF CONTENTS", r'TOC \o "1-2" \h \z'),
            ("LIST OF FIGURES", r'TOC \h \z \c "Figure"'),
            ("LIST OF TABLES", r'TOC \h \z \c "Table"'),
        )
        for heading, instruction in lists:
            self.body += [
                _p(_run(heading), "FrontHeading"),
                _p(_field(instruction)),
                _p('<w:r><w:br w:type="page"/></w:r>'),
            ]
        self.body.append(_p(_run("LIST OF ABBREVIATIONS"), "FrontHeading"))
        self.body.append(
            _table(
                _rows(abbreviations.splitlines()), widths=[2200, TEXT_WIDTH_DXA - 2200], size=BODY
            )
        )
        # the cover counts as page i without showing it, so the contents start at ii
        self.body.append(
            _p("", ppr=_section('<w:pgNumType w:fmt="lowerRoman" w:start="2"/>', footer=True))
        )

    def add_chapters(self, markdown: str) -> None:
        for block in re.split(r"\n\s*\n", markdown.strip()):
            self._add_block(block.strip().splitlines())
        self.body.append(_section('<w:pgNumType w:fmt="decimal" w:start="1"/>', footer=True))

    def _add_block(self, lines: list[str]) -> None:
        first = lines[0].strip()
        if first.startswith("## "):
            name = first[3:].upper()
            self.body.append(_p(_run(f"CHAPTER {name}" if name[0].isdigit() else name), "Heading1"))
        elif first.startswith("### "):
            self.body.append(_p(_inline(first[4:]), "Heading2"))
        elif image := IMAGE.match(first):
            self.body += [self.picture(image[2]), _title(image[1], "Figure")]
        elif first.startswith("*Table "):
            self.body.append(_title(first.strip("*"), "Table"))
        elif first.startswith("|"):
            self.body += [_table(_rows(lines)), _p("", ppr=_spacing(after=120))]
        elif reference := REFERENCE.match(first):
            self.body.append(
                _p(_run(reference[1]) + "<w:r><w:tab/></w:r>" + _inline(reference[2]), "Reference")
            )
        else:
            self._add_text([line.strip() for line in lines])

    def _add_text(self, lines: list[str]) -> None:
        """A paragraph, a list, or a paragraph that leads into a list."""
        text = " ".join(
            line for line in lines if not (ORDERED.match(line) or line.startswith("- "))
        )
        if text:
            self.body.append(_p(_inline(text), "BodyText"))
        for line in lines:
            ordered = ORDERED.match(line)
            if not ordered and not line.startswith("- "):
                continue
            label, item = (ordered[1], ordered[2]) if ordered else ("•", line[2:])
            self.body.append(_p(_run(label) + "<w:r><w:tab/></w:r>" + _inline(item), "ListItem"))

    def save(self, target: Path) -> None:
        word = "application/vnd.openxmlformats-officedocument.wordprocessingml"
        kinds = {
            "document": "document.main",
            "styles": "styles",
            "settings": "settings",
            "footer1": "footer",
        }
        types = "".join(
            f'<Override PartName="/word/{name}.xml" ContentType="{word}.{kind}+xml"/>'
            for name, kind in kinds.items()
        )
        links = "".join(
            f'<Relationship Id="rId{kind.title()}" Type="{OFFICE}/{kind}" Target="{name}.xml"/>'
            for name, kind in list(kinds.items())[1:]
        )
        links += "".join(
            f'<Relationship Id="rIdImage{n}" Type="{OFFICE}/image" Target="media/image{n}.png"/>'
            for n in range(1, len(self.pictures) + 1)
        )
        parts = {
            "[Content_Types].xml": f'{XML}<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>{types}</Types>',
            "_rels/.rels": f'{XML}<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="rId1" Type="{OFFICE}/officeDocument" Target="word/document.xml"/></Relationships>',
            "word/_rels/document.xml.rels": f'{XML}<Relationships xmlns="{PACKAGE}/relationships">{links}</Relationships>',
            "word/document.xml": f"{XML}<w:document {W}><w:body>{''.join(self.body)}</w:body></w:document>",
            "word/styles.xml": STYLES_XML,
            "word/settings.xml": SETTINGS_XML,
            "word/footer1.xml": FOOTER_XML,
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in parts.items():
                ET.fromstring(content.encode("utf-8"))  # fail here rather than in Word
                archive.writestr(name, content.encode("utf-8"))
            for n, path in enumerate(self.pictures, 1):
                archive.write(path, f"word/media/image{n}.png")


def update_fields_with_word(docx: Path) -> None:
    """Let Word fill in the contents and lists, so page numbers show as soon as the file is opened."""
    quoted = str(docx).replace("'", "''")
    script = (
        "$ErrorActionPreference='Stop'; $w = New-Object -ComObject Word.Application; $w.Visible = $false; $w.DisplayAlerts = 0;"
        f"try {{ $d = $w.Documents.Open('{quoted}'); [void]$d.Fields.Update(); $d.Repaginate(); [void]$d.Fields.Update(); $d.Save();"
        " 'pages: ' + $d.ComputeStatistics(2); $d.Close($false) } finally { $w.Quit() }"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True, text=True
    )
    print(result.stdout.strip())


def build(source: Path, target: Path) -> None:
    markdown = source.read_text(encoding="utf-8")
    cover, rest = CONTENTS_MARK.split(markdown, maxsplit=1)
    abbreviations, chapters = re.split(r"(?m)^(?=## 1\. )", rest, maxsplit=1)
    report = Report(source.parent)
    report.add_cover(cover)
    report.add_front_matter(abbreviations)
    report.add_chapters(re.sub(r"<!--.*?-->", "", chapters, flags=re.DOTALL))
    report.save(target)
    update_fields_with_word(target.resolve())
    print(f"built {target}")
    for missing in PLACEHOLDER.findall(markdown):
        print(f"STILL MISSING on the cover: {missing}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Word report from Markdown.")
    parser.add_argument("--input", type=Path, default=DOCS_DIR / "REPORT.md")
    parser.add_argument("--output", type=Path, default=DOCS_DIR / "IELTS_Coach_AI_Report.docx")
    args = parser.parse_args()
    build(args.input, args.output)


if __name__ == "__main__":
    main()
