"""Pure production envelope and ledger conversions; no IO or mutable globals."""
from datetime import date, timedelta
from calendar import monthrange
import json
import re
from freight_flow.core.contracts import AI_VALIDITY_DAYS, YEAR_ROLLOVER_MONTHS
from freight_flow.services.workflow import source_row_key, source_row_matches
MONTHS = {name: number for number, name in enumerate(
    ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), start=1)}
MONTHS.update({name: number for number, name in enumerate(
    ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
     'september', 'october', 'november', 'december'), start=1)})
PRODUCT_FIELDS = ('起运港', '目的港', '船司', '柜型', '海运费USD', 'ETD',
                  '有效期开始', '有效期截止', 'service', 'tag', '船名航次', '目的码头')
PRICE_TIER_TYPES = {
    2: ('20GP', '40HQ/HC'),
    3: ('20GP', '40HQ/HC', '40NOR'),
}
SOUTHEAST_ASIA_GROUPS = frozenset({'qingdao_seasia', 'xiamen_seasia', 'ningbo_seasia'})
WEEK_LAST_DAY_OFFSET = 6
FREE_TIME_MAX_DAYS = 30
TWO_DIGIT_YEAR_BASE = 2000
RANGE_SEPARATOR = r'\s*(?:[-~–—]|至|到|\bto\b)\s*'
COMPACT_MONTH_RANGE = re.compile(r'^(\d{1,2})\.\s*-\s*(\d{1,2})$')
NUMERIC_DATE = r'(?:\d{4}[-/.])?\d{1,2}[-/.]\d{1,2}'
ENGLISH_DATE = r'(?:\d{1,2}[- /][A-Za-z]{3}|[A-Za-z]{3}[- /]\d{1,2})'
WEEK_PATTERN = (r'(?:(\d{4})\s*年?\s*)?(?:第\s*)?(\d{1,2})\s*周|'
                r'(?:(\d{4})\s*[-/]?\s*)?W(?:EEK)?\s*(\d{1,2})|'
                r'(?:(\d{4})\s*)?WK\s*(\d{1,2})')
WEEKDAY_TOKEN = (r'(?:周一|周二|周三|周四|周五|周六|周日|周天|星期[一二三四五六日天]|'
                 r'mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|'
                 r'sat(?:urday)?|sun(?:day)?)')
WEEKDAY_REFERENCE = re.compile(
    r'^(?:' + WEEKDAY_TOKEN + r')(?:\s*[/,、]\s*' + WEEKDAY_TOKEN + r')*$', re.I)
FREE_TIME_UNIT = r'(?:天|日|(?:calendar\s+)?days?(?![A-Za-z]))'
FREE_TIME_EXTRA = r'\d{1,3}(?!\d)(?:\s*' + FREE_TIME_UNIT + r')?'
FREE_TIME_ALIAS = (
    r'(?:(?<![A-Za-z])(?:free[\s_-]*time|freetime|f/t|ft)(?![A-Za-z])'
    r'|目免|免柜(?:期)?|免箱(?:期)?)'
)
FREE_TIME_PREFIX = re.compile(
    FREE_TIME_ALIAS +
    r'\s*(?:(?:tariff|period)\s+)?(?:(?:[:：=]|为|是|is|of)\s*)?'
    r'(?P<days>\d{1,3})(?!\d)(?![./~-]\s*\d)'
    r'(?:\s*' + FREE_TIME_UNIT + r')?'
    r'(?P<extra>\s*\+\s*' + FREE_TIME_EXTRA + r')?', re.I)
FREE_TIME_SUFFIX = re.compile(
    r'(?<![\w./])(?P<days>\d{1,3})(?!\d)(?![./~-]\s*\d)'
    r'(?:\s*' + FREE_TIME_UNIT + r')?'
    r'(?P<extra>\s*\+\s*' + FREE_TIME_EXTRA + r')?'
    r'\s*' + FREE_TIME_ALIAS, re.I)
FREE_TIME_SCALAR = re.compile(
    r'^\s*(?P<days>\d{1,3})(?!\d)(?![./~-]\s*\d)'
    r'(?:\s*' + FREE_TIME_UNIT + r')?'
    r'(?P<extra>\s*\+\s*' + FREE_TIME_EXTRA + r')?\s*$', re.I)
FREE_TIME_CONTAINER_SIZE = re.compile(r'(?<![A-Za-z0-9])(?:20|40|45)\s*FT(?![A-Za-z])', re.I)
COMPOUND_DAYS = re.compile(r'(\d{1,3})')
KARACHI_STANDARD_PORT = 'Karachi'
KARACHI_PORT_PATTERN = re.compile(
    r'^\s*(?:KARACHI(?:\s*(?:\(\s*[SK]\s*\)|[-\s]+(?:S|K|SOUTH)))?|PKKHI)'
    r'(?:\s*,\s*(?:PAKISTAN|PK))?\s*$', re.I)
KARACHI_SPLIT_TERMINAL = re.compile(r'^\s*(?:KARACHI\s*)?(?:S|K|SOUTH)\s*$', re.I)
INLAND_VIA_PORT = re.compile(
    r'^\s*(?P<destination>[A-Za-z][A-Za-z .\'()-]{1,80}?)\s+via\s+'
    r'(?P<gateway>[A-Za-z][A-Za-z .\'()-]{1,80})\s*$', re.I)
MULTI_ETD_DAYS = re.compile(r'^\d{1,2}(?:\s*,\s*\d{1,2}){1,}\s+[A-Za-z]{3,9}\.?$')
MULTI_ETD_SOURCE = re.compile(r'\bETD\s*[:：]?\s*((?:\d{1,2}\s*,\s*){1,}\d{1,2}\s+[A-Za-z]{3,9})', re.I)
MULTI_NUMERIC_DATES = re.compile(r'^\d{1,2}/\d{1,2}(?:\s*,\s*\d{1,2}/\d{1,2})+$')
UNSUPPORTED_CONTAINER_TYPES = frozenset({'40RF'})
UNSUPPORTED_CONTAINER_EVIDENCE = re.compile(
    r'(?<![A-Z0-9])(?:20|40|45)\s*[\'’]?\s*RF(?![A-Z0-9])', re.I)
NON_NEGATIVE_INTEGER = re.compile(r'^\d+$')
BOOKING_FACT_TERMS = re.compile(
    r'现舱|现仓|停收|停接|停订|停舱|询舱|求舱|舱位需求|订舱需求|放舱|开舱|可订舱|有舱|余舱|库存|少量现舱',
    re.I)
BOOKING_SCOPE_FIELDS = ('目的港', 'pod', '航线', 'service', '航线服务')


