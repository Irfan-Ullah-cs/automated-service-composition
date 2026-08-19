from typing import List
from graphdb.connector import GraphDBConnector

PREFIXES = """
PREFIX td:  <https://www.w3.org/2019/wot/td#>
PREFIX dom: <http://example.org/domain#>
"""

DOMAIN_CLASS = {
    "SmartCity": "dom:SmartCityThing",
    "SmartHome": "dom:SmartHomeThing",
    "Hospital":  "dom:HospitalThing",
    "Campus":    "dom:CampusThing",
}


def get_candidates(domains: List[str], connector: GraphDBConnector) -> List[str]:
    if not domains:
        return _get_all_titles(connector)

    classes = [DOMAIN_CLASS[d] for d in domains if d in DOMAIN_CLASS]
    if not classes:
        return _get_all_titles(connector)

    union_blocks = "\n    UNION\n    ".join(
        f"{{ ?thing a {cls} }}" for cls in classes
    )

    query = f"""
{PREFIXES}
SELECT DISTINCT ?title WHERE {{
    {union_blocks}
    ?thing td:title ?title .
}}
"""
    rows = connector.query(query)
    return [row["title"] for row in rows]


def _get_all_titles(connector: GraphDBConnector) -> List[str]:
    query = f"""
{PREFIXES}
SELECT DISTINCT ?title WHERE {{
    ?thing a td:Thing ;
           td:title ?title .
}}
"""
    rows = connector.query(query)
    return [row["title"] for row in rows]