"""Cluster linked records into entities (connected components over the accepted links)."""

from __future__ import annotations

from typing import Iterable


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict[tuple[str, str], tuple[str, str]] = {}

    def add(self, x: tuple[str, str]) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: tuple[str, str]) -> tuple[str, str]:
        self.add(x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:  # path compression
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: tuple[str, str], b: tuple[str, str]) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # deterministic root: companies_house first, then lowest id
            self.parent[max(ra, rb, key=_rank)] = min(ra, rb, key=_rank)


def _rank(node: tuple[str, str]) -> tuple[int, str]:
    source, rid = node
    return (0 if source == "companies_house" else 1, rid)


def clusters(records: Iterable[tuple[str, str]], links: Iterable[tuple[str, str, str, str]]) -> list[dict]:
    """``records``: (source, record_id); ``links``: (left_source, left_id, right_source, right_id).
    Returns rows ``{cluster_id, source, record_id, cluster_size}``; singletons are their own cluster."""
    uf = UnionFind()
    for r in records:
        uf.add(r)
    for ls, lid, rs, rid in links:
        uf.union((ls, lid), (rs, rid))
    members: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for node in uf.parent:
        members.setdefault(uf.find(node), []).append(node)
    out = []
    prefix = {"companies_house": "CH", "fsa": "FSA"}
    for root, nodes in members.items():
        cid = f"{prefix.get(root[0], root[0])}-{root[1]}"
        for s, rid in sorted(nodes, key=_rank):
            out.append({"cluster_id": cid, "source": s, "record_id": rid, "cluster_size": len(nodes)})
    return out
