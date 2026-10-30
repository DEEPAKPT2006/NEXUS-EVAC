"""
NEXUS-EVAC MATSim-Style Synthetic Population & Heterogeneous Mobility Generator
Generates micro-zones V_C and stratified 3-tier mobility demand vectors:
  P_u(t) = [P_u^veh(t), P_u^ped(t), P_u^vuln(t)]^T
Models surplus vehicular seats S_u^surplus(t) and Helbing escape panic dynamics psi_u(t).
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any
import math
import numpy as np
import networkx as nx

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS


@dataclass
class ZonePopulationDemand:
    """Micro-zone state representation u in V_C."""
    zone_id: int
    name: str
    x: float
    y: float
    lat: float
    lon: float
    access_node_id: int
    distance_to_access_m: float

    # Initial demands
    initial_p_veh: int
    initial_p_ped: int
    initial_p_vuln: int

    # Current remaining evacuees at time t
    p_veh: int
    p_ped: int
    p_vuln: int

    # Evacuated count
    evacuated_veh: int = 0
    evacuated_ped: int = 0
    evacuated_vuln: int = 0

    # Behavioral and environmental state
    panic_state: float = 0.0          # psi_u(t) in [0, 1]
    local_hazard: float = 0.0         # h_u(t) in [0, 1]
    time_to_impact_sec: float = 86400.0  # T_impact(u)
    dwell_time_sec: float = 0.0       # time spent waiting under threat

    @property
    def total_initial_population(self) -> int:
        return self.initial_p_veh + self.initial_p_ped + self.initial_p_vuln

    @property
    def total_remaining_population(self) -> int:
        return self.p_veh + self.p_ped + self.p_vuln

    @property
    def total_evacuated_population(self) -> int:
        return self.evacuated_veh + self.evacuated_ped + self.evacuated_vuln

    @property
    def num_vehicles(self) -> int:
        # Average vehicle occupancy ~ 2.5 persons per evacuating private vehicle
        return int(math.ceil(self.p_veh / 2.5))

    def calculate_surplus_seats(self, kappa_spare: float = 2.2) -> int:
        """Surplus seats S_u^surplus(t) = floor(kappa_spare * Vehicles_u(t))."""
        return int(math.floor(kappa_spare * self.num_vehicles))

    def population_vector(self) -> np.ndarray:
        return np.array([float(self.p_veh), float(self.p_ped), float(self.p_vuln)], dtype=np.float64)


class PopulationMobilityGenerator:
    """
    MATSim-style Synthetic Population Generator.
    Synthesizes or extracts 150-400 micro-zones V_C across the transportation network,
    stratified into Vehicular (P_veh), Pedestrian (P_ped), and Vulnerable (P_vuln) tiers.
    Continuously tracks Helbing et al. psychological panic dynamics psi_u(t).
    """

    def __init__(
        self,
        transport_graph: Any,
        assumptions: Optional[SimulationAssumptions] = None,
        num_zones: int = 200,
        target_total_population: int = 30000,
        random_seed: int = 42
    ):
        self.transport_graph = transport_graph
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.num_zones = num_zones
        self.target_total_population = target_total_population
        self.rng = np.random.RandomState(random_seed)

        self.zones: Dict[int, ZonePopulationDemand] = {}
        self._generate_micro_zones()

    def _generate_micro_zones(self) -> None:
        """
        Synthesizes 200 micro-zones distributed across the urban twin:
        - 100 zones on South Bank (residential and commercial)
        - 100 zones on North Bank (residential, university, medical)
        Maps each zone to the nearest physical road intersection / access node in G_T.
        """
        G = self.transport_graph.G
        nodes_data = [
            (n, d["x"], d["y"], d["lat"], d["lon"])
            for n, d in G.nodes(data=True)
            if d.get("node_type") != "shelter"
        ]

        if not nodes_data:
            raise ValueError("Transportation graph has no available non-shelter road nodes!")

        node_coords = np.array([[d[1], d[2]] for d in nodes_data])
        node_ids = [d[0] for d in nodes_data]

        # Target distribution: ~30,000 evacuees across 200 zones (~150 evacuees/zone)
        # Using Dirichlet or Log-Normal distribution for realistic urban density heterogeneity
        zone_weights = self.rng.lognormal(mean=0.0, sigma=0.45, size=self.num_zones)
        zone_weights /= np.sum(zone_weights)
        zone_populations = (zone_weights * self.target_total_population).astype(int)

        # Distribute zones across the two banks
        south_nodes = [d for d in nodes_data if d[2] < 2000.0]
        north_nodes = [d for d in nodes_data if d[2] > 2400.0]

        for i in range(self.num_zones):
            zone_id = 1000 + i

            # Pick a base node from South or North bank
            bank_nodes = south_nodes if (i % 2 == 0 and south_nodes) else (north_nodes or nodes_data)
            base_node = bank_nodes[self.rng.randint(0, len(bank_nodes))]
            bn_id, bx, by, blat, blon = base_node

            # Displace zone centroid slightly from road node (e.g. residential block interior 30-150m)
            angle = self.rng.uniform(0, 2 * np.pi)
            dist = self.rng.uniform(30.0, 150.0)
            zx = bx + dist * np.cos(angle)
            zy = by + dist * np.sin(angle)

            # Prevent zone from falling directly into river basin
            if 1800.0 < zy < 2300.0:
                zy = 1750.0 if zy < 2100.0 else 2350.0

            # Convert to lat/lon
            m_per_lat = 111000.0
            m_per_lon = 96000.0
            zlat = blat + (zy - by) / m_per_lat
            zlon = blon + (zx - bx) / m_per_lon

            # Find nearest road access node in G_T
            dists = np.hypot(node_coords[:, 0] - zx, node_coords[:, 1] - zy)
            nearest_idx = int(np.argmin(dists))
            access_nid = node_ids[nearest_idx]
            access_dist = float(dists[nearest_idx])

            total_pop = max(40, int(zone_populations[i]))

            # Modal split:
            # 60% Vehicular (P_veh)
            # 28% Able-bodied Pedestrians (P_ped)
            # 12% High-Priority Vulnerable (P_vuln) (elderly, disabled, mobility impaired)
            frac_veh = self.rng.uniform(0.55, 0.65)
            frac_vuln = self.rng.uniform(0.08, 0.16)
            frac_ped = 1.0 - (frac_veh + frac_vuln)

            p_veh = int(round(total_pop * frac_veh))
            p_vuln = int(round(total_pop * frac_vuln))
            p_ped = max(0, total_pop - (p_veh + p_vuln))

            bank_label = "South" if zy < 2200.0 else "North"
            zone = ZonePopulationDemand(
                zone_id=zone_id,
                name=f"Zone_{zone_id}_{bank_label}",
                x=float(zx),
                y=float(zy),
                lat=float(zlat),
                lon=float(zlon),
                access_node_id=access_nid,
                distance_to_access_m=access_dist,
                initial_p_veh=p_veh,
                initial_p_ped=p_ped,
                initial_p_vuln=p_vuln,
                p_veh=p_veh,
                p_ped=p_ped,
                p_vuln=p_vuln,
                panic_state=0.0
            )
            self.zones[zone_id] = zone

    def update_hazard_and_panic(
        self,
        hazard_engine: Any,
        dt_sec: float
    ) -> None:
        """
        Updates local hazard h_u(t), estimated time-to-impact T_impact(u),
        and Helbing et al. psychological escape panic dynamics psi_u(t):
          psi_u(t+dt) = min(1.0, psi_u(t) + dt * (w_haz * h_u(t) + (1 - w_haz) * (dwell / tau_panic)))
        """
        w_haz = self.assumptions.panic_hazard_weight
        tau_scale = self.assumptions.panic_wait_time_scale_sec

        for z in self.zones.values():
            h_local = hazard_engine.get_point_hazard(z.x, z.y)
            t_impact = hazard_engine.compute_time_to_impact(z.x, z.y)

            z.local_hazard = h_local
            z.time_to_impact_sec = t_impact
            z.dwell_time_sec += dt_sec

            # Stress rate increases steeply if hazard is high or time-to-impact is short (< 600s)
            urgency = 1.0 if t_impact < 300.0 else (1.0 / (1.0 + t_impact / 600.0))
            stress_rate = (w_haz * max(h_local, urgency) + (1.0 - w_haz) * (z.dwell_time_sec / tau_scale)) / 300.0

            z.panic_state = float(np.clip(z.panic_state + stress_rate * dt_sec, 0.0, 1.0))

    def get_aggregate_demand(self) -> Dict[str, Any]:
        """Returns total remaining, initial, and evacuated counts across tiers."""
        total_init = sum(z.total_initial_population for z in self.zones.values())
        rem_veh = sum(z.p_veh for z in self.zones.values())
        rem_ped = sum(z.p_ped for z in self.zones.values())
        rem_vuln = sum(z.p_vuln for z in self.zones.values())
        total_rem = rem_veh + rem_ped + rem_vuln

        total_surplus_seats = sum(z.calculate_surplus_seats(self.assumptions.avg_spare_seats_per_vehicle) for z in self.zones.values())
        avg_panic = float(np.mean([z.panic_state for z in self.zones.values()]))

        return {
            "total_zones": len(self.zones),
            "initial_population": total_init,
            "remaining_total": total_rem,
            "remaining_vehicular": rem_veh,
            "remaining_pedestrian": rem_ped,
            "remaining_vulnerable": rem_vuln,
            "evacuated_total": total_init - total_rem,
            "total_surplus_seats": total_surplus_seats,
            "average_panic_state": round(avg_panic, 3)
        }

    @property
    def aggregate_total_population(self) -> int:
        return sum(z.total_initial_population for z in self.zones.values())

    @property
    def aggregate_p_veh(self) -> int:
        return sum(z.initial_p_veh for z in self.zones.values())

    @property
    def aggregate_p_ped(self) -> int:
        return sum(z.initial_p_ped for z in self.zones.values())

    @property
    def aggregate_p_vuln(self) -> int:
        return sum(z.initial_p_vuln for z in self.zones.values())

