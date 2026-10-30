"""
NEXUS-EVAC Capacity-Reserved Community D* Lite & Staggered Wave Scheduler
Upgrades Koenig & Likhachev D* Lite incremental path replanning to operate on cohesive community
flow capsules with Space-Time Corridor Reservations, Helbing panic-bounded departure staggering,
Hoogendoorn walking kinematics, and dynamic contraflow activation.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Set
import heapq
import math
import numpy as np
import networkx as nx

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator


class PriorityQueue:
    """Indexed priority queue with key updates for D* Lite."""

    def __init__(self):
        self.heap: List[Tuple[Tuple[float, float], int]] = []
        self.entry_finder: Dict[int, Tuple[Tuple[float, float], int]] = {}
        self.REMOVED = -99999999

    def insert(self, vertex: int, priority: Tuple[float, float]) -> None:
        if vertex in self.entry_finder:
            self.remove(vertex)
        entry = (priority, vertex)
        self.entry_finder[vertex] = entry
        heapq.heappush(self.heap, entry)

    def remove(self, vertex: int) -> None:
        entry = self.entry_finder.pop(vertex, None)
        if entry is not None:
            # Mark entry as removed
            idx = self.heap.index(entry) if entry in self.heap else -1
            # Instead of index lookup which is O(N), replace entry in dict and lazily drop on pop
            # In entry_finder, it's already removed

    def top_key(self) -> Tuple[float, float]:
        while self.heap:
            priority, vertex = self.heap[0]
            if vertex in self.entry_finder and self.entry_finder[vertex] == (priority, vertex):
                return priority
            heapq.heappop(self.heap)
        return (float("inf"), float("inf"))

    def pop(self) -> Optional[int]:
        while self.heap:
            priority, vertex = heapq.heappop(self.heap)
            if vertex in self.entry_finder and self.entry_finder[vertex] == (priority, vertex):
                del self.entry_finder[vertex]
                return vertex
        return None

    def contains(self, vertex: int) -> bool:
        return vertex in self.entry_finder

    def is_empty(self) -> bool:
        return len(self.entry_finder) == 0


class CommunityDStarLiteInstance:
    """
    Backward Incremental D* Lite search tree rooted at goal shelter s_k toward origin v_origin.
    Enforces Koenig & Likhachev (2002) invariant with predicted travel times and space-time reservation costs.
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        origin_node: int,
        goal_shelter: int,
        community_id: int,
        assumptions: Optional[SimulationAssumptions] = None
    ):
        self.transport = transport_graph
        self.origin = origin_node
        self.goal = goal_shelter
        self.community_id = community_id
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

        self.G = self.transport.G
        self.nodes = list(self.G.nodes())

        # g and rhs maps
        self.g: Dict[int, float] = {u: float("inf") for u in self.nodes}
        self.rhs: Dict[int, float] = {u: float("inf") for u in self.nodes}
        self.rhs[self.goal] = 0.0

        self.km: float = 0.0
        self.last_origin: int = self.origin

        # Priority queue U
        self.U = PriorityQueue()
        self.U.insert(self.goal, self.calculate_key(self.goal))

        # Dynamic edge costs c(u, v)
        self.edge_costs: Dict[Tuple[int, int], float] = {}
        self._initialize_edge_costs()

        # Initial path extraction
        self.current_path: List[int] = []
        self.compute_shortest_path()

    def _initialize_edge_costs(self) -> None:
        """Initializes baseline edge traversal costs."""
        for u, v, d in self.G.edges(data=True):
            eff_cap = float(d.get("effective_capacity", 50.0))
            if eff_cap <= 1e-4:
                self.edge_costs[(u, v)] = 1e6
            else:
                self.edge_costs[(u, v)] = float(d.get("travel_time_sec", 60.0))

    def heuristic(self, u: int, v: int) -> float:
        """Consistent Euclidean heuristic / free-flow speed."""
        u_d = self.G.nodes[u]
        v_d = self.G.nodes[v]
        dist = math.hypot(u_d["x"] - v_d["x"], u_d["y"] - v_d["y"])
        # Free flow speed ~ 16.67 m/s (60 km/h)
        return dist / 16.67

    def calculate_key(self, u: int) -> Tuple[float, float]:
        """Lexicographical key k(u) = [k_1(u), k_2(u)]."""
        min_g_rhs = min(self.g[u], self.rhs[u])
        k1 = min_g_rhs + self.heuristic(self.origin, u) + self.km
        k2 = min_g_rhs
        return (k1, k2)

    def update_vertex(self, u: int) -> None:
        """Updates rhs(u) and priority queue membership."""
        if u != self.goal:
            min_rhs = float("inf")
            for succ in self.G.successors(u):
                cost = self.edge_costs.get((u, succ), 1e6)
                val = cost + self.g.get(succ, float("inf"))
                if val < min_rhs:
                    min_rhs = val
            self.rhs[u] = min_rhs

        if self.U.contains(u):
            self.U.remove(u)

        if self.g[u] != self.rhs[u]:
            self.U.insert(u, self.calculate_key(u))

    def compute_shortest_path(self, max_expansions: int = 2500) -> None:
        """Koenig & Likhachev D* Lite expansion loop."""
        expansions = 0
        while not self.U.is_empty() and expansions < max_expansions:
            expansions += 1
            top_k = self.U.top_key()
            origin_k = self.calculate_key(self.origin)

            if top_k >= origin_k and self.rhs[self.origin] == self.g[self.origin]:
                break

            u = self.U.pop()
            if u is None:
                break

            k_old = top_k
            k_new = self.calculate_key(u)

            if k_old < k_new:
                self.U.insert(u, k_new)
            elif self.g[u] > self.rhs[u]:
                self.g[u] = self.rhs[u]
                for pred in self.G.predecessors(u):
                    self.update_vertex(pred)
            else:
                self.g[u] = float("inf")
                self.update_vertex(u)
                for pred in self.G.predecessors(u):
                    self.update_vertex(pred)

        # Extract path from origin to goal
        self._reconstruct_path()

    def _reconstruct_path(self) -> None:
        """Extracts greedy path along minimum (cost + g(succ))."""
        path = [self.origin]
        curr = self.origin
        visited = {curr}

        while curr != self.goal and len(path) < 100:
            best_succ = None
            min_val = float("inf")

            for succ in self.G.successors(curr):
                cost = self.edge_costs.get((curr, succ), 1e6)
                if cost >= 1e5:
                    continue
                val = cost + self.g.get(succ, float("inf"))
                if val < min_val:
                    min_val = val
                    best_succ = succ

            if best_succ is None or best_succ in visited or min_val >= 1e5:
                # No valid path found
                break

            path.append(best_succ)
            visited.add(best_succ)
            curr = best_succ

        self.current_path = path if (path and path[-1] == self.goal) else []

    def update_edge_costs(self, changed_costs: Dict[Tuple[int, int], float]) -> None:
        """
        Incremental update: adjusts edge costs and updates priority queue.
        km += heuristic(last_origin, origin)
        """
        if not changed_costs:
            return

        self.km += self.heuristic(self.last_origin, self.origin)
        self.last_origin = self.origin

        for (u, v), new_cost in changed_costs.items():
            self.edge_costs[(u, v)] = new_cost
            self.update_vertex(u)

        self.compute_shortest_path()


