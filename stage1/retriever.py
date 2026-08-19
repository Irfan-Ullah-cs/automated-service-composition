import faiss
from typing import List, Dict, Tuple
from sentence_transformers import SentenceTransformer
from graphdb.connector import GraphDBConnector

JS_NS = "https://www.w3.org/2019/wot/json-schema#"

SCHEMA_TYPES = {
    "StringSchema": "string",
    "NumberSchema": "number",
    "IntegerSchema": "integer",
    "BooleanSchema": "boolean",
    "ArraySchema": "array",
    "ObjectSchema": "object",
}


def _short_type(uri: str) -> str:
    return SCHEMA_TYPES.get(uri.replace(JS_NS, ""), "")


def _query_affordances(candidates: List[str], connector: GraphDBConnector) -> Dict:
    values = " ".join(f'"{t}"' for t in candidates)

    query = f"""
PREFIX td: <https://www.w3.org/2019/wot/td#>
PREFIX js: <https://www.w3.org/2019/wot/json-schema#>

SELECT ?title ?affType ?affName ?affDesc ?schemaClass ?propName ?propClass WHERE {{
    ?thing td:title ?title .
    VALUES ?title {{ {values} }}
    {{
        ?thing td:hasActionAffordance ?aff .
        BIND("ACTION" AS ?affType)
        OPTIONAL {{
            ?aff td:hasInputSchema ?schema .
            ?schema a ?schemaClass .
            OPTIONAL {{
                ?schema js:properties ?prop .
                ?prop js:propertyName ?propName ; a ?propClass .
            }}
        }}
    }} UNION {{
        ?thing td:hasEventAffordance ?aff .
        BIND("EVENT" AS ?affType)
        OPTIONAL {{
            ?aff td:hasNotificationSchema ?schema .
            ?schema a ?schemaClass .
            OPTIONAL {{
                ?schema js:properties ?prop .
                ?prop js:propertyName ?propName ; a ?propClass .
            }}
        }}
    }} UNION {{
        ?thing td:hasPropertyAffordance ?aff .
        BIND("PROPERTY" AS ?affType)
        OPTIONAL {{
            ?aff a ?schemaClass .
        }}
    }}
    ?aff td:name ?affName ; td:description ?affDesc .
}}
"""
    rows = connector.query(query)

    grouped = {}
    for row in rows:
        key = (row["title"], row["affType"], row["affName"])
        if key not in grouped:
            grouped[key] = {"desc": row.get("affDesc", ""), "schema_class": "", "props": []}

        sc = row.get("schemaClass", "")
        if sc and not grouped[key]["schema_class"] and _short_type(sc):
            grouped[key]["schema_class"] = sc

        pname = row.get("propName", "")
        pclass = row.get("propClass", "")
        if pname and pclass:
            t = _short_type(pclass)
            if t:
                entry = (pname, t)
                if entry not in grouped[key]["props"]:
                    grouped[key]["props"].append(entry)

    return grouped


def _build_chunk(title: str, aff_type: str, aff_name: str, data: Dict) -> str:
    desc = data["desc"]
    props = data["props"]
    sc = _short_type(data["schema_class"]) if data["schema_class"] else ""

    if aff_type == "PROPERTY":
        type_str = sc if sc else "value"
        return f"{title}.{aff_name} [PROPERTY: {type_str}] - {desc}"

    label = "PARAMS" if aff_type == "ACTION" else "OUTPUTS"
    if props:
        parts = ", ".join(f"{n}: {t}" for n, t in props)
        schema_str = f" [{label}: {parts}]"
    elif sc and sc not in ("object", "array"):
        schema_str = f" [{label}: value: {sc}]"
    else:
        schema_str = ""

    return f"{title}.{aff_name}{schema_str} - {desc}"


class SemanticRetriever:

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.embedder = SentenceTransformer(model_name)

    def retrieve(
        self,
        query: str,
        candidates: List[str],
        connector: GraphDBConnector,
        num_domains: int = 1,
        base_k_events: int = 6,
        base_k_actions: int = 9,
        base_k_properties: int = 3,
    ) -> Tuple[List[str], List[str], List[str]]:
        if not candidates:
            return [], [], []

        # Scale the number of shown services with the number of active domains.
        # A single-domain query keeps the original caps. A cross-domain query
        # has a candidate pool roughly twice as large and needs actions from
        # every domain, so the caps grow per domain. This stops one domain from
        # filling every slot and starving the other one of its required actions.
        k_events = base_k_events * num_domains
        k_actions = base_k_actions * num_domains
        k_properties = base_k_properties

        affordances = _query_affordances(candidates, connector)

        chunks = []
        meta = []
        for (title, aff_type, aff_name), data in affordances.items():
            chunks.append(_build_chunk(title, aff_type, aff_name, data))
            meta.append({"type": aff_type})

        if not chunks:
            return [], [], []

        embeddings = self.embedder.encode(chunks, convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(embeddings)
        index = faiss.IndexFlatIP(embeddings.shape[1])
        index.add(embeddings)

        q_emb = self.embedder.encode([query], convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(q_emb)

        # Rank the entire candidate pool. Nothing is excluded before the per-type
        # caps are applied, so a needed action can never be dropped just because
        # the candidate pool happens to be large (the cross-domain case).
        _, indices = index.search(q_emb, len(chunks))

        events, actions, properties = [], [], []
        for idx in indices[0]:
            if idx < 0:
                continue
            t = meta[idx]["type"]
            if t == "EVENT" and len(events) < k_events:
                events.append(chunks[idx])
            elif t == "ACTION" and len(actions) < k_actions:
                actions.append(chunks[idx])
            elif t == "PROPERTY" and len(properties) < k_properties:
                properties.append(chunks[idx])
            if len(events) >= k_events and len(actions) >= k_actions and len(properties) >= k_properties:
                break

        return events, actions, properties