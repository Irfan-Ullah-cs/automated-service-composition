import os
import re
import json
from typing import Dict, Optional
from models import Composition, DataFlow
from llm import chat
from stage2.prompts import FEW_SHOT_EXAMPLES, RULES, SYSTEM_PROMPT

THING_DIR = "http://localhost:8080/thingdirectory"


def _format_composition(composition: Composition) -> str:
    lines = [f"TRIGGER_RELATION: {composition.trigger_relation}"]

    lines.append("\nTRIGGERS:")
    for t in composition.triggers:
        label = f" [FOR: {t.for_label}]" if t.for_label else ""
        outputs = ", ".join(f"{k}({v})" for k, v in t.outputs.items()) if t.outputs else "none"
        lines.append(f"  {label} {t.thing}.{t.event} → outputs: {outputs}")

    lines.append("\nPROPERTY READS:")
    if composition.property_reads:
        for pr in composition.property_reads:
            lines.append(f"  {pr.thing}.{pr.property_name} [GUARD: {pr.guard_action}, CHECK: {pr.check_operator} {pr.check_value}]")
    else:
        lines.append("  none")

    lines.append("\nCOMPUTED FIELDS:")
    if composition.computed_fields:
        for cf in composition.computed_fields:
            lines.append(f"  {cf.name} = {cf.expression}")
    else:
        lines.append("  none")

    lines.append("\nACTIONS:")
    if composition.actions:
        for a in composition.actions:
            for_tag = f" [FOR: {a.for_trigger}]" if a.for_trigger else ""
            params_str = ", ".join(f'{k}="{v}"' for k, v in a.params.items()) if a.params else "none"
            lines.append(f"  {for_tag} {a.thing}.{a.action} → params: {params_str}")
    else:
        lines.append("  none")

    lines.append("\nDATA FLOWS:")
    if composition.data_flows:
        for df in composition.data_flows:
            for_tag = f" [FOR: {df.for_trigger}]" if df.for_trigger else ""
            lines.append(f"  {for_tag} event.{df.source_field} → {df.target_thing}.{df.target_action}.{df.target_param}")
    else:
        lines.append("  none")

    lines.append("\nCONDITIONS:")
    if composition.conditions:
        for c in composition.conditions:
            lines.append(f"  {c.source} {c.operator} {c.value} → {c.then_action}")
    else:
        lines.append("  none")

    lines.append("\nEXCLUSIVE CONDITIONS:")
    if composition.exclusive_branches:
        for eb in composition.exclusive_branches:
            action_strs = []
            for a in eb.actions:
                params_str = ", ".join(f'{k}="{v}"' for k, v in a.params.items()) if a.params else "none"
                action_strs.append(f"{a.thing}.{a.action} (params: {params_str})")
            lines.append(f"  {eb.source} {eb.operator} {eb.value} → {' + '.join(action_strs)}")
    else:
        lines.append("  none")

    return "\n".join(lines)


def _format_tds(thing_descriptions: Dict[str, dict]) -> str:
    lines = []
    def _s(s): return str(s).replace('"', "'")

    for title, td in thing_descriptions.items():
        if not td:
            continue
        uri = td.get("id", f"http://localhost:8080/{title.lower()}")
        lines.append(f"\n{title} (uri: {uri}):")

        events = td.get("events", {})
        if events:
            lines.append("  events:")
            for ename, edef in events.items():
                data = edef.get("data", {})
                lines.append(f"    {ename}:")
                lines.append(f"      output: {json.dumps(data)}")
                lines.append(f"      description: \"{_s(edef.get('description', ''))}\"")
                lines.append(f"      title: \"{_s(edef.get('title', ename))}\"")

        actions = td.get("actions", {})
        if actions:
            lines.append("  actions:")
            for aname, adef in actions.items():
                inp = adef.get("input", {})
                lines.append(f"    {aname}:")
                lines.append(f"      input: {json.dumps(inp)}")
                lines.append(f"      description: \"{_s(adef.get('description', ''))}\"")
                lines.append(f"      title: \"{_s(adef.get('title', aname))}\"")

        props = td.get("properties", {})
        if props:
            lines.append("  properties:")
            for pname, pdef in props.items():
                lines.append(f"    {pname}:")
                lines.append(f"      type: \"{pdef.get('type', 'string')}\"")
                lines.append(f"      description: \"{_s(pdef.get('description', ''))}\"")
                lines.append(f"      title: \"{_s(pdef.get('title', pname))}\"")

    return "\n".join(lines)


def _build_prompt(composition: Composition, thing_descriptions: Dict[str, dict]) -> str:
    return (
        f"{RULES}\n\n"
        f"EXAMPLES:\n\n{FEW_SHOT_EXAMPLES}\n\n"
        f"---\n\n"
        f"NOW GENERATE A FLOW FOR:\n\n"
        f"COMPOSITION:\n{_format_composition(composition)}\n\n"
        f"THING DESCRIPTIONS:{_format_tds(thing_descriptions)}\n\n"
        f"Output only the JSON array."
    )