@dataclass
class CommunityRouteSchedule:
    """Scheduled routing and departure directive for a community K_k."""
    community_id: int
    primary_corridor: List[int]
    secondary_corridor: List[int]
    pedestrian_corridor: List[int]
    departure_delay_sec: float     # Delta tau_k (staggered offset)
    flow_split_primary_ratio: float
    contraflow_activated_edges: List[Tuple[int, int]]
    estimated_arrival_sec: float
    panic_at_departure: float
    risk_priority: float


class SpaceTimeReservationScheduler:
    """
    Space-Time Corridor Reservation Table & Staggered Wave Scheduler.
    Manages reserved flows per edge per time bin, activates dynamic contraflow,
    staggers departure waves bounded by Helbing panic thresholds, and splits multi-corridor flow.
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        assumptions: Optional[SimulationAssumptions] = None,
        time_horizon_sec: float = 3600.0,
        time_bin_sec: float = 60.0,
        horizon_sec: Optional[float] = None,
        dt_bin_sec: Optional[float] = None
    ):
        self.transport = transport_graph
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.horizon = horizon_sec if horizon_sec is not None else time_horizon_sec
        self.dt_bin = dt_bin_sec if dt_bin_sec is not None else time_bin_sec
        self.num_bins = int(self.horizon / self.dt_bin) + 1

        # Reservation table: (u, v) -> array of reserved volume (veh/min) per time bin
        self.reservation_table: Dict[Tuple[int, int], np.ndarray] = {
            (u, v): np.zeros(self.num_bins, dtype=np.float32)
            for u, v in self.transport.G.edges()
        }

        # Active community D* Lite instances
        self.dstar_instances: Dict[int, CommunityDStarLiteInstance] = {}

    def compute_composite_risk_priority(
        self,
        community: Dict[str, Any],
        pop_gen: PopulationMobilityGenerator,
        sim_time_sec: float
    ) -> float:
        """
        Priority(K_k) = 0.45 * h_bar(K_k, t) + 0.35 * (P_vuln / (Pop + 1)) + 0.20 * psi_bar(K_k, t)
        """
        zones = community.get("zones", [])
        if not zones:
            return 0.0

        hazards = [pop_gen.zones[z].local_hazard for z in zones if z in pop_gen.zones]
        panics = [pop_gen.zones[z].panic_state for z in zones if z in pop_gen.zones]
        vulns = sum(pop_gen.zones[z].p_vuln for z in zones if z in pop_gen.zones)
        total_pop = sum(pop_gen.zones[z].total_remaining_population for z in zones if z in pop_gen.zones)

        h_bar = float(np.mean(hazards)) if hazards else 0.0
        psi_bar = float(np.mean(panics)) if panics else 0.0
        vuln_ratio = vulns / max(1.0, float(total_pop + 1))

        return float(0.45 * h_bar + 0.35 * vuln_ratio + 0.20 * psi_bar)

    def plan_staggered_community_routes(
        self,
        communities: List[Dict[str, Any]],
        shelter_assignments: Dict[int, Dict[str, Any]],
        pop_gen: PopulationMobilityGenerator,
        predicted_edge_times: Optional[Dict[Tuple[int, int], float]] = None,
        sim_time_sec: float = 0.0
    ) -> Dict[int, CommunityRouteSchedule]:
        """
        Main scheduling loop:
          1. Rank communities by Composite Risk Priority
          2. In priority order, extract D* Lite primary and pedestrian paths
          3. Check Space-Time Corridor Reservation Table
          4. Execute Action A (Contraflow), Action B (Staggering), or Action C (Multi-corridor split)
          5. Commit reservations to table
        """
        G = self.transport.G
        schedules = {}

        # 1. Rank communities by Risk Priority
        ranked_communities = sorted(
            communities,
            key=lambda c: self.compute_composite_risk_priority(c, pop_gen, sim_time_sec),
            reverse=True
        )

        for comm in ranked_communities:
            cid = comm["community_id"]
            access_node = comm["access_node_id"]
            pop_veh = comm.get("p_veh", 100)
            pop_vuln = comm.get("p_vuln", 20)
            pop_ped = comm.get("p_ped", 40)
            total_pop = pop_veh + pop_vuln + pop_ped

            # Number of private vehicles (~2.5 persons/veh)
            num_vehicles = max(10.0, float(pop_veh + pop_vuln) / 2.5)

            dest_shelter = shelter_assignments.get(cid, {}).get("primary_shelter_id", 8000)
            risk_priority = self.compute_composite_risk_priority(comm, pop_gen, sim_time_sec)

            # Get or create D* Lite instance
            if cid not in self.dstar_instances:
                self.dstar_instances[cid] = CommunityDStarLiteInstance(
                    transport_graph=self.transport,
                    origin_node=access_node,
                    goal_shelter=dest_shelter,
                    community_id=cid,
                    assumptions=self.assumptions
                )
            dstar = self.dstar_instances[cid]

            # Update D* Lite with latest predicted travel times & reservations
            cost_updates = {}
            for u, v in G.edges():
                eff_cap = float(G[u][v].get("effective_capacity", 50.0))
                if eff_cap <= 1e-4:
                    cost_updates[(u, v)] = 1e6
                else:
                    pred_t = predicted_edge_times.get((u, v), G[u][v].get("travel_time_sec", 60.0)) if predicted_edge_times else G[u][v].get("travel_time_sec", 60.0)
                    haz = float(G[u][v].get("hazard_intensity", 0.0))
                    # Congestion penalty from current reservations
                    res_flow = float(self.reservation_table[(u, v)][0])
                    res_penalty = 1.0 + 0.5 * (res_flow / (eff_cap + 1e-3))
                    haz_penalty = 5.0 * (haz / (1.0 - min(0.95, haz) + 1e-3))
                    cost_updates[(u, v)] = pred_t * res_penalty + haz_penalty

            dstar.update_edge_costs(cost_updates)
            primary_path = list(dstar.current_path)

            if not primary_path or len(primary_path) < 2:
                # Fallback to shortest path avoiding blocked edges
                try:
                    primary_path = nx.shortest_path(G, source=access_node, target=dest_shelter, weight="travel_time_sec")
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    primary_path = [access_node, dest_shelter]

            # Extract walkable pedestrian corridor (Hoogendoorn walking speed = 1.34 m/s)
            ped_path = self._extract_pedestrian_path(access_node, dest_shelter)

            # 2. Check Space-Time Reservations along Primary Corridor
            contraflow_activated = []
            stagger_hold_sec = 0.0
            split_ratio = 1.0
            secondary_path = []

            # Calculate edge traversal windows along primary corridor
            path_edges = [(primary_path[i], primary_path[i + 1]) for i in range(len(primary_path) - 1)]

            # Check for bottleneck congestion
            cumulative_travel_time = 0.0
            bottleneck_detected = False
            bottleneck_edge = None

            for u, v in path_edges:
                edge_data = G.get_edge_data(u, v, default={})
                eff_cap = float(edge_data.get("effective_capacity", 50.0))
                edge_t = float(edge_data.get("travel_time_sec", 60.0))

                start_bin = int(min(self.num_bins - 1, (sim_time_sec + cumulative_travel_time) / self.dt_bin))
                duration_bins = max(1, int(math.ceil((num_vehicles / max(1.0, eff_cap)) / (self.dt_bin / 60.0))))
                end_bin = min(self.num_bins, start_bin + duration_bins)

                # Check reserved flow in this window
                window_flow = self.reservation_table[(u, v)][start_bin:end_bin]
                max_current_res = float(np.max(window_flow)) if len(window_flow) > 0 else 0.0

                if max_current_res + num_vehicles > 0.90 * eff_cap and eff_cap > 1e-4:
                    bottleneck_detected = True
                    bottleneck_edge = (u, v)
                    break

                cumulative_travel_time += edge_t

            # 3. Decision Tree: Actions A, B, C
            if bottleneck_detected and bottleneck_edge:
                u_b, v_b = bottleneck_edge
                b_data = G[u_b][v_b]

                # ACTION A: Dynamic Contraflow Activation
                if b_data.get("contraflow_eligible", False) and not b_data.get("contraflow_active", 0):
                    self.transport.activate_contraflow(u_b, v_b)
                    contraflow_activated.append((u_b, v_b))
                    # Capacity boosted by +65%
                    boosted_cap = G[u_b][v_b]["effective_capacity"]
                    # Re-check if contraflow resolved the bottleneck
                    if max_current_res + num_vehicles <= 0.90 * boosted_cap:
                        bottleneck_detected = False

                # If still congested:
                if bottleneck_detected:
                    # ACTION B: Staggered Departure Hold (Delta tau_k) bounded by Helbing panic threshold
                    # Panic constraint: psi(t + Delta tau) <= 0.80
                    avg_panic = float(np.mean([pop_gen.zones[z].panic_state for z in comm["zones"] if z in pop_gen.zones]))
                    avg_haz = float(np.mean([pop_gen.zones[z].local_hazard for z in comm["zones"] if z in pop_gen.zones]))

                    # Max safe delay before panic exceeds 0.80
                    alpha_psi = 0.001
                    max_safe_hold_sec = max(0.0, (0.80 - avg_panic) / max(1e-4, alpha_psi * (avg_haz + 0.1)))

                    # Needed hold: shift by 2-5 minutes
                    needed_hold_sec = 180.0

                    if needed_hold_sec <= max_safe_hold_sec:
                        stagger_hold_sec = needed_hold_sec
                    else:
                        # ACTION C: Multi-Corridor Flow Split
                        # Holding would cause panic; split traffic across secondary corridor
                        stagger_hold_sec = min(60.0, max_safe_hold_sec)
                        split_ratio = 0.60  # 60% primary, 40% secondary

                        # Extract secondary path avoiding bottleneck_edge
                        # Temporarily spike bottleneck edge cost in D* Lite
                        dstar.update_edge_costs({bottleneck_edge: 1e5})
                        secondary_path = list(dstar.current_path)
                        # Restore cost
                        dstar.update_edge_costs({bottleneck_edge: cost_updates.get(bottleneck_edge, 60.0)})

            # 4. Commit Space-Time Flow Reservations
            self._commit_path_reservations(
                path=primary_path,
                flow_rate_vpmin=num_vehicles * split_ratio,
                start_offset_sec=stagger_hold_sec,
                sim_time_sec=sim_time_sec
            )
            if secondary_path and split_ratio < 1.0:
                self._commit_path_reservations(
                    path=secondary_path,
                    flow_rate_vpmin=num_vehicles * (1.0 - split_ratio),
                    start_offset_sec=stagger_hold_sec,
                    sim_time_sec=sim_time_sec
                )

            # Total estimated trip time
            est_trip_time = cumulative_travel_time + stagger_hold_sec

            schedules[cid] = CommunityRouteSchedule(
                community_id=cid,
                primary_corridor=primary_path,
                secondary_corridor=secondary_path,
                pedestrian_corridor=ped_path,
                departure_delay_sec=round(stagger_hold_sec, 1),
                flow_split_primary_ratio=round(split_ratio, 2),
                contraflow_activated_edges=contraflow_activated,
                estimated_arrival_sec=round(sim_time_sec + est_trip_time, 1),
                panic_at_departure=round(avg_panic if "avg_panic" in locals() else 0.0, 3),
                risk_priority=round(risk_priority, 3)
            )

        return schedules

    def _extract_pedestrian_path(self, origin: int, destination: int) -> List[int]:
        """Finds shortest walkable path using Hoogendoorn pedestrian walking speeds."""
        G = self.transport.G
        if not G.has_node(origin) or not G.has_node(destination):
            return [origin, destination]

        try:
            # Walk network weight: length / 1.34 m/s
            walk_edges = [
                (u, v) for u, v, d in G.edges(data=True)
                if d.get("effective_capacity", 0.0) > 1e-4 and d.get("mode") in ["ped", "mixed"]
            ]
            subG = G.edge_subgraph(walk_edges)
            return nx.shortest_path(subG, source=origin, target=destination, weight="length_m")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return [origin, destination]

    def _commit_path_reservations(
        self,
        path: List[int],
        flow_rate_vpmin: float,
        start_offset_sec: float,
        sim_time_sec: float
    ) -> None:
        """Commits flow into reservation table."""
        G = self.transport.G
        cur_t = sim_time_sec + start_offset_sec

        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            if not G.has_edge(u, v):
                continue

            edge_t = float(G[u][v].get("travel_time_sec", 60.0))
            bin_idx = int(min(self.num_bins - 1, cur_t / self.dt_bin))
            self.reservation_table[(u, v)][bin_idx] += flow_rate_vpmin
            cur_t += edge_t

    def schedule_all_communities(
        self,
        communities: List[Dict[str, Any]],
        shelter_assignments: Dict[int, Dict[str, Any]],
        pop_gen: PopulationMobilityGenerator,
        sim_time_sec: float = 0.0,
        predicted_edge_times: Optional[Dict[Tuple[int, int], float]] = None
    ) -> Dict[int, CommunityRouteSchedule]:
        """Convenience alias for plan_staggered_community_routes."""
        return self.plan_staggered_community_routes(
            communities=communities,
            shelter_assignments=shelter_assignments,
            pop_gen=pop_gen,
            predicted_edge_times=predicted_edge_times,
            sim_time_sec=sim_time_sec
        )