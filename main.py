import sys
import json
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

from graphdb.connector import GraphDBConnector
from stage1.classifier import classify
from stage1.sparql_filter import get_candidates
from stage1.retriever import SemanticRetriever
from stage1.composer import compose
from stage1.parser import parse
from stage2.td_retriever import get_all_tds
from stage2.generator import generate

GRAPHDB_URL = "http://localhost:7200"
REPOSITORY = "iot-composition"
OUTPUT_DIR = "outputs"

_connector = GraphDBConnector(GRAPHDB_URL, REPOSITORY)
_retriever = SemanticRetriever()


def _section(label):
    print(f"\n- {label}")


def run(query: str) -> dict:
    output = {
        "query": query,
        "timestamp": datetime.now().isoformat(),
        "stages": {},
    }

    _section("1. DOMAIN CLASSIFICATION")
    domains = classify(query, _connector, threshold=3)
    print(f"   {domains}")
    output["stages"]["1_classification"] = {"domains": domains}

    _section("2. CANDIDATE THINGS")
    candidates = get_candidates(domains, _connector)
    print(f"   {candidates}")
    output["stages"]["2_candidates"] = {"count": len(candidates), "things": candidates}

    _section("3. RETRIEVED SERVICES")
    events, actions, properties = _retriever.retrieve(query, candidates, _connector, num_domains=len(domains))

    print(f"   Events ({len(events)}):")
    for e in events:
        print(f"     {e}")
    print(f"   Actions ({len(actions)}):")
    for a in actions:
        print(f"     {a}")
    print(f"   Properties ({len(properties)}):")
    for p in properties:
        print(f"     {p}")
    output["stages"]["3_retrieval"] = {"events": events, "actions": actions, "properties": properties}

    _section("4. COMPOSITION")
    raw_composition = compose(query, events, actions, properties)
    print(f"   {raw_composition}")
    output["stages"]["4_raw_composition"] = raw_composition

    _section("5. PARSED")
    composition = parse(raw_composition)
    for t in composition.triggers:
        label = f" [FOR: {t.for_label}]" if t.for_label else ""
        print(f"   TRIGGER  {t.thing}.{t.event}{label}")
    for pr in composition.property_reads:
        print(f"   PROPERTY {pr.thing}.{pr.property_name} guards {pr.guard_action} CHECK {pr.check_operator} {pr.check_value}")
    for a in composition.actions:
        for_tag = f" [FOR: {a.for_trigger}]" if a.for_trigger else ""
        print(f"   ACTION   {a.thing}.{a.action}{for_tag}  params={a.params}")
    for df in composition.data_flows:
        for_tag = f" [FOR: {df.for_trigger}]" if df.for_trigger else ""
        print(f"   FLOW{for_tag}  event.{df.source_field} -> {df.target_thing}.{df.target_action}.{df.target_param}")
    for c in composition.conditions:
        print(f"   COND     {c.source} {c.operator} {c.value} -> {c.then_action}")
    for cf in composition.computed_fields:
        print(f"   COMPUTE  {cf.name} = {cf.expression}")
    for eb in composition.exclusive_branches:
        acts = " + ".join(f"{a.thing}.{a.action}" for a in eb.actions)
        print(f"   EXCL     {eb.source} {eb.operator} {eb.value} -> {acts}")

    output["stages"]["5_parsed_composition"] = {
        "triggers": [{"thing": t.thing, "event": t.event, "for_label": t.for_label} for t in composition.triggers],
        "property_reads": [{"thing": pr.thing, "property": pr.property_name, "guard": pr.guard_action, "check": f"{pr.check_operator} {pr.check_value}"} for pr in composition.property_reads],
        "actions": [{"thing": a.thing, "action": a.action, "params": a.params, "for_trigger": a.for_trigger} for a in composition.actions],
        "data_flows": [{"for_trigger": df.for_trigger, "source_field": df.source_field, "target": f"{df.target_thing}.{df.target_action}.{df.target_param}"} for df in composition.data_flows],
        "conditions": [{"source": c.source, "operator": c.operator, "value": c.value, "then": c.then_action} for c in composition.conditions],
        "trigger_relation": composition.trigger_relation,
        "computed_fields": [{"name": cf.name, "expression": cf.expression} for cf in composition.computed_fields],
        "exclusive_branches": [{"source": eb.source, "operator": eb.operator, "value": eb.value,
                                "actions": [{"thing": a.thing, "action": a.action, "params": a.params} for a in eb.actions]}
                               for eb in composition.exclusive_branches],
    }

    _section("6. THING DESCRIPTIONS")
    thing_descriptions = get_all_tds(composition)
    for title, td in thing_descriptions.items():
        status = "OK" if td else "MISSING"
        print(f"   [{status}] {title}")
    output["stages"]["6_thing_descriptions"] = {
        title: ("retrieved" if td else "missing") for title, td in thing_descriptions.items()
    }

    _section("7. NODE-RED FLOW")
    node_red_raw = generate(composition, thing_descriptions)

    try:
        node_red_json = json.loads(node_red_raw)
        print(f"   Valid - {len(node_red_json)} nodes")
        for node in node_red_json:
            ntype = node.get("type", "?")
            name = node.get("name") or node.get("label") or node.get("id", "")[:8]
            print(f"     [{ntype}] {name}")
        output["stages"]["7_generation"] = {"status": "valid", "node_count": len(node_red_json)}
    except json.JSONDecodeError as e:
        print(f"   INVALID JSON: {e}")
        node_red_json = None
        output["stages"]["7_generation"] = {"status": "invalid", "error": str(e)}

    output["node_red_flow"] = node_red_json
    return output


def save_output(result: dict) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_query = result["query"][:40].replace(" ", "_").replace("/", "-")
    path = os.path.join(OUTPUT_DIR, f"{ts}_{safe_query}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return path


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else input("Query: ")
    print(f"\nQuery: {query}")

    result = run(query)

    path = save_output(result)
    print(f"\n- DONE")
    print(f"   saved -> {path}")

    if result.get("node_red_flow"):
        flow_path = path.replace(".json", "_flow.json")
        with open(flow_path, "w", encoding="utf-8") as f:
            json.dump(result["node_red_flow"], f, indent=2)
        print(f"   flow  -> {flow_path}")
    print()