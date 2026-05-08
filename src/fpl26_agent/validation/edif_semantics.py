from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TypeAlias


EdifNode: TypeAlias = str | list["EdifNode"]

_BUS_RANGE_RE = re.compile(r"^(?P<base>.+)\[(?P<left>-?\d+):(?P<right>-?\d+)\]$")

_NON_LOGICAL_FORM_NAMES = frozenset({"comment", "status"})
_NON_LOGICAL_PROPERTY_NAMES = frozenset(
    {
        "ASYNC_REG",
        "BEL",
        "CLOCK_DEDICATED_ROUTE",
        "CLOCK_DOMAINS",
        "DONT_TOUCH",
        "ECO_CHECKSUM",
        "FSM_ENCODED_STATES",
        "FSM_ENCODING",
        "HD.CLK_SRC",
        "HLUTNM",
        "KEEP",
        "KEEP_HIERARCHY",
        "LOC",
        "LOCK_PINS",
        "MARK_DEBUG",
        "METHODOLOGY_DRC_VIOS",
        "OPT_MODIFIED",
        "ORIG_REF_NAME",
        "PART",
        "PHYS_OPT_MODIFIED",
        "PHYS_OPT_SKIPPED",
        "RLOC",
        "RLOC_ORIGIN",
        "RTL_RAM_BITS",
        "RTL_RAM_NAME",
        "RTL_RAM_STYLE",
        "RTL_RAM_TYPE",
        "SHREG_EXTRACT",
        "SIM_COLLISION_CHECK",
        "SOFT_HLUTNM",
        "USE_DSP",
        "ram_addr_begin",
        "ram_addr_end",
        "ram_offset",
        "ram_slice_begin",
        "ram_slice_end",
    }
)
_NON_LOGICAL_PROPERTY_NAMES_UPPER = frozenset(
    name.upper() for name in _NON_LOGICAL_PROPERTY_NAMES
)
_NON_LOGICAL_PROPERTY_PREFIXES = ("HD.", "X_INTERFACE_")
_NON_LOGICAL_PROPERTY_SUFFIXES = ("_MODIFIED", "_SKIPPED")


class EdifSemanticError(RuntimeError):
    pass


@dataclass
class PortMap:
    scalar_names: dict[str, str] = field(default_factory=dict)
    array_members: dict[tuple[str, int], str] = field(default_factory=dict)

    def resolve(self, value: EdifNode) -> EdifNode:
        if isinstance(value, str):
            return self.scalar_names.get(value, _canonical_atom(value))
        if _form_name(value) == "member" and len(value) >= 3:
            base = _name_text(value[1])
            index = _int_atom(value[2])
            if base is not None and index is not None:
                mapped = self.array_members.get((base, index))
                if mapped is not None:
                    return mapped
        return _normalize_node(value)


@dataclass
class CellContext:
    cell_ports: dict[str, PortMap]
    current_ports: PortMap
    instance_cells: dict[str, str]

    def ports_for_instance(self, instance_ref: str | None) -> PortMap:
        if instance_ref is None:
            return self.current_ports
        cell_name = self.instance_cells.get(instance_ref)
        if cell_name is None:
            return PortMap()
        return self.cell_ports.get(cell_name, PortMap())


def canonicalize_edif_semantics(text: str) -> str:
    """Return a stable semantic EDIF representation for logical hashing.

    The normal form is deliberately narrower than a complete EDIF elaborator: it
    preserves logical cells, instances, nets, ports, and logical properties while
    removing known metadata and normalizing Vivado/RapidWright serialization
    differences such as scalar bus-bit ports versus EDIF array/member ports.
    """

    tokens = _edif_tokens(text)
    if not tokens:
        return ""
    parsed = _parse_tokens(tokens)
    stripped = _strip_metadata(parsed)
    cell_ports = _collect_cell_port_maps(stripped)
    normalized = _normalize_node(stripped, cell_ports=cell_ports)
    serialized = _serialize(normalized)
    return "\n".join(serialized) + "\n" if serialized else ""


def _edif_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if char in "()":
            tokens.append(char)
            index += 1
            continue
        if char == '"':
            token, index = _read_quoted_token(text, index)
            tokens.append(token)
            continue
        start = index
        while index < length and (not text[index].isspace()) and text[index] not in "()":
            index += 1
        tokens.append(text[start:index])
    return tokens


