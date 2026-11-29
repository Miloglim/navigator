import importlib.util
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from freight_flow.services.production import source_for_message
from freight_flow.services.production import normalize_candidate_dates
from freight_flow.services.workflow import source_row_key
from freight_flow.transport.documents import XLSX_MAIN_NS, document_text
from freight_flow.transport.production import Production
from freight_flow.transport.store import Store


PROJECT = Path(__file__).resolve().parents[2]
PDF_FIXTURES_AVAILABLE = bool(importlib.util.find_spec('reportlab') and importlib.util.find_spec('pdfplumber'))


def write_xlsx(path, sheet_name, rows):
    """Create a small standards-compliant workbook without third-party packages."""
    shared = []
    shared_index = {}
    sheet_rows = []
    for row_number, values in enumerate(rows, 1):
        cells = []
        for column, value in enumerate(values, 1):
            reference = chr(64 + column) + str(row_number)
            if value is None or value == '':
                continue
            if isinstance(value, datetime):
                serial = (value.date() - datetime(1899, 12, 30).date()).days
                cells.append(f'<c r="{reference}" s="1"><v>{serial}</v></c>')
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cells.append(f'<c r="{reference}"><v>{value}</v></c>')
            else:
                text = str(value)
                if text not in shared_index:
                    shared_index[text] = len(shared)
                    shared.append(text)
                cells.append(f'<c r="{reference}" t="s"><v>{shared_index[text]}</v></c>')
        sheet_rows.append(f'<row r="{row_number}">{"".join(cells)}</row>')
    shared_xml = ''.join(f'<si><t>{escape(value)}</t></si>' for value in shared)
    payloads = {
        '[Content_Types].xml': '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>''',
        '_rels/.rels': '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''',
        'xl/workbook.xml': f'''<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="{escape(sheet_name)}" sheetId="1" r:id="rId1"/></sheets></workbook>''',
        'xl/_rels/workbook.xml.rels': '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>''',
        'xl/sharedStrings.xml': f'<?xml version="1.0" encoding="UTF-8"?><sst xmlns="{XLSX_MAIN_NS}">{shared_xml}</sst>',
        'xl/styles.xml': f'''<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="{XLSX_MAIN_NS}"><fonts count="1"><font/></fonts><fills count="1"><fill/></fills><borders count="1"><border/></borders>
<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>''',
        'xl/worksheets/sheet1.xml': f'''<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="{XLSX_MAIN_NS}"><sheetData>{''.join(sheet_rows)}</sheetData></worksheet>''',
    }
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, value in payloads.items():
            archive.writestr(name, value)


class FakeLedger:
    def images_dir(self):
        return str(PROJECT / 'Database/images')


