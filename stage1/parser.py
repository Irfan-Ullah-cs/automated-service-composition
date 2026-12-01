import re
from typing import Optional, List
from models import (Composition, Trigger, Action, PropertyRead, Condition,
                    DataFlow, ComputedField, ExclusiveBranchAction, ExclusiveBranch)

_TRIGGER_REL_RE = re.compile(r"TRIGGER_RELATION:\s*(AND|OR)", re.IGNORECASE)
_TRIGGER_RE = re.compile(
    r"TRIGGER(?:\s+\[FOR:\s*(\w+)\])?:\s*(\w+)\.(\w+)(?:\s+\[OUTPUTS:[^\]]*\])?"
)
_ACTION_RE = re.compile(
    r"\d+\.\s+(?:\[FOR:\s*(\w+)\]\s+)?(\w+)\.(\w+)(?:\s+\[PARAMS:\s*([^\]]*)\])?"
)
_PROPERTY_READ_RE = re.compile(
    r"-\s+(\w+)\.(\w+)\s+\[GUARD:\s*([\w.]+),\s*CHECK:\s*(==|>=|<=|>|<|!=)\s*[\"']?([^\"'\]]+)[\"']?\]"
)
_CONDITION_RE = re.compile(
    r"(?:event|computed)\.([\w.]+)\s*(>=|<=|==|>|<|!=)\s*(.+?)\s*->\s*(\w+)\.(\w+)"
)
_DATAFLOW_RE = re.compile(
    r"(?:\[FOR:\s*(\w+)\]\s+)?event\.([\w.]+)\s*->\s*(\w+)\.(\w+)\.(\w+)"
)
_SECTION_END = r"(?=\n\s*(?:TRIGGER|PROPERTY_READS|COMPUTE|ACTIONS|DATA_FLOW|CONDITIONS)\b|\Z)"
_PARAM_RE = re.compile(r'(\w+)\s*=\s*(?:"([^"]*)"|([\w.{}]+))')
_COMPUTE_FIELD_RE = re.compile(r"^\s*-\s+(\w+)\s*=\s*(.+?)\s*$", re.MULTILINE)
_EXCL_BRANCH_RE = re.compile(
    r"^\s*-\s+((?:computed|event)\.[\w.]+)\s*(>=|<=|==|>|<|!=)\s*(\S+)\s*->\s*(.+?)\s*$",
    re.MULTILINE
)
_EXCL_ACTION_ITEM_RE = re.compile(r"(\w+)\.(\w+)(?:\s*\[PARAMS:\s*([^\]]*)\])?")


def _parse_params(params_str: Optional[str]) -> dict:
    if not params_str:
        return {}
    result = {}
    for m in _PARAM_RE.finditer(params_str):
        key = m.group(1)
        value = m.group(2) if m.group(2) is not None else m.group(3)
        result[key] = value
    return result


def _find_trigger_by_label(triggers: List[Trigger], label: Optional[str]) -> Optional[Trigger]:
    if not label:
        return triggers[0] if triggers else None
    for t in triggers:
        if t.for_label == label:
            return t
    return triggers[0] if triggers else None


def _is_computed(raw_text: str, field_name: str) -> bool:
    m = re.search(r"\bCOMPUTE:(.*?)(?=\nACTIONS:|\nDATA_FLOW:|\nCONDITIONS|\Z)",
                  raw_text, re.DOTALL | re.IGNORECASE)
    if m and re.search(rf"\b{re.escape(field_name)}\s*=", m.group(1)):
        return True
    return False


def _parse_excl_actions(actions_str: str) -> List[ExclusiveBranchAction]:
    result = []
    for m in _EXCL_ACTION_ITEM_RE.finditer(actions_str):
        result.append(ExclusiveBranchAction(
            thing=m.group(1), action=m.group(2), params=_parse_params(m.group(3))
        ))
    return result


def _section(raw_text: str, header: str) -> str:
    m = re.search(rf"(?:^|\n)\s*{header}:(.*?){_SECTION_END}", raw_text, re.DOTALL)
    return m.group(1) if m else ""


def parse(raw_text: str) -> Composition:
    composition = Composition(raw_text=raw_text)

    rel = _TRIGGER_REL_RE.search(raw_text)
    if rel:
        composition.trigger_relation = rel.group(1).upper()

    for m in _TRIGGER_RE.finditer(raw_text):
        composition.triggers.append(Trigger(
            thing=m.group(2), event=m.group(3), outputs={}, for_label=m.group(1),
        ))

    for m in _ACTION_RE.finditer(_section(raw_text, "ACTIONS")):
        composition.actions.append(Action(
            thing=m.group(2), action=m.group(3),
            params=_parse_params(m.group(4)), for_trigger=m.group(1),
        ))

    prop_section = re.search(r"PROPERTY_READS:(.*?)(?=ACTIONS:|$)", raw_text, re.DOTALL)
    if prop_section:
        for m in _PROPERTY_READ_RE.finditer(prop_section.group(1)):
            composition.property_reads.append(PropertyRead(
                thing=m.group(1), property_name=m.group(2), guard_action=m.group(3),
                check_operator=m.group(4), check_value=m.group(5).strip(),
            ))

    compute_section = re.search(
        r"\bCOMPUTE:(.*?)(?=\nACTIONS:|\nDATA_FLOW:|\nCONDITIONS|\Z)",
        raw_text, re.DOTALL | re.IGNORECASE
    )
    if compute_section:
        text = compute_section.group(1).strip()
        if text.lower() not in ("none", ""):
            for m in _COMPUTE_FIELD_RE.finditer(text):
                composition.computed_fields.append(
                    ComputedField(name=m.group(1), expression=m.group(2).strip())
                )

    for m in _CONDITION_RE.finditer(_section(raw_text, "CONDITIONS")):
        field_name = m.group(1)
        prefix = "computed" if _is_computed(raw_text, field_name) else "event"
        composition.conditions.append(Condition(
            source=f"{prefix}.{field_name}",
            operator=m.group(2),
            value=m.group(3).strip().strip('"').strip("'").strip(),
            then_action=f"{m.group(4)}.{m.group(5)}",
        ))

    for m in _DATAFLOW_RE.finditer(_section(raw_text, "DATA_FLOW")):
        composition.data_flows.append(DataFlow(
            for_trigger=m.group(1) or "", source_field=m.group(2),
            target_thing=m.group(3), target_action=m.group(4), target_param=m.group(5),
        ))

    excl_section = re.search(r"CONDITIONS\s*\[EXCLUSIVE\]:(.*)", raw_text, re.DOTALL | re.IGNORECASE)
    if excl_section:
        for branch in _EXCL_BRANCH_RE.finditer(excl_section.group(1)):
            actions = _parse_excl_actions(branch.group(4))
            if actions:
                composition.exclusive_branches.append(ExclusiveBranch(
                    source=branch.group(1),
                    operator=branch.group(2),
                    value=branch.group(3).strip().strip('"').strip("'"),
                    actions=actions,
                ))

    return composition