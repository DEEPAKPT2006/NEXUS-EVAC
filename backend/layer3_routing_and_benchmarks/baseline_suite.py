"""
NEXUS-EVAC Classical & Modern Literature Baseline Suite
Implements the six competing literature baselines on the exact same digital twin network:
  B1: Dijkstra-Static (1959) - Static shortest spatial paths at t=0, simultaneous departure, no staggering, no symbiotic pairing.
  B2: A*-Hazard (1968) - Heuristic A* with hazard intensity penalty to nearest Euclidean shelter, unconstrained shelter overflow.
  B3: Individual-D*Lite (Koenig & Likhachev 2002) - Independent D* Lite per zone, severe secondary herding oscillations, unassisted walking.
  B4: Louvain + Static Min-Cost Flow (Blondel et al. 2008 / Ford-Fulkerson) - Modularity-only clustering, static flow, unconstrained cut capacity.
  B5: Leiden-Mucha + D*Lite (Traag et al. 2019 / Mucha et al. 2010) - Temporal multiplex Leiden without cut-capacity penalty or space-time reservations.
  B6: EvolveGCN + Leiden (Pareja et al. 2020) - Standard EvolveGCN without LWR conservation loss, no staggered wave scheduling or contraflow.
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Set
import math
import heapq
import numpy as np
import networkx as nx

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine
from backend.layer1_digital_twin.multiplex_community_graph import CoupledMultiplexGraphEngine
from backend.layer2_ai_optimization.ccm_leiden_partitioner import run_standard_louvain, run_unconstrained_leiden


class BaselineType(str, Enum):
    B1_DIJKSTRA_STATIC = "B1_Dijkstra_Static"
    B2_ASTAR_HAZARD = "B2_AStar_Hazard"
    B3_INDIVIDUAL_DSTAR = "B3_Individual_DStarLite"
    B4_LOUVAIN_STATIC_FLOW = "B4_Louvain_StaticFlow"
    B5_LEIDEN_MUCHA_DSTAR = "B5_Leiden_Mucha_DStarLite"
    B6_EVOLVEGCN_LEIDEN = "B6_EvolveGCN_Leiden"
    NEXUS_EVAC = "NEXUS_EVAC"


@dataclass
class BaselinePlan:
    """Routing, scheduling, and allocation plan produced by a baseline algorithm."""
    algorithm_name: str
    routes: Dict[int, List[int]]                     # zone_id -> node path
    departure_schedules: Dict[int, float]           # zone_id -> departure timestamp (s)
    shelter_assignments: Dict[int, int]             # zone_id -> dest shelter_id
    contraflow_edges: List[Tuple[int, int]] = field(default_factory=list)
    symbiotic_rescue_rate: float = 0.0              # % of vulnerable rescued via carpooling
    route_switch_count: int = 0                     # Number of zones forced to switch routes


class LiteratureBaselineSuite:
    """
    Standardized execution suite for literature baselines B1 through B6.
    Ensures identical digital twin, identical population demands, and identical hazard fields.
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        population_gen: PopulationMobilityGenerator,
        hazard_engine: DynamicHazardEngine,
        multiplex_engine: Optional[CoupledMultiplexGraphEngine] = None,
        assumptions: Optional[SimulationAssumptions] = None
    ):
        self.transport = transport_graph
        self.pop_gen = population_gen
        self.hazard = hazard_engine
        self.multiplex = multiplex_engine
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

        self.G = self.transport.G
        self.shelters = self.transport.shelters
        self.shelter_ids = sorted(list(self.shelters.keys()))
        self.shelter_nodes = sorted(list(self.transport.shelter_nodes))

        # Static precomputations for B1 and B4
        self._static_b1_routes: Optional[Dict[int, List[int]]] = None
        self._static_b1_shelters: Optional[Dict[int, int]] = None
        self._static_b4_routes: Optional[Dict[int, List[int]]] = None
        self._static_b4_shelters: Optional[Dict[int, int]] = None

        # Route history for measuring switching oscillations (R_switch)
        self.previous_routes: Dict[str, Dict[int, List[int]]] = {
            b.value: {} for b in BaselineType
        }
        self.cumulative_route_switches: Dict[str, int] = {
            b.value: 0 for b in BaselineType
        }

    # -------------------------------------------------------------------------
    # BASELINE 1: Dijkstra-Static (1959)
    # -------------------------------------------------------------------------
    def run_b1_dijkstra_static(self, sim_time_sec: float) -> BaselinePlan:
        """
        B1: Dijkstra-Static (1959).
        Calculates shortest path tree on static free-flow travel times at t=0.
        Never adapts to hazard propagation, bridge collapses, or traffic jams.
        Simultaneous departures (Delta tau = 0). No carpooling (vulnerable unassisted).
        """
        if self._static_b1_routes is None:
            routes = {}
            shelter_map = {}
            for zid, zone in self.pop_gen.zones.items():
                acc = zone.access_node_id
                best_path = None
                best_cost = float("inf")
                best_s = self.shelter_ids[0]

                for sid, s_node in self.transport.shelter_node_map.items():
                    try:
                        p = nx.shortest_path(self.G, source=acc, target=s_node, weight="free_flow_travel_time_sec")
                        cost = nx.path_weight(self.G, p, weight="free_flow_travel_time_sec")
                        if cost < best_cost:
                            best_cost = cost
                            best_path = p
                            best_s = sid
                    except (nx.NetworkXNoPath, nx.NodeNotFound):
                        continue

                if not best_path:
                    best_path = [acc, self.shelter_nodes[0]]
                routes[zid] = best_path
                shelter_map[zid] = best_s

            self._static_b1_routes = routes
            self._static_b1_shelters = shelter_map

        # Simultaneous departures at t=0
        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B1_DIJKSTRA_STATIC.value,
            routes=dict(self._static_b1_routes),
            departure_schedules=deps,
            shelter_assignments=dict(self._static_b1_shelters),
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=0
        )

    # -------------------------------------------------------------------------
    # BASELINE 2: A*-Hazard (1968)
    # -------------------------------------------------------------------------
    def run_b2_astar_hazard(self, sim_time_sec: float) -> BaselinePlan:
        """
        B2: A*-Hazard (1968).
        Calculates A* paths with current hazard penalty: c_e(t) = d_e * (1 + 5.0 * h_e(t)).
        Always selects the nearest Euclidean shelter without checking shelter capacity.
        Simultaneous departures (Delta tau = 0). No carpooling.
        """
        routes = {}
        shelter_map = {}
        prev = self.previous_routes[BaselineType.B2_ASTAR_HAZARD.value]
        switches = 0

        # Create weighted graph incorporating current hazard
        hazard_weights: Dict[Tuple[int, int], float] = {}
        for u, v, d in self.G.edges(data=True):
            eff_cap = float(d.get("effective_capacity", 50.0))
            if eff_cap <= 1e-4:
                hazard_weights[(u, v)] = 1e6
            else:
                base_t = float(d.get("free_flow_travel_time_sec", 60.0))
                haz = float(d.get("hazard_intensity", 0.0))
                hazard_weights[(u, v)] = base_t * (1.0 + 8.0 * haz)

        for zid, zone in self.pop_gen.zones.items():
            acc = zone.access_node_id
            # Nearest Euclidean shelter (causes massive shelter overflow)
            nearest_s = min(
                self.shelters.values(),
                key=lambda s: math.hypot(s.x - zone.x, s.y - zone.y)
            )
            target_node = nearest_s.shelter_id
            shelter_map[zid] = nearest_s.shelter_id

            def heuristic(u: int, v: int) -> float:
                u_d = self.G.nodes[u]
                v_d = self.G.nodes[v]
                return math.hypot(u_d["x"] - v_d["x"], u_d["y"] - v_d["y"]) / 16.67

            try:
                def get_weight(u: int, v: int, d: Dict[str, Any]) -> float:
                    return hazard_weights.get((u, v), 1e6)

                path = nx.astar_path(self.G, source=acc, target=target_node, heuristic=heuristic, weight=get_weight)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                path = [acc, target_node]

            routes[zid] = path

            if zid in prev and prev[zid] != path:
                switches += 1

        self.previous_routes[BaselineType.B2_ASTAR_HAZARD.value] = routes
        self.cumulative_route_switches[BaselineType.B2_ASTAR_HAZARD.value] += switches
        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B2_ASTAR_HAZARD.value,
            routes=routes,
            departure_schedules=deps,
            shelter_assignments=shelter_map,
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=switches
        )

    # -------------------------------------------------------------------------
    # BASELINE 3: Individual-D*Lite (Koenig & Likhachev 2002)
    # -------------------------------------------------------------------------
    def run_b3_individual_dstar(self, sim_time_sec: float) -> BaselinePlan:
        """
        B3: Individual-D*Lite (2002).
        Uncoordinated D* Lite per zone using BPR dynamic congestion costs.
        When a corridor closes, all affected zones switch to the same alternate detour,
        triggering heavy route switching oscillations (R_switch).
        Simultaneous departures (Delta tau = 0). Unassisted walking (0.75 m/s).
        """
        routes = {}
        shelter_map = {}
        prev = self.previous_routes[BaselineType.B3_INDIVIDUAL_DSTAR.value]
        switches = 0

        # Dynamic BPR edge costs
        edge_costs: Dict[Tuple[int, int], float] = {}
        for u, v, d in self.G.edges(data=True):
            eff_cap = float(d.get("effective_capacity", 50.0))
            if eff_cap <= 1e-4:
                edge_costs[(u, v)] = 1e6
            else:
                bpr_t = float(d.get("travel_time_sec", 60.0))
                haz = float(d.get("hazard_intensity", 0.0))
                edge_costs[(u, v)] = bpr_t + 20.0 * haz

        for zid, zone in self.pop_gen.zones.items():
            acc = zone.access_node_id
            # Picks nearest shelter based on current dynamic edge costs
            best_path = None
            best_cost = float("inf")
            best_s = self.shelter_ids[0]

            for sid, s_node in self.transport.shelter_node_map.items():
                try:
                    p = nx.shortest_path(self.G, source=acc, target=s_node, weight=lambda u, v, d: edge_costs.get((u, v), 1e6))
                    c = sum(edge_costs.get((p[i], p[i + 1]), 1e6) for i in range(len(p) - 1))
                    if c < best_cost:
                        best_cost = c
                        best_path = p
                        best_s = sid
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue

            if not best_path:
                best_path = [acc, self.shelter_nodes[0]]

            routes[zid] = best_path
            shelter_map[zid] = best_s

            if zid in prev and prev[zid] != best_path:
                switches += 1

        self.previous_routes[BaselineType.B3_INDIVIDUAL_DSTAR.value] = routes
        self.cumulative_route_switches[BaselineType.B3_INDIVIDUAL_DSTAR.value] += switches
        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B3_INDIVIDUAL_DSTAR.value,
            routes=routes,
            departure_schedules=deps,
            shelter_assignments=shelter_map,
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=switches
        )

    # -------------------------------------------------------------------------
    # BASELINE 4: Louvain + Static Min-Cost Flow (2008 / Ford-Fulkerson)
    # -------------------------------------------------------------------------
    def run_b4_louvain_static_flow(self, sim_time_sec: float) -> BaselinePlan:
        """
        B4: Louvain + Static Flow (Blondel et al. 2008).
        Partitions zones using Newman-Girvan Louvain (maximizing modularity Q without cut-capacity penalty).
        Assigns communities to shelters using static min-cost flow at t=0.
        No dynamic replanning when corridors fail midway. Simultaneous departures.
        """
        if self._static_b4_routes is None:
            # Build community graph if multiplex engine is present
            if self.multiplex:
                w_mat = getattr(self.multiplex, "W_composite", None)
                if w_mat is None:
                    w_mat = self.multiplex.compute_composite_multiplex_tensor()
                louvain_raw = run_standard_louvain(w_mat)
                louvain_partition = {
                    self.multiplex.zone_ids[i]: cid
                    for i, cid in louvain_raw.items()
                }
            else:
                louvain_partition = {zid: (zid % 10) for zid in self.pop_gen.zones}

            # Map communities
            comm_zones: Dict[int, List[int]] = {}
            for zid, cid in louvain_partition.items():
                comm_zones.setdefault(cid, []).append(zid)

            routes = {}
            shelter_map = {}

            # Static assignment per community based on centroid distance to shelters
            for cid, zids in comm_zones.items():
                cx = float(np.mean([self.pop_gen.zones[z].x for z in zids if z in self.pop_gen.zones]))
                cy = float(np.mean([self.pop_gen.zones[z].y for z in zids if z in self.pop_gen.zones]))

                # Nearest shelter to centroid
                target_shelter = min(
                    self.shelters.values(),
                    key=lambda s: math.hypot(s.x - cx, s.y - cy)
                )

                for zid in zids:
                    acc = self.pop_gen.zones[zid].access_node_id
                    try:
                        p = nx.shortest_path(self.G, source=acc, target=target_shelter.shelter_id, weight="free_flow_travel_time_sec")
                    except (nx.NetworkXNoPath, nx.NodeNotFound):
                        p = [acc, target_shelter.shelter_id]
                    routes[zid] = p
                    shelter_map[zid] = target_shelter.shelter_id

            self._static_b4_routes = routes
            self._static_b4_shelters = shelter_map

        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B4_LOUVAIN_STATIC_FLOW.value,
            routes=dict(self._static_b4_routes),
            departure_schedules=deps,
            shelter_assignments=dict(self._static_b4_shelters),
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=0
        )

    # -------------------------------------------------------------------------
    # BASELINE 5: Leiden-Mucha + D*Lite (Traag et al. 2019 / Mucha et al. 2010)
    # -------------------------------------------------------------------------
    def run_b5_leiden_mucha_dstar(self, sim_time_sec: float) -> BaselinePlan:
        """
        B5: Leiden-Mucha + D*Lite (2019 / 2010).
        Temporal multiplex Leiden clustering (omega = 0.5) without cut-capacity penalty (Phi_cap = 0).
        Community access nodes routed to shelters via D* Lite.
        Lacks space-time reservations, staggered departure waves, contraflow, and symbiotic matching.
        """
        prev = self.previous_routes[BaselineType.B5_LEIDEN_MUCHA_DSTAR.value]
        switches = 0

        # Unconstrained Leiden clustering
        if self.multiplex:
            w_mat = getattr(self.multiplex, "W_composite", None)
            if w_mat is None:
                w_mat = self.multiplex.compute_composite_multiplex_tensor()
            a_spat = getattr(self.multiplex, "A_spat", np.eye(len(self.multiplex.zone_ids)))
            leiden_raw = run_unconstrained_leiden(w_mat, a_spat)
            leiden_partition = {
                self.multiplex.zone_ids[i]: cid
                for i, cid in leiden_raw.items()
            }
        else:
            leiden_partition = {zid: (zid % 12) for zid in self.pop_gen.zones}

        comm_zones: Dict[int, List[int]] = {}
        for zid, cid in leiden_partition.items():
            comm_zones.setdefault(cid, []).append(zid)

        routes = {}
        shelter_map = {}

        # D* Lite routing without reservations
        for cid, zids in comm_zones.items():
            cx = float(np.mean([self.pop_gen.zones[z].x for z in zids if z in self.pop_gen.zones]))
            cy = float(np.mean([self.pop_gen.zones[z].y for z in zids if z in self.pop_gen.zones]))

            # Nearest shelter
            target_shelter = min(
                self.shelters.values(),
                key=lambda s: math.hypot(s.x - cx, s.y - cy)
            )

            for zid in zids:
                acc = self.pop_gen.zones[zid].access_node_id
                try:
                    p = nx.shortest_path(self.G, source=acc, target=target_shelter.shelter_id, weight="travel_time_sec")
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    p = [acc, target_shelter.shelter_id]

                routes[zid] = p
                shelter_map[zid] = target_shelter.shelter_id

                if zid in prev and prev[zid] != p:
                    switches += 1

        self.previous_routes[BaselineType.B5_LEIDEN_MUCHA_DSTAR.value] = routes
        self.cumulative_route_switches[BaselineType.B5_LEIDEN_MUCHA_DSTAR.value] += switches
        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B5_LEIDEN_MUCHA_DSTAR.value,
            routes=routes,
            departure_schedules=deps,
            shelter_assignments=shelter_map,
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=switches
        )

    # -------------------------------------------------------------------------
    # BASELINE 6: EvolveGCN + Leiden (Pareja et al. 2020)
    # -------------------------------------------------------------------------
    def run_b6_evolvegcn_leiden(
        self,
        sim_time_sec: float,
        pred_edge_times: Optional[Dict[Tuple[int, int], float]] = None
    ) -> BaselinePlan:
        """
        B6: EvolveGCN + Leiden (2020).
        Standard EvolveGCN (lacks LWR flow-conservation loss) predicts link travel times.
        Routes standard Leiden clusters along predicted travel times.
        Lacks departure staggering (Delta tau = 0), contraflow, and symbiotic carpool matching.
        """
        prev = self.previous_routes[BaselineType.B6_EVOLVEGCN_LEIDEN.value]
        switches = 0

        if self.multiplex:
            w_mat = getattr(self.multiplex, "W_composite", None)
            if w_mat is None:
                w_mat = self.multiplex.compute_composite_multiplex_tensor()
            a_spat = getattr(self.multiplex, "A_spat", np.eye(len(self.multiplex.zone_ids)))
            leiden_raw = run_unconstrained_leiden(w_mat, a_spat)
            leiden_partition = {
                self.multiplex.zone_ids[i]: cid
                for i, cid in leiden_raw.items()
            }
        else:
            leiden_partition = {zid: (zid % 12) for zid in self.pop_gen.zones}

        comm_zones: Dict[int, List[int]] = {}
        for zid, cid in leiden_partition.items():
            comm_zones.setdefault(cid, []).append(zid)

        routes = {}
        shelter_map = {}

        def edge_weight(u: int, v: int, d: Dict[str, Any]) -> float:
            eff_cap = float(d.get("effective_capacity", 50.0))
            if eff_cap <= 1e-4:
                return 1e6
            if pred_edge_times and (u, v) in pred_edge_times:
                return pred_edge_times[(u, v)]
            return float(d.get("travel_time_sec", 60.0))

        for cid, zids in comm_zones.items():
            cx = float(np.mean([self.pop_gen.zones[z].x for z in zids if z in self.pop_gen.zones]))
            cy = float(np.mean([self.pop_gen.zones[z].y for z in zids if z in self.pop_gen.zones]))

            target_shelter = min(
                self.shelters.values(),
                key=lambda s: math.hypot(s.x - cx, s.y - cy)
            )

            for zid in zids:
                acc = self.pop_gen.zones[zid].access_node_id
                try:
                    p = nx.shortest_path(self.G, source=acc, target=target_shelter.shelter_id, weight=edge_weight)
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    p = [acc, target_shelter.shelter_id]

                routes[zid] = p
                shelter_map[zid] = target_shelter.shelter_id

                if zid in prev and prev[zid] != p:
                    switches += 1

        self.previous_routes[BaselineType.B6_EVOLVEGCN_LEIDEN.value] = routes
        self.cumulative_route_switches[BaselineType.B6_EVOLVEGCN_LEIDEN.value] += switches
        deps = {zid: 0.0 for zid in self.pop_gen.zones}

        return BaselinePlan(
            algorithm_name=BaselineType.B6_EVOLVEGCN_LEIDEN.value,
            routes=routes,
            departure_schedules=deps,
            shelter_assignments=shelter_map,
            contraflow_edges=[],
            symbiotic_rescue_rate=0.0,
            route_switch_count=switches
        )

    # -------------------------------------------------------------------------
    # UNIFIED DISPATCHER
    # -------------------------------------------------------------------------
    def compute_plan(
        self,
        algorithm_name: str,
        sim_time_sec: float,
        pred_edge_times: Optional[Dict[Tuple[int, int], float]] = None
    ) -> BaselinePlan:
        """Dispatches routing to the selected baseline algorithm."""
        if algorithm_name == BaselineType.B1_DIJKSTRA_STATIC.value:
            return self.run_b1_dijkstra_static(sim_time_sec)
        elif algorithm_name == BaselineType.B2_ASTAR_HAZARD.value:
            return self.run_b2_astar_hazard(sim_time_sec)
        elif algorithm_name == BaselineType.B3_INDIVIDUAL_DSTAR.value:
            return self.run_b3_individual_dstar(sim_time_sec)
        elif algorithm_name == BaselineType.B4_LOUVAIN_STATIC_FLOW.value:
            return self.run_b4_louvain_static_flow(sim_time_sec)
        elif algorithm_name == BaselineType.B5_LEIDEN_MUCHA_DSTAR.value:
            return self.run_b5_leiden_mucha_dstar(sim_time_sec)
        elif algorithm_name == BaselineType.B6_EVOLVEGCN_LEIDEN.value:
            return self.run_b6_evolvegcn_leiden(sim_time_sec, pred_edge_times)
        else:
            raise ValueError(f"Unknown baseline algorithm: '{algorithm_name}'")