def _read_quoted_token(text: str, index: int) -> tuple[str, int]:
    token = ['"']
    index += 1
    escaped = False
    while index < len(text):
        char = text[index]
        token.append(char)
        index += 1
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == '"':
            return "".join(token), index
    raise EdifSemanticError("Unterminated quoted string in EDIF artifact")


def _parse_tokens(tokens: list[str]) -> EdifNode:
    nodes: list[EdifNode] = []
    index = 0
    while index < len(tokens):
        node, index = _parse_node(tokens, index)
        nodes.append(node)
    return nodes[0] if len(nodes) == 1 else ["edif_document", *nodes]


def _parse_node(tokens: list[str], index: int) -> tuple[EdifNode, int]:
    token = tokens[index]
    if token != "(":
        if token == ")":
            raise EdifSemanticError("Unexpected ')' in EDIF artifact")
        return token, index + 1
    index += 1
    children: list[EdifNode] = []
    while index < len(tokens) and tokens[index] != ")":
        child, index = _parse_node(tokens, index)
        children.append(child)
    if index >= len(tokens):
        raise EdifSemanticError("Unbalanced EDIF form in artifact")
    return children, index + 1


def _strip_metadata(node: EdifNode) -> EdifNode | None:
    if isinstance(node, str):
        return node
    name = _form_name(node)
    if name in _NON_LOGICAL_FORM_NAMES:
        return None
    if name == "property" and any(
        _is_non_logical_property_name(property_name)
        for property_name in _property_names(node)
    ):
        return None
    output: list[EdifNode] = []
    for child in node:
        stripped = _strip_metadata(child)
        if stripped is not None:
            output.append(stripped)
    return output


def _collect_cell_port_maps(node: EdifNode | None) -> dict[str, PortMap]:
    cell_ports: dict[str, PortMap] = {}
    for cell in _walk_forms(node, "cell"):
        cell_name = _form_name_operand(cell)
        if cell_name is None:
            continue
        port_map = PortMap()
        for interface in _direct_forms(cell, "interface"):
            _collect_interface_ports(interface, port_map)
        for view in _direct_forms(cell, "view"):
            for interface in _direct_forms(view, "interface"):
                _collect_interface_ports(interface, port_map)
        cell_ports[cell_name] = port_map
    return cell_ports


def _collect_interface_ports(interface: list[EdifNode], port_map: PortMap) -> None:
    for port in _direct_forms(interface, "port"):
        if len(port) < 2:
            continue
        for internal, external in _port_scalar_names(port[1]):
            port_map.scalar_names[internal] = external
        for internal, index, external in _port_array_members(port[1]):
            port_map.array_members[(internal, index)] = external


def _normalize_cell(cell: list[EdifNode], cell_ports: dict[str, PortMap]) -> EdifNode:
    cell_name = _form_name_operand(cell)
    current_ports = cell_ports.get(cell_name or "", PortMap())
    normalized: list[EdifNode] = ["cell"]
    if len(cell) > 1:
        normalized.append(_normalize_node(cell[1], cell_ports=cell_ports))
    for child in cell[2:]:
        if _form_name(child) == "view":
            normalized.append(_normalize_view(child, cell_ports, current_ports))
        else:
            normalized.append(_normalize_node(child, cell_ports=cell_ports))
    return _sort_form(normalized)


def _normalize_view(
    view: list[EdifNode],
    cell_ports: dict[str, PortMap],
    current_ports: PortMap,
) -> EdifNode:
    instance_cells = _collect_instance_cells(view)
    context = CellContext(
        cell_ports=cell_ports,
        current_ports=current_ports,
        instance_cells=instance_cells,
    )
    normalized: list[EdifNode] = ["view"]
    if len(view) > 1:
        normalized.append(_normalize_node(view[1], cell_ports=cell_ports, context=context))
    for child in view[2:]:
        if _form_name(child) == "interface":
            normalized.append(_normalize_interface(child, cell_ports, context))
        elif _form_name(child) == "contents":
            normalized.append(_normalize_contents(child, cell_ports, context))
        else:
            normalized.append(_normalize_node(child, cell_ports=cell_ports, context=context))
    return _sort_form(normalized)


