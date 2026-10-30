"""
NEXUS-EVAC Layer 4 Geospatial Middleware & State Broker Schemas
Pydantic v2 Models for Simulation Control, "Disaster God-Mode" Chaos Injection,
3D Deck.gl Coupled-Graph Payloads, Live QR Citizen Pod Directives, and Benchmark Arena.
"""

from typing import List, Dict, Tuple, Optional, Any, Literal, Union
from pydantic import BaseModel, Field


# =============================================================================
# 1. SIMULATION CONTROL SCHEMAS
# =============================================================================

class SimulationInitRequest(BaseModel):
    """Initializes or resets the digital twin simulation environment."""
    scenario_id: Literal[
        "SCENARIO_A_COASTAL_SURGE",
        "SCENARIO_B_URBAN_BRIDGE_FLOOD"
    ] = Field(
        default="SCENARIO_B_URBAN_BRIDGE_FLOOD",
        description="Preset disaster scenario to load."
    )
    num_zones: int = Field(default=200, ge=50, le=500, description="Number of building/residential zones.")
    total_population: int = Field(default=30000, ge=1000, description="Total evacuee demand to generate.")
    compliance_rate: float = Field(default=0.90, ge=0.0, le=1.0, description="Fraction complying with directives.")
    random_seed: int = Field(default=42, description="Random seed for deterministic initialization.")


class SimulationStepRequest(BaseModel):
    """Advances the closed-loop simulation by N epochs."""
    num_steps: int = Field(default=1, ge=1, le=20, description="Number of decision epochs to step.")
    dt_sec: float = Field(default=60.0, ge=10.0, le=300.0, description="Time duration in seconds per epoch.")
    run_online_gnn_adaptation: bool = Field(
        default=True,
        description="Whether to execute PI-EvolveGCN 1-step online gradient descent adaptation."
    )


class SimulationStepResponse(BaseModel):
    """Summary response returned after executing a simulation step."""
    step: int
    sim_time_sec: float
    total_evacuated: int
    total_population: int
    clearance_pct: float
    active_packets: int
    contraflow_edges_active: int
    symbiotic_rescue_rate: float
    route_switches_total: int
    cumulative_hazard_exposure: float
    step_metrics: Dict[str, Any] = Field(default_factory=dict)
    state_3d: Optional[Dict[str, Any]] = None


# =============================================================================
# 2. "DISASTER GOD-MODE" CHAOS INJECTION SCHEMAS
# =============================================================================

class BlockEdgeRequest(BaseModel):
    """Instantly severs a bridge or arterial road link (effective capacity -> 0)."""
    edge_u: Optional[int] = Field(default=None, description="Source node id of road edge.")
    edge_v: Optional[int] = Field(default=None, description="Target node id of road edge.")
    target_bridge_index: Optional[int] = Field(
        default=0,
        ge=0,
        le=3,
        description="0: Bridge 1 (402->9000), 1: Bridge 2 (405->9001), 2: Bridge 3 (408->9002), 3: Bridge 4 (411->9003)."
    )
    reason: str = Field(default="FLASH_FLOOD_BRIDGE_COLLAPSE", description="Operational failure reason.")


class HazardPolygonInjectRequest(BaseModel):
    """Injects a NOAA/FEMA flood or wildfire hazard front."""
    center_lat: float = Field(description="Latitude of hazard epicenter.")
    center_lon: float = Field(description="Longitude of hazard epicenter.")
    radius_m: float = Field(default=450.0, gt=0.0, description="Initial radius in meters.")
    hazard_intensity: float = Field(default=0.95, ge=0.0, le=1.0, description="Intensity h in [0, 1].")
    propagation_speed_mps: float = Field(default=1.5, ge=0.0, description="Front expansion speed in m/s.")
    front_type: Literal["storm_surge", "flash_flood", "wildfire", "chemical_plume"] = "flash_flood"


class SaturateShelterRequest(BaseModel):
    """Force-saturates an emergency shelter to trigger downstream Sinkhorn overflow surgery."""
    shelter_id: int = Field(default=8000, description="Shelter ID (8000..8007).")
    occupancy_ratio: float = Field(default=0.98, ge=0.0, le=1.0, description="Forced occupancy ratio.")


class ContraflowToggleRequest(BaseModel):
    """Toggles dynamic reversible contraflow on an eligible corridor."""
    edge_u: int
    edge_v: int
    activate: bool = Field(default=True, description="True to activate (+65% capacity), False to restore.")


