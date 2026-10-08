"""Enterprise knowledge graph: entities and typed, sourced relations in state.db.

Not tini/graph/ (the workflow engine around the loop). This is memory: who and what
the business knows, linked, so one lookup around "Client A" returns its drafts,
meetings and emails together. See specs/032-enterprise-knowledge-graph.
"""

from tini.memory.graph.ingest import ingest_all
from tini.memory.graph.proposals import (
    apply_relations,
    approve_proposal,
    list_proposals,
    reject_proposal,
)
from tini.memory.graph.query import (
    context_for,
    context_with_status,
    fuzzy_candidates,
    match_entities,
    render_subgraph,
    search_entities,
    subgraph,
)
from tini.memory.graph.store import (
    ENTITY_TYPES,
    RELATIONS,
    add_alias,
    add_edge,
    find_entity,
    supersede_edge,
    upsert_entity,
)

__all__ = ["ENTITY_TYPES", "RELATIONS", "add_alias", "add_edge", "apply_relations", "approve_proposal",
           "context_for", "search_entities", "context_with_status", "fuzzy_candidates", "list_proposals", "reject_proposal", "find_entity",
           "ingest_all", "match_entities", "render_subgraph", "subgraph", "supersede_edge", "upsert_entity"]
