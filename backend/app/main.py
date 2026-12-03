"""
FastAPI application entrypoint for Mowsis Deep Research Agent.
Sets up CORS, REST routes, WebSocket endpoint, Windows event loop policy, and startup/shutdown lifecycle.
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

# On Windows, psycopg async requires WindowsSelectorEventLoopPolicy
if sys.platform == "win32":
    import asyncio

    if not isinstance(asyncio.get_event_loop_policy(), asyncio.WindowsSelectorEventLoopPolicy):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.api.routes.export import router as export_router
from app.api.routes.graph import router as graph_router
from app.api.routes.research import router as research_router
from app.api.websocket import router as ws_router
from app.config import settings
from app.db.repository import ResearchRepository
from app.graph.workflow import build_research_graph
from app.services.neo4j_service import neo4j_service
from app.services.qdrant_service import qdrant_service
from app.services.session_runner import session_runner

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle events (Postgres checkpointer, Qdrant, Neo4j)."""
    # ── Startup ──
    logger.info("Starting Mowsis Deep Research Agent backend...")
    async with AsyncPostgresSaver.from_conn_string(settings.postgres_dsn) as checkpointer:
        await checkpointer.setup()
        session_runner.configure(
            graph=build_research_graph(checkpointer=checkpointer),
            repository=ResearchRepository(),
        )
        await qdrant_service.initialize()
        if settings.enable_neo4j:
            await neo4j_service.initialize()
        logger.info("All services initialized successfully (AsyncPostgresSaver + Repository active).")

        yield

        # ── Shutdown ──
        logger.info("Shutting down services...")
        await qdrant_service.close()
        if settings.enable_neo4j:
            await neo4j_service.close()
        logger.info("Shutdown complete.")


app = FastAPI(
    title="Mowsis Deep Research Agent API",
    description="AI-powered research assistant — Plan -> Search -> Read -> Synthesize -> Reflect",
    version="0.1.0",
    lifespan=lifespan,
)

# ── CORS Middleware ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Register Routers ──
app.include_router(research_router, prefix="/api/v1/research", tags=["Research"])
app.include_router(export_router, prefix="/api/v1/research", tags=["Export"])
app.include_router(graph_router, prefix="/api/v1/graph", tags=["Graph"])
app.include_router(ws_router, tags=["WebSocket"])


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for Docker / load balancer."""
    return {"status": "healthy", "service": "mowsis-deep-research-agent"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.is_development,
    )