class DocumentTests(unittest.TestCase):
    def test_xlsx_projection_preserves_sheet_and_physical_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'MCC青岛合约.xlsx'
            write_xlsx(path, 'BAS+Surcharges', [
                ['MCC'], [],
                ['COUNTRY', 'POL', 'POD', '20GP', '40HC', '有效期'],
                ['泰国', 'Qingdao', 'Bangkok,TH', 1600, 1700, datetime(2026, 11, 1)],
            ])

            parsed = document_text(path, path.name)

            self.assertFalse(parsed['truncated'])
            self.assertEqual(parsed['sheets'][0]['name'], 'BAS+Surcharges')
            self.assertIn('A3=COUNTRY', parsed['text'])
            self.assertIn('D4=1600', parsed['text'])
            self.assertIn('2026-11-01 00:00:00', parsed['text'])

    def test_message_file_resource_is_preserved_without_treating_it_as_image(self):
        message = {
            'openMessageId': 'msg-file', 'createTime': '2026-10-27 10:36:23',
            'sender': '李希桐Alan', 'content': '[文件] MCC青岛合约 (140).xlsx fileId: file-safe',
            'resourceRefs': [{
                'contentType': 'file', 'resourceId': 'file-safe', 'resourceIdType': 'fileId',
                'type': 'fileId', 'name': 'MCC青岛合约 (140).xlsx',
                'download': {'arguments': {'resource-id': 'file-safe', 'type': 'fileId'},
                             'ready': True, 'missing': []},
            }],
        }
        source = source_for_message({'name': '青岛-东南亚群', 'cid': 'cid', 'default_pol': '青岛'},
                                    message, '群规范')

        self.assertEqual(source['file_ids'], ['file-safe'])
        self.assertEqual(source['file_resources'][0]['name'], 'MCC青岛合约 (140).xlsx')
        self.assertEqual(source['media_ids'], [])

    def test_file_materialization_downloads_and_projects_before_agent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            adapter = Production(PROJECT, root, Store(root / 'control.db'), None, ledger=FakeLedger())

            def fake_dws(args, cwd):
                write_xlsx(Path(cwd) / 'MCC青岛合约 (140).xlsx', 'BAS+Surcharges', [
                    ['MCC'], ['POL', 'POD', '20GP', '40HC'],
                    ['Qingdao', 'Bangkok,TH', 1600, 1700],
                ])
                return {'localPath': 'MCC青岛合约 (140).xlsx', 'sizeBytes': 100}

            adapter._dws = fake_dws
            path, digest, name, parsed = adapter.materialize_file(root, {
                'resource_id': 'safe-file-id', 'name': 'MCC青岛合约 (140).xlsx'})

            self.assertTrue(path.is_file())
            self.assertEqual(len(digest), 64)
            self.assertEqual(name, 'MCC青岛合约 (140).xlsx')
            self.assertEqual(parsed['sheets'][0]['name'], 'BAS+Surcharges')
            self.assertIn('B3=Bangkok,TH', parsed['text'])

    @unittest.skipUnless(PDF_FIXTURES_AVAILABLE, 'PDF optional test libraries are not installed')
    def test_pdf_projection_keeps_page_and_line_evidence(self):
        from reportlab.pdfgen import canvas
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'MSC中东运价.pdf'
            pdf = canvas.Canvas(str(path))
            pdf.drawString(72, 760, 'MSC Qingdao to Jebel Ali')
            pdf.drawString(72, 740, '20GP 1600 / 40HQ 2600 valid 2026-11-01 to 2026-11-07')
            pdf.save()

            parsed = document_text(path, path.name)

            self.assertEqual(parsed['suffix'], '.pdf')
            self.assertEqual(parsed['pages'][0]['page'], 1)
            self.assertIn('PDF 第 1 页', parsed['text'])
            self.assertIn('MSC Qingdao to Jebel Ali', parsed['text'])

    @unittest.skipUnless(PDF_FIXTURES_AVAILABLE, 'PDF optional test libraries are not installed')
    def test_pdf_without_text_fails_visibly_instead_of_guessing(self):
        from reportlab.pdfgen import canvas
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scanned.pdf'
            pdf = canvas.Canvas(str(path))
            pdf.showPage()
            pdf.save()

            with self.assertRaisesRegex(ValueError, '需要 OCR/视觉识别'):
                document_text(path, path.name)

    def test_document_source_rows_are_valid_evidence_keys(self):
        self.assertEqual(source_row_key({'_source_row': 'file:BAS+Surcharges:row:7'}),
                         'file:BAS+Surcharges:row:7')
        self.assertEqual(source_row_key({'_source_row': 'pdf:1:table:2:row:14'}),
                         'pdf:1:table:2:row:14')
        self.assertEqual(source_row_key({'_source_row': 'pdf:2:line:11'}), 'pdf:2:line:11')

    def test_pdf_weekday_schedule_is_note_not_etd(self):
        normalized = normalize_candidate_dates(
            {'ETD': '周二', '有效期开始': '2026-11-02', '有效期截止': '2026-11-08',
             '备注': 'CY/CY；Direct'},
            datetime(2026, 10, 26).date())
        self.assertEqual(normalized['ETD'], '')
        self.assertIn('船期:周二', normalized['备注'])


if __name__ == '__main__':
    unittest.main()