def merge_products(records):
    """The ledger stores price/space fields as a union, one row per actual product."""
    def source_span(row):
        key = source_row_key(row)
        match = re.fullmatch(r'(image:[1-9][0-9]*:row:|file:[^:\r\n]+:row:)([1-9][0-9]*)(?:-([1-9][0-9]*))?', key)
        return (key, match.group(1), int(match.group(2)), int(match.group(3) or match.group(2))) if match else None
    def can_merge_live(current, candidate):
        if current.get('舱位类型') != '现舱' or candidate.get('舱位类型') != '现舱':
            return False
        left, right = source_span(current), source_span(candidate)
        if not left or not right or left[1] != right[1] or left[3] + 1 != right[2]:
            return False
        return current.get('箱量') not in ('', None) and candidate.get('箱量') not in ('', None)
    def merge_live(current, candidate):
        current_qty = int(str(current['箱量']).strip())
        candidate_qty = int(str(candidate['箱量']).strip())
        total_qty = current_qty + candidate_qty
        current['箱量'] = str(total_qty)
        box_match = re.fullmatch(r'([0-9]+)(\*[^\s]+.*)', str(current.get('箱型箱量') or ''))
        if box_match:
            current['箱型箱量'] = str(total_qty) + box_match.group(2)
        left, right = source_span(current), source_span(candidate)
        current['_source_row'] = left[1] + str(left[2]) + '-' + str(right[3])
        for field in ('备注', '证据'):
            if candidate.get(field) and candidate.get(field) != current.get(field):
                current[field] = ';'.join(filter(None, (current.get(field), candidate.get(field))))
    products = {}
    for candidate in records:
        product_key = tuple(str(candidate.get(k, '')).strip() for k in PRODUCT_FIELDS)
        key = product_key if candidate.get('舱位类型') == '现舱' else (*product_key, source_row_key(candidate))
        current = products.get(key)
        if (current and current['_table'] == candidate['_table'] == 'space'
                and current.get('箱量') not in ('', None) and candidate.get('箱量') not in ('', None)
                and current.get('箱型箱量') and candidate.get('箱型箱量')
                and current['箱型箱量'] != candidate['箱型箱量']
                and str(current['箱量']).strip() != str(candidate['箱量']).strip()):
            # Explicit distinct allocations are distinct source rows, not duplicate prices.
            key = (*key, '箱量', str(candidate['箱量']).strip())
        if key not in products:
            products[key] = dict(candidate)
            continue
        current = products[key]
        if can_merge_live(current, candidate):
            merge_live(current, candidate)
            continue
        if current['_table'] == candidate['_table']:
            raise ValueError('同产品重复候选，不能用多余行凑覆盖')
        for field, value in candidate.items():
            if field == '_table' or value in ('', None):
                continue
            old = current.get(field)
            if field in ('备注', '证据'):
                if value != old:
                    current[field] = ';'.join(filter(None, (old, value)))
            elif old in ('', None):
                current[field] = value
            elif str(old).strip() != str(value).strip():
                raise ValueError('同报价运价/舱位字段冲突: ' + field)
        current['_table'] = 'space'
    return list(products.values())


def expand_price_tiers(records, group=None):
    """Split unlabelled 2/3-value price strings using the global cabinet order."""
    expanded = []
    pattern = re.compile(
        r'^\s*(?:USD\s*)?(\d+)\s*/\s*(?:USD\s*)?(\d+)'
        r'(?:\s*/\s*(?:USD\s*)?(\d+)\s*(?:NOR)?)?\s*$', re.I)
    for candidate in records or []:
        record = dict(candidate)
        role = str(record.get('section_role') or 'product').strip().lower()
        table = str(record.get('_table') or '').strip().lower()
        container = record.get('柜型', record.get('container'))
        amount = record.get('海运费USD', record.get('price'))
        match = pattern.fullmatch(str(amount)) if not container and role == 'product' and table != 'space' else None
        if not match:
            expanded.append(record)
            continue
        prices = [int(value) for value in match.groups() if value is not None]
        tier_prices = prices
        subtypes = ('',) * len(tier_prices)
        # 40HQ and 40NOR cannot share the same price. Equal 2nd/3rd values are
        # therefore the common 20GP/40GP/40HQ form, not a three-cabinet form.
        if len(prices) == 3 and prices[1] == prices[2]:
            tier_prices = prices[:2]
        if str(group or '') in SOUTHEAST_ASIA_GROUPS and len(tier_prices) == 3:
            # Southeast Asia normally does not quote NOR. Keep the two 40-foot
            # tiers distinguishable through the ledger's subtype field.
            subtypes = ('', '40GP', '40HQ')
        if str(group or '') == 'qingdao_latam' and len(prices) == 3 and prices[1] == prices[2]:
            tier_prices = prices[:2]
        types = PRICE_TIER_TYPES.get(len(tier_prices))
        if not types:
            expanded.append(record)
            continue
        if len(types) == 3 and str(group or '') in SOUTHEAST_ASIA_GROUPS:
            types = ('20GP', '40HQ/HC', '40HQ/HC')
        for container_type, price, subtype in zip(types, tier_prices, subtypes):
            item = dict(record)
            item['柜型' if '柜型' in record else 'container'] = container_type
            item['海运费USD' if '海运费USD' in record else 'price'] = price
            if subtype:
                item['柜型细分'] = subtype
            if '海运费USD' in item:
                item['AI判断'] = '是'
            note = str(item.get('备注') or '')
            marker = '柜型按全局价格档顺序由金额串拆分'
            if marker not in note:
                item['备注'] = '；'.join(filter(None, (note, marker)))
            expanded.append(item)
    return expanded


def parse_pull(envelope):
    if (not isinstance(envelope, dict) or envelope.get('success') is False
            or envelope.get('complete') is not True or envelope.get('paginationKnown') is not True
            or envelope.get('hasMore') is not False
            or any(envelope.get(key) for key in ('partial', 'truncated', 'truncatedByPageLimit',
                   'truncatedByResultLimit', 'failedCount', 'decryptFailedCount', 'failures'))):
        raise ValueError('DWS 拉取不完整，不能推进水位')
    messages = envelope.get('messages')
    if not isinstance(messages, list) or envelope.get('count', len(messages)) != len(messages):
        raise ValueError('DWS 条数与消息列表不一致')
    if any(not isinstance(m, dict) or not (m.get('openMessageId') or m.get('messageId') or m.get('id'))
           or not m.get('createTime') for m in messages):
        raise ValueError('DWS 缺消息ID或时间')
    ids = [str(m.get('openMessageId') or m.get('messageId') or m.get('id')) for m in messages]
    if len(ids) != len(set(ids)):
        raise ValueError('DWS 返回重复消息ID，不能证明消息集合完整')
    return messages


def source_text(message):
    text = message.get('content') if message.get('content') is not None else message.get('text', '')
    if not isinstance(text, str):
        raise ValueError('原文不是文本，需明确处理该消息类型')
    quoted = message.get('quotedMessage') or {}
    content = quoted.get('content') or quoted.get('text') or ''
    if content.strip():
        mid = quoted.get('openMessageId') or quoted.get('messageId') or quoted.get('id')
        text += '\n\n——引用 ' + str(quoted.get('createTime') or '')[:16] + ' ' + str(quoted.get('sender') or '')
        text += (' mID=' + mid if mid else '') + '——\n' + content.strip()
    return text


