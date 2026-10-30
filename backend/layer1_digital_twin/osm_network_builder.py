"""
NEXUS-EVAC Multimodal Transportation Graph G_T(t) Builder
Constructs and maintains the dynamic physical transportation graph G_T(t) = (V_T, E_T(t), W_T(t)).
Compliant with OSMnx 2.0+ API with high-fidelity procedural urban river-crossing fallback.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Set
import logging
import math
import numpy as np
import networkx as nx

try:
    import osmnx as ox
    from shapely.geometry import Point, LineString, Polygon
    import geopandas as gpd
except ImportError:
    ox = None
    Point, LineString, Polygon = None, None, None
    gpd = None

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS

logger = logging.getLogger(__name__)


@dataclass
class ShelterState:
    """Dynamic shelter state vector z_s(t) = [C_s^max, O_s(t), R_s^in(t), Med_s]"""
    shelter_id: int
    name: str
    capacity_max: float        # C_s^max
    current_occupancy: float   # O_s(t)
    intake_rate_max: float     # R_s^in(t) (evacuees/min)
    medical_capable: int       # Med_s in {0, 1}
    elevation_m: float
    x: float
    y: float
    lat: float
    lon: float

    @property
    def residual_capacity(self) -> float:
        return max(0.0, self.capacity_max - self.current_occupancy)

    @property
    def is_full(self) -> bool:
        return self.current_occupancy >= self.capacity_max

    def state_vector(self) -> np.ndarray:
        return np.array([
            self.capacity_max,
            self.current_occupancy,
            self.intake_rate_max,
            float(self.medical_capable)
        ], dtype=np.float64)


class DynamicTransportationGraph:
    """
    Multimodal Transportation Graph G_T(t) = (V_T, E_T(t), W_T(t))
    Maintains road networks, pedestrian ways, bridges, shelters, and dynamic edge physics:
      - Effective Residual Capacity c_tilde_e(t)
      - Hazard-Coupled BPR Travel Time tau_e(t)
      - Reversible contraflow activation u_e(t)
    """

    def __init__(
        self,
        assumptions: Optional[SimulationAssumptions] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.config = config or {}
        self.G: nx.DiGraph = nx.DiGraph()
        self.shelters: Dict[int, ShelterState] = {}
        self.bridge_edges: Set[Tuple[int, int]] = set()
        self.intersection_nodes: Set[int] = set()
        self.access_nodes: Set[int] = set()
        self.shelter_nodes: Set[int] = set()

        # Build or synthesize graph
        self._initialize_network()

    def _initialize_network(self) -> None:
        """Initializes network from OSMnx if configured and reachable; otherwise uses procedural city."""
        use_live_osm = self.config.get("use_live_osm", False)
        lat = self.config.get("lat", 29.9511)
        lon = self.config.get("lon", -90.0715)
        self.ref_lat = lat
        self.ref_lon = lon
        dist_m = self.config.get("dist_m", 2500)

        success = False
        if use_live_osm and ox is not None:
            try:
                logger.info(f"Attempting live OSMnx 2.x extraction around ({lat}, {lon}) dist={dist_m}m...")
                self._load_from_osmnx(lat, lon, dist_m)
                success = True
            except Exception as e:
                logger.warning(f"OSMnx live query failed or unreachable: {e}. Falling back to procedural urban twin.")

        if not success:
            logger.info("Building procedural urban river-crossing digital twin G_T(0)...")
            self._build_procedural_river_city()

        # Update initial physics on all edges
        self.update_all_edge_physics()

    def _load_from_osmnx(self, lat: float, lon: float, dist_m: int) -> None:
        """OSMnx 2.0+ compliant multimodal extraction."""
        # Drive network
        G_drive = ox.graph_from_point((lat, lon), dist=dist_m, network_type="drive", simplify=True)
        # Walk network
        G_walk = ox.graph_from_point((lat, lon), dist=dist_m, network_type="walk", simplify=True)

        # OSMnx 2.x edge speed and travel time calculations
        try:
            G_drive = ox.routing.add_edge_speeds(G_drive)
            G_drive = ox.routing.add_edge_travel_times(G_drive)
        except AttributeError:
            G_drive = ox.speed.add_edge_speeds(G_drive)
            G_drive = ox.speed.add_edge_travel_times(G_drive)

        self.G = nx.DiGraph()

        # Integrate nodes
        for n, data in G_drive.nodes(data=True):
            self.G.add_node(
                n,
                x=data.get("x", 0.0),
                y=data.get("y", 0.0),
                lat=data.get("y", lat),
                lon=data.get("x", lon),
                elevation_m=data.get("elevation", 10.0),
                node_type="intersection",
                is_signalized=data.get("highway") == "traffic_signals",
                signal_factor=0.85 if data.get("highway") == "traffic_signals" else 1.0
            )
            self.intersection_nodes.add(n)

        # Integrate vehicular edges
        for u, v, data in G_drive.edges(data=True):
            length = float(data.get("length", 100.0))
            speed_kph = float(data.get("speed_kph", 40.0)) if "speed_kph" in data else 40.0
            free_flow_speed = max(2.0, speed_kph / 3.6)
            lanes = int(data.get("lanes", 1)) if isinstance(data.get("lanes"), (int, str)) and str(data.get("lanes")).isdigit() else 1
            is_bridge = bool(data.get("bridge", False) or "bridge" in str(data.get("name", "")).lower())

            # Base saturation flow: 25 veh/lane/min = 1500 veh/hr/lane
            base_capacity = float(lanes * 25.0)

            edge_attr = {
                "length_m": length,
                "free_flow_speed_mps": free_flow_speed,
                "lanes": lanes,
                "is_bridge": is_bridge,
                "mode": "veh",
                "contraflow_eligible": lanes >= 2,
                "contraflow_active": 0,
                "base_capacity_vpmin": base_capacity,
                "current_flow": 0.0,
                "current_density": 0.0,
                "queue_length": 0.0,
                "hazard_intensity": 0.0,
                "effective_capacity": base_capacity,
                "travel_time_sec": length / free_flow_speed,
                "free_flow_travel_time_sec": length / free_flow_speed
            }
            self.G.add_edge(u, v, **edge_attr)
            if is_bridge:
                self.bridge_edges.add((u, v))

        # Integrate pedestrian edges from G_walk
        for u, v, data in G_walk.edges(data=True):
            if not self.G.has_edge(u, v):
                length = float(data.get("length", 80.0))
                free_flow_speed = self.assumptions.walking_speed_able_mps[0]
                base_capacity = 60.0  # pedestrians/min width equivalent
                self.G.add_edge(
                    u, v,
                    length_m=length,
                    free_flow_speed_mps=free_flow_speed,
                    lanes=1,
                    is_bridge=bool(data.get("bridge", False)),
                    mode="ped",
                    contraflow_eligible=False,
                    contraflow_active=0,
                    base_capacity_vpmin=base_capacity,
                    current_flow=0.0,
                    current_density=0.0,
                    queue_length=0.0,
                    hazard_intensity=0.0,
                    effective_capacity=base_capacity,
                    travel_time_sec=length / free_flow_speed,
                    free_flow_travel_time_sec=length / free_flow_speed
                )

        # Place 8 shelters on periphery safe nodes
        self._attach_emergency_shelters(count=8)

    def _build_procedural_river_city(self) -> None:
        """
        Builds a high-fidelity procedural urban twin:
        - River dividing the city into North Bank and South Bank
        - 4 Major multi-lane bridges across the river
        - Arterial highways, grid avenues, pedestrian walkways
        - Strategic elevation profile (river basin lower, periphery higher)
        - 8 Shelters located on high-elevation periphery safe nodes
        """
        self.G = nx.DiGraph()
        self.bridge_edges.clear()
        self.intersection_nodes.clear()
        self.access_nodes.clear()
        self.shelter_nodes.clear()
        self.shelters.clear()

        # Grid specifications: 12 columns (X: 0 to 4400m), 12 rows (Y: 0 to 4400m)
        # River spans Y in [2000, 2400]
        nx_cols = 12
        ny_rows = 12
        dx = 400.0
        dy = 400.0

        ref_lat = 29.9511
        ref_lon = -90.0715
        # 1 deg lat ~ 111,000m; 1 deg lon ~ 96,000m at lat 30
        m_per_lat = 111000.0
        m_per_lon = 96000.0

        def node_id(r: int, c: int) -> int:
            return r * 100 + c

        # 1. Create nodes for North Bank (r >= 6, Y >= 2400) and South Bank (r <= 4, Y <= 1600)
        # River buffer zone is row 5 (Y around 2000m). River bridge landing nodes at r=4 (south) and r=6 (north).
        for r in range(ny_rows):
            for c in range(nx_cols):
                y_coord = r * dy
                x_coord = c * dx

                # Skip intermediate river basin water nodes except for bridge midpoints
                if 1700 < y_coord < 2300:
                    continue

                nid = node_id(r, c)
                lat = ref_lat + (y_coord - 2200.0) / m_per_lat
                lon = ref_lon + (x_coord - 2200.0) / m_per_lon

                # Elevation: higher at periphery (45m), dropping to 2m near river
                dist_from_river = abs(y_coord - 2200.0)
                elevation = 2.0 + (dist_from_river / 2200.0) * 35.0

                is_arterial_cross = (r in [1, 4, 7, 10]) and (c in [2, 5, 8, 11])
                is_signalized = is_arterial_cross

                self.G.add_node(
                    nid,
                    x=x_coord,
                    y=y_coord,
                    lat=lat,
                    lon=lon,
                    elevation_m=elevation,
                    node_type="intersection",
                    is_signalized=is_signalized,
                    signal_factor=0.80 if is_signalized else 1.0
                )
                self.intersection_nodes.add(nid)

        # 2. Add intra-bank streets (Horizontal and Vertical)
        for r in range(ny_rows):
            for c in range(nx_cols):
                u = node_id(r, c)
                if not self.G.has_node(u):
                    continue

                # East neighbor
                if c + 1 < nx_cols:
                    v = node_id(r, c + 1)
                    if self.G.has_node(v):
                        self._add_street_pair(u, v, is_arterial=(r in [1, 4, 7, 10]))

                # North neighbor (within same bank)
                if r + 1 < ny_rows:
                    v = node_id(r + 1, c)
                    if self.G.has_node(v):
                        self._add_street_pair(u, v, is_arterial=(c in [2, 5, 8, 11]))

        # 3. Construct 4 Major River Crossing Bridges between South Bank (r=4, Y=1600) and North Bank (r=6, Y=2400)
        # Bridge columns: c=2 (West Bridge), c=5 (Central-West Bridge), c=8 (Central-East Bridge), c=11 (East Bridge)
        bridge_columns = [2, 5, 8, 11]
        for idx, col in enumerate(bridge_columns):
            s_node = node_id(4, col)
            n_node = node_id(6, col)

            # Insert a bridge midpoint node to allow realistic spatial geometry and hazard intersection
            mid_node = 9000 + idx
            mid_x = col * dx
            mid_y = 2000.0  # exactly over center of river
            self.G.add_node(
                mid_node,
                x=mid_x,
                y=mid_y,
                lat=ref_lat + (mid_y - 2200.0) / m_per_lat,
                lon=ref_lon + (mid_x - 2200.0) / m_per_lon,
                elevation_m=8.0,  # bridge deck elevation
                node_type="bridge_mid",
                is_signalized=False,
                signal_factor=1.0
            )

            # Two-segment bridge: s_node <-> mid_node <-> n_node
            for (u, v) in [(s_node, mid_node), (mid_node, n_node)]:
                self._add_bridge_segment_pair(u, v, bridge_index=idx + 1)

        # 4. Attach 8 High-Elevation Emergency Shelters
        self._attach_emergency_shelters(count=8)

    def _add_street_pair(self, u: int, v: int, is_arterial: bool) -> None:
        """Adds bidirectional streets with vehicular and pedestrian modes."""
        u_data = self.G.nodes[u]
        v_data = self.G.nodes[v]
        dist = math.hypot(u_data["x"] - v_data["x"], u_data["y"] - v_data["y"])

        lanes = 2 if is_arterial else 1
        speed_mps = 16.67 if is_arterial else 11.11  # 60 km/h or 40 km/h
        # 30 veh/lane/min for arterial, 20 veh/lane/min for local
        capacity_veh = lanes * (30.0 if is_arterial else 20.0)

        for src, dst in [(u, v), (v, u)]:
            self.G.add_edge(
                src, dst,
                length_m=dist,
                free_flow_speed_mps=speed_mps,
                lanes=lanes,
                is_bridge=False,
                mode="mixed",  # mixed vehicular and pedestrian
                contraflow_eligible=is_arterial,
                contraflow_active=0,
                base_capacity_vpmin=capacity_veh,
                current_flow=0.0,
                current_density=0.0,
                queue_length=0.0,
                hazard_intensity=0.0,
                effective_capacity=capacity_veh,
                travel_time_sec=dist / speed_mps,
                free_flow_travel_time_sec=dist / speed_mps
            )

    def _add_bridge_segment_pair(self, u: int, v: int, bridge_index: int) -> None:
        """Adds high-capacity bottleneck bridge edges."""
        u_data = self.G.nodes[u]
        v_data = self.G.nodes[v]
        dist = math.hypot(u_data["x"] - v_data["x"], u_data["y"] - v_data["y"])

        # Bridges are 3 lanes per direction, 70 km/h free flow, capacity 35 veh/lane/min
        lanes = 3
        speed_mps = 19.44  # 70 km/h
        capacity_veh = lanes * 35.0  # 105 veh/min

        for src, dst in [(u, v), (v, u)]:
            self.G.add_edge(
                src, dst,
                length_m=dist,
                free_flow_speed_mps=speed_mps,
                lanes=lanes,
                is_bridge=True,
                bridge_id=f"Bridge_{bridge_index}",
                mode="mixed",
                contraflow_eligible=True,
                contraflow_active=0,
                base_capacity_vpmin=capacity_veh,
                current_flow=0.0,
                current_density=0.0,
                queue_length=0.0,
                hazard_intensity=0.0,
                effective_capacity=capacity_veh,
                travel_time_sec=dist / speed_mps,
                free_flow_travel_time_sec=dist / speed_mps
            )
            self.bridge_edges.add((src, dst))

    def _attach_emergency_shelters(self, count: int = 8) -> None:
        """Attaches 8 strategically placed shelters at peripheral high elevations."""
        # 4 on North Periphery (high elevation), 4 on South Periphery
        shelter_configs = [
            # South Bank Shelters (Periphery Y=0)
            {"name": "Southwest Civic Center", "base_node": 1, "elevation": 42.0, "cap": 5000, "rate": 60.0, "med": 1},
            {"name": "South Regional Hospital", "base_node": 4, "elevation": 44.0, "cap": 6000, "rate": 80.0, "med": 1},
            {"name": "South Metro High School", "base_node": 7, "elevation": 41.0, "cap": 4500, "rate": 50.0, "med": 0},
            {"name": "Southeast Sports Arena", "base_node": 10, "elevation": 43.0, "cap": 5500, "rate": 70.0, "med": 0},
            # North Bank Shelters (Periphery Y=4400)
            {"name": "Northwest University Dome", "base_node": 1101, "elevation": 45.0, "cap": 6500, "rate": 85.0, "med": 1},
            {"name": "North Central Community Center", "base_node": 1104, "elevation": 46.0, "cap": 4000, "rate": 50.0, "med": 0},
            {"name": "North General Hospital", "base_node": 1107, "elevation": 48.0, "cap": 5000, "rate": 75.0, "med": 1},
            {"name": "Northeast Exhibition Center", "base_node": 1110, "elevation": 44.0, "cap": 5500, "rate": 65.0, "med": 0},
        ]

        for idx, sc in enumerate(shelter_configs[:count]):
            s_id = 8000 + idx
            base_nid = sc["base_node"]
            if not self.G.has_node(base_nid):
                # Fallback to closest available node
                nodes = list(self.G.nodes)
                base_nid = nodes[idx % len(nodes)]

            b_data = self.G.nodes[base_nid]
            # Shelter node placed adjacent to base intersection node
            sx = b_data["x"]
            sy = b_data["y"] + (50.0 if b_data["y"] < 2200 else -50.0)
            slat = b_data["lat"]
            slon = b_data["lon"]

            self.G.add_node(
                s_id,
                x=sx,
                y=sy,
                lat=slat,
                lon=slon,
                elevation_m=sc["elevation"],
                node_type="shelter",
                is_signalized=True,
                signal_factor=1.0
            )

            # Connect shelter to base node with high-capacity access links
            for u, v in [(base_nid, s_id), (s_id, base_nid)]:
                self.G.add_edge(
                    u, v,
                    length_m=50.0,
                    free_flow_speed_mps=11.11,
                    lanes=3,
                    is_bridge=False,
                    mode="mixed",
                    contraflow_eligible=False,
                    contraflow_active=0,
                    base_capacity_vpmin=120.0,
                    current_flow=0.0,
                    current_density=0.0,
                    queue_length=0.0,
                    hazard_intensity=0.0,
                    effective_capacity=120.0,
                    travel_time_sec=50.0 / 11.11,
                    free_flow_travel_time_sec=50.0 / 11.11
                )

            shelter_state = ShelterState(
                shelter_id=s_id,
                name=sc["name"],
                capacity_max=float(sc["cap"]),
                current_occupancy=0.0,
                intake_rate_max=float(sc["rate"]),
                medical_capable=int(sc["med"]),
                elevation_m=float(sc["elevation"]),
                x=sx,
                y=sy,
                lat=slat,
                lon=slon
            )
            self.shelters[s_id] = shelter_state
            self.shelter_nodes.add(s_id)

    @property
    def shelter_node_map(self) -> Dict[int, int]:
        """Maps shelter_id to its node id in G_T."""
        return {s_id: s_id for s_id in self.shelters}

    # --- Physics & Capacity Dynamic Equations ---

    def calculate_effective_residual_capacity(
        self,
        base_capacity: float,
        hazard_intensity: float,
        contraflow_active: int
    ) -> float:
        """
        Exact Physics Equation:
          c_tilde_e(t) = c_e^base * (1 + 0.65 * u_e(t)) * (1 - (h_e(t) / h_crit)^gamma) if h_e(t) < h_crit
                         0.0 (Blocked) if h_e(t) >= h_crit
        """
        h_crit = self.assumptions.hazard_crit_threshold
        gamma = self.assumptions.hazard_gamma
        cf_mult = self.assumptions.contraflow_capacity_multiplier

        if hazard_intensity >= h_crit:
            return 0.0

        ratio = max(0.0, min(1.0, hazard_intensity / h_crit))
        degradation = 1.0 - math.pow(ratio, gamma)
        contraflow_boost = 1.0 + (cf_mult if contraflow_active else 0.0)

        return float(base_capacity * contraflow_boost * degradation)

    def calculate_hazard_bpr_travel_time(
        self,
        length_m: float,
        free_flow_speed_mps: float,
        effective_capacity: float,
        current_flow: float,
        hazard_intensity: float
    ) -> float:
        """
        Exact Hazard-Coupled BPR Travel Time Equation:
          tau_e(t) = [ L_e / (v_e^free * max(0.05, 1 - (h_e(t)/h_crit)^beta)) ] * [ 1 + alpha_0 * ( f_e(t) / (c_tilde_e(t) + eps) )^beta_0 ]
          If c_tilde_e(t) == 0: tau_e(t) = 1e6 (effectively impassable).
        """
        if effective_capacity <= 1e-4:
            return 1e6

        h_crit = self.assumptions.hazard_crit_threshold
        beta = self.assumptions.hazard_beta
        alpha_0 = self.assumptions.bpr_alpha
        beta_0 = self.assumptions.bpr_beta
        eps = 1e-3

        ratio = max(0.0, min(1.0, hazard_intensity / h_crit))
        speed_degradation = max(0.05, 1.0 - math.pow(ratio, beta))
        effective_speed = free_flow_speed_mps * speed_degradation

        free_flow_time = length_m / max(0.1, effective_speed)
        congestion_factor = 1.0 + alpha_0 * math.pow(current_flow / (effective_capacity + eps), beta_0)

        return float(min(1e6, free_flow_time * congestion_factor))

    def update_edge_physics(
        self,
        u: int,
        v: int,
        flow: Optional[float] = None,
        density: Optional[float] = None,
        hazard: Optional[float] = None,
        contraflow: Optional[int] = None
    ) -> None:
        """Updates physics state vector on a specific directed edge (u, v)."""
        edge = self.G[u][v]

        if flow is not None:
            edge["current_flow"] = float(flow)
        if density is not None:
            edge["current_density"] = float(density)
        if hazard is not None:
            edge["hazard_intensity"] = float(max(0.0, min(1.0, hazard)))
        if contraflow is not None:
            edge["contraflow_active"] = int(contraflow)

        c_eff = self.calculate_effective_residual_capacity(
            base_capacity=edge["base_capacity_vpmin"],
            hazard_intensity=edge["hazard_intensity"],
            contraflow_active=edge["contraflow_active"]
        )
        edge["effective_capacity"] = c_eff

        tau = self.calculate_hazard_bpr_travel_time(
            length_m=edge["length_m"],
            free_flow_speed_mps=edge["free_flow_speed_mps"],
            effective_capacity=c_eff,
            current_flow=edge["current_flow"],
            hazard_intensity=edge["hazard_intensity"]
        )
        edge["travel_time_sec"] = tau

    def update_all_edge_physics(self) -> None:
        """Recomputes effective capacities and BPR travel times for all directed edges."""
        for u, v in self.G.edges():
            self.update_edge_physics(u, v)

    def activate_contraflow(self, u: int, v: int) -> bool:
        """Activates contraflow on edge (u, v) if eligible, reversing or dedicating lanes."""
        if not self.G.has_edge(u, v):
            return False
        edge = self.G[u][v]
        if not edge.get("contraflow_eligible", False):
            return False

        edge["contraflow_active"] = 1
        self.update_edge_physics(u, v)
        logger.info(f"Contraflow ACTIVATED on edge ({u}, {v}). Residual capacity boosted.")
        return True

    def deactivate_contraflow(self, u: int, v: int) -> bool:
        """Deactivates contraflow on edge (u, v)."""
        if not self.G.has_edge(u, v):
            return False
        edge = self.G[u][v]
        edge["contraflow_active"] = 0
        self.update_edge_physics(u, v)
        return True

    def get_shelter_states(self) -> Dict[int, ShelterState]:
        return self.shelters

    def update_shelter_occupancy(self, shelter_id: int, delta_occupants: float) -> float:
        """Updates occupancy of a shelter and returns new occupancy."""
        if shelter_id not in self.shelters:
            raise KeyError(f"Shelter {shelter_id} not found in G_T(t).")
        shelter = self.shelters[shelter_id]
        shelter.current_occupancy = max(0.0, min(shelter.capacity_max, shelter.current_occupancy + delta_occupants))
        return shelter.current_occupancy

    def get_edge_telemetry(self) -> Dict[str, Any]:
        """Returns diagnostic telemetry of road network integrity."""
        total_edges = self.G.number_of_edges()
        blocked_edges = 0
        bridge_blocked = 0
        total_travel_time = 0.0
        active_count = 0

        for u, v, d in self.G.edges(data=True):
            if d.get("effective_capacity", 0.0) <= 1e-4:
                blocked_edges += 1
                if d.get("is_bridge", False):
                    bridge_blocked += 1
            else:
                total_travel_time += d.get("travel_time_sec", 0.0)
                active_count += 1

        avg_travel_time = (total_travel_time / active_count) if active_count > 0 else 1e6

        return {
            "total_nodes": self.G.number_of_nodes(),
            "total_edges": total_edges,
            "active_edges": total_edges - blocked_edges,
            "blocked_edges": blocked_edges,
            "total_bridges": len(self.bridge_edges),
            "blocked_bridges": bridge_blocked,
            "avg_active_bpr_travel_time_sec": round(avg_travel_time, 2),
            "shelters_count": len(self.shelters),
            "total_shelter_capacity": sum(s.capacity_max for s in self.shelters.values()),
            "total_shelter_occupancy": sum(s.current_occupancy for s in self.shelters.values()),
        }

