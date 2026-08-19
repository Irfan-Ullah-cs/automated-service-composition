import json
from pathlib import Path
from graphdb.connector import GraphDBConnector

THING_FILES = [
    "data/smart-city.json",
    "data/smart-home.json",
    "data/smart-hospital.json",
    "data/smart-campus.json",
]

ONTOLOGY_FILE = "data/ontology.ttl"
ONTOLOGY_GRAPH = "http://localhost:8080/ontology"
THINGS_BASE = "http://localhost:8080/things"

TD   = "https://www.w3.org/2019/wot/td#"
JS   = "https://www.w3.org/2019/wot/json-schema#"
META = "http://example.org/meta#"

JS_TYPES = {
    "string":  "StringSchema",
    "number":  "NumberSchema",
    "integer": "IntegerSchema",
    "boolean": "BooleanSchema",
    "array":   "ArraySchema",
    "object":  "ObjectSchema",
}


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def _schema_triples(schema: dict, schema_uri: str, link_pred: str, parent_uri: str) -> list:
    # Stores a full JSON Schema as RDF so it can be rebuilt exactly. Captures the
    # schema type, its description, every property (name, type, description, and
    # original order), and array items recursively.
    triples = []
    if not schema:
        return triples

    stype = schema.get("type", "")
    js_class = JS_TYPES.get(stype, "")

    triples.append(f'<{parent_uri}> <{link_pred}> <{schema_uri}> .')
    if js_class:
        triples.append(f'<{schema_uri}> a <{JS}{js_class}> .')

    sdesc = schema.get("description", "")
    if sdesc:
        triples.append(f'<{schema_uri}> <{TD}description> "{_esc(sdesc)}" .')

    props = schema.get("properties", {})
    for i, (pname, pdef) in enumerate(props.items()):
        prop_uri = f"{schema_uri}/{pname}"
        triples.append(f'<{schema_uri}> <{JS}properties> <{prop_uri}> .')
        triples.append(f'<{prop_uri}> <{JS}propertyName> "{_esc(pname)}" .')
        triples.append(f'<{prop_uri}> <{META}propertyIndex> "{i}" .')
        pjs = JS_TYPES.get(pdef.get("type", ""), "")
        if pjs:
            triples.append(f'<{prop_uri}> a <{JS}{pjs}> .')
        pdesc = pdef.get("description", "")
        if pdesc:
            triples.append(f'<{prop_uri}> <{TD}description> "{_esc(pdesc)}" .')

    items = schema.get("items")
    if items:
        items_uri = f"{schema_uri}/items"
        triples += _schema_triples(items, items_uri, f"{JS}items", schema_uri)

    return triples


def _to_turtle(thing: dict) -> str:
    tid = thing["id"]
    title = thing["title"]
    triples = []

    triples.append(f'<{tid}> a <{TD}Thing> .')
    triples.append(f'<{tid}> <{TD}title> "{_esc(title)}" .')

    for aname, adef in thing.get("actions", {}).items():
        aff = f"{tid}/{aname}"
        triples.append(f'<{tid}> <{TD}hasActionAffordance> <{aff}> .')
        triples.append(f'<{aff}> <{TD}name> "{_esc(aname)}" .')
        triples.append(f'<{aff}> <{TD}title> "{_esc(adef.get("title", aname))}" .')
        triples.append(f'<{aff}> <{TD}description> "{_esc(adef.get("description", ""))}" .')
        inp = adef.get("input", {})
        if inp:
            triples += _schema_triples(inp, f"{aff}/_input", f"{TD}hasInputSchema", aff)

    for ename, edef in thing.get("events", {}).items():
        aff = f"{tid}/{ename}"
        triples.append(f'<{tid}> <{TD}hasEventAffordance> <{aff}> .')
        triples.append(f'<{aff}> <{TD}name> "{_esc(ename)}" .')
        triples.append(f'<{aff}> <{TD}title> "{_esc(edef.get("title", ename))}" .')
        triples.append(f'<{aff}> <{TD}description> "{_esc(edef.get("description", ""))}" .')
        data = edef.get("data", {})
        if data:
            triples += _schema_triples(data, f"{aff}/_data", f"{TD}hasNotificationSchema", aff)

    for pname, pdef in thing.get("properties", {}).items():
        aff = f"{tid}/{pname}"
        triples.append(f'<{tid}> <{TD}hasPropertyAffordance> <{aff}> .')
        triples.append(f'<{aff}> <{TD}name> "{_esc(pname)}" .')
        triples.append(f'<{aff}> <{TD}title> "{_esc(pdef.get("title", pname))}" .')
        triples.append(f'<{aff}> <{TD}description> "{_esc(pdef.get("description", ""))}" .')
        pjs = JS_TYPES.get(pdef.get("type", ""), "")
        if pjs:
            triples.append(f'<{aff}> a <{JS}{pjs}> .')

    return "\n".join(triples) + "\n"


def upload_things(connector: GraphDBConnector):
    total = 0
    failed = []
    for file_path in THING_FILES:
        things = json.loads(Path(file_path).read_text(encoding="utf-8"))
        domain = Path(file_path).stem
        print(f"  [{domain}] uploading {len(things)} things...")
        for thing in things:
            title = thing["title"].lower()
            graph_uri = f"{THINGS_BASE}/{title}"
            connector.clear_graph(graph_uri)
            try:
                connector.upload_turtle(_to_turtle(thing), graph_uri)
                print(f"    uploaded → {graph_uri}")
                total += 1
            except Exception as e:
                print(f"    FAILED  → {graph_uri} : {e}")
                failed.append(title)
    print(f"\n  uploaded: {total}  failed: {len(failed)}")
    if failed:
        for f in failed:
            print(f"    - {f}")


def upload_ontology(connector: GraphDBConnector):
    ttl = Path(ONTOLOGY_FILE).read_text(encoding="utf-8")
    connector.clear_graph(ONTOLOGY_GRAPH)
    connector.upload_turtle(ttl, ONTOLOGY_GRAPH)
    print(f"  ontology uploaded → {ONTOLOGY_GRAPH}")


def upload_all(connector: GraphDBConnector):
    print("uploading ontology...")
    upload_ontology(connector)
    print("uploading things...")
    upload_things(connector)
    print("done.")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    connector = GraphDBConnector("http://localhost:7200", "iot-composition")
    upload_all(connector)