def source_for_message(group, message, knowledge, allow_conflict_recovery=False):
    quoted_message = message.get('quotedMessage') or {}
    current_message_id = message.get('openMessageId') or message.get('messageId') or message['id']
    items = (quoted_message, message)
    verified = {}
    conflicts = []
    for item in items:
        for resource in item.get('resourceRefs') or []:
            args = (resource.get('download') or {}).get('arguments') or {}
            rid, owner = resource.get('resourceId'), args.get('message-id')
            if not rid or not owner:
                continue
            if args.get('resource-id') not in (None, rid) or args.get('open-conversation-id') not in (None, group['cid']):
                raise ValueError('图片下载元数据与当前资源/群不一致')
            if rid in verified and verified[rid] != owner:
                if current_message_id in (verified[rid], owner):
                    verified[rid] = current_message_id
                    continue
                if allow_conflict_recovery:
                    conflicts.append({'resource_id': rid, 'owners': [verified[rid], owner],
                                      'resolution': 'quoted_only'})
                    continue
                raise ValueError('图片真实所属消息元数据冲突')
            verified[rid] = owner
    display_media = {}
    parse_media = {}
    for item in items:
        mid = item.get('openMessageId') or item.get('messageId') or item.get('id')
        resources = [r['resourceId'] for r in item.get('resourceRefs') or []
                     if r.get('resourceId') and (r.get('resourceIdType') or r.get('type')) == 'mediaId']
        content = item.get('content') or item.get('text') or ''
        if isinstance(content, str):
            resources += re.findall(r'mediaId=(@[A-Za-z0-9_-]+)', content)
        for resource in resources:
            if not mid:
                raise ValueError('图片缺少所属消息ID，不能假定属于回复消息')
            owner = verified.get(resource) or mid
            display_media.setdefault(resource, owner)
            if owner == current_message_id:
                parse_media.setdefault(resource, owner)
    file_resources = []
    seen_files = {}
    for resource in message.get('resourceRefs') or []:
        kind = resource.get('resourceIdType') or resource.get('type') or ''
        if kind not in ('fileId', 'file'):
            continue
        resource_id = str(resource.get('resourceId') or '')
        if not resource_id or '/' in resource_id or '\\' in resource_id or resource_id in ('.', '..'):
            raise ValueError('群文件资源ID无法安全对应本地文件')
        name = str(resource.get('name') or resource.get('fileName') or resource_id).strip()
        previous = seen_files.get(resource_id)
        if previous and previous != name:
            raise ValueError('同一群文件资源名称元数据冲突')
        seen_files[resource_id] = name
        if resource_id not in {item['resource_id'] for item in file_resources}:
            file_resources.append({'resource_id': resource_id, 'name': name,
                                   'content_type': str(resource.get('contentType') or 'file')})
    own_text = message.get('content') if message.get('content') is not None else message.get('text', '')
    quoted_text = quoted_message.get('content') or quoted_message.get('text') or ''
    quoted_media_ids = [resource for resource, owner in display_media.items()
                        if owner != current_message_id]
    return {'message_id': message.get('openMessageId') or message.get('messageId') or message['id'],
            'text': source_text(message), 'own_text': str(own_text or ''),
            'quoted_text': str(quoted_text or ''),
            'quoted_message_id': quoted_message.get('openMessageId') or quoted_message.get('messageId') or quoted_message.get('id') or '',
            'message_time': message['createTime'], 'group': group,
            'sender': message.get('sender') or '', 'sender_id': message.get('senderId') or '',
            'sender_openid': message.get('senderOpenDingTalkId') or '', 'group_knowledge': knowledge,
            'media_ids': list(display_media), 'display_media_ids': list(display_media),
            'parse_media_ids': list(parse_media), 'quoted_media_ids': quoted_media_ids,
            'media_messages': display_media,
            'media_roles': {resource: ('own' if resource in parse_media else 'quoted')
                            for resource in display_media},
            'media_conflicts': conflicts,
            'file_resources': file_resources, 'file_ids': [item['resource_id'] for item in file_resources]}


def classify_quoted_followup(source, result):
    """Quoted prices are private sales context unless the reply itself has a new price."""
    if not isinstance(result, dict) or result.get('decision') != 'quote':
        return result
    own = str(source.get('own_text') or '').strip()
    quoted = str(source.get('quoted_text') or '').strip()
    if not own or not quoted:
        return result
    explicit_price = re.search(
        r'(?i)(?:USD|US\$|\$)\s*\d{3,6}|\d{3,6}\s*/\s*\d{3,6}|\b\d{3,6}\s*(?:USD|美金)\b', own)
    if explicit_price:
        return result
    return {**result, 'decision': 'followup',
            'reason': '引用内容仅用于发起询盘的销售，不作为公共报价；本条不生成产品。引用消息=' +
                      str(source.get('quoted_message_id') or '')}


def classify_booking_fact(source, result):
    """Do not let a no-price booking fact disappear as noise."""
    if not isinstance(result, dict) or result.get('decision') != 'noise':
        return result
    own = str(source.get('own_text') or source.get('text') or '').strip()
    if not own or not BOOKING_FACT_TERMS.search(own):
        return result
    return {**result, 'decision': 'uncertain',
            'reason': '原文含明确无价舱位/停收/询舱业务事实，不能判 noise；转 uncertain 进入抽取并保留可核实产品。'}


def _date(value, anchor):
    if not value:
        return ''
    value = value.strip()
    value = re.sub(r'(?<=\d)\s*(?:晚|傍晚|下午|上午|早上)\s*\d*$', '', value)
    value = re.sub(r'\s*[（(](?:周|星期)[一二三四五六日天][)）]\s*$', '', value)
    value = re.sub(r'^([A-Za-z]{3})\.\s*', r'\1 ', value)
    numeric_day_suffix = re.fullmatch(
        r'((?:\d{4}[-/.])?\d{1,2}[-/.]\d{1,2})[日号]', value)
    if numeric_day_suffix:
        value = numeric_day_suffix.group(1)
    chinese = re.fullmatch(r'(?:(\d{4})年)?(\d{1,2})月(\d{1,2})(?:日|号)?', value)
    if chinese:
        year, month, day = chinese.groups()
        if year:
            return date(int(year), int(month), int(day)).isoformat()
        value = month + '/' + day
    full = re.fullmatch(
        r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?',
        value)
    if full:
        return date(*map(int, full.groups())).isoformat()
    month_day_year_numeric = re.fullmatch(
        r'(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?', value)
    if month_day_year_numeric:
        month, day, year = map(int, month_day_year_numeric.groups())
        return date(year, month, day).isoformat()
    month_day_year = re.fullmatch(
        r'([A-Za-z]+)[- /.](\d{1,2})(?:st|nd|rd|th)?[- /.](\d{2}|\d{4})'
        r'(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?', value, re.I)
    if month_day_year:
        name, day, year = month_day_year.groups()
        if name.lower() in MONTHS:
            year_number = int(year)
            if year_number < 100:
                year_number += TWO_DIGIT_YEAR_BASE
            return date(year_number, MONTHS[name.lower()], int(day)).isoformat()
    day_month_year = re.fullmatch(
        r'(\d{1,2})(?:st|nd|rd|th)?[- /]([A-Za-z]+)[- /.](\d{2}|\d{4})'
        r'(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?', value, re.I)
    if day_month_year:
        day, name, year = day_month_year.groups()
        if name.lower() in MONTHS:
            year_number = int(year)
            if year_number < 100:
                year_number += TWO_DIGIT_YEAR_BASE
            return date(year_number, MONTHS[name.lower()], int(day)).isoformat()
    bare_day = re.fullmatch(r'(\d{1,2})[号日]', value)
    if bare_day:
        day = int(bare_day.group(1))
        month = anchor.month + 1 if day < anchor.day else anchor.month
        year = anchor.year + (1 if month > 12 else 0)
        month = 1 if month > 12 else month
        return date(year, month, day).isoformat()
    match = re.fullmatch(r'(\d{1,2})[-/.](\d{1,2})', value)
    if not match:
        english = re.fullmatch(r'([A-Za-z]+)[- /.](\d{1,2})(?:st|nd|rd|th)?', value, re.I)
        reverse = re.fullmatch(r'(\d{1,2})(?:st|nd|rd|th)?[- /.]([A-Za-z]+)\.?', value, re.I)
        if english or reverse:
            name, day = english.groups() if english else reverse.groups()[::-1]
            if name.lower() in MONTHS:
                value = str(MONTHS[name.lower()]) + '/' + day
                match = re.fullmatch(r'(\d{1,2})[/.](\d{1,2})', value)
    if not match:
        raise ValueError('日期无法机械转换: ' + value)
    month, day = map(int, match.groups())
    year = anchor.year + (1 if anchor.month - month > YEAR_ROLLOVER_MONTHS else
                          -1 if month - anchor.month > YEAR_ROLLOVER_MONTHS else 0)
    return date(year, month, day).isoformat()


