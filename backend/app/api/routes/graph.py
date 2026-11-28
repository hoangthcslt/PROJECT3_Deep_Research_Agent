"""
Knowledge Graph Node Detail Route (UC-09, W5-5).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.services.neo4j_service import neo4j_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/node/{node_id}")
async def get_graph_node_detail(node_id: str) -> dict[str, Any]:
    """
    GET /api/v1/graph/node/{node_id}
    Retrieve properties and 1-hop neighbors for a single Knowledge Graph node.
    """
    if not settings.enable_neo4j or not neo4j_service.enabled:
        return {"enabled": False, "node": None, "neighbors": []}

    try:
        detail = await neo4j_service.get_node_detail(node_id)
    except Exception as exc:
        logger.error("Neo4j node detail query failed for node %s: %s", node_id, exc)
        raise HTTPException(
            status_code=503,
            detail="Neo4j knowledge graph service is currently unavailable.",
        ) from exc

    if detail is None:
        raise HTTPException(status_code=404, detail=f"Graph node '{node_id}' not found.")

    return detail