def _normalize_interface(
    interface: list[EdifNode],
    cell_ports: dict[str, PortMap],
    context: CellContext,
) -> EdifNode:
    output: list[EdifNode] = ["interface"]
    for child in interface[1:]:
        if _form_name(child) == "port":
            output.extend(_normalize_interface_port(child, cell_ports, context))
            continue
        output.append(_normalize_node(child, cell_ports=cell_ports, context=context))
    return _sort_form(output)


def _normalize_contents(
    contents: list[EdifNode],
    cell_ports: dict[str, PortMap],
    context: CellContext,
) -> EdifNode:
    output = ["contents"]
    for child in contents[1:]:
        output.append(_normalize_node(child, cell_ports=cell_ports, context=context))
    return _sort_form(output)


def _normalize_interface_port(
    port: list[EdifNode],
    cell_ports: dict[str, PortMap],
    context: CellContext,
) -> list[EdifNode]:
    if len(port) < 2:
        return [
            _sort_form(
                [
                    _normalize_node(child, cell_ports=cell_ports, context=context)
                    for child in port
                ]
            )
        ]
    scalar_names = [external for _internal, external in _port_scalar_names(port[1])]
    array_names = [
        external for _internal, _index, external in _port_array_members(port[1])
    ]
    names = scalar_names or array_names
    if not names:
        normalized_name = _normalize_node(
            port[1],
            cell_ports=cell_ports,
            context=context,
        )
        names = [_serialize_inline(normalized_name)]
    suffix = [
        _normalize_node(child, cell_ports=cell_ports, context=context)
        for child in port[2:]
    ]
    return [_sort_form(["port", name, *suffix]) for name in names]


def _normalize_portref(
    form: list[EdifNode],
    context: CellContext | None,
) -> EdifNode:
    if len(form) < 2:
        return ["portref"]
    instance_ref = _portref_instance_ref(form)
    ports = context.ports_for_instance(instance_ref) if context is not None else PortMap()
    normalized_name = ports.resolve(form[1])
    output: list[EdifNode] = ["portref", normalized_name]
    for child in form[2:]:
        output.append(_normalize_node(child, context=context))
    return _sort_form(output)


def _collect_instance_cells(view: list[EdifNode]) -> dict[str, str]:
    instance_cells: dict[str, str] = {}
    for contents in _direct_forms(view, "contents"):
        for instance in _direct_forms(contents, "instance"):
            instance_name = _form_name_operand(instance)
            cell_name = _instance_cell_name(instance)
            if instance_name is not None and cell_name is not None:
                instance_cells[instance_name] = cell_name
    return instance_cells


def _instance_cell_name(instance: list[EdifNode]) -> str | None:
    for cellref in _walk_forms(instance, "cellref"):
        if len(cellref) > 1:
            return _name_text(cellref[1])
    return None


def _portref_instance_ref(form: list[EdifNode]) -> str | None:
    for child in form[2:]:
        if _form_name(child) == "instanceref" and isinstance(child, list) and len(child) > 1:
            return _name_text(child[1])
    return None


def _port_scalar_names(name_node: EdifNode) -> list[tuple[str, str]]:
    if isinstance(name_node, str):
        name = _canonical_atom(name_node)
        return [(name, name)]
    if _form_name(name_node) == "rename" and len(name_node) >= 3:
        internal = _name_text(name_node[1])
        external = _name_text(name_node[2])
        if internal is not None and external is not None:
            return [(internal, external)]
    return []


def _port_array_members(name_node: EdifNode) -> list[tuple[str, int, str]]:
    if _form_name(name_node) != "array" or not isinstance(name_node, list) or len(name_node) < 3:
        return []
    internal = _name_text(name_node[1])
    external = _external_name_text(name_node[1])
    width = _int_atom(name_node[2])
    if internal is None or external is None or width is None or width <= 0:
        return []
    range_match = _BUS_RANGE_RE.match(external)
    if range_match is None:
        return [(internal, index, f"{external}[{index}]") for index in range(width)]
    base = range_match.group("base")
    left = int(range_match.group("left"))
    right = int(range_match.group("right"))
    step = -1 if left >= right else 1
    values = list(range(left, right + step, step))
    if len(values) != width:
        return [(internal, index, f"{base}[{index}]") for index in range(width)]
    return [(internal, index, f"{base}[{bit}]") for index, bit in enumerate(values)]


def _canonical_rename(form: list[EdifNode]) -> EdifNode:
    if len(form) >= 3:
        external = _name_text(form[2])
        if external is not None:
            return external
    return [_normalize_node(child) for child in form]