def _validity_window(value, anchor):
    """Only a validity field authorizes interpreting a week/range as a window."""
    value = (value or '').strip()
    compact_month = COMPACT_MONTH_RANGE.fullmatch(value)
    if compact_month:
        month, end_day = map(int, compact_month.groups())
        start = date.fromisoformat(_date(f'{month}/1', anchor))
        end = date.fromisoformat(_date(f'{month}/{end_day}', anchor))
        if end < start:
            raise ValueError('有效期起晚于止')
        return start.isoformat(), end.isoformat()
    week = re.fullmatch(WEEK_PATTERN, value, re.I)
    if week:
        year = int(week.group(1) or week.group(3) or week.group(5) or anchor.year)
        number = int(week.group(2) or week.group(4) or week.group(6))
        start = date.fromisocalendar(year, number, 1)
        return start.isoformat(), (start + timedelta(days=WEEK_LAST_DAY_OFFSET)).isoformat()
    if re.fullmatch(ENGLISH_DATE + r'[- /.]\d{2,4}', value, re.I):
        # Keep an explicit two/four-digit year attached to a single English date;
        # otherwise "31-Oct-26" is misread as the range 31-Oct..26.
        return None
    atom = '(?:' + NUMERIC_DATE + '|' + ENGLISH_DATE + ')'
    match = re.fullmatch('(' + atom + ')' + RANGE_SEPARATOR + '(' + atom + r'|\d{1,2})',
                         value, re.I)
    if not match:
        return None
    left, right = match.groups()
    start = date.fromisoformat(_date(left, anchor))
    if right.isdigit():
        end = date(start.year, start.month, int(right))
    else:
        end = date.fromisoformat(_date(right, start))
        # A missing right-hand year follows the left year, rolling only across December.
        explicit_year = re.match(r'\d{4}[-/.]', right)
        if not explicit_year:
            end = end.replace(year=start.year + (1 if end.month < start.month else 0))
    if end < start:
        raise ValueError('有效期起晚于止')
    return start.isoformat(), end.isoformat()


def _is_invalid_calendar_date(error):
    text = str(error)
    return 'day is out of range for month' in text or 'month must be in 1..12' in text


def _has_valid_start_invalid_end(value, anchor):
    atom = '(?:' + NUMERIC_DATE + '|' + ENGLISH_DATE + ')'
    match = re.fullmatch('(' + atom + ')' + RANGE_SEPARATOR + '(' + atom + r'|\d{1,2})',
                         str(value or '').strip(), re.I)
    if not match:
        return False
    left, right = match.groups()
    try:
        start = date.fromisoformat(_date(left, anchor))
    except ValueError:
        return False
    try:
        if right.isdigit():
            date(start.year, start.month, int(right))
        else:
            date.fromisoformat(_date(right, start))
    except ValueError as exc:
        return _is_invalid_calendar_date(exc)
    return False


def _append_note(candidate, note):
    previous = str(candidate.get('备注') or '').strip()
    if note not in previous:
        candidate['备注'] = ';'.join(filter(None, (previous, note)))


def _week_reference(value):
    value = (value or '').strip()
    return bool(re.fullmatch(WEEK_PATTERN, value, re.I)
                or re.fullmatch(r'(?:WK|WEEK)?\s*\d{1,2}\s*周?\s*开始', value, re.I))


def normalize_candidate_ports(candidate):
    """Remove routing text from the PO D and keep it as the transport mode."""
    normalized = dict(candidate)
    pod = str(normalized.get('目的港') or '').strip()
    via = INLAND_VIA_PORT.fullmatch(pod)
    if via:
        normalized['目的港'] = via.group('destination').strip()
        if not str(normalized.get('运输方式') or '').strip():
            normalized['运输方式'] = 'VIA ' + via.group('gateway').strip()
    elif KARACHI_PORT_PATTERN.fullmatch(pod):
        normalized['目的港'] = KARACHI_STANDARD_PORT
        normalized['目的码头'] = ''
    elif pod.casefold() == KARACHI_STANDARD_PORT.casefold() and KARACHI_SPLIT_TERMINAL.fullmatch(
            str(normalized.get('目的码头') or '')):
        normalized['目的码头'] = ''
    return normalized


def backfill_booking_spaces(records, inventory, source_text_value):
    """Recover explicit no-price booking cells that extraction omitted."""
    if not BOOKING_FACT_TERMS.search(str(source_text_value or '')):
        return [dict(row) for row in records]
    def text(value):
        return str(value or '').strip()
    def has_scope(row):
        return any(text(row.get(field)) for field in BOOKING_SCOPE_FIELDS)
    def same_space(row, cell):
        try:
            if not source_row_matches(source_row_key(row), source_row_key(cell)):
                return False
        except ValueError:
            return False
        return (text(row.get('目的港', row.get('pod'))).casefold()
                == text(cell.get('pod', cell.get('目的港'))).casefold()
                and text(row.get('柜型', row.get('container'))).upper()
                == text(cell.get('container', cell.get('柜型'))).upper())
    expanded = [dict(row) for row in records]
    for cell in inventory or []:
        role = str(cell.get('section_role') or 'product').strip().lower()
        if role not in ('product', 'inquiry') or text(cell.get('price', cell.get('海运费USD'))):
            continue
        if not has_scope(cell) or not text(cell.get('source_row', cell.get('_source_row'))):
            continue
        if any(str(row.get('_table') or '').lower() == 'space' and same_space(row, cell)
               for row in expanded):
            continue
        item = {
            '_table': 'space', 'section_role': 'product',
            '起运港': cell.get('起运港', ''), '目的港': cell.get('pod', cell.get('目的港', '')),
            '船司': cell.get('船司', ''), '柜型': cell.get('container', cell.get('柜型', '')),
            'ETD': cell.get('ETD', ''), '有效期开始': cell.get('有效期开始', ''),
            '有效期截止': cell.get('有效期截止', ''), '运输方式': cell.get('运输方式', ''),
            'service': cell.get('service', ''), 'tag': cell.get('tag', ''),
            '船名航次': cell.get('船名航次', ''), '目的码头': cell.get('目的码头', ''),
            '舱位类型': cell.get('舱位类型', ''), '箱量': cell.get('箱量', ''),
            '箱型箱量': cell.get('箱型箱量', ''), '目免': cell.get('目免', ''),
            '_source_row': cell.get('source_row', cell.get('_source_row', '')),
        }
        item = {key: value for key, value in item.items() if value not in ('', None)}
        _append_note(item, '独立盘点确认明确无价舱位事实')
        expanded.append(item)
    return expanded


