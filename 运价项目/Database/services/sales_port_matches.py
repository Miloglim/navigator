"""Derive concrete ports matched by a sales port-group query."""
import re


PORT_VALUE_SEPARATOR = re.compile(r"[,，;；/、]+")


def _parts(value) -> list[str]:
    return [part.strip() for part in PORT_VALUE_SEPARATOR.split(str(value or ""))
            if part.strip()]


def _expand_ports(master, side: str, value) -> list[str]:
    out = []
    for part in _parts(value):
        decision = master.name_resolver.resolve(side, part)
        if decision.get("status") != "resolved":
            continue
        if decision.get("entity") == "port_group":
            group = master.group_by_name.get(decision.get("canonical"))
            candidates = group.get("members", []) if group else []
        else:
            candidates = [decision.get("canonical")]
        for name in candidates:
            if name and name not in out:
                out.append(name)
    return out


def matched_ports(master, side: str, requested, row_value) -> list[str]:
    requested_ports = _expand_ports(master, side, requested)
    row_ports = set(_expand_ports(master, side, row_value))
    return [name for name in requested_ports if name in row_ports]


def annotate_matched_ports(master, query: dict, quote: dict) -> dict:
    for side in ("pol", "pod"):
        quote[f"{side}_matches"] = matched_ports(
            master, side, query.get(side), quote.get(side))
    return quote
