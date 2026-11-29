import unittest
from datetime import date

from freight_flow.services import production


class ProductionDateTests(unittest.TestCase):
    anchor = date(2026, 10, 12)

    def test_explicit_full_dates_preserve_year(self):
        for value in ('2026/10/17', '2026.10.17', '2026-10-17', '2026/1/7'):
            expected = '2026-01-07' if value.endswith('/1/7') else '2026-10-17'
            self.assertEqual(production._date(value, self.anchor), expected)

    def test_existing_english_day_is_not_month_year(self):
        self.assertEqual(production._date('Oct-26', self.anchor), '2026-10-26')
        self.assertEqual(production._date('OCT.25', self.anchor), '2026-10-25')
        self.assertEqual(production._date('25 Oct.', self.anchor), '2026-10-25')
        self.assertEqual(production._date('1st November', self.anchor), '2026-11-01')
        self.assertEqual(production._date('October 24TH', self.anchor), '2026-10-24')

    def test_english_dates_with_year_time_and_weekday_annotation(self):
        self.assertEqual(production._date('NOV-04-2026 09:00', self.anchor), '2026-11-04')
        self.assertEqual(production._date('30 Oct 2026', self.anchor), '2026-10-30')
        self.assertEqual(production._date('2026-11-05 06:00(周四)', self.anchor), '2026-11-05')

    def test_english_dates_accept_two_digit_years_without_becoming_ranges(self):
        self.assertEqual(production._date('31-Oct-26', self.anchor), '2026-10-31')
        self.assertEqual(production._date('7-Nov-26', self.anchor), '2026-11-07')
        result = production.normalize_candidate_dates(
            {'有效期开始': '31-Oct-26', '有效期截止': '7-Nov-26'}, self.anchor)
        self.assertEqual((result['有效期开始'], result['有效期截止']),
                         ('2026-10-31', '2026-11-07'))

    def test_explicit_english_validity_range_still_uses_both_bounds(self):
        result = production.normalize_candidate_dates({'有效期开始': '31-Oct to 7-Nov'}, self.anchor)
        self.assertEqual((result['有效期开始'], result['有效期截止']),
                         ('2026-10-31', '2026-11-07'))

    def test_compact_month_range_at_message_start_is_validity_not_etd(self):
        source = '11.-7  cma 南美西 墨西哥'
        result = production.normalize_candidate_dates(
            {'ETD': '11.-7'}, self.anchor, source_text=source)
        self.assertEqual((result['有效期开始'], result['有效期截止'], result['ETD']),
                         ('2026-11-01', '2026-11-07', ''))
        self.assertIn('有效期原文:11.-7', result.get('备注', ''))

    def test_combined_inventory_ports_expand_without_losing_source_row(self):
        rows = production.expand_combined_ports(
            [{'pod': 'BRPEC/BRSUA/BRSSA', 'source_row': 'image:1:row:5'}], 'pod')
        self.assertEqual([row['pod'] for row in rows], ['BRPEC', 'BRSUA', 'BRSSA'])
        self.assertTrue(all(row['source_row'] == 'image:1:row:5' for row in rows))

    def test_candidate_source_range_aligns_to_matching_inventory_rows(self):
        records = [{'目的港': 'Nhava Sheva', '柜型': '40HQ/HC', '海运费USD': 3150,
                    '船名航次': 'SEASPAN BELLWETHER / 0103W', 'ETD': '2026-11-08',
                    '箱量': '3', '箱型箱量': '3*40HQ', '_source_row': 'image:1:row:2-4'}]
        inventory = [
            {'pod': 'Nhava Sheva', 'container': '40HQ/HC', 'price': 3150,
             '船名航次': 'SEASPAN BELLWETHER / 0103W', 'ETD': '2026-11-08',
             '箱量': '1', 'source_row': f'image:1:row:{row}'}
            for row in range(2, 9)
        ]
        aligned = production.align_candidates_to_inventory(records, inventory)
        self.assertEqual(aligned[0]['_source_row'], 'image:1:row:2-8')
        self.assertEqual(aligned[0]['箱量'], '7')
        self.assertEqual(aligned[0]['箱型箱量'], '7*40HQ')

    def test_alignment_uses_unique_source_pod_and_drops_exact_duplicate(self):
        records = [
            {'目的港': 'Hamad', '柜型': '40HQ/HC', '海运费USD': 12300,
             '船名航次': 'HMM PREMIUM / 0107W', 'ETD': '2026-11-10',
             '箱量': '1', '箱型箱量': '1*40HQ', '_source_row': 'image:1:row:30'},
            {'目的港': 'QATAR', '柜型': '40HQ/HC', '海运费USD': 12300,
             '船名航次': 'HMM PREMIUM / 0107W', 'ETD': '2026-11-10',
             '箱量': '1', '箱型箱量': '1*40HQ', '_source_row': 'image:1:row:30'},
        ]
        inventory = [{'pod': 'Hamad', 'container': '40HQ/HC', 'price': 12300,
                      '船名航次': 'HMM PREMIUM / 0107W', 'ETD': '2026-11-10',
                      '箱量': '1', 'source_row': 'image:1:row:30'}]
        aligned = production.align_candidates_to_inventory(records, inventory)
        self.assertEqual(len(aligned), 1)
        self.assertEqual(aligned[0]['目的港'], 'Hamad')

    def test_row_drift_keeps_distinct_neighbouring_destination(self):
        def record(pod, source):
            return {'起运港': 'Shanghai', '目的港': pod, '柜型': '40HQ/HC',
                    '海运费USD': 5800, '船名航次': 'ALBERT MAERSK 649W',
                    'ETD': '2026-12-07', '箱量': '2', '箱型箱量': '2*40HQ',
                    '_source_row': source}
        records = [record('Izmit', 'image:1:row:15'),
                   record('Istanbul', 'image:1:row:16')]
        inventory = [
            {'起运港': 'Shanghai', 'pod': 'Istanbul', 'container': '40HQ/HC',
             'price': 5800, '船名航次': 'ALBERT MAERSK 649W', 'ETD': '12/7',
             '箱量': '24', 'source_row': 'image:1:row:15'},
            {'起运港': 'Shanghai', 'pod': 'Izmit', 'container': '40HQ/HC',
             'price': 5800, '船名航次': 'ALBERT MAERSK 649W', 'ETD': '12/7',
             '箱量': '2', 'source_row': 'image:1:row:16'},
        ]
        aligned = production.align_candidates_to_inventory(records, inventory)
        self.assertEqual(sorted(row['目的港'] for row in aligned), ['Istanbul', 'Izmit'])
        izmit = next(row for row in aligned if row['目的港'] == 'Izmit')
        self.assertEqual(izmit['_source_row'], 'image:1:row:16')

    def test_equal_priced_neighbour_ports_never_pick_one_for_the_model(self):
        record = {'起运港': 'Shanghai', '目的港': 'Izmir', '柜型': '40HQ/HC',
                  '海运费USD': 5800, '船名航次': 'ALBERT MAERSK 649W',
                  'ETD': '2026-12-07', '箱量': '2', '_source_row': 'image:1:row:15'}
        inventory = [
            {'起运港': 'Shanghai', 'pod': 'Istanbul', 'container': '40HQ/HC',
             'price': 5800, '船名航次': 'ALBERT MAERSK 649W', 'ETD': '12/7',
             '箱量': '24', 'source_row': 'image:1:row:15'},
            {'起运港': 'Shanghai', 'pod': 'Izmit', 'container': '40HQ/HC',
             'price': 5800, '船名航次': 'ALBERT MAERSK 649W', 'ETD': '12/7',
             '箱量': '2', 'source_row': 'image:1:row:16'},
        ]
        aligned = production.align_candidates_to_inventory([record], inventory)
        self.assertEqual(len(aligned), 1)
        self.assertEqual(aligned[0]['目的港'], 'Izmir')

    def test_common_numeric_and_datetime_spellings_are_mechanical(self):
        self.assertEqual(production._date('10-25', self.anchor), '2026-10-25')
        self.assertEqual(production._date('2026-10-22 14:30', self.anchor), '2026-10-22')

    def test_port_code_suffix_matches_inventory_before_any_port_repair(self):
        records = [{'起运港': 'Xingang', '目的港': 'Aqaba', '柜型': '20GP',
                    '海运费USD': 7500, 'tag': 'HAZ RATE', '_source_row': 'image:1:row:5'}]
        inventory = [{'起运港': 'Xingang', 'pod': 'AQABA (JOAAJ)', 'container': '20GP',
                      'price': 7500, 'tag': 'HAZ RATE', 'source_row': 'image:1:row:5'}]
        aligned = production.align_candidates_to_inventory(records, inventory)
        self.assertEqual(aligned[0]['目的港'], 'Aqaba')
        self.assertEqual(aligned[0]['_source_row'], 'image:1:row:5')

    def test_missing_haz_cell_does_not_relabel_same_priced_neighbour_port(self):
        # The inventory missed AQABA HAZ; SOKHNA HAZ happens to have the same
        # price. The old fallback rewrote Aqaba into Sokhna and lost the real
        # dangerous-goods row. A port that exists on the page must not move.
        records = [{'起运港': 'Xingang', '目的港': 'Aqaba', '柜型': '20GP',
                    '海运费USD': 7500, 'tag': 'HAZ RATE', '_source_row': 'image:1:row:5'}]
        inventory = [
            {'起运港': 'Xingang', 'pod': 'SOKHNA (EGAS)', 'container': '20GP',
             'price': 7500, 'tag': 'HAZ RATE', 'source_row': 'image:1:row:4'},
            {'起运港': 'Xingang', 'pod': 'AQABA (JOAAJ)', 'container': '20GP',
             'price': 5300, 'tag': 'GENERAL RATE', 'source_row': 'image:1:row:5'},
        ]
        aligned = production.align_candidates_to_inventory(records, inventory)
        self.assertEqual(aligned[0]['目的港'], 'Aqaba')

    def test_numeric_date_with_trailing_sailing_qualifier(self):
        self.assertEqual(production._date('10-29晚1', self.anchor), '2026-10-29')

    def test_numeric_date_accepts_chinese_day_suffix(self):
        for value in ('11.6号', '11.10号', '2026.11.6日'):
            with self.subTest(value=value):
                self.assertEqual(production._date(value, self.anchor), '2026-11-06' if value != '11.10号' else '2026-11-10')

    def test_numeric_month_day_year_is_supported(self):
        self.assertEqual(production._date('11/08/2026', self.anchor), '2026-11-08')
        self.assertEqual(production._date('11/14/2026 18:00', self.anchor), '2026-11-14')

    def test_multiple_explicit_etd_days_are_preserved_as_schedule_note(self):
        result = production.normalize_candidate_dates(
            {'ETD': '7, 8, 10, 11 NOV', '有效期开始': '1 NOV', '有效期截止': '14 NOV'},
            self.anchor, source_text='OOCL ETD 7 , 8, 10, 11 NOV')
        self.assertEqual(result['ETD'], '')
        self.assertEqual((result['有效期开始'], result['有效期截止']), ('2026-11-01', '2026-11-14'))
        self.assertIn('多船期:7, 8, 10, 11 NOV', result['备注'])

    def test_multi_etd_phrase_expands_candidates_and_inventory_to_four_dates(self):
        source = 'OOCL ETD 7 , 8, 10, 11 NOV\nTHBKK-IZMIT\n$4775 /40HC'
        base = {'_table': 'rate', '起运港': 'Bangkok', '目的港': 'Izmit', '船司': 'OOCL', '柜型': '40HQ/HC',
                '海运费USD': 4775, 'ETD': '11/07,11/08,11/10,11/11', '有效期开始': '11/01',
                '有效期截止': '11/14', '备注': 'AMS 30', '_source_row': 'text:4'}
        rows = production.expand_multi_etd_rows([base], source, self.anchor)
        self.assertEqual([row['ETD'] for row in rows],
                         ['2026-11-07', '2026-11-08', '2026-11-10', '2026-11-11'])
        inventory = production.expand_multi_etd_rows(
            [{'pod': 'Izmit', 'container': '40HQ/HC', 'price': 4775,
              'section_role': 'product', '起运港': 'Bangkok', 'ETD': '7, 8, 10, 11 NOV',
              'source_row': 'text:5'}], source, self.anchor)
        self.assertEqual([row['ETD'] for row in inventory],
                         ['2026-11-07', '2026-11-08', '2026-11-10', '2026-11-11'])
        aligned = production.align_candidates_to_inventory(
            rows, inventory)
        self.assertEqual(aligned[0]['_source_row'], 'text:5')
        self.assertEqual(aligned[0].get('箱量', ''), '')

    def test_bare_day_uses_message_month_and_rolls_forward_when_past(self):
        self.assertEqual(production._date('29号', date(2026, 10, 22)), '2026-10-29')
        self.assertEqual(production._date('3号', date(2026, 10, 22)), '2026-11-03')
        self.assertEqual(production._date('3日', date(2026, 12, 22)), '2027-01-03')

    def test_explicit_chinese_dates_follow_existing_year_rules(self):
        for value, anchor, expected in (
            ('10月16日', self.anchor, '2026-10-16'),
            ('2025年10月16日', self.anchor, '2025-10-16'),
            ('1月7日', date(2026, 12, 20), '2027-01-07'),
            ('12月28日', date(2026, 1, 5), '2025-12-28'),
        ):
            with self.subTest(value=value):
                self.assertEqual(production._date(value, anchor), expected)

    def test_chinese_dates_reject_invalid_days_and_uncertain_modifiers(self):
        for value in ('2026年2月29日', '2月30日', '13月1日', '10月16日（可能开航）', '可能10月16日'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                production._date(value, self.anchor)

    def test_validity_range_fills_both_bounds_without_etd(self):
        for field in ('有效期开始', '有效期截止'):
            candidate = {field: '10.20-10.31', 'ETD': ''}
            result = production.normalize_candidate_dates(candidate, self.anchor)
            self.assertEqual(result['有效期开始'], '2026-10-20')
            self.assertEqual(result['有效期截止'], '2026-10-31')
            self.assertEqual(result['ETD'], '')
            self.assertEqual(candidate[field], '10.20-10.31')

    def test_single_week_uses_iso_bounds(self):
        for value in ('43周', 'WK43', 'W43', 'week43', '2026年第43周', '2026-W43'):
            result = production.normalize_candidate_dates({'有效期截止': value}, self.anchor)
            self.assertEqual((result['有效期开始'], result['有效期截止']),
                             ('2026-10-19', '2026-10-25'))
            self.assertEqual(result['ETD'], '')

    def test_chinese_month_day_accepts_number_suffix_or_omitted_suffix(self):
        for value in ('10月16日', '10月16号', '10月16'):
            with self.subTest(value=value):
                self.assertEqual(production._date(value, self.anchor), '2026-10-16')

    def test_explicit_year_and_december_range(self):
        for value, expected in (
            ('2025/10/20~10/31', ('2025-10-20', '2025-10-31')),
            ('12.28-1.3', ('2026-12-28', '2027-01-03')),
            ('10.20-31', ('2026-10-20', '2026-10-31')),
            ('20 Oct to 31 Oct', ('2026-10-20', '2026-10-31')),
        ):
            result = production.normalize_candidate_dates({'有效期开始': value}, self.anchor)
            self.assertEqual((result['有效期开始'], result['有效期截止']), expected)

    def test_ambiguous_or_invalid_windows_are_rejected(self):
        for value in ('41/42周', 'WK41/WK42', '54周', '10.31-10.20', '2.30-3.1'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                production.normalize_candidate_dates({'有效期开始': value}, self.anchor)

    def test_invalid_explicit_validity_end_is_preserved_for_review(self):
        result = production.normalize_candidate_dates({
            '有效期开始': '11.16',
            '有效期截止': '11.31',
            '备注': '11.16--11.31有效',
        }, date(2026, 11, 6))
        self.assertEqual((result['有效期开始'], result['有效期截止']), ('2026-11-16', ''))
        self.assertTrue(result['_日期待核'])
        self.assertIn('有效期日期无效，保留原文: 11.31', result['备注'])

    def test_etd_does_not_select_one_day_from_window(self):
        with self.assertRaises(ValueError):
            production.normalize_candidate_dates({'ETD': '10.20-10.31'}, self.anchor)

    def test_week_etd_is_preserved_as_unbound_note_instead_of_blocking(self):
        result = production.normalize_candidate_dates({'ETD': 'wk32开始'}, self.anchor)
        self.assertEqual(result['ETD'], '')
        self.assertIn('未绑定船期:wk32开始', result['备注'])
        validity = production.normalize_candidate_dates({'有效期开始': 'wk32开始'}, self.anchor)
        self.assertEqual((validity['有效期开始'], validity['有效期截止']), ('', ''))
        self.assertIn('未绑定有效期:wk32开始', validity['备注'])

    def test_weekday_only_values_are_notes_not_invalid_calendar_dates(self):
        for value in ('周五', '周四/周日'):
            with self.subTest(value=value):
                result = production.normalize_candidate_dates({'ETD': value}, self.anchor)
                self.assertEqual(result['ETD'], '')
                self.assertIn('船期:' + value, result['备注'])
                validity = production.normalize_candidate_dates({'有效期开始': value}, self.anchor)
                self.assertEqual((validity['有效期开始'], validity['有效期截止']), ('', ''))
                self.assertIn('未绑定有效期:' + value, validity['备注'])

    def test_source_explicit_etd_window_is_preserved_without_single_etd(self):
        candidate = {'ETD': '10.20-10.31', '备注': '新单运价'}
        result = production.normalize_candidate_dates(candidate, self.anchor,
            source_text='HPL 新单运价 ETD10.20-10.31')
        self.assertEqual(result['ETD'], '')
        self.assertNotIn('船期截关', result)
        self.assertIn('ETD10.20-10.31', result['备注'])
        self.assertEqual((result['有效期开始'], result['有效期截止']), ('', ''))

    def test_etd_window_does_not_modify_explicit_cutoff(self):
        result = production.normalize_candidate_dates(
            {'ETD': '10.20-10.31', '船期截关': '10/18截关'}, self.anchor,
            source_text='ETD10.20-10.31；10/18截关')
        self.assertEqual(result['ETD'], '')
        self.assertEqual(result['船期截关'], '10/18截关')
        self.assertIn('ETD10.20-10.31', result['备注'])

    def test_misplaced_validity_range_cannot_be_converted_to_etd_note(self):
        with self.assertRaises(ValueError):
            production.normalize_candidate_dates({'ETD': '10.20-10.31'}, self.anchor,
                source_text='有效期10.20-10.31')

    def test_month_end_only_in_validity_end_and_uses_source_month(self):
        result = production.normalize_candidate_dates({'有效期截止': '月底'}, date(2024, 2, 10))
        self.assertEqual(result['有效期截止'], '2024-02-29')
        self.assertEqual(result['有效期开始'], '')
        for field in ('ETD', '有效期开始'):
            with self.assertRaises(ValueError):
                production.normalize_candidate_dates({field: '月底'}, self.anchor)

    def test_source_week_derivation_requires_rule_opt_in(self):
        candidate = {'ETD': '', '有效期开始': '', '有效期截止': ''}
        text = 'MSK 43周 价格更新'
        plain = production.normalize_candidate_dates(candidate, self.anchor, source_text=text)
        self.assertEqual((plain['有效期开始'], plain['有效期截止']), ('', ''))
        derived = production.normalize_candidate_dates(candidate, self.anchor,
            source_text=text, week_as_validity=True)
        self.assertEqual((derived['有效期开始'], derived['有效期截止']),
                         ('2026-10-19', '2026-10-25'))
        for text in ('MSK 41/42周', 'WK41/WK42', '41周 42周'):
            ambiguous = production.normalize_candidate_dates(candidate, self.anchor,
                source_text=text, week_as_validity=True)
            self.assertEqual((ambiguous['有效期开始'], ambiguous['有效期截止']), ('', ''))

    def test_conflicting_bounds_do_not_silently_overwrite(self):
        with self.assertRaises(ValueError):
            production.normalize_candidate_dates(
                {'有效期开始': '43周', '有效期截止': '10/31'}, self.anchor)

    def test_ledger_preserves_explicit_window_without_ai_default(self):
        source = {'message_id': 'm', 'text': '43周运价', 'message_time': '2026-10-12 10:00:00',
                  'group': {'name': 'test', 'cid': 'g'}, 'sender': 'test'}
        row = production.records_for_ledger(source, [{'_table': 'rate', '有效期开始': '43周'}])['rates'][0]
        self.assertEqual((row['有效期起'], row['有效期止'], row['船期ETD']),
                         ('2026-10-19', '2026-10-25', ''))
        self.assertNotIn('AI判断', row)

    def test_ledger_kind_specific_fallback_without_dates(self):
        source = {'message_id': 'm', 'text': 'case by case', 'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'起运港': 'Shanghai', '目的港': 'Santos', '船司': 'MSC', '柜型': '20GP',
                'ETD': '', '有效期开始': '', '有效期截止': ''}
        rate = production.records_for_ledger(source, [{**base, '_table': 'rate', '海运费USD': 1000}])['rates'][0]
        space = production.records_for_ledger(source, [{**base, '_table': 'space'}])['space'][0]
        self.assertEqual((rate['有效期起'], rate['有效期止'], rate.get('AI判断')),
                         ('2026-10-27', '2026-11-03', '是'))
        self.assertEqual((space['有效期起'], space['有效期止'], space.get('AI判断')),
                         ('2026-10-27', '2026-10-29', '是'))

    def test_ningbo_live_price_creates_rate_and_unpriced_space(self):
        source = {'message_id': 'm', 'text': 'CMA 还有现仓 3544/3644', 'message_time': '2026-10-29 10:00:00',
                  'group': {'name': '宁波舱位滚动更新群', 'slug': 'ningbo_space', 'cid': 'g'},
                  'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Ningbo', '目的港': 'ECSA', '船司': 'CMA',
                     '柜型': '20GP', '海运费USD': 3544, 'ETD': '', '有效期开始': '2026-11-01',
                     '有效期截止': '2026-11-07', '舱位类型': '现舱'}
        result = production.records_for_ledger(source, [candidate])
        self.assertEqual(len(result['rates']), 1)
        self.assertEqual(len(result['space']), 1)
        self.assertEqual(result['rates'][0]['海运费USD'], 3544)
        self.assertEqual(result['space'][0]['价格USD'], '')
        self.assertEqual(result['space'][0]['舱位类型'], '现舱')

    def test_ningbo_live_space_uses_space_validity_fallback(self):
        source = {'message_id': 'm', 'text': 'CMA 还有现仓 3544', 'message_time': '2026-10-29 10:00:00',
                  'group': {'name': '宁波舱位滚动更新群', 'slug': 'ningbo_space', 'cid': 'g'},
                  'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Ningbo', '目的港': 'ECSA', '船司': 'CMA',
                     '柜型': '20GP', '海运费USD': 3544, 'ETD': '', '有效期开始': '', '有效期截止': '',
                     '舱位类型': '现舱'}
        result = production.records_for_ledger(source, [candidate])
        self.assertEqual((result['rates'][0]['有效期止'], result['rates'][0].get('AI判断')),
                         ('2026-11-05', '是'))
        self.assertEqual((result['space'][0]['有效期止'], result['space'][0].get('AI判断')),
                         ('2026-10-31', '是'))

    def test_ledger_etd_completes_missing_validity_bounds(self):
        source = {'message_id': 'm', 'text': 'ETD 2026-11-02', 'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'起运港': 'Shanghai', '目的港': 'Santos', '船司': 'MSC', '柜型': '20GP',
                'ETD': '2026-11-02'}
        for table in ('rate', 'space'):
            row = production.records_for_ledger(
                source, [{**base, '_table': table, '有效期开始': '', '有效期截止': ''}]
            )['rates' if table == 'rate' else 'space'][0]
            self.assertEqual((row['有效期起'], row['有效期止'], row['船期ETD']),
                             ('2026-10-27', '2026-11-02', '2026-11-02'))
            self.assertNotIn('AI判断', row)

    def test_ledger_single_bound_is_completed_or_rejected(self):
        source = {'message_id': 'm', 'text': '', 'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'起运港': 'Shanghai', '目的港': 'Santos', '船司': 'MSC', '柜型': '20GP', 'ETD': ''}
        end_only = production.records_for_ledger(
            source, [{**base, '_table': 'rate', '海运费USD': 1000,
                      '有效期开始': '', '有效期截止': '2026-10-31'}])['rates'][0]
        start_only = production.records_for_ledger(
            source, [{**base, '_table': 'space', '有效期开始': '2026-10-29', '有效期截止': ''}])['space'][0]
        self.assertEqual((end_only['有效期起'], end_only['有效期止']), ('2026-10-27', '2026-10-31'))
        self.assertEqual((start_only['有效期起'], start_only['有效期止']), ('2026-10-29', '2026-10-31'))

    def test_ledger_does_not_replace_invalid_explicit_window_with_fallback(self):
        source = {'message_id': 'm', 'text': '价格适用时间：2026.11.01--2026.10.07',
                  'message_time': '2026-10-26 12:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Shekou', '目的港': 'Chennai',
                     '船司': 'KMTC', '柜型': '20GP', '海运费USD': 2400,
                     '有效期开始': '2026-11-01', '有效期截止': '2026-10-07'}
        with self.assertRaises(ValueError):
            production.records_for_ledger(source, [candidate])

    def test_free_time_aliases_extract_only_explicit_day_counts(self):
        cases = {
            'Freetime：10days': 10,
            '14天FREE TIME': 14,
            'FT14': 14,
            'F/T 7': 7,
            '目免7天': 7,
            '免柜21天': 21,
            '免箱期 14 days': 14,
            '14 days free time': 14,
            'FT 21': 21,
            '21FT': 21,
            'free time tariff is 10 days': 10,
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(production.parse_free_time(value)[0], expected)
        compound = production.parse_free_time('FT 4+12')
        self.assertEqual(compound, (16, 'FT 4+12', True))
        self.assertEqual(production.parse_free_time('FT7+7'), (14, 'FT7+7', True))
        self.assertEqual(production.parse_free_time('免柜14+7'), (21, '免柜14+7', True))
        for value in ('14/21 days免柜', 'FT fee USD25/柜，72小时内', 'Demurrage 14 days', '20FT', '40FT', '45FT', 'FT100'):
            with self.subTest(value=value):
                self.assertIsNone(production.parse_free_time(value))

    def test_karachi_s_k_aliases_collapse_to_standard_port(self):
        for value in ('KARACHI S', 'KARACHI-S', 'KARACHI K', 'KARACHI(S),PAKISTAN', 'PKKHI'):
            with self.subTest(value=value):
                row = production.normalize_candidate_ports({
                    '目的港': value, '目的码头': 'South' if 'S' in value.upper() else 'K',
                })
                self.assertEqual(row['目的港'], 'Karachi')
                self.assertEqual(row['目的码头'], '')
        row = production.normalize_candidate_ports({'目的港': 'Karachi', '目的码头': 'South'})
        self.assertEqual(row['目的码头'], '')

    def test_inland_destination_via_gateway_is_split(self):
        row = production.normalize_candidate_ports({'目的港': 'Calgary via Vancouver'})
        self.assertEqual(row['目的港'], 'Calgary')
        self.assertEqual(row['运输方式'], 'VIA Vancouver')
        explicit = production.normalize_candidate_ports({
            '目的港': 'Saskatoon via Vancouver', '运输方式': 'DIRECT',
        })
        self.assertEqual(explicit['运输方式'], 'DIRECT')

    def test_rf_rows_are_excluded_without_blocking_supported_containers(self):
        supported = {'_table': 'rate', '起运港': 'Shekou', '目的港': 'Jakarta', '船司': 'ZIM',
                     '柜型': '40HQ/HC', '海运费USD': 1850, '证据': '40HQ=1850', '备注': '40RF列另价'}
        unsupported = {'_table': 'rate', '起运港': 'Shekou', '目的港': 'Jakarta', '船司': 'ZIM',
                       '柜型': '', '海运费USD': 2000, '证据': '40RF=2000', '备注': ''}
        source = {'message_id': 'm', 'text': '40RF=2000; 40HQ=1850', 'message_time': '2026-10-28 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shekou'}, 'sender': 'test'}
        rows = production.records_for_ledger(source, [supported, unsupported])['rates']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['柜型'], '40HQ/HC')
        self.assertFalse(production.is_unsupported_container(supported))
        self.assertTrue(production.is_unsupported_container(unsupported))

    def test_ledger_fills_free_time_without_overwriting_explicit_value(self):
        base = {'message_id': 'm', 'text': 'FT 4+12', 'message_time': '2026-10-27 10:00:00',
                'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Shanghai', '目的港': 'Santos',
                     '船司': 'MSC', '柜型': '20GP', '海运费USD': 1000}
        filled = production.records_for_ledger(base, [candidate])['rates'][0]
        self.assertEqual(filled['目免'], 16)
        self.assertIn('免期原文=FT 4+12', filled['备注'])
        explicit = production.records_for_ledger(base, [{**candidate, '目免': 21}])['rates'][0]
        self.assertEqual(explicit['目免'], 21)

    def test_text_source_row_binds_compound_free_time_to_its_own_product(self):
        source = {'message_id': 'm', 'text': 'heading\nCOSCO FT7+7 1000/40HQ\nother 21FT container',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Ningbo'}, 'sender': 'test'}
        candidate = {'_table': 'rate', '_source_row': 'text:2', '起运港': 'Ningbo',
                     '目的港': 'Laem Chabang', '船司': 'COSCO', '柜型': '40HQ/HC',
                     '海运费USD': 1000}
        row = production.records_for_ledger(source, [candidate])['rates'][0]
        self.assertEqual(row['目免'], 14)
        self.assertIn('免期原文=FT7+7', row['备注'])

    def test_candidate_evidence_disambiguates_multiple_free_time_values(self):
        source = {'message_id': 'm', 'text': '第1行 FT4；第2行 目免21天',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Shanghai', '目的港': 'Santos',
                     '船司': 'MSC', '柜型': '20GP', '海运费USD': 1000, '证据': '第2行 目免21天'}
        row = production.records_for_ledger(source, [candidate])['rates'][0]
        self.assertEqual(row['目免'], 21)

    def test_scoped_free_time_is_not_broadcast_across_unbound_products(self):
        source = {'message_id': 'm', 'text': '免柜21天仅本图五行埃及港',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        candidate = {'_table': 'rate', '起运港': 'Shanghai', '目的港': 'Santos',
                     '船司': 'MSC', '柜型': '20GP', '海运费USD': 1000}
        row = production.records_for_ledger(source, [candidate])['rates'][0]
        self.assertNotIn('目免', row)

    def test_free_time_clause_is_not_broadcast_across_different_products(self):
        source = {'message_id': 'm', 'text': 'MSK Santos 3850\nZIM Manzanillo USD5500/5700 21FT',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'_table': 'rate', '起运港': 'Shanghai', '船司': 'MSK', '柜型': '40NOR',
                '海运费USD': 3850, 'ETD': '', '有效期开始': '', '有效期截止': '', 'service': '', 'tag': ''}
        rows = production.records_for_ledger(source, [
            {**base, '目的港': 'Santos'},
            {**base, '目的港': 'Buenos Aires'},
        ])['rates']
        self.assertTrue(all('目免' not in row for row in rows))

    def test_free_time_clause_can_fill_same_product_container_tiers(self):
        source = {'message_id': 'm', 'text': 'Shanghai Santos FT 14 days',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'_table': 'rate', '起运港': 'Shanghai', '目的港': 'Santos', '船司': 'MSC',
                '海运费USD': 1000, 'ETD': '', '有效期开始': '', '有效期截止': '', 'service': '', 'tag': ''}
        rows = production.records_for_ledger(source, [
            {**base, '柜型': '20GP'},
            {**base, '柜型': '40HQ/HC', '海运费USD': 1200},
        ])['rates']
        self.assertEqual([row['目免'] for row in rows], [14, 14])

    def test_free_time_clause_does_not_join_duplicate_container_products(self):
        source = {'message_id': 'm', 'text': 'Shanghai Santos MSC 20GP 1000/1200 FT 14 days',
                  'message_time': '2026-10-27 10:00:00',
                  'group': {'name': 'test', 'cid': 'g', 'default_pol': 'Shanghai'}, 'sender': 'test'}
        base = {'_table': 'rate', '起运港': 'Shanghai', '目的港': 'Santos', '船司': 'MSC',
                '柜型': '20GP', 'ETD': '', '有效期开始': '', '有效期截止': '', 'service': '', 'tag': ''}
        rows = production.records_for_ledger(source, [
            {**base, '海运费USD': 1000}, {**base, '海运费USD': 1200},
        ])['rates']
        self.assertTrue(all('目免' not in row for row in rows))

    def test_production_schemas_make_free_time_visible_to_both_readers(self):
        from freight_flow.transport.agent import PRODUCTION_SCHEMAS
        extract = PRODUCTION_SCHEMAS['extract']['properties']['records']['items']['properties']
        inventory = PRODUCTION_SCHEMAS['inventory']['properties']['cells']['items']['properties']
        self.assertEqual(extract['目免']['type'], ['integer', 'string'])
        self.assertEqual(inventory['目免']['type'], ['integer', 'string'])


if __name__ == '__main__':
    unittest.main()