def expand_combined_ports(rows, field):
    """Expand one evidence cell that lists slash-separated standard port codes."""
    expanded = []
    for row in rows:
        value = str(row.get(field) or '').strip()
        parts = [part.strip() for part in value.split('/') if part.strip()]
        if len(parts) > 1 and all(re.fullmatch(r'[A-Z0-9]{3,}', part) for part in parts):
            expanded.extend({**row, field: part} for part in parts)
        else:
            expanded.append(row)
    return expanded


def align_candidates_to_inventory(records, inventory):
    """Use matching inventory rows as the source range when model row numbers drift.

    Port repair is deliberately the last resort. An exact commercial key match
    wins, then a unique cell with the same price/container/vessel/ETD, and only
    then a unique neighbouring pod. Correcting the pod first (the old order)
    rewrote a correct Izmit into a neighbouring Istanbul and silently dropped
    the real Izmit rows before coverage.
    """
    def price_text(row):
        value = str(row.get('海运费USD', row.get('price')) or '').strip()
        return re.sub(r'^(?:USD\s*)?([0-9]+)\.0+$', r'\1', value, flags=re.I)
    def vessel(row):
        return re.sub(r'\s+', ' ', str(row.get('船名航次') or '').strip()).casefold()
    def pod(row):
        # Inventory often appends the port code ("AQABA (JOAAJ)"). Compare the
        # base name, otherwise a correct candidate falls through to the price
        # fallback and gets reassigned to a different port on the same page.
        value = re.sub(r'\s*\([^)]*\)\s*$', '', str(row.get('目的港', row.get('pod')) or '').strip())
        return re.sub(r'\s+', ' ', value).casefold()
    def container(row):
        return str(row.get('柜型', row.get('container')) or '').strip().upper()
    def etd_key(value):
        text = str(value or '').strip()
        match = re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', text)
        if match:
            return (int(match.group(2)), int(match.group(3)))
        match = re.fullmatch(r'(\d{1,2})\s*[/.\-月]\s*(\d{1,2})\s*日?', text)
        if match:
            return (int(match.group(1)), int(match.group(2)))
        return text.casefold()
    def key(row):
        return (pod(row), container(row), price_text(row),
                re.sub(r'\s*/\s*', ' ', vessel(row)),
                etd_key(row.get('ETD')))
    def key_without_pod(row):
        return (container(row), price_text(row),
                re.sub(r'\s*/\s*', ' ', vessel(row)),
                etd_key(row.get('ETD')))
    def source_span(row):
        try:
            value = source_row_key(row)
        except ValueError:
            return None
        match = re.fullmatch(r'(image:[1-9][0-9]*:row:|file:[^:\r\n]+:row:|text:)([1-9][0-9]*)(?:-([1-9][0-9]*))?', value)
        return (match.group(1), int(match.group(2)), int(match.group(3) or match.group(2))) if match else None

    def identity_source(row):
        try:
            return source_row_key(row)
        except ValueError:
            return str(row.get('_source_row', row.get('source_row', '')) or '').strip()
    buckets = {}
    source_cells = []
    for cell in inventory:
        if str(cell.get('section_role') or 'product').lower() != 'product':
            continue
        span = source_span(cell)
        if span:
            buckets.setdefault(key(cell), []).append((cell, span))
            source_cells.append((cell, span))
    inventory_pods = {pod(cell) for cell, _ in source_cells if pod(cell)}
    aligned = []
    seen = set()
    for record in records:
        row = dict(record)
        pod_field = '目的港' if '目的港' in row else 'pod'
        matches = list(buckets.get(key(row)) or [])
        ambiguous_ports = False
        if not matches:
            # The model may have read the wrong port for this row. A unique
            # cell with identical container/price/vessel/ETD is trustworthy
            # even when the row numbers drifted by a line.
            commercial = [item for item in source_cells
                          if key_without_pod(item[0]) == key_without_pod(row)
                          and (price_text(row) or vessel(row) or str(row.get('ETD') or '').strip())]
            commercial_pods = {str(cell.get('pod') or '').strip() for cell, _ in commercial
                               if str(cell.get('pod') or '').strip()}
            # Never move a port that already exists on the page: the candidate's
            # own pod is evidence. A missing inventory cell is a coverage gap,
            # not permission to re-label the row as a same-priced neighbour.
            if len(commercial_pods) == 1 and pod(row) not in inventory_pods:
                row[pod_field] = next(iter(commercial_pods))
                matches = [item for item in commercial
                           if str(item[0].get('pod') or '').strip() == next(iter(commercial_pods))]
            elif len(commercial_pods) > 1:
                # Identical price/vessel/ETD under different ports: the model's
                # own port is the only evidence we have. Guessing here is how
                # Izmit used to become Istanbul.
                ambiguous_ports = True
        span = source_span(row)
        if not matches and span and not ambiguous_ports:
            nearby = [cell for cell, cell_span in source_cells if cell_span[0] == span[0]
                      and cell_span[1] <= span[2] and span[1] <= cell_span[2]]
            if row.get('海运费USD', row.get('price')) not in ('', None):
                nearby = [cell for cell in nearby
                          if price_text(cell) == price_text(row)]
            if row.get('柜型', row.get('container')):
                nearby = [cell for cell in nearby
                          if container(cell) == container(row)]
            nearby_pods = {str(cell.get('pod') or '').strip() for cell in nearby
                           if str(cell.get('pod') or '').strip()}
            if len(nearby_pods) == 1 and pod(row) not in inventory_pods:
                row[pod_field] = next(iter(nearby_pods))
                matches = list(buckets.get(key(row)) or [])
        if matches:
            prefix = matches[0][1][0]
            spans = [span for _, span in matches if span[0] == prefix]
            if spans and len(spans) == len(matches):
                start = min(span[1] for span in spans)
                end = max(span[2] for span in spans)
                row['_source_row'] = prefix + str(start) + ('-' + str(end) if end != start else '')
                raw_quantities = [str(cell.get('箱量') or '').strip() for cell, _ in matches]
                if all(re.fullmatch(r'[1-9][0-9]*', value) for value in raw_quantities):
                    quantity = sum(int(value) for value in raw_quantities)
                    row['箱量'] = str(quantity)
                    box = re.fullmatch(r'[0-9]+(\*[^\s]+.*)', str(row.get('箱型箱量') or ''))
                    if box:
                        row['箱型箱量'] = str(quantity) + box.group(1)
        identity = (key(row), identity_source(row), str(row.get('_table') or ''))
        if identity not in seen:
            seen.add(identity)
            aligned.append(row)
    return aligned


