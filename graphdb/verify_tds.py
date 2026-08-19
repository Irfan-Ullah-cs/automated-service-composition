"""
Sanity check to run once after re-uploading, before generating the 25 flows.

Reconstructs every Thing Description from GraphDB (the new Stage 2 source) and
compares it against the original JSON files. Schemas are compared by content,
ignoring key order. If it reports that everything matches, the GraphDB retrieval
path returns the same TDs the JSON path did, so your generated flows will not
drift because of the source change.

    python -m graphdb.verify_tds

Requires GraphDB running and the things uploaded (python -m graphdb.upload).
"""
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from stage2 import td_retriever

FILES = [
    "data/smart-city.json",
    "data/smart-home.json",
    "data/smart-hospital.json",
    "data/smart-campus.json",
]


def _norm(schema) -> str:
    return json.dumps(schema, sort_keys=True)


def _compare(title, json_td, graph_td):
    diffs = []
    if graph_td is None:
        return [f"{title}: not found in GraphDB"]

    for kind, skey in [("actions", "input"), ("events", "data")]:
        j = json_td.get(kind, {})
        g = graph_td.get(kind, {})
        if set(j) != set(g):
            missing = sorted(set(j) - set(g))
            extra = sorted(set(g) - set(j))
            diffs.append(f"{title}.{kind}: names differ (missing {missing}, extra {extra})")
            continue
        for name in j:
            js = j[name].get(skey, {})
            gs = g[name].get(skey, {})
            if _norm(js) != _norm(gs):
                diffs.append(f"{title}.{kind}.{name}: schema differs")
                diffs.append(f"      json : {_norm(js)}")
                diffs.append(f"      graph: {_norm(gs)}")

    jp = json_td.get("properties", {})
    gp = graph_td.get("properties", {})
    if set(jp) != set(gp):
        diffs.append(f"{title}.properties: names differ")
    else:
        for name in jp:
            jt = jp[name].get("type", "string")
            gt = gp[name].get("type", "string")
            if jt != gt:
                diffs.append(f"{title}.properties.{name}: type {jt} vs {gt}")

    return diffs


def main():
    all_diffs = []
    total = 0
    for fpath in FILES:
        things = json.loads(Path(fpath).read_text(encoding="utf-8"))
        for thing in things:
            total += 1
            title = thing["title"]
            graph_td = td_retriever.get_td(title)
            all_diffs += _compare(title, thing, graph_td)

    print(f"\nChecked {total} things.")
    if not all_diffs:
        print("OK. All things match between GraphDB and the JSON files.")
    else:
        print(f"{len([d for d in all_diffs if not d.startswith('      ')])} differences:")
        for d in all_diffs:
            print(f"  - {d}" if not d.startswith("      ") else d)


if __name__ == "__main__":
    main()