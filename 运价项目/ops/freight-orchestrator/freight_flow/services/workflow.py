from freight_flow.core.contracts import STAGES, ERROR_SAMPLE_LIMIT
import re


def source_row_key(row):
    value = str(row.get('_source_row', row.get('source_row', '')) or '').strip()
    if value and not re.fullmatch(
            r'(?:bill:[A-Za-z0-9][A-Za-z0-9/_-]*'
            r'|image:[1-9][0-9]*:row:[1-9][0-9]*(?:-[1-9][0-9]*)?'
            r'|file:[^:\r\n]+:row:[1-9][0-9]*(?:-[1-9][0-9]*)?'
            r'|pdf:[1-9][0-9]*(?::table:[1-9][0-9]*:row:[1-9][0-9]*|:line:[1-9][0-9]*)'
            r'|text:[1-9][0-9]*(?:-[1-9][0-9]*)?)', value):
        raise ValueError('来源行标识不符合证据定位契约')
    range_match = re.fullmatch(r'(image:[1-9][0-9]*:row:|file:[^:\r\n]+:row:|text:)([1-9][0-9]*)-([1-9][0-9]*)', value)
    if range_match and int(range_match.group(2)) > int(range_match.group(3)):
        raise ValueError('来源行范围起始不得晚于结束')
    return value


def source_row_matches(candidate, observed):
    if candidate == observed:
        return True
    candidate_range = re.fullmatch(r'(image:[1-9][0-9]*:row:|file:[^:\r\n]+:row:|text:)([1-9][0-9]*)(?:-([1-9][0-9]*))?', candidate)
    observed_range = re.fullmatch(r'(image:[1-9][0-9]*:row:|file:[^:\r\n]+:row:|text:)([1-9][0-9]*)(?:-([1-9][0-9]*))?', observed)
    if not candidate_range or not observed_range or candidate_range.group(1) != observed_range.group(1):
        return False
    candidate_start = int(candidate_range.group(2))
    candidate_end = int(candidate_range.group(3) or candidate_start)
    observed_start = int(observed_range.group(2))
    observed_end = int(observed_range.group(3) or observed_start)
    return candidate_start <= observed_end and observed_start <= candidate_end


def plan(source):
    if any(not isinstance(source.get(k), str) or not source[k]
           for k in ("message_id", "text", "group_knowledge")):
        raise ValueError("需要 message_id、text、group_knowledge")
    return [s for s in STAGES if s != "vision" or source.get("image_path")]