def expand_summary_to_inventory(records, inventory):
    """Expand a port/price summary across independently observed valid sailings."""
    def text(value):
        return str(value or '').strip()
    def folded(value):
        return re.sub(r'\s+', ' ', text(value)).casefold()
    def container(value):
        value = text(value).upper()
        return {'40HQ': '40HQ/HC', '40HC': '40HQ/HC', '45HQ': '45HQ/HC', '45HC': '45HQ/HC'}.get(value, value)
    def price(value):
        value = text(value)
        match = re.fullmatch(r'(?:USD\s*)?(\d+)\s*\+?', value, re.I)
        return str(int(match.group(1))) if match else value
    def cell_is_usable(cell):
        return (str(cell.get('section_role') or 'product').strip().lower() == 'product'
                and text(cell.get('source_row') or cell.get('_source_row'))
                and text(cell.get('price', cell.get('海运费USD'))))
    usable = [cell for cell in inventory if cell_is_usable(cell)]
    expanded = []
    for record in records:
        row = dict(record)
        if text(row.get('船名航次') or row.get('ETD') or row.get('船期ETD')):
            expanded.append(row)
            continue
        pol = folded(row.get('起运港'))
        pod = folded(row.get('目的港', row.get('pod')))
        amount = price(row.get('海运费USD', row.get('price')))
        wanted_container = container(row.get('柜型', row.get('container')))
        wanted_service = folded(row.get('service') or row.get('航线服务'))
        matches = []
        for cell in usable:
            if folded(cell.get('起运港')) != pol or folded(cell.get('pod', cell.get('目的港'))) != pod:
                continue
            if price(cell.get('price', cell.get('海运费USD'))) != amount:
                continue
            if wanted_container and container(cell.get('container', cell.get('柜型'))) != wanted_container:
                continue
            if wanted_service and folded(cell.get('service')) != wanted_service:
                continue
            matches.append(cell)
        if len(matches) <= 1:
            expanded.append(row)
            continue
        for cell in matches:
            derived = dict(row)
            derived['柜型'] = container(cell.get('container', cell.get('柜型')))
            derived['船名航次'] = text(cell.get('船名航次'))
            derived['ETD'] = text(cell.get('ETD'))
            derived['有效期开始'] = text(cell.get('有效期开始'))
            derived['有效期截止'] = text(cell.get('有效期截止'))
            derived['service'] = text(cell.get('service') or row.get('service') or row.get('航线服务'))
            derived['目的码头'] = text(cell.get('目的码头'))
            derived['_source_row'] = source_row_key(cell)
            base_note = text(row.get('备注'))
            evidence = text(cell.get('location'))
            derived['备注'] = '；'.join(value for value in (base_note, evidence) if value)
            expanded.append(derived)
    return expanded


def is_unsupported_container(candidate):
    """RF/reefer rows stay as source evidence but are not pending products yet."""
    container = str(candidate.get('柜型') or candidate.get('container') or '').strip().upper()
    if container in UNSUPPORTED_CONTAINER_TYPES:
        return True
    if container:
        return False
    evidence_text = ' '.join(str(candidate.get(key) or '') for key in ('证据', 'location'))
    return bool(UNSUPPORTED_CONTAINER_EVIDENCE.search(evidence_text))


def _free_time_candidates(value):
    matches = []
    value = FREE_TIME_CONTAINER_SIZE.sub(' ', str(value or ''))
    for pattern in (FREE_TIME_PREFIX, FREE_TIME_SUFFIX):
        for match in pattern.finditer(str(value or '')):
            extra = str(match.group('extra') or '')
            extra_match = COMPOUND_DAYS.search(extra)
            days = int(match.group('days')) + (int(extra_match.group(1)) if extra_match else 0)
            if days > FREE_TIME_MAX_DAYS:
                continue
            evidence = re.sub(r'\s+', ' ', match.group(0)).strip()
            matches.append((days, evidence, bool(extra)))
    return matches


def parse_free_time(value):
    """Return one unambiguous day count, evidence, and whether extra days exist."""
    matches = _free_time_candidates(value)
    values = {days for days, _, _ in matches}
    if len(values) != 1:
        return None
    days = values.pop()
    evidence, compound = next(
        ((evidence, extra) for matched_days, evidence, extra in matches if extra),
        (matches[0][1], False) if matches else ('', False),
    )
    return days, evidence, compound


def _apply_free_time(normalized, days, evidence, compound):
    normalized['目免'] = days
    if not compound:
        return
    note = '免期原文=' + evidence
    previous = str(normalized.get('备注') or '')
    if note not in previous:
        normalized['备注'] = ';'.join(filter(None, (previous, note)))


def _source_row_text(source_text, source_row):
    match = re.fullmatch(r'text:(\d+)(?:-(\d+))?', str(source_row or ''))
    if not match:
        return ''
    lines = str(source_text or '').splitlines()
    start = int(match.group(1))
    end = int(match.group(2) or start)
    if start < 1 or end < start or end > len(lines):
        return ''
    return '\n'.join(lines[start - 1:end])


def normalize_candidate_free_time(candidate, source_text='', *, allow_source_fallback=False, source_row=''):
    """Fill only an omitted or scalar free-time field from explicit source evidence."""
    normalized = dict(candidate)
    current = normalized.get('目免')
    scalar = FREE_TIME_SCALAR.fullmatch(str(current or '').strip())
    if scalar:
        extra = str(scalar.group('extra') or '')
        extra_match = COMPOUND_DAYS.search(extra)
        days = int(scalar.group('days')) + (int(extra_match.group(1)) if extra_match else 0)
        if days <= FREE_TIME_MAX_DAYS:
            _apply_free_time(normalized, days, str(current).strip(), bool(extra))
        return normalized
    if str(current or '').strip():
        return normalized

    for field in ('证据', '备注'):
        parsed = parse_free_time(normalized.get(field))
        if parsed:
            _apply_free_time(normalized, *parsed)
            return normalized

    row_text = _source_row_text(source_text, source_row)
    parsed = parse_free_time(row_text) if row_text else None
    if parsed:
        _apply_free_time(normalized, *parsed)
        return normalized

    if not allow_source_fallback:
        return normalized
    parsed = parse_free_time(source_text)
    scoped = re.search(
        r'(?:(?:仅|只限|限定|仅适用|适用于)[^。\n]{0,24}' + FREE_TIME_ALIAS +
        r'|' + FREE_TIME_ALIAS + r'[^。\n]{0,16}(?:仅|只限|限定))',
        str(source_text or ''), re.I)
    if parsed and not scoped:
        _apply_free_time(normalized, *parsed)
    return normalized


def _same_free_time_product_scope(candidates):
    """Allow whole-message clauses only when rows share one product identity."""
    fields = ('船司', '起运港', '目的港', 'ETD', '有效期开始', '有效期截止', 'service', 'tag',
              '航线', '目的码头', '船名航次')
    rows = [candidate for candidate in candidates or [] if isinstance(candidate, dict)]
    scopes = {
        tuple(str(candidate.get(field) or '').strip() for field in fields)
        for candidate in rows
    }
    containers = [str(candidate.get('柜型') or '').strip() for candidate in rows]
    return len(scopes) == 1 and (len(rows) == 1 or len(containers) == len(set(containers)))


