from graphdb.connector import GraphDBConnector

THING_COUNT_QUERY = """
PREFIX td: <https://www.w3.org/2019/wot/td#>
SELECT (COUNT(DISTINCT ?thing) AS ?count) WHERE {
    ?thing a td:Thing .
}
"""

AFFORDANCE_NAME_QUERY = """
PREFIX td: <https://www.w3.org/2019/wot/td#>
SELECT ?title ?name WHERE {
    ?thing a td:Thing ;
           td:title ?title ;
           td:hasActionAffordance|td:hasEventAffordance ?aff .
    ?aff td:name ?name .
} LIMIT 10
"""

DOMAIN_CLASSIFICATION_QUERY = """
PREFIX td:  <https://www.w3.org/2019/wot/td#>
PREFIX dom: <http://example.org/domain#>
SELECT ?title ?domain WHERE {
    {
        ?thing a dom:SmartCityThing .
        BIND("SmartCity" AS ?domain)
    } UNION {
        ?thing a dom:SmartHomeThing .
        BIND("SmartHome" AS ?domain)
    } UNION {
        ?thing a dom:HospitalThing .
        BIND("Hospital" AS ?domain)
    } UNION {
        ?thing a dom:CampusThing .
        BIND("Campus" AS ?domain)
    }
    ?thing td:title ?title .
} ORDER BY ?domain ?title
"""


def run_all(connector: GraphDBConnector) -> dict:
    return {
        "thing_count": connector.query(THING_COUNT_QUERY),
        "affordance_names": connector.query(AFFORDANCE_NAME_QUERY),
        "domain_classification": connector.query(DOMAIN_CLASSIFICATION_QUERY),
    }
