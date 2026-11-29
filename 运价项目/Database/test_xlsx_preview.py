import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ops.xlsx_preview import XlsxPreviewError, build_xlsx_preview


def write_minimal_xlsx(path: Path) -> None:
    workbook = '''<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="运价" sheetId="1" r:id="rId1"/></sheets></workbook>'''
    rels = '''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'''
    theme = '''<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:themeElements><a:clrScheme name="Test"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2><a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2><a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4><a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6><a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme></a:themeElements></a:theme>'''
    styles = '''<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="176" formatCode="yyyy/m/d;@"/></numFmts><fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><color theme="1"/><sz val="12"/><name val="Arial"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor theme="0" tint="-0.15"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="2"><border/><border><left style="thin"><color rgb="FF8EA9C1"/></left><right style="thin"><color rgb="FF8EA9C1"/></right><top style="thin"><color rgb="FF8EA9C1"/></top><bottom style="thin"><color rgb="FF8EA9C1"/></bottom></border></borders><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf><xf numFmtId="176" fontId="0" fillId="0" borderId="1" applyAlignment="1"><alignment horizontal="center"/></xf></cellXfs></styleSheet>'''
    sheet = '''<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="14"/><col min="2" max="2" width="9"/></cols><sheetData><row r="1" ht="24"><c r="A1" s="1" t="inlineStr"><is><t>青岛运价</t></is></c><c r="B1" s="1"/><c r="Z100" s="1"/></row><row r="2" ht="20"><c r="A2" t="inlineStr"><is><t>Qingdao</t></is></c><c r="B2"><v>1600</v></c></row><row r="3"><c r="A3" s="2"><v>46327</v></c><c r="B3" t="inlineStr"><is><t>USD</t></is></c></row></sheetData><mergeCells count="1"><mergeCell ref="A1:B1"/></mergeCells></worksheet>'''
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/styles.xml", styles)
        archive.writestr("xl/theme/theme1.xml", theme)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


class XlsxPreviewTests(unittest.TestCase):
    def test_preserves_visible_range_layout_and_cell_styles(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rates.xlsx"
            write_minimal_xlsx(path)
            preview = build_xlsx_preview(path)

        sheet = preview["sheets"][0]
        self.assertEqual(("运价", 3, 2, 1), (sheet["name"], sheet["max_row"], sheet["max_col"], sheet["merges"]))
        first = sheet["rows"][0]["cells"][0]
        self.assertEqual(("青岛运价", 2), (first["v"], first.get("cs")))
        header_style = preview["styles"][str(first["s"])]
        self.assertIn("background-color:#D9D9D9", header_style)
        self.assertIn("color:#000000", header_style)
        self.assertIn("font-weight:700", header_style)
        self.assertIn("border-left:1px solid #8EA9C1", header_style)
        self.assertEqual("2026/11/01", sheet["rows"][2]["cells"][0]["v"])
        self.assertNotIn(str(path), json.dumps(preview, ensure_ascii=False))

    def test_rejects_non_xlsx_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.xlsx"
            path.write_bytes(b"not a zip")
            with self.assertRaises(XlsxPreviewError):
                build_xlsx_preview(path)


if __name__ == "__main__":
    unittest.main()
