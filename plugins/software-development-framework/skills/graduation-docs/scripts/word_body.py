"""Export a validated, standalone graduation document body with native Word numbering."""

import argparse
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from plain_text import marker, paragraphs, read_packet


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PKG = "http://schemas.openxmlformats.org/package/2006"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml"
LEVELS = (
    ("chineseCountingThousand", "%1、", "nothing", 420),
    ("decimal", "%2.", "space", 210),
    ("decimal", "（%3）", "nothing", 525),
)
FONTS = ('<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/>'
         '<w:sz w:val="21"/><w:lang w:val="en-US" w:eastAsia="zh-CN"/>')


def num_pr(index):
    return f'<w:numPr><w:ilvl w:val="{index}"/><w:numId w:val="1"/></w:numPr>'


def styles():
    headings = []
    for i in range(3):
        bold = '<w:rPr><w:b/></w:rPr>' if i == 1 else ''
        headings.append(f"""
        <w:style w:type="paragraph" w:styleId="Heading{i+1}">
          <w:name w:val="heading {i+1}"/><w:basedOn w:val="Normal"/><w:next w:val="Body"/>
          <w:qFormat/>
          <w:pPr><w:keepLines/>{num_pr(i)}<w:jc w:val="left"/><w:outlineLvl w:val="{i}"/></w:pPr>
          {bold}
        </w:style>""")
    return f"""<w:styles xmlns:w="{W}">
      <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
        <w:name w:val="Normal"/>
        <w:pPr><w:overflowPunct w:val="1"/><w:spacing w:before="0" w:after="0" w:line="360" w:lineRule="auto"/></w:pPr>
        <w:rPr>{FONTS}</w:rPr>
      </w:style>
      <w:style w:type="paragraph" w:styleId="Body">
        <w:name w:val="正文段落"/><w:basedOn w:val="Normal"/><w:qFormat/>
        <w:pPr><w:ind w:firstLine="420" w:firstLineChars="200"/><w:jc w:val="both"/></w:pPr>
      </w:style>
      {''.join(headings)}
    </w:styles>"""


def numbering():
    levels = []
    for i, (fmt, pattern, suffix, indent) in enumerate(LEVELS):
        restart = f'<w:lvlRestart w:val="{i}"/>' if i else ''
        levels.append(f"""
        <w:lvl w:ilvl="{i}">
          <w:start w:val="1"/><w:numFmt w:val="{fmt}"/>{restart}
          <w:pStyle w:val="Heading{i+1}"/><w:suff w:val="{suffix}"/>
          <w:lvlText w:val="{pattern}"/><w:lvlJc w:val="left"/>
          <w:pPr><w:ind w:left="{indent}" w:hanging="{indent}"/></w:pPr>
          <w:rPr>{FONTS}</w:rPr>
        </w:lvl>""")
    return f"""<w:numbering xmlns:w="{W}">
      <w:abstractNum w:abstractNumId="0">
        <w:multiLevelType w:val="multilevel"/>{''.join(levels)}
      </w:abstractNum>
      <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
    </w:numbering>"""


def hanging_override(p):
    """Widen the continuation margin only for numbers longer than the style default."""
    if not p.level:
        return ""
    extra = len(p.prefix) - len(marker(p.level, 1))
    if not extra:
        return ""
    width = LEVELS[p.level - 1][3] + extra * (210 if p.level == 1 else 105)
    return f'<w:ind w:left="{width}" w:hanging="{width}"/>'


def document(packet):
    items = paragraphs(packet)
    if packet.get("parents"):
        raise ValueError("Word 正文需带全父级，请将所有父标题移入 blocks")
    body = []
    for p in items:
        if "\ufffe" in p.text or "\uffff" in p.text:
            raise ValueError("正文含 XML 不允许的字符")
        style = f"Heading{p.level}" if p.level else "Body"
        keep = "<w:keepNext/>" if p.heading else ""
        # Direct numPr would override the level when the user changes heading styles.
        body.append(f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{keep}{hanging_override(p)}</w:pPr>'
                    f'<w:r><w:t xml:space="preserve">{escape(p.text)}</w:t></w:r></w:p>')
    return f"""<w:document xmlns:w="{W}"><w:body>{''.join(body)}
      <w:sectPr>
        <w:pgSz w:w="11906" w:h="16838"/>
        <w:pgMar w:top="1440" w:bottom="1440" w:left="1800" w:right="1800"
                 w:header="720" w:footer="720" w:gutter="0"/>
      </w:sectPr>
    </w:body></w:document>"""


def relationships(*targets):
    links = ''.join(f'<Relationship Id="rId{i}" Type="{OFFICE}/{kind}" Target="{path}"/>'
                    for i, (kind, path) in enumerate(targets, 1))
    return f'<Relationships xmlns="{PKG}/relationships">{links}</Relationships>'


def save(path, xml):
    if path.suffix.lower() != ".docx":
        raise ValueError("请在已有目录中指定新的 .docx 文件")
    # Publish only a closed ZIP. On Windows rename also refuses existing destinations.
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp, ZipFile(tmp, "w", ZIP_DEFLATED) as package:
            package.writestr("[Content_Types].xml", f"""<Types xmlns="{PKG}/content-types">
              <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
              <Default Extension="xml" ContentType="application/xml"/>
              <Override PartName="/word/document.xml" ContentType="{MIME}.document.main+xml"/>
              <Override PartName="/word/styles.xml" ContentType="{MIME}.styles+xml"/>
              <Override PartName="/word/numbering.xml" ContentType="{MIME}.numbering+xml"/>
            </Types>""")
            package.writestr("_rels/.rels", relationships(("officeDocument", "word/document.xml")))
            package.writestr("word/_rels/document.xml.rels",
                             relationships(("styles", "styles.xml"), ("numbering", "numbering.xml")))
            package.writestr("word/document.xml", xml)
            package.writestr("word/styles.xml", styles())
            package.writestr("word/numbering.xml", numbering())
        if os.name == "nt":
            os.rename(tmp.name, path)
        else:
            os.link(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从标准输入生成可编辑的独立 Word 正文")
    parser.add_argument("--out", type=Path, required=True, help="全新的 .docx 路径")
    args = parser.parse_args()
    try:
        save(args.out, document(read_packet()))
    except FileExistsError:
        sys.exit("目标已存在，请指定新文件名")
    except (ValueError, RecursionError, OSError) as error:
        sys.exit(f"导出失败，{error}")