def _extract_json(raw: str) -> str:
    raw = re.sub(r"```json\s*", "", raw)
    raw = re.sub(r"```\s*", "", raw)
    raw = raw.strip()
    start = raw.find("[")
    end = raw.rfind("]") + 1
    if start == -1 or end == 0:
        raise ValueError("No JSON array found in LLM response")
    return raw[start:end]


def _replace_ids(nodes: list) -> list:
    id_map = {n["id"]: os.urandom(8).hex() for n in nodes if "id" in n}
    text = json.dumps(nodes)
    for old, new in id_map.items():
        text = text.replace(f'"{old}"', f'"{new}"')
    return json.loads(text)


def _fix_fields(nodes: list) -> list:
    tab_id = next((n["id"] for n in nodes if n["type"] == "tab"), None)

    for node in nodes:
        t = node["type"]

        if tab_id and t != "tab":
            node["z"] = tab_id

        if t == "tab":
            node.setdefault("disabled", False)
            node.setdefault("info", "")
            node.setdefault("env", [])

        elif t == "system-event-node":
            node["name"] = ""
            node["outputToMsg"] = True
            node["redeploy"] = "true"
            node.setdefault("thingDirectoryURI", THING_DIR)
            if "thingEvent" not in node:
                try:
                    node["thingEvent"] = json.loads(node["thingEventValue"]).get("event", "")
                except Exception:
                    pass

        elif t == "system-action-node":
            node["name"] = ""
            node["outputToMsg"] = False
            node["redeploy"] = "false"
            node["wires"] = [[]]
            node.setdefault("thingDirectoryURI", THING_DIR)
            if "thingAction" not in node:
                try:
                    node["thingAction"] = json.loads(node["thingActionValue"]).get("action", "")
                except Exception:
                    pass

        elif t == "system-property-node":
            node["name"] = ""
            node["mode"] = "read"
            node["redeploy"] = "false"
            node.setdefault("thingDirectoryURI", THING_DIR)
            if "thingProperty" not in node:
                try:
                    node["thingProperty"] = json.loads(node["thingPropertyValue"]).get("property", "")
                except Exception:
                    pass

        elif t == "join":
            node.setdefault("mode", "custom")
            node.setdefault("build", "object")
            node.setdefault("property", "payload")
            node.setdefault("propertyType", "msg")
            node.setdefault("key", "topic")
            node.setdefault("joiner", "\\n")
            node.setdefault("joinerType", "str")
            node.setdefault("accumulate", False)
            node.setdefault("timeout", "")
            node.setdefault("reduceRight", False)
            node.setdefault("outputs", 1)

        elif t == "function":
            node.setdefault("outputs", 1)
            node.setdefault("timeout", 0)
            node.setdefault("noerr", 0)
            node.setdefault("initialize", "")
            node.setdefault("finalize", "")
            node.setdefault("libs", [])

        elif t == "change":
            node.setdefault("action", "")
            node.setdefault("property", "")
            node.setdefault("from", "")
            node.setdefault("to", "")
            node.setdefault("reg", False)

        elif t == "switch":
            node.setdefault("checkall", "true")
            node.setdefault("repair", False)

    return nodes


def _assign_coordinates(nodes: list) -> list:
    tab = next((n for n in nodes if n["type"] == "tab"), None)
    non_tab = [n for n in nodes if n["type"] != "tab"]

    if not non_tab:
        return nodes

    id_to_node = {n["id"]: n for n in non_tab}
    children = {n["id"]: [] for n in non_tab}
    in_degree = {n["id"]: 0 for n in non_tab}

    for node in non_tab:
        for wire_group in node.get("wires", []):
            for target in wire_group:
                if target in id_to_node:
                    children[node["id"]].append(target)
                    in_degree[target] += 1

    roots = [n for n in non_tab if in_degree[n["id"]] == 0]
    current_y = [80]
    assigned = {}

    def place(node_id, depth):
        if node_id in assigned:
            return assigned[node_id]
        node = id_to_node[node_id]
        node["x"] = 130 + depth * 200
        child_ids = [c for c in children.get(node_id, []) if c in id_to_node and c not in assigned]
        if not child_ids:
            y = current_y[0]
            node["y"] = y
            assigned[node_id] = y
            current_y[0] += 80
            return y
        else:
            first_y = None
            for child_id in child_ids:
                cy = place(child_id, depth + 1)
                if first_y is None:
                    first_y = cy
            y = first_y
            node["y"] = y
            assigned[node_id] = y
            return y

    for root in roots:
        place(root["id"], 0)
        current_y[0] += 40

    return ([tab] if tab else []) + non_tab


def _post_process(nodes: list) -> list:
    nodes = _replace_ids(nodes)
    nodes = _fix_fields(nodes)
    nodes = _assign_coordinates(nodes)
    return nodes


def generate(composition: Composition, thing_descriptions: Dict[str, dict]) -> str:
    prompt = _build_prompt(composition, thing_descriptions)
    raw = chat(prompt, system=SYSTEM_PROMPT, max_tokens=8000)

    try:
        json_str = _extract_json(raw)
        nodes = json.loads(json_str)
    except (ValueError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Stage 2 LLM output is not valid JSON: {e}\n\nRaw output:\n{raw}")

    nodes = _post_process(nodes)
    return json.dumps(nodes, indent=2)