from typing import List
from collections import Counter
import faiss
from sentence_transformers import SentenceTransformer
from graphdb.connector import GraphDBConnector

PREFIXES = """
PREFIX td:  <https://www.w3.org/2019/wot/td#>
PREFIX dom: <http://example.org/domain#>
"""

_embedder = SentenceTransformer("all-MiniLM-L6-v2")
_index = None
_domains: List[str] = []


def _build_index(connector: GraphDBConnector):
    global _index, _domains

    query = f"""
                {PREFIXES}
                SELECT ?title ?domain ?affDesc WHERE {{
                    {{ ?thing a dom:SmartCityThing . BIND("SmartCity" AS ?domain) }}
                    UNION {{ ?thing a dom:SmartHomeThing . BIND("SmartHome" AS ?domain) }}
                    UNION {{ ?thing a dom:HospitalThing  . BIND("Hospital"  AS ?domain) }}
                    UNION {{ ?thing a dom:CampusThing    . BIND("Campus"    AS ?domain) }}
                    ?thing td:title ?title .
                    OPTIONAL {{
                        {{ ?thing td:hasActionAffordance ?aff }} UNION
                        {{ ?thing td:hasEventAffordance  ?aff }}
                        ?aff td:description ?affDesc .
                    }}
                }}
                """
    rows = connector.query(query)

    thing_data = {}
    for row in rows:
        title  = row["title"]
        domain = row["domain"]
        if title not in thing_data:
            thing_data[title] = {"domain": domain, "descs": []}
        desc = row.get("affDesc", "")
        if desc:
            thing_data[title]["descs"].append(desc)

    texts = []
    domain_list = []
    for title, d in thing_data.items():
        text = title + ". " + " ".join(d["descs"])
        texts.append(text)
        domain_list.append(d["domain"])

    embeddings = _embedder.encode(texts, convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(embeddings)

    idx = faiss.IndexFlatIP(embeddings.shape[1])
    idx.add(embeddings)

    _index   = idx
    _domains = domain_list


def classify(query: str, connector: GraphDBConnector,
             top_k: int = 10, threshold: int = 2) -> List[str]:
    global _index, _domains

    if _index is None:
        _build_index(connector)

    q_emb = _embedder.encode([query], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(q_emb)

    _, indices = _index.search(q_emb, top_k)

    counts = Counter(_domains[i] for i in indices[0] if i >= 0)
    result = [d for d, c in counts.items() if c >= threshold]

    if not result:
        result = [counts.most_common(1)[0][0]]

    return result