class ChaosSurgeryResponse(BaseModel):
    """Immediate response payload returned upon chaos injection (< 50ms)."""
    disruption_type: str
    affected_community_id: Optional[int] = None
    surgery_executed: bool = True
    head_subcommunity: List[int] = Field(default_factory=list, description="Zones past shock front (continue).")
    mid_divert_subcommunity: List[int] = Field(default_factory=list, description="Zones between diverge node and front (divert).")
    tail_merge_subcommunity: List[int] = Field(default_factory=list, description="Zones upstream of diverge node (staged/merged).")
    diverge_junctions: List[int] = Field(default_factory=list, description="Junctions where flow was bifurcated.")
    reassigned_shelters: Dict[int, int] = Field(default_factory=dict, description="Community -> New Shelter ID mapping.")
    latency_ms: float = Field(description="Total computation latency in milliseconds.")


# =============================================================================
# 3. CITIZEN QR MOBILE COMPANION SCHEMAS
# =============================================================================

class CitizenRegisterRequest(BaseModel):
    """Registers an active citizen / professor mobile QR scanning session."""
    client_id: Optional[str] = Field(default=None, description="Unique client UUID; generated if null.")
    preferred_role: Literal["AUTO", "VEHICLE_DRIVER", "VULNERABLE_RESIDENT", "PEDESTRIAN"] = Field(
        default="AUTO",
        description="Mobility persona requested."
    )
    zone_id: Optional[int] = Field(default=None, description="Specific building zone if testing specific origin.")


class CitizenPodDirectiveResponse(BaseModel):
    """Personalized real-time directive pushed to mobile evacuee client."""
    client_id: str
    assigned_zone_id: int
    persona_role: str = Field(description="VEHICLE_DRIVER, VULNERABLE_RESIDENT, or PEDESTRIAN.")
    community_id: int
    community_color_hex: str
    local_hazard_intensity: float
    panic_index: float
    staggered_departure_countdown_sec: float
    departure_status: Literal[
        "HOLD_IN_STAGING",
        "BOARDING_SYMBIOTIC_NEIGHBOR",
        "DEPART_NOW_GREEN_WAVE",
        "CAUSAL_REROUTE_ACTIVE",
        "SHELTERED_SAFE"
    ]
    symbiotic_match: Dict[str, Any] = Field(
        default_factory=dict,
        description="Buddy zone, role, rendezvous coords, reserved seats, dwell time."
    )
    assigned_shelter: Dict[str, Any] = Field(
        default_factory=dict,
        description="Shelter ID, name, [lon, lat], occupancy %, medical capacity."
    )
    active_escape_route_coords: List[List[float]] = Field(
        default_factory=list,
        description="Waypoints [[lon, lat], ...] along community D* Lite corridor."
    )
    escape_corridor: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Primary corridor metadata with waypoints and shelter targets."
    )
    emergency_shockwave_alert: Optional[Union[str, Dict[str, Any]]] = Field(
        default=None,
        description="Alert banner if 3-way surgery split or rerouted citizen's community."
    )
    shockwave_alert: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Client formatted alert dictionary."
    )


# =============================================================================
# 4. 3D DECK.GL COUPLED-GRAPH VISUALIZATION SCHEMAS
# =============================================================================

class DeckGLState3DResponse(BaseModel):
    """Complete 3D Deck.gl Holographic State Tensor."""
    epoch: int
    sim_time_sec: float
    ground_transport_layer: Dict[str, Any] = Field(
        description="z=0m plane: road_edges, shelters, hazard_polygons."
    )
    floating_community_layer: Dict[str, Any] = Field(
        description="z=300m plane: building_zone_nodes, multiplex_edges, community_hulls."
    )
    inter_layer_tethers_layer: Dict[str, Any] = Field(
        description="3D tether vectors E_TC(t) connecting z=300m community centroids to z=0m ground."
    )
    symbiotic_and_shockwave_layer: Dict[str, Any] = Field(
        description="3D symbiotic pickup arcs (z_peak=45m) and shockwave cones."
    )
    telemetry: Dict[str, Any] = Field(default_factory=dict)


# =============================================================================
# 5. BENCHMARK ARENA SCHEMAS
# =============================================================================

class BenchmarkArenaRequest(BaseModel):
    """Request to execute or retrieve 7-Algorithm comparative evaluation."""
    num_epochs: int = Field(default=6, ge=4, le=12, description="Simulation epochs to evaluate.")
    dt_sec: float = Field(default=120.0, ge=60.0, le=180.0, description="Seconds per epoch.")
    shock_at_epoch: int = Field(default=3, ge=1, description="Epoch at which Bridge 1 & 2 fail and Shelter 8000 saturates.")
    force_recompute: bool = Field(default=False, description="Whether to bypass memory cache.")


class BenchmarkArenaResponse(BaseModel):
    """Complete 7-Algorithm comparison matrix and Figure 7 time-series curves."""
    summary_table: List[Dict[str, Any]]
    ascii_table: str
    markdown_table: str
    figure7_curves: Dict[str, Any] = Field(
        description="S-curve clearance trajectories, bottleneck queues, and equity ratios for charting."
    )
    execution_time_sec: float

