from typing import Dict, Optional
from collections import defaultdict
from models import Composition
from graphdb.connector import GraphDBConnector

GRAPHDB_URL = "http://localhost:7200"
REPOSITORY = "iot-composition"

RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
TD   = "https://www.w3.org/2019/wot/td#"
JS   = "https://www.w3.org/2019/wot/json-schema#"
META = "http://example.org/meta#"

JS_TO_JSON = {
    "StringSchema": "string",
    "NumberSchema": "number",
    "IntegerSchema": "integer",
    "BooleanSchema": "boolean",
    "ArraySchema": "array",
    "ObjectSchema": "object",
}

_connector = GraphDBConnector(GRAPHDB_URL, REPOSITORY)
_CACHE: Dict[str, Optional[dict]] = {}


def _fetch_many_thing_triples(titles: list) -> Dict[str, Dict[str, Dict[str, list]]]:
    """One batched SPARQL query for all requested titles, read explicitly from
    each Thing's own named graph (GRAPH ?g) instead of one query per Thing."""
    if not titles:
        return {}

    values = " ".join(f'"{t}"' for t in titles)
    query = f"""
PREFIX td: <{TD}>
SELECT ?title ?s ?p ?o WHERE {{
    VALUES ?title {{ {values} }}
    GRAPH ?g {{
        ?thing a td:Thing ; td:title ?title .
        ?s ?p ?o .
        FILTER(?s = ?thing || STRSTARTS(STR(?s), CONCAT(STR(?thing), "/")))
    }}
}}
"""
    rows = _connector.query(query)
    by_title: Dict[str, Dict[str, Dict[str, list]]] = {}
    for r in rows:
        g = by_title.setdefault(r["title"], defaultdict(lambda: defaultdict(list)))
        g[r["s"]][r["p"]].append(r["o"])
    return by_title


def _first(g, s, p, default=None):
    vals = g.get(s, {}).get(p, [])
    return vals[0] if vals else default


def _schema_type(g, uri) -> str:
    for cls in g.get(uri, {}).get(RDF_TYPE, []):
        short = cls.replace(JS, "")
        if short in JS_TO_JSON:
            return JS_TO_JSON[short]
    return ""


def _build_schema(g, uri) -> dict:
    stype = _schema_type(g, uri)
    desc = _first(g, uri, TD + "description")
    prop_uris = g.get(uri, {}).get(JS + "properties", [])
    items_uri = _first(g, uri, JS + "items")

    if prop_uris or stype == "object":
        ordered = []
        for pu in prop_uris:
            pname = _first(g, pu, JS + "propertyName", "")
            idx = _first(g, pu, META + "propertyIndex")
            order = int(idx) if (idx is not None and idx.isdigit()) else len(ordered)
            ordered.append((order, pname, pu))
        ordered.sort(key=lambda x: x[0])
        props = {}
        for _, pname, pu in ordered:
            if not pname:
                continue
            pschema = {"type": _schema_type(g, pu) or "string"}
            pdesc = _first(g, pu, TD + "description")
            if pdesc is not None:
                pschema["description"] = pdesc
            props[pname] = pschema
        schema = {"type": "object", "properties": props}
        if desc is not None:
            schema["description"] = desc
        return schema

    if items_uri or stype == "array":
        schema = {"type": "array"}
        if desc is not None:
            schema["description"] = desc
        if items_uri:
            schema["items"] = _build_schema(g, items_uri)
        return schema

    if stype:
        schema = {"type": stype}
        if desc is not None:
            schema["description"] = desc
        return schema

    return {}


def _build_td(g) -> Optional[dict]:
    thing_uri = None
    for s, preds in g.items():
        if TD + "Thing" in preds.get(RDF_TYPE, []):
            thing_uri = s
            break
    if not thing_uri:
        return None

    td = {
        "id": thing_uri,
        "title": _first(g, thing_uri, TD + "title", ""),
        "actions": {},
        "events": {},
        "properties": {},
    }

    for aff in g.get(thing_uri, {}).get(TD + "hasActionAffordance", []):
        name = _first(g, aff, TD + "name", "")
        if not name:
            continue
        schema_uri = _first(g, aff, TD + "hasInputSchema")
        td["actions"][name] = {
            "input": _build_schema(g, schema_uri) if schema_uri else {},
            "description": _first(g, aff, TD + "description", ""),
            "title": _first(g, aff, TD + "title", name),
        }

    for aff in g.get(thing_uri, {}).get(TD + "hasEventAffordance", []):
        name = _first(g, aff, TD + "name", "")
        if not name:
            continue
        schema_uri = _first(g, aff, TD + "hasNotificationSchema")
        td["events"][name] = {
            "data": _build_schema(g, schema_uri) if schema_uri else {},
            "description": _first(g, aff, TD + "description", ""),
            "title": _first(g, aff, TD + "title", name),
        }

    for aff in g.get(thing_uri, {}).get(TD + "hasPropertyAffordance", []):
        name = _first(g, aff, TD + "name", "")
        if not name:
            continue
        td["properties"][name] = {
            "type": _schema_type(g, aff) or "string",
            "description": _first(g, aff, TD + "description", ""),
            "title": _first(g, aff, TD + "title", name),
        }

    return td


def get_td(thing_title: str) -> Optional[dict]:
    if thing_title in _CACHE:
        return _CACHE[thing_title]
    by_title = _fetch_many_thing_triples([thing_title])
    g = by_title.get(thing_title)
    td = _build_td(g) if g else None
    _CACHE[thing_title] = td
    return td


def get_all_tds(composition: Composition) -> Dict[str, dict]:
    needed = set()
    for t in composition.triggers:
        needed.add(t.thing)
    for a in composition.actions:
        needed.add(a.thing)
    for pr in composition.property_reads:
        needed.add(pr.thing)
    for c in composition.conditions:
        if c.source.startswith("property:"):
            thing = c.source.split(":")[1].split(".")[0]
            needed.add(thing)
    for eb in getattr(composition, "exclusive_branches", []):
        for ba in eb.actions:
            needed.add(ba.thing)

    to_fetch = [title for title in needed if title not in _CACHE]
    by_title = _fetch_many_thing_triples(to_fetch)
    for title in to_fetch:
        g = by_title.get(title)
        _CACHE[title] = _build_td(g) if g else None

    return {title: _CACHE[title] for title in needed}


if __name__ == "__main__":
    import sys
    import json
    from dotenv import load_dotenv
    load_dotenv()
    title = sys.argv[1] if len(sys.argv) > 1 else "SmokeDetector"
    td = get_td(title)
    print(json.dumps(td, indent=2))