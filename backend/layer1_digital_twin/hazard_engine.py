"""
NEXUS-EVAC NOAA/FEMA Spatio-Temporal Hazard Generator
Simulates dynamic hurricane storm surge, riverine inundation, and wildfire spread.
Supports advecting elliptical hazard fronts, manual chaos injection, and sensor noise.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any, Set
import math
import numpy as np
from shapely.geometry import Point, Polygon, LineString

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS


@dataclass
class HazardFront:
    """
    Parametric advecting and expanding hazard front:
    c_m(t) = c_m(0) + v_m * t
    Sigma_m(t) = Sigma_m(0) + expansion_rate * t * I
    """
    front_id: int
    name: str
    hazard_type: str  # 'storm_surge', 'flash_flood', 'wildfire'
    origin_x: float
    origin_y: float
    velocity_x: float          # m/s
    velocity_y: float          # m/s
    initial_radius_m: float
    expansion_rate_mps: float  # m/s
    peak_intensity: float      # peak intensity at epicenter in [0, 1]
    decay_power: float = 2.0   # spatial decay rate (Gaussian or polynomial)

    current_x: float = field(init=False)
    current_y: float = field(init=False)
    current_radius: float = field(init=False)

    def __post_init__(self):
        self.current_x = self.origin_x
        self.current_y = self.origin_y
        self.current_radius = self.initial_radius_m

    def update(self, t_elapsed_sec: float) -> None:
        """Advects epicenter and expands boundary."""
        self.current_x = self.origin_x + self.velocity_x * t_elapsed_sec
        self.current_y = self.origin_y + self.velocity_y * t_elapsed_sec
        self.current_radius = self.initial_radius_m + self.expansion_rate_mps * t_elapsed_sec

    @property
    def speed(self) -> float:
        return math.hypot(self.velocity_x, self.velocity_y)

    def intensity_at(self, x: float, y: float, elevation_m: float = 10.0) -> float:
        """
        Computes spatial intensity at (x, y) taking into account elevation.
        Storm surge and riverine floods attenuate at higher elevations.
        """
        dx = x - self.current_x
        dy = y - self.current_y
        dist = math.hypot(dx, dy)

        if dist >= self.current_radius * 1.5:
            return 0.0

        # Radial profile: 1.0 inside core, decaying to 0 at boundary
        if dist <= self.current_radius:
            base_h = self.peak_intensity * (1.0 - 0.5 * (dist / max(1.0, self.current_radius)) ** self.decay_power)
        else:
            # Tapering fringe
            fringe = (self.current_radius * 1.5 - dist) / (0.5 * max(1.0, self.current_radius))
            base_h = 0.5 * self.peak_intensity * max(0.0, fringe)

        # Elevation dampening for floods: high ground (> 30m) avoids surface inundation
        if self.hazard_type in ['storm_surge', 'flash_flood']:
            elev_factor = max(0.0, min(1.0, 1.0 - (elevation_m - 2.0) / 35.0))
            return float(np.clip(base_h * elev_factor, 0.0, 1.0))

        return float(np.clip(base_h, 0.0, 1.0))

    def time_to_impact_sec(self, x: float, y: float) -> float:
        """
        Calculates time-to-impact T_impact for point (x, y).
        0.0 if already inundated; otherwise distance to advancing front boundary / speed.
        """
        dx = x - self.current_x
        dy = y - self.current_y
        dist = math.hypot(dx, dy)

        if dist <= self.current_radius:
            return 0.0

        dist_to_boundary = dist - self.current_radius
        speed = self.speed + self.expansion_rate_mps
        if speed <= 1e-4:
            return 86400.0  # static front

        return max(0.0, dist_to_boundary / speed)


class DynamicHazardEngine:
    """
    Multi-source NOAA/FEMA Dynamic Hazard Propagation Engine.
    Simulates hurricane storm surge advection, flash flooding along river corridors,
    and supports manual chaos injection (sudden bridge failures, levee breaches).
    """

    def __init__(
        self,
        assumptions: Optional[SimulationAssumptions] = None,
        random_seed: int = 42
    ):
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.rng = np.random.RandomState(random_seed)
        self.current_time_sec: float = 0.0
        self.fronts: List[HazardFront] = []
        self.manual_edge_blockages: Set[Tuple[int, int]] = set()
        self.manual_polygons: List[Tuple[Polygon, float]] = []

        self._initialize_scenario()

    def _initialize_scenario(self) -> None:
        """
        Initializes default hurricane storm surge and riverine surge scenario:
        - Front 1: Major coastal hurricane surge entering from South-East (moving NW at 12 m/s, expanding at 8 m/s).
        - Front 2: Secondary riverine levee surge along the central river basin (Y=2200).
        """
        # Front 1: Hurricane Coastal Surge (enters from south/south-east)
        f1 = HazardFront(
            front_id=1,
            name="Category 4 Coastal Surge",
            hazard_type="storm_surge",
            origin_x=1200.0,
            origin_y=-500.0,          # starts south of the city
            velocity_x=0.5,           # drifting slightly east-to-west
            velocity_y=1.5,           # advecting northward
            initial_radius_m=900.0,
            expansion_rate_mps=1.0,
            peak_intensity=0.98,
            decay_power=1.8
        )

        # Front 2: River Basin Inundation (along river corridor Y=2200)
        f2 = HazardFront(
            front_id=2,
            name="Riverine Flash Inundation",
            hazard_type="flash_flood",
            origin_x=2200.0,
            origin_y=2000.0,
            velocity_x=0.5,
            velocity_y=0.2,
            initial_radius_m=600.0,
            expansion_rate_mps=0.8,
            peak_intensity=0.92,
            decay_power=2.2
        )

        self.fronts = [f1, f2]

    def step(self, dt_sec: float) -> None:
        """Advances hazard time and updates front geometries."""
        self.current_time_sec += dt_sec
        for front in self.fronts:
            front.update(self.current_time_sec)

    def inject_road_blockage(self, u: int, v: int) -> None:
        """Manual Chaos Injection: collapses a bridge or blocks an edge instantly."""
        self.manual_edge_blockages.add((u, v))
        self.manual_edge_blockages.add((v, u))  # Bidirectional blockage

    def inject_hazard_polygon(self, polygon_coords: List[Tuple[float, float]], intensity: float = 1.0) -> None:
        """Manual Chaos Injection: creates an arbitrary localized hazard polygon."""
        poly = Polygon(polygon_coords)
        self.manual_polygons.append((poly, float(np.clip(intensity, 0.0, 1.0))))

    def get_point_hazard(self, x: float, y: float, elevation_m: float = 10.0) -> float:
        """
        Calculates exact cumulative hazard intensity at point (x, y)
        from all active fronts plus injected polygons:
        h(x, y) = 1 - prod_m (1 - h_m(x, y))
        """
        p = Point(x, y)
        h_vals = [front.intensity_at(x, y, elevation_m) for front in self.fronts]

        for poly, intensity in self.manual_polygons:
            if poly.contains(p):
                h_vals.append(intensity)

        if not h_vals:
            return 0.0

        # Probabilistic or soft union of hazard intensities
        complement_prod = 1.0
        for h in h_vals:
            complement_prod *= (1.0 - h)

        return float(np.clip(1.0 - complement_prod, 0.0, 1.0))

    def get_edge_hazard(
        self,
        u: int,
        v: int,
        u_coords: Tuple[float, float, float],
        v_coords: Tuple[float, float, float]
    ) -> float:
        """
        Computes edge hazard intensity by evaluating endpoints and midpoint.
        Checks for manual blockage overrides.
        """
        if (u, v) in self.manual_edge_blockages:
            return 1.0  # Complete physical failure / blockage

        ux, uy, u_elev = u_coords
        vx, vy, v_elev = v_coords
        mx, my, m_elev = (ux + vx) / 2.0, (uy + vy) / 2.0, (u_elev + v_elev) / 2.0

        h_u = self.get_point_hazard(ux, uy, u_elev)
        h_v = self.get_point_hazard(vx, vy, v_elev)
        h_mid = self.get_point_hazard(mx, my, m_elev)

        # Simpson's or max envelope rule for edge hazard
        edge_h = max(h_mid, (h_u + 4.0 * h_mid + h_v) / 6.0)
        return float(np.clip(edge_h, 0.0, 1.0))

    def compute_time_to_impact(self, x: float, y: float) -> float:
        """
        Computes estimated time-to-impact T_impact(u) across all advancing fronts.
        T_impact(u) = min_m T_impact,m(u)
        """
        times = [front.time_to_impact_sec(x, y) for front in self.fronts]
        return min(times) if times else 86400.0

    def add_sensor_noise(self, true_hazard: float) -> float:
        """
        Adds realistic Gaussian sensor observation noise epsilon_h ~ N(0, 0.05^2)
        for downstream perception and ML algorithms.
        """
        noise = self.rng.normal(0.0, self.assumptions.hazard_sensor_noise_std)
        return float(np.clip(true_hazard + noise, 0.0, 1.0))

    def apply_to_network(self, transport_net: Any) -> Dict[str, Any]:
        """
        Updates hazard intensities on all nodes and edges of the transportation network
        and triggers edge physics recomputations.
        """
        G = transport_net.G
        node_hazards = {}
        for n, data in G.nodes(data=True):
            h_n = self.get_point_hazard(data["x"], data["y"], data.get("elevation_m", 10.0))
            data["hazard_intensity"] = h_n
            node_hazards[n] = h_n

        edge_hazards = {}
        for u, v, data in G.edges(data=True):
            u_data = G.nodes[u]
            v_data = G.nodes[v]
            u_coords = (u_data["x"], u_data["y"], u_data.get("elevation_m", 10.0))
            v_coords = (v_data["x"], v_data["y"], v_data.get("elevation_m", 10.0))

            h_e = self.get_edge_hazard(u, v, u_coords, v_coords)
            transport_net.update_edge_physics(u, v, hazard=h_e)
            edge_hazards[(u, v)] = h_e

        return {
            "current_time_sec": self.current_time_sec,
            "active_fronts": len(self.fronts),
            "manual_blockages": len(self.manual_edge_blockages) // 2,
            "max_edge_hazard": max(edge_hazards.values()) if edge_hazards else 0.0,
            "mean_edge_hazard": float(np.mean(list(edge_hazards.values()))) if edge_hazards else 0.0
        }