def _source_multi_etd(source_text, anchor):
    for match in MULTI_ETD_SOURCE.finditer(str(source_text or '')):
        phrase = re.sub(r'\s+', ' ', match.group(1)).strip()
        values = re.fullmatch(r'((?:\d{1,2}\s*,\s*){1,}\d{1,2})\s+([A-Za-z]{3,9})', phrase)
        if not values:
            continue
        days = [part.strip() for part in values.group(1).split(',')]
        month = values.group(2)
        try:
            dates = [_date(day + ' ' + month, anchor) for day in days]
        except ValueError:
            continue
        return phrase, dates
    return '', []


def expand_multi_etd_rows(rows, source_text, anchor):
    """Expand rows governed by one explicit multi-sailing phrase into one row per date."""
    _, source_dates = _source_multi_etd(source_text, anchor)
    if not source_dates:
        return list(rows)
    source_set = set(source_dates)
    expanded, seen = [], set()
    for row in rows:
        raw_etd = str(row.get('ETD') or '').strip()
        targets = []
        if raw_etd:
            if MULTI_ETD_DAYS.fullmatch(raw_etd) or MULTI_NUMERIC_DATES.fullmatch(raw_etd):
                targets = source_dates
            else:
                try:
                    if _date(raw_etd, anchor) in source_set:
                        targets = source_dates
                except ValueError:
                    targets = []
        for etd in targets or [raw_etd]:
            item = dict(row)
            item['ETD'] = etd
            key = (tuple(str(item.get(field) or '') for field in PRODUCT_FIELDS),
                   source_row_key(item), str(item.get('section_role') or ''))
            if key in seen:
                continue
            seen.add(key)
            expanded.append(item)
    return expanded


def normalize_candidate_dates(candidate, anchor, *, source_text='', week_as_validity=False):
    """Return a copy with single ETD and explicit validity bounds; never infer ETD."""
    normalized = dict(candidate)
    raw_etd = (candidate.get('ETD') or '').strip()
    date_review = False
    etd_window = _validity_window(raw_etd, anchor)
    inferred_bounds = ['', '']
    if MULTI_ETD_DAYS.fullmatch(raw_etd):
        previous = str(normalized.get('备注') or '')
        note = '多船期:' + raw_etd
        if note not in previous:
            normalized['备注'] = ';'.join(filter(None, (previous, note)))
        normalized['ETD'] = ''
    elif WEEKDAY_REFERENCE.fullmatch(raw_etd):
        previous = str(normalized.get('备注') or '')
        note = '船期:' + raw_etd
        if note not in previous:
            normalized['备注'] = ';'.join(filter(None, (previous, note)))
        normalized['ETD'] = ''
    elif _week_reference(raw_etd):
        previous = str(normalized.get('备注') or '')
        note = '未绑定船期:' + raw_etd
        if note not in previous:
            normalized['备注'] = ';'.join(filter(None, (previous, note)))
        normalized['ETD'] = ''
    elif etd_window:
        # Only the source's explicit ETD label authorizes preserving a sailing window.
        explicit_etd = re.search(
                r'\bETD\s*[:：]?\s*' + re.escape(raw_etd) + r'(?![\d./])', source_text, re.I)
        if not explicit_etd and COMPACT_MONTH_RANGE.fullmatch(raw_etd) and source_text.strip().startswith(raw_etd):
            inferred_bounds = list(etd_window)
            previous = str(normalized.get('备注') or '')
            note = '有效期原文:' + raw_etd
            if note not in previous:
                normalized['备注'] = ';'.join(filter(None, (previous, note)))
            normalized['ETD'] = ''
        else:
            if not explicit_etd:
                raise ValueError('船期区间缺少原文明示ETD证据: ' + raw_etd)
            original = 'ETD' + raw_etd
            previous = str(normalized.get('备注') or '')
            if original not in previous:
                normalized['备注'] = ';'.join(filter(None, (previous, original)))
            normalized['ETD'] = ''
    else:
        normalized['ETD'] = _date(raw_etd, anchor)
    bounds = inferred_bounds[:]
    for index, field in enumerate(('有效期开始', '有效期截止')):
        value = candidate.get(field)
        if field == '有效期截止' and (value or '').strip() == '月底':
            value = date(anchor.year, anchor.month, monthrange(anchor.year, anchor.month)[1]).isoformat()
        if WEEKDAY_REFERENCE.fullmatch((value or '').strip()):
            previous = str(normalized.get('备注') or '')
            note = '未绑定有效期:' + value.strip()
            if note not in previous:
                normalized['备注'] = ';'.join(filter(None, (previous, note)))
            continue
        try:
            window = _validity_window(value, anchor)
        except ValueError as exc:
            if not (_is_invalid_calendar_date(exc) and _has_valid_start_invalid_end(value, anchor)):
                raise
            _append_note(normalized, '有效期日期无效，保留原文: ' + str(value).strip())
            date_review = True
            continue
        if _week_reference(value) and window is None:
            previous = str(normalized.get('备注') or '')
            note = '未绑定有效期:' + value.strip()
            if note not in previous:
                normalized['备注'] = ';'.join(filter(None, (previous, note)))
            continue
        try:
            proposed = window or ((_date(value, anchor), '') if index == 0 else
                                  ('', _date(value, anchor)))
        except ValueError as exc:
            if not (index == 1 and bounds[0] and _is_invalid_calendar_date(exc)):
                raise
            _append_note(normalized, '有效期日期无效，保留原文: ' + str(value).strip())
            date_review = True
            continue
        for position, bound in enumerate(proposed):
            if bound and bounds[position] and bound != bounds[position]:
                raise ValueError('有效期区间与明示日期冲突: ' + field)
            if bound:
                bounds[position] = bound
    if not any(bounds) and week_as_validity:
        weeks = list(re.finditer(WEEK_PATTERN, source_text, re.I))
        # A source with multiple week numbers requires explicit per-image/per-product binding.
        if len(weeks) == 1 and not re.search(r'\d{1,2}\s*/\s*\d{1,2}\s*周', source_text):
            bounds = list(_validity_window(weeks[0].group(), anchor))
    if all(bounds) and bounds[0] > bounds[1]:
        raise ValueError('有效期起晚于止')
    normalized['有效期开始'], normalized['有效期截止'] = bounds
    if date_review:
        normalized['_日期待核'] = True
    return normalized


def normalize_candidate_transit_days(candidate):
    """Keep transit days as an optional integer; preserve ranges in the note."""
    raw = candidate.get('T/T航程')
    if raw in (None, ''):
        return candidate
    text = str(raw).strip()
    if type(raw) is int and raw >= 0 or NON_NEGATIVE_INTEGER.fullmatch(text):
        return candidate
    normalized = dict(candidate)
    normalized['T/T航程'] = ''
    note = str(normalized.get('备注') or '').strip()
    if text not in note:
        normalized['备注'] = ';'.join(filter(None, (note, 'T/T原文=' + text)))
    return normalized