def coverage(records, inventory, port_groups=None):
    """Compare evidence cells while allowing explicit source groups and finer candidates."""
    def container(value):
        aliases = {"40HQ": "40HQ/HC", "40HC": "40HQ/HC", "45HQ": "45HQ/HC", "45HC": "45HQ/HC"}
        value = text(value)
        return aliases.get(value.upper(), value.upper())
    def text(value):
        return str(value or "").strip()
    def folded(value):
        return re.sub(r"\s+", " ", text(value)).casefold()
    def price(value):
        if type(value) in (int, float):
            return str(value)
        value = text(value)
        match = re.fullmatch(r'(?:USD\s*)?(\d+)\s*\+?', value, re.I)
        return str(int(match.group(1))) if match else value
    def grouped(value):
        return port_groups.get(text(value), set()) if isinstance(port_groups, dict) else set()
    country_tail = re.compile(r"^(.*?),\s*([A-Za-z][A-Za-z .'()/-]{1,24})$")
    def loose(value):
        return re.sub(r"[^0-9a-z]", "", folded(value))
    def split_country(value):
        match = country_tail.match(text(value))
        return (match.group(1), match.group(2)) if match else (text(value), "")
    def port_matches(candidate, observed, groups):
        candidate, observed = text(candidate), text(observed)
        if folded(candidate) == folded(observed):
            return True
        # 图片常带国家后缀（"Poti, Georgia"、"Milano, IT"）或连字符差异；
        # 只在其中一侧带后缀时用去标点后的主名比对，避免把同名异国港口混在一起。
        cand_base, cand_tail = split_country(candidate)
        obs_base, obs_tail = split_country(observed)
        if (cand_tail or obs_tail) and loose(cand_base) == loose(obs_base):
            return True
        members = groups.get(candidate, set()) if isinstance(groups, dict) else set()
        if not members:
            members = groups.get(cand_base, set()) if isinstance(groups, dict) else set()
        return any(loose(obs_base) == loose(split_country(member)[0]) for member in members)
    def label_matches(candidate, observed):
        observed = folded(observed)
        if not observed:
            return True
        for value in candidate:
            value = folded(value)
            if value and (value == observed or observed in value or value in observed):
                return True
        return False
    def date_key(value):
        value = text(value)
        if not value:
            return None
        iso = re.search(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})', value)
        if iso:
            return (int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        cn = re.search(r'(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?', value)
        if cn:
            return (None, int(cn.group(1)), int(cn.group(2)))
        md = re.fullmatch(r'\s*(\d{1,2})[-/](\d{1,2})\s*', value)
        if md:
            return (None, int(md.group(1)), int(md.group(2)))
        return None
    def same_date(candidate, observed):
        left, right = date_key(candidate), date_key(observed)
        if not left or not right or (left[1], left[2]) != (right[1], right[2]):
            return False
        return left[0] is None or right[0] is None or left[0] == right[0]
    def row_matches(record, cell, *, space=False):
        if not port_matches(record.get("起运港"), cell.get("起运港"), port_groups):
            return False
        record_row = source_row_key(record)
        observed_row = source_row_key(cell)
        if observed_row and not source_row_matches(record_row, observed_row):
            return False
        merged_evidence = bool(record_row and observed_row and record_row != observed_row)
        pod = record.get("目的港", record.get("pod"))
        if not port_matches(pod, cell.get("pod", cell.get("目的港")), port_groups):
            observed_pod = text(cell.get("pod", cell.get("目的港")))
            bilingual_evidence = (record_row and observed_row
                                  and source_row_matches(record_row, observed_row)
                                  and re.search(r'[\u4e00-\u9fff]', observed_pod))
            if not bilingual_evidence:
                return False
        record_container = container(record.get("柜型", record.get("container", "")))
        cell_container = container(cell.get("container", cell.get("柜型", "")))
        if record_container != cell_container:
            # 柜型是全局规则允许的参照反推项（AI判断=是）；独立盘点没有柜型列时
            # 不能因此判整格缺失，但非推断值仍必须逐字相符。
            inferred = text(record.get("AI判断")).lower() in ("是", "true", "1")
            if not (inferred and not cell_container):
                return False
        if not space:
            record_price = record.get("海运费USD", record.get("价格USD", record.get("price", "")))
            if price(record_price) != price(cell.get("price", cell.get("海运费USD", ""))):
                return False
        scalar_pairs = (
            (("船期ETD", "ETD"), ("ETD",)),
            (("有效期起", "有效期开始"), ("有效期开始", "有效期起")),
            (("有效期止", "有效期截止"), ("有效期截止", "有效期止")),
            (("船名航次",), ("船名航次",)),
            (("目的码头",), ("目的码头",)),
            (("箱量",), ("箱量",)),
        )
        for candidate_keys, cell_keys in scalar_pairs:
            if merged_evidence and candidate_keys == ("箱量",):
                continue
            observed = next((cell.get(key) for key in cell_keys if text(cell.get(key))), "")
            if not text(observed):
                continue
            candidate = next((record.get(key) for key in candidate_keys if text(record.get(key))), "")
            if candidate_keys[0] in ("船期ETD", "有效期起", "有效期止") and same_date(candidate, observed):
                continue
            left, right = folded(candidate), folded(observed)
            if candidate_keys[0] in ("船名航次", "目的码头"):
                left, right = re.sub(r"\s*/\s*", " ", left), re.sub(r"\s*/\s*", " ", right)
            if left != right:
                return False
        if not label_matches((record.get("service"), record.get("航线服务"), record.get("航线")), cell.get("service")):
            return False
        observed_tag = text(cell.get("tag"))
        if observed_tag and not label_matches((record.get("tag"), record.get("价格分类")), observed_tag):
            return False
        return True
    def signature(row, *, space=False):
        return (
            text(row.get("目的港", row.get("pod"))),
            container(row.get("柜型", row.get("container", ""))),
            "" if space else price(row.get("海运费USD", row.get("价格USD", row.get("price", "")))),
            text(row.get("起运港")),
            text(row.get("船期ETD", row.get("ETD"))),
            text(row.get("有效期起", row.get("有效期开始"))),
            text(row.get("有效期止", row.get("有效期截止"))),
            text(row.get("service")),
            text(row.get("航线服务")),
            text(row.get("航线")),
            text(row.get("tag")),
            text(row.get("价格分类")),
            text(row.get("船名航次")),
            text(row.get("目的码头")),
            text(row.get("箱量")),
            source_row_key(row),
        )
    def coverage_identity(row, *, space=False):
        # Source row proves the physical cell, not the commercial identity.
        # Repeated image sections can duplicate the same product on another row.
        return signature(row, space=space)[:-1]
    def is_product(row):
        role = str(row.get("section_role") or "product").strip().lower()
        if role == "product":
            return True
        # A concrete no-price space/inquiry is still a business product fact.
        # Generic inquiries without a route scope remain non-products.
        table = str(row.get("_table") or "").strip().lower()
        inferred_space = table == "space" or (not table and not text(row.get("price", row.get("海运费USD"))))
        return (role == "inquiry"
                and inferred_space
                and any(text(row.get(key)) for key in
                        ("目的港", "pod", "航线", "service", "航线服务")))
    def is_rate_product(row):
        return is_product(row) and str(row.get("_table") or "rate").lower() != "space"
    def has_base_price(row):
        value = row.get("海运费USD", row.get("价格USD", row.get("price", "")))
        if type(value) in (int, float):
            return value >= 0
        # A standalone surcharge or an explicit no-service marker is evidence,
        # not a base product price. This prevents phantom coverage failures.
        return bool(re.match(r'^\s*(?:USD\s*)?\d{2,7}(?:\b|[/.+(])', str(value or ""), re.I))
    def price_cell_label(row):
        return " ".join(str(row.get(key) or "") for key in
                        ("location", "column", "价格分类", "tag"))
    has_explicit_sea = any(re.search(r'\bSEA\b', price_cell_label(row), re.I)
                           for row in inventory)
    def derived_price_cell(row):
        label = price_cell_label(row)
        return (bool(re.search(r'\b(?:ALL\s*IN|MFR|PSS)\b', label, re.I))
                or (has_explicit_sea and not re.search(r'\bSEA\b', label, re.I)))
    product_records = [r for r in records if is_rate_product(r) and has_base_price(r)]
    product_inventory = [r for r in inventory
                         if is_rate_product(r) and has_base_price(r) and not derived_price_cell(r)]
    cells = {signature(r) for r in product_records}
    if len(cells) != len(product_records):
        raise ValueError("候选存在同港同柜型同船期同价格的重复行")
    matched_inventory = [c for c in product_inventory if any(row_matches(r, c) for r in product_records)]
    repeated_identities = {coverage_identity(c) for c in matched_inventory}
    missing = [c for c in product_inventory
               if c not in matched_inventory and coverage_identity(c) not in repeated_identities]
    if missing:
        raise ValueError(f"明确报价格未覆盖 {len(missing)} 格，示例: " + repr(missing[:ERROR_SAMPLE_LIMIT]))
    for record in product_records:
        record_row = source_row_key(record)
        merged_cells = [c for c in matched_inventory
                        if source_row_key(c) != record_row and row_matches(record, c)]
        if not merged_cells:
            continue
        record_qty = text(record.get("箱量"))
        quantities = [text(c.get("箱量")) for c in merged_cells]
        if record_qty.isdigit() and all(q.isdigit() for q in quantities):
            total = sum(int(q) for q in quantities)
            if total != int(record_qty):
                raise ValueError(f"合并舱位箱量与覆盖行合计不一致: {record_qty} != {total}")
    if product_inventory and not product_records:
        raise ValueError("有明确报价却无候选")
    if product_records and not product_inventory:
        raise ValueError("候选有价但独立盘点没有任何报价格")
    uncovered_records = [r for r in product_records if not any(row_matches(r, c) for c in product_inventory)]
    if uncovered_records:
        raise ValueError("候选有价但独立盘点没有对应格，不能用多余行凑覆盖；示例: "
                         + repr(uncovered_records[:ERROR_SAMPLE_LIMIT]))
    space_records = [r for r in records if is_product(r) and not is_rate_product(r)]
    # Inventory cells do not carry the source table. An empty price is a
    # space allocation; placeholders such as "见原图" remain rate cells.
    space_inventory = [r for r in inventory
                       if is_product(r) and not str(r.get("price", "")).strip()]
    space_cells = {signature(r, space=True) for r in space_records}
    if len(space_cells) != len(space_records):
        raise ValueError("舱位候选存在重复行")
    matched_spaces = [cell for cell in space_inventory if any(row_matches(r, cell, space=True) for r in space_records)]
    repeated_space_ids = {coverage_identity(cell, space=True) for cell in matched_spaces}
    missing_spaces = [cell for cell in space_inventory
                      if cell not in matched_spaces and coverage_identity(cell, space=True) not in repeated_space_ids]
    if space_inventory:
        if missing_spaces:
            raise ValueError(f"明确舱位未覆盖 {len(missing_spaces)} 格")
        uncovered_spaces = [r for r in space_records if not any(row_matches(r, c, space=True) for c in space_inventory)]
        if uncovered_spaces:
            raise ValueError("舱位候选在独立盘点中没有对应格")
    covered = product_records + space_records
    preserved_records = [r for r in records if is_product(r) and r not in covered]
    return {"ok": True, "priced_cells": len(product_inventory),
            "space_cells": len(space_inventory),
            "records": covered + preserved_records,
            "ignored_inventory_cells": len(inventory) - len(product_inventory) - len(space_inventory),
            "ignored_candidate_records": len(records) - len(covered) - len(preserved_records)}


def validate_schema(value, spec):
    """Validate the deliberately small supported JSON-schema subset."""
    kind = spec.get("type")
    if isinstance(kind, list):
        for k in kind:
            try:
                validate_schema(value, {**spec, "type": k})
                return value
            except ValueError:
                continue  # Try the next explicitly permitted scalar type.
        raise ValueError("JSON value type mismatch")
    correct = {"object": isinstance(value, dict), "array": isinstance(value, list),
               "string": isinstance(value, str), "integer": type(value) is int,
               "boolean": type(value) is bool}.get(kind, False)
    if not correct:
        raise ValueError("JSON value type mismatch: " + str(kind))
    if "enum" in spec and value not in spec["enum"]:
        raise ValueError("JSON enum mismatch")
    if kind == "object":
        properties = spec["properties"]
        if set(spec.get("required", ())) - value.keys() or (not spec.get("additionalProperties", True)
                                                          and value.keys() - properties.keys()):
            raise ValueError("JSON fields mismatch")
        for key, item in value.items():
            if key in properties:
                validate_schema(item, properties[key])
    if kind == "array":
        for item in value:
            validate_schema(item, spec["items"])
    return value
