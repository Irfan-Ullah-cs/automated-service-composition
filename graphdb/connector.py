import requests
from typing import List, Dict, Any


class GraphDBConnector:

    def __init__(self, base_url: str, repository: str):
        self.base_url = base_url.rstrip("/")
        self.repository = repository
        self.sparql_url = f"{self.base_url}/repositories/{repository}"
        self.statements_url = f"{self.sparql_url}/statements"

    def query(self, sparql: str) -> List[Dict[str, Any]]:
        response = requests.get(
            self.sparql_url,
            params={"query": sparql},
            headers={"Accept": "application/sparql-results+json"},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        bindings = data.get("results", {}).get("bindings", [])
        return [
            {k: v["value"] for k, v in row.items()}
            for row in bindings
        ]

    def upload_turtle(self, ttl: str, named_graph: str):
        response = requests.post(
            self.statements_url,
            params={"context": f"<{named_graph}>"},
            data=ttl.encode("utf-8"),
            headers={"Content-Type": "text/turtle"},
            timeout=60,
        )
        response.raise_for_status()

    def upload_jsonld(self, jsonld: str, named_graph: str):
        response = requests.post(
            self.statements_url,
            params={"context": f"<{named_graph}>"},
            data=jsonld.encode("utf-8"),
            headers={"Content-Type": "application/ld+json"},
            timeout=60,
        )
        if not response.ok:
            print(f"    ERROR {response.status_code}: {response.text}")
        response.raise_for_status()

    def clear_graph(self, named_graph: str):
        response = requests.delete(
            self.statements_url,
            params={"context": f"<{named_graph}>"},
            timeout=30,
        )
        response.raise_for_status()

    def construct(self, sparql: str) -> str:
        response = requests.get(
            self.sparql_url,
            params={"query": sparql},
            headers={"Accept": "application/ld+json"},
            timeout=30,
        )
        response.raise_for_status()
        return response.text