def records_for_ledger(source, candidates, *, allow_free_time_source_fallback=None):
    grouped = {'rates': [], 'space': []}
    anchor = date.fromisoformat(source['message_time'][:10])
    expanded = [candidate for candidate in expand_price_tiers(
        candidates, source.get('group', {}).get('slug')) if not is_unsupported_container(candidate)]
    if allow_free_time_source_fallback is None:
        allow_free_time_source_fallback = _same_free_time_product_scope(expanded)
    for candidate in expanded:
        kind = 'space' if candidate['_table'] == 'space' else 'rates'
        candidate = normalize_candidate_ports(candidate)
        candidate = normalize_candidate_free_time(
            candidate, source['text'], allow_source_fallback=allow_free_time_source_fallback,
            source_row=source_row_key(candidate))
        candidate = normalize_candidate_transit_days(candidate)
        candidate = normalize_candidate_dates(candidate, anchor, source_text=source['text'],
                                               week_as_validity=source.get('week_as_validity') is True)
        rec = {k: v for k, v in candidate.items() if not k.startswith('_') and k not in
               ('section_role', '证据', 'ETD', '有效期开始', '有效期截止', 'service', 'tag') and v != ''}
        currency = str(rec.pop('currency', '') or 'USD').strip().upper()
        rec['起运港'] = candidate.get('起运港') or source['group'].get('default_pol') or ''
        etd = candidate['ETD']
        start = candidate['有效期开始']
        end = candidate['有效期截止']
        date_review = candidate.get('_日期待核') is True
        fallback_days = AI_VALIDITY_DAYS[kind]
        if not start and not date_review:
            start = anchor.isoformat()
        if not end and not date_review:
            if etd and etd >= start:
                end = etd
            else:
                end = (date.fromisoformat(start) + timedelta(days=fallback_days)).isoformat()
                rec['AI判断'] = '是'
        if start and end and start > end:
            raise ValueError('有效期起晚于止')
        rec.update({'有效期起': start, '有效期止': end, '船期ETD': etd,
                    '航线服务': candidate.get('service') or '', '价格分类': candidate.get('tag') or '',
                    '币种': currency,
                    '消息原文': source['text'], '消息ID': source['message_id'],
                    '消息时间': source['message_time'], '来源群': source['group']['name'],
                    '来源群ID': source['group']['cid'], '发送人': source['sender'],
                    '发送人ID': source.get('sender_id', ''), '发送人OpenID': source.get('sender_openid', ''),
                    '图片名': ','.join(source.get('image_files') or [])})
        rec['_运输方式已判定'] = True
        source_row = source_row_key(candidate)
        if source_row:
            rec['_source_row'] = source_row
        tag = candidate.get('tag') or ''
        if tag and tag not in str(rec.get('备注') or ''):
            rec['备注'] = ';'.join(filter(None, (rec.get('备注'), tag)))
        if kind == 'space':
            rec['价格USD'] = rec.pop('海运费USD', '')
        elif (source.get('group', {}).get('slug') == 'ningbo_space'
              and str(candidate.get('舱位类型') or '').strip() == '现舱'
              and rec.get('海运费USD') not in ('', None)):
            live_candidate = {**candidate, '_table': 'space'}
            live_candidate.pop('海运费USD', None)
            live_candidate.pop('价格USD', None)
            grouped['space'].extend(records_for_ledger(
                source, [live_candidate],
                allow_free_time_source_fallback=allow_free_time_source_fallback)['space'])
        grouped[kind].append(rec)
    return grouped


PARTIAL_META_FIELDS = (
    'partial_review', 'partial_stage', 'partial_reasons', 'partial_completed_stages',
    'partial_products_identified', 'partial_candidates_excluded', 'partial_product_status',
    'message_partial_review', 'message_partial_stage', 'message_partial_reasons',
    'message_partial_completed_stages', 'message_partial_products_identified',
    'message_partial_candidates_excluded',
)


def _invalid_product_reason(kind, record):
    """Drop only confirmed non-products; incomplete source rows stay visible for review."""
    if kind == 'rates':
        price = str(record.get('海运费USD') or '').strip()
        note = str(record.get('备注') or '')
        if price in ('不收', '不接', '/', '停止接载', '暂停接载') or (
                not price and re.search(r'无确认报价|没有价格|不是海运费|原图.{0,8}不收', note)):
            return '明确不是可订舱的基础运价产品'
        if not str(record.get('目的港') or '').strip() and not price:
            return '无目的港且无价格：无法绑定为运价产品'
    return ''


def partial_records(source, candidates, failed_stage, reason, completed_stages=()):
    """Build the largest auditable subset without hiding candidates that failed conversion."""
    grouped = {'rates': [], 'space': []}
    excluded = []
    identified = 0
    normalized_input = isinstance(candidates, dict)
    if normalized_input:
        items = [(kind, candidate) for kind in ('rates', 'space')
                 for candidate in expand_price_tiers(candidates.get(kind) or [],
                                                     source.get('group', {}).get('slug'))]
        identified = len(items)
    else:
        items = [('candidate', candidate) for candidate in expand_price_tiers(
            candidates or [], source.get('group', {}).get('slug'))]
        identified = len(items)

    for expected_kind, candidate in items:
        if not isinstance(candidate, dict):
            excluded.append({'candidate': candidate, 'reason': '候选不是对象'})
            continue
        if is_unsupported_container(candidate):
            excluded.append({'candidate': candidate, 'reason': '柜型暂不录入: RF/40RF'})
            continue
        section_role = str(candidate.get('section_role') or '').strip().lower()
        if section_role and section_role != 'product':
            excluded.append({'candidate': candidate,
                             'reason': '非产品分区，仅保留证据：' + section_role})
            continue
        try:
            if normalized_input:
                kind = expected_kind
                converted = {kind: [dict(candidate)]}
            else:
                converted = records_for_ledger(
                    source, [candidate], allow_free_time_source_fallback=False)
        except (KeyError, TypeError, ValueError) as exc:
            excluded.append({'candidate': candidate, 'reason': str(exc)})
            continue  # One malformed candidate must not discard independently usable products.
        for kind in ('rates', 'space'):
            for record in converted.get(kind) or []:
                invalid = _invalid_product_reason(kind, record)
                if invalid:
                    excluded.append({'candidate': record, 'kind': kind, 'reason': invalid})
                else:
                    grouped[kind].append(record)

    completed = list(dict.fromkeys(str(stage) for stage in completed_stages if stage))
    metadata = {
        'partial_review': False,
        'partial_stage': str(failed_stage),
        'partial_reasons': [str(reason)],
        'partial_completed_stages': completed,
        'partial_products_identified': identified,
        'partial_candidates_excluded': excluded,
        'partial_product_status': 'pending_validation',
        'message_partial_review': True,
        'message_partial_stage': str(failed_stage),
        'message_partial_reasons': [str(reason)],
        'message_partial_completed_stages': completed,
        'message_partial_products_identified': identified,
        'message_partial_candidates_excluded': excluded,
    }
    prepared = {'rates': [], 'space': []}
    seen = set()
    for kind in ('rates', 'space'):
        for record in grouped[kind]:
            source_record = {key: value for key, value in record.items() if key not in PARTIAL_META_FIELDS}
            identity = json.dumps(source_record, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            if identity in seen:
                continue
            seen.add(identity)
            enriched = {**source_record, **metadata}
            enriched['备注'] = str(source_record.get('备注') or '').strip()
            prepared[kind].append(enriched)
    return {
        'records': prepared,
        'identified': identified,
        'recorded': sum(len(rows) for rows in prepared.values()),
        'excluded': excluded,
        'completed_stages': completed,
        'metadata': metadata,
    }
