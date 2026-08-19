import json
from pathlib import Path

TD = "https://www.w3.org/2019/wot/td#"
JS = "https://www.w3.org/2019/wot/json-schema#"

PREFIXES = """@prefix td: <https://www.w3.org/2019/wot/td#> .
@prefix js: <https://www.w3.org/2019/wot/json-schema#> .

"""

TYPE_MAP = {
    "string":  "js:StringSchema",
    "number":  "js:NumberSchema",
    "integer": "js:IntegerSchema",
    "boolean": "js:BooleanSchema",
    "array":   "js:ArraySchema",
    "object":  "js:ObjectSchema",
}

FILES = [
    ("data/smart-city.json",     "data/smart-city.ttl"),
    ("data/smart-home.json",     "data/smart-home.ttl"),
    ("data/smart-hospital.json", "data/smart-hospital.ttl"),
    ("data/smart-campus.json",   "data/smart-campus.ttl"),
]


def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def aff_uri(thing_id, aff_type, aff_name):
    return f"{thing_id.rstrip('/')}/{aff_type}/{aff_name}"


def schema_uri(aff_base, role):
    return f"{aff_base}/{role}"


def prop_uri(schema_base, prop_name):
    return f"{schema_base}/prop/{prop_name}"


def items_uri(schema_base):
    return f"{schema_base}/items"


def write_schema(lines, uri, schema):
    rdf_type = TYPE_MAP.get(schema.get("type", "object"), "js:ObjectSchema")
    lines.append(f"<{uri}> a {rdf_type} .")

    desc = schema.get("description", "")
    if desc:
        lines.append(f'<{uri}> td:description "{esc(desc)}" .')

    props = schema.get("properties", {})
    if props:
        prop_uris = []
        for pname, pdef in props.items():
            pu = prop_uri(uri, pname)
            prop_uris.append(f"<{pu}>")
            ptype = TYPE_MAP.get(pdef.get("type", "string"), "js:StringSchema")
            lines.append(f"<{pu}> a {ptype} .")
            lines.append(f'<{pu}> js:propertyName "{pname}" .')
            pdesc = pdef.get("description", "")
            if pdesc:
                lines.append(f'<{pu}> td:description "{esc(pdesc)}" .')
        lines.append(f"<{uri}> js:properties {', '.join(prop_uris)} .")

    items = schema.get("items")
    if items:
        iu = items_uri(uri)
        lines.append(f"<{uri}> js:items <{iu}> .")
        write_schema(lines, iu, items)


def convert_thing(thing):
    lines = []
    tid = thing["id"]
    title = thing["title"]

    lines.append(f"<{tid}> a td:Thing .")
    lines.append(f'<{tid}> td:title "{title}" .')

    for aname, adef in thing.get("actions", {}).items():
        auri = aff_uri(tid, "action", aname)
        lines.append(f"<{tid}> td:hasActionAffordance <{auri}> .")
        lines.append(f'<{auri}> td:name "{aname}" .')
        lines.append(f'<{auri}> td:title "{esc(adef.get("title", ""))}" .')
        lines.append(f'<{auri}> td:description "{esc(adef.get("description", ""))}" .')

        inp = adef.get("input", {})
        if inp:
            suri = schema_uri(auri, "input")
            lines.append(f"<{auri}> td:hasInputSchema <{suri}> .")
            write_schema(lines, suri, inp)

    for ename, edef in thing.get("events", {}).items():
        euri = aff_uri(tid, "event", ename)
        lines.append(f"<{tid}> td:hasEventAffordance <{euri}> .")
        lines.append(f'<{euri}> td:name "{ename}" .')
        lines.append(f'<{euri}> td:title "{esc(edef.get("title", ""))}" .')
        lines.append(f'<{euri}> td:description "{esc(edef.get("description", ""))}" .')

        data = edef.get("data", {})
        if data:
            suri = schema_uri(euri, "data")
            lines.append(f"<{euri}> td:hasNotificationSchema <{suri}> .")
            write_schema(lines, suri, data)

    return "\n".join(lines)


def convert_file(input_path, output_path):
    things = json.loads(Path(input_path).read_text())
    blocks = [convert_thing(t) for t in things]
    Path(output_path).write_text(PREFIXES + "\n\n".join(blocks) + "\n")


def convert_all():
    for input_path, output_path in FILES:
        convert_file(input_path, output_path)


if __name__ == "__main__":
    convert_all()