def _sort_form(form: list[EdifNode]) -> EdifNode:
    name = _form_name(form)
    if name in {
        "edif",
        "library",
        "cell",
        "view",
        "design",
        "instance",
        "net",
        "port",
        "property",
    }:
        fixed = 2 if len(form) > 1 else 1
        return [*form[:fixed], *sorted(form[fixed:], key=_serialize_inline)]
    if name in {"interface", "contents", "joined", "edif_document"}:
        return [form[0], *sorted(form[1:], key=_serialize_inline)]
    return form


def _normalize_form_with_context(
    form: list[EdifNode],
    cell_ports: dict[str, PortMap] | None,
    context: CellContext | None,
) -> EdifNode:
    if _form_name(form) == "portref":
        return _normalize_portref(form, context)
    return _sort_form(
        [_normalize_node(child, cell_ports=cell_ports, context=context) for child in form]
    )


def _form_name(node: EdifNode | None) -> str | None:
    if isinstance(node, list) and node and isinstance(node[0], str):
        return node[0].lower()
    return None


def _form_name_operand(form: list[EdifNode]) -> str | None:
    if len(form) <= 1:
        return None
    return _name_text(form[1])


def _name_text(node: EdifNode) -> str | None:
    if isinstance(node, str):
        return _canonical_atom(node)
    if _form_name(node) == "rename" and isinstance(node, list) and len(node) >= 2:
        return _name_text(node[1])
    return None


def _external_name_text(node: EdifNode) -> str | None:
    if isinstance(node, str):
        return _canonical_atom(node)
    if _form_name(node) == "rename" and isinstance(node, list) and len(node) >= 3:
        return _name_text(node[2])
    return None


def _int_atom(node: EdifNode) -> int | None:
    if isinstance(node, str):
        try:
            return int(_canonical_atom(node))
        except ValueError:
            return None
    return None


def _canonical_atom(token: str) -> str:
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return token[1:-1]
    return token


def _property_names(form: list[EdifNode]) -> tuple[str, ...]:
    if len(form) < 2:
        return ()
    name = form[1]
    if isinstance(name, str):
        return (_canonical_atom(name),)
    if _form_name(name) == "rename" and isinstance(name, list) and len(name) >= 3:
        first = _name_text(name[1])
        second = _name_text(name[2])
        return tuple(value for value in (first, second) if value is not None)
    return ()


def _is_non_logical_property_name(name: str) -> bool:
    upper_name = name.upper()
    if upper_name in _NON_LOGICAL_PROPERTY_NAMES_UPPER:
        return True
    if any(upper_name.startswith(prefix) for prefix in _NON_LOGICAL_PROPERTY_PREFIXES):
        return True
    return any(upper_name.endswith(suffix) for suffix in _NON_LOGICAL_PROPERTY_SUFFIXES)


def _walk_forms(node: EdifNode | None, name: str) -> list[list[EdifNode]]:
    forms: list[list[EdifNode]] = []
    if not isinstance(node, list):
        return forms
    if _form_name(node) == name:
        forms.append(node)
    for child in node:
        forms.extend(_walk_forms(child, name))
    return forms


def _direct_forms(node: list[EdifNode], name: str) -> list[list[EdifNode]]:
    return [
        child
        for child in node[1:]
        if isinstance(child, list) and _form_name(child) == name
    ]


def _serialize(node: EdifNode) -> list[str]:
    if isinstance(node, str):
        return [_quote_if_needed(node)]
    output = ["("]
    for child in node:
        output.extend(_serialize(child))
    output.append(")")
    return output


def _serialize_inline(node: EdifNode) -> str:
    return " ".join(_serialize(node))


def _quote_if_needed(value: str) -> str:
    if value == "":
        return '""'
    if any(char.isspace() or char in "()" for char in value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _normalize_node(
    node: EdifNode | None,
    *,
    cell_ports: dict[str, PortMap] | None = None,
    context: CellContext | None = None,
) -> EdifNode:
    if node is None:
        return []
    if isinstance(node, str):
        return _canonical_atom(node)
    if not node:
        return []
    if _form_name(node) == "portref":
        return _normalize_portref(node, context)
    if _form_name(node) == "cell":
        return _normalize_cell(node, cell_ports or {})
    if _form_name(node) == "rename":
        return _canonical_rename(node)
    return _normalize_form_with_context(node, cell_ports, context)
