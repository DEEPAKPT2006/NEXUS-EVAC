"""
NEXUS-EVAC Production FastAPI Geospatial Middleware & Real-Time Crisis API
Exposes high-throughput REST and WebSocket endpoints connecting the AI & Simulation Core
with the Deck.gl 3D EOC Command Deck and mobile Citizen Companion App.
"""

from pathlib import Path
from typing import Dict, Any, Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from backend.layer4_api_middleware.schemas import (
    SimulationInitRequest,
    SimulationStepRequest,
    SimulationStepResponse,
    BlockEdgeRequest,
    HazardPolygonInjectRequest,
    SaturateShelterRequest,
    ContraflowToggleRequest,
    ChaosSurgeryResponse,
    CitizenRegisterRequest,
    CitizenPodDirectiveResponse,
    DeckGLState3DResponse,
    BenchmarkArenaRequest,
    BenchmarkArenaResponse,
)
from backend.layer4_api_middleware.simulation_state_broker import SimulationStateBroker

# Singleton State Broker instance
broker = SimulationStateBroker()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes digital twin simulation upon application startup."""
    broker.ensure_initialized()
    yield


app = FastAPI(
    title="NEXUS-EVAC Cyber-Physical Crisis Management API",
    description="Full-stack real-time evacuation digital twin, coupled-graph optimizer, and mobile companion backend.",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for local dev servers (Vite, React, Deck.gl clients)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# 1. SYSTEM HEALTH
# =============================================================================

@app.get("/api/v1/health")
async def health_check():
    """Health check endpoint confirming broker status."""
    return {
        "status": "HEALTHY",
        "service": "NEXUS-EVAC Geospatial Middleware",
        "layer": "LAYER_4_STATE_BROKER",
        "simulation_initialized": broker.is_initialized,
        "current_epoch": broker.controller.epoch_count if broker.controller else 0,
        "sim_time_sec": broker.controller.sim_time_sec if broker.controller else 0.0
    }


# =============================================================================
# 2. SIMULATION LIFECYCLE & 3D STATE
# =============================================================================

@app.post("/api/v1/simulation/init")
@app.post("/simulation/init")
async def init_simulation(req: SimulationInitRequest):
    """Initializes or resets the digital twin simulation environment."""
    summary = broker.initialize_simulation(req)
    return summary


@app.post("/api/v1/simulation/step", response_model=SimulationStepResponse)
@app.post("/simulation/step", response_model=SimulationStepResponse)
async def step_simulation(req: SimulationStepRequest):
    """Advances closed-loop simulation by N epochs."""
    resp = await broker.step_simulation(req)
    return resp


@app.get("/api/v1/simulation/state-3d", response_model=DeckGLState3DResponse)
@app.get("/simulation/state-3d", response_model=DeckGLState3DResponse)
async def get_state_3d():
    """Retrieves the full 3D Deck.gl Holographic State Tensor."""
    raw_3d = broker.get_state_3d()
    return raw_3d


# =============================================================================
# 3. "DISASTER GOD-MODE" CHAOS INJECTION API
# =============================================================================

@app.post("/api/v1/chaos/block-edge", response_model=ChaosSurgeryResponse)
@app.post("/chaos/block-edge", response_model=ChaosSurgeryResponse)
async def chaos_block_edge(req: BlockEdgeRequest):
    """Instantly severs an edge or bridge, triggering sub-50ms 3-way surgery."""
    return await broker.inject_bridge_or_edge_blockage(req)


@app.post("/api/v1/chaos/inject-hazard")
@app.post("/chaos/inject-hazard")
async def chaos_inject_hazard(req: HazardPolygonInjectRequest):
    """Injects a NOAA/FEMA flood or wildfire hazard front."""
    return await broker.inject_hazard_polygon(req)


@app.post("/api/v1/chaos/saturate-shelter")
@app.post("/chaos/saturate-shelter")
async def chaos_saturate_shelter(req: SaturateShelterRequest):
    """Force-saturates an emergency shelter to trigger Sinkhorn overflow surgery."""
    return await broker.inject_shelter_saturation(req)


@app.post("/api/v1/chaos/toggle-contraflow")
@app.post("/chaos/toggle-contraflow")
async def chaos_toggle_contraflow(req: ContraflowToggleRequest):
    """Toggles dynamic reversible contraflow on an eligible corridor."""
    return await broker.toggle_contraflow(req)


# =============================================================================
# 4. LIVE CITIZEN QR COMPANION API
# =============================================================================

@app.post("/api/v1/citizen/register", response_model=CitizenPodDirectiveResponse)
@app.post("/citizen/register", response_model=CitizenPodDirectiveResponse)
async def citizen_register(req: CitizenRegisterRequest):
    """Registers an active citizen mobile QR scanning session."""
    broker.ensure_initialized()
    return broker.citizen_manager.register_citizen(req, broker.controller)


@app.get("/api/v1/citizen/{client_id}/directive", response_model=CitizenPodDirectiveResponse)
@app.get("/citizen/{client_id}/directive", response_model=CitizenPodDirectiveResponse)
async def citizen_directive(client_id: str):
    """Pulls current personalized directive for mobile citizen."""
    broker.ensure_initialized()
    return broker.citizen_manager.get_citizen_directive(client_id, broker.controller)


# =============================================================================
# 5. 7-ALGORITHM BENCHMARK ARENA
# =============================================================================

@app.post("/api/v1/benchmark/run-arena", response_model=BenchmarkArenaResponse)
@app.post("/benchmark/run-arena", response_model=BenchmarkArenaResponse)
def benchmark_run_arena(req: BenchmarkArenaRequest):
    """Executes or retrieves cached 7-Algorithm comparative evaluation."""
    return broker.run_benchmark_arena(req)


# =============================================================================
# 6. REAL-TIME WEBSOCKET HUBS
# =============================================================================

@app.websocket("/ws/eoc-command")
async def ws_eoc_command(websocket: WebSocket):
    """WebSocket stream for Emergency Operations Center (EOC) dashboard."""
    await broker.register_eoc_client(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action", "")

            if action == "STEP":
                num_steps = int(data.get("num_steps", 1))
                dt_sec = float(data.get("dt_sec", 60.0))
                step_req = SimulationStepRequest(num_steps=num_steps, dt_sec=dt_sec)
                resp = await broker.step_simulation(step_req)
                await websocket.send_json({
                    "type": "STEP_RESULT",
                    "step_response": resp.model_dump()
                })

            elif action == "GET_STATE":
                state_3d = broker.get_state_3d()
                await websocket.send_json({
                    "type": "STATE_UPDATE",
                    "state_3d": state_3d
                })

            elif action == "BLOCK_BRIDGE":
                b_idx = int(data.get("bridge_index", 0))
                block_req = BlockEdgeRequest(target_bridge_index=b_idx)
                surgery = await broker.inject_bridge_or_edge_blockage(block_req)
                await websocket.send_json({
                    "type": "CHAOS_SURGERY_RESULT",
                    "surgery": surgery.model_dump()
                })

            elif action == "PING":
                await websocket.send_json({"type": "PONG"})

    except WebSocketDisconnect:
        broker.unregister_eoc_client(websocket)
    except Exception as e:
        import traceback
        traceback.print_exc()
        broker.unregister_eoc_client(websocket)


@app.websocket("/ws/citizen/{client_id}")
async def ws_citizen(websocket: WebSocket, client_id: str):
    """WebSocket stream for mobile Citizen Companion App."""
    await broker.register_citizen_client(client_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action", "")

            if action == "POLL_DIRECTIVE":
                directive = broker.citizen_manager.get_citizen_directive(client_id, broker.controller)
                await websocket.send_json({
                    "type": "CITIZEN_DIRECTIVE_UPDATE",
                    "directive": directive.model_dump()
                })
            elif action == "PING":
                await websocket.send_json({"type": "PONG"})

    except WebSocketDisconnect:
        broker.unregister_citizen_client(client_id, websocket)
    except Exception:
        broker.unregister_citizen_client(client_id, websocket)


# =============================================================================
# 7. STATIC SPA SERVING (FRONTEND PRODUCTION BUILD)
# =============================================================================

frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists() and (frontend_dist / "index.html").exists():
    from fastapi.staticfiles import StaticFiles
    from starlette.responses import FileResponse

    if (frontend_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not Found")
        target = frontend_dist / full_path
        if target.is_file():
            return FileResponse(target)
        return FileResponse(frontend_dist / "index.html")


