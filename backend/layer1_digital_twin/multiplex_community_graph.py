"""
NEXUS-EVAC Coupled Multiplex Community Graph Engine
Constructs and maintains the 4-layer multiplex community graph G_C(t)
and inter-layer coupling structure E_TC(t) with minimum s-t cut capacity calculations.
"""

from typing import List, Dict, Tuple, Optional, Any, Set
import math
import numpy as np
import networkx as nx
from scipy.spatial import distance_matrix

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator, ZonePopulationDemand


class CoupledMultiplexGraphEngine:
    """
    Bi-Level Coupled Graph Engine:
      - Transportation Graph: G_T(t) = (V_T, E_T(t), W_T(t))
      - 4-Layer Evacuation-Community Multiplex: G_C(t) = (V_C, E_C^(1), E_C^(2)(t), E_C^(3)(t), E_C^(4)(t))
      - Inter-Layer Coupling: E_TC(t) binding micro-zones u in V_C to access nodes in V_T
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        population_gen: PopulationMobilityGenerator,
        assumptions: Optional[SimulationAssumptions] = None
    ):
        self.transport = transport_graph
        self.pop_gen = population_gen
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

        self.zones: Dict[int, ZonePopulationDemand] = self.pop_gen.zones
        self.zone_ids: List[int] = sorted(list(self.zones.keys()))
        self.zone_idx_map: Dict[int, int] = {zid: idx for idx, zid in enumerate(self.zone_ids)}
        self.num_zones: int = len(self.zone_ids)

        # 4 Multiplex Adjacency Matrices (N x N)
        self.A_spat: np.ndarray = np.zeros((self.num_zones, self.num_zones), dtype=np.float64)
        self.A_haz: np.ndarray = np.zeros((self.num_zones, self.num_zones), dtype=np.float64)
        self.A_mob: np.ndarray = np.zeros((self.num_zones, self.num_zones), dtype=np.float64)
        self.A_route: np.ndarray = np.zeros((self.num_zones, self.num_zones), dtype=np.float64)
        self.W_composite: np.ndarray = np.zeros((self.num_zones, self.num_zones), dtype=np.float64)

        # Cache of shortest escape routes per zone
        self.zone_escape_trees: Dict[int, Set[Tuple[int, int]]] = {}

        # Build Layer 1 (Static Spatial Adjacency)
        self._build_spatial_layer()

    def _build_spatial_layer(self) -> None:
        """
        Layer 1 — Spatial Adjacency Matrix A^spat in R^(|V_C| x |V_C|):
          A_uv^spat = exp( - d_euclid(u,v)^2 / (2 * sigma_d^2) ) * I(d_euclid(u,v) <= r_max) * I(NoBarrier(u,v))
        River barrier spans Y in [1800, 2300]; zones on opposite banks cannot directly connect.
        """
        coords = np.array([[self.zones[zid].x, self.zones[zid].y] for zid in self.zone_ids])
        dists = distance_matrix(coords, coords)

        sigma_d = self.assumptions.spatial_sigma_m
        r_max = self.assumptions.spatial_max_radius_m

        gaussian_weights = np.exp(- (dists ** 2) / (2.0 * (sigma_d ** 2)))
        distance_mask = (dists <= r_max)

        # Barrier constraint: check if segment crosses river (Y=1800 to Y=2300)
        # That is, u and v are on opposite banks
        y_coords = coords[:, 1]
        south_mask = (y_coords < 2000.0)
        north_mask = (y_coords > 2200.0)

        # NoBarrier(u, v) is False if one is south and one is north
        cross_bank_mask = np.outer(south_mask, north_mask) | np.outer(north_mask, south_mask)
        no_barrier_mask = ~cross_bank_mask

        self.A_spat = gaussian_weights * distance_mask * no_barrier_mask
        np.fill_diagonal(self.A_spat, 0.0)

    def update_hazard_layer(self) -> None:
        """
        Layer 2 — Shared Hazard Exposure & Urgency Matrix A^haz(t):
          A_uv^haz(t) = sqrt(h_u(t) * h_v(t)) * exp( - |T_impact(u) - T_impact(v)| / sigma_h )
        """
        h_vec = np.array([self.zones[zid].local_hazard for zid in self.zone_ids], dtype=np.float64)
        t_vec = np.array([self.zones[zid].time_to_impact_sec for zid in self.zone_ids], dtype=np.float64)

        # Geometric mean of hazards
        H_geom = np.sqrt(np.outer(h_vec, h_vec))

        # Absolute temporal difference
        T_diff = np.abs(np.subtract.outer(t_vec, t_vec))
        sigma_h = self.assumptions.hazard_sigma_sec

        T_decay = np.exp(- T_diff / sigma_h)

        self.A_haz = H_geom * T_decay
        np.fill_diagonal(self.A_haz, 0.0)

    def update_mobility_layer(self) -> None:
        """
        Layer 3 — Symbiotic Mobility Compatibility Matrix A^mob(t):
          A_uv^mob(t) = 0.5 * [ <P_u(t), P_v(t)> / ( ||P_u(t)|| * ||P_v(t)|| + eps ) ]
                      + 0.5 * [ (min(S_u^surplus, P_v^vuln) + min(S_v^surplus, P_u^vuln)) / (P_u^vuln + P_v^vuln + 1) ]
        """
        eps = 1e-6
        N = self.num_zones

        # P matrix (N x 3)
        P_mat = np.array([self.zones[zid].population_vector() for zid in self.zone_ids], dtype=np.float64)
        norms = np.linalg.norm(P_mat, axis=1, keepdims=True)

        # Cosine similarity (N x N)
        dots = np.dot(P_mat, P_mat.T)
        norm_outer = np.dot(norms, norms.T)
        cos_sim = dots / (norm_outer + eps)

        # Surplus seats vector S and Vulnerable vector P_vuln
        kappa = self.assumptions.avg_spare_seats_per_vehicle
        S_vec = np.array([self.zones[zid].calculate_surplus_seats(kappa) for zid in self.zone_ids], dtype=np.float64)
        V_vec = np.array([self.zones[zid].p_vuln for zid in self.zone_ids], dtype=np.float64)

        # Vectorized rescue affinity: min(S_u, V_v) + min(S_v, V_u)
        # S_u broadcasted against V_v
        S_u_grid = np.repeat(S_vec[:, np.newaxis], N, axis=1)
        V_v_grid = np.repeat(V_vec[np.newaxis, :], N, axis=0)

        min_uv = np.minimum(S_u_grid, V_v_grid)
        min_vu = min_uv.T  # min(S_v, V_u)

        V_sum = np.add.outer(V_vec, V_vec) + 1.0
        rescue_affinity = (min_uv + min_vu) / V_sum

        self.A_mob = 0.5 * cos_sim + 0.5 * rescue_affinity
        np.fill_diagonal(self.A_mob, 0.0)

    def update_route_affinity_layer(self, top_k_shelters: int = 2) -> None:
        """
        Layer 4 — Downstream Route & Bottleneck Affinity Matrix A^route(t):
          For each zone u in V_C, extracts shortest safe escape paths T_u(t) subset E_T(t) to shelters.
          A_uv^route(t) = [ sum_(e in T_u cap T_v) c_tilde_e(t) ] / [ sum_(e in T_u cup T_v) c_tilde_e(t) + eps ]
        """
        G = self.transport.G
        shelter_nodes = list(self.transport.shelter_nodes)

        # Re-extract shortest escape trees per zone
        self.zone_escape_trees.clear()

        # Weight edges by travel_time_sec; filter out blocked edges (effective_capacity == 0)
        valid_G = nx.DiGraph()
        for u, v, d in G.edges(data=True):
            cap = d.get("effective_capacity", 0.0)
            if cap > 1e-4:
                valid_G.add_edge(u, v, weight=d.get("travel_time_sec", 1.0), capacity=cap)

        for zid in self.zone_ids:
            zone = self.zones[zid]
            access_node = zone.access_node_id
            route_edges: Set[Tuple[int, int]] = set()

            if valid_G.has_node(access_node):
                # Find shortest path to nearest top-k reachable shelters
                shelter_dists = []
                for s_node in shelter_nodes:
                    if valid_G.has_node(s_node):
                        try:
                            dist = nx.shortest_path_length(valid_G, source=access_node, target=s_node, weight="weight")
                            shelter_dists.append((dist, s_node))
                        except (nx.NetworkXNoPath, nx.NodeNotFound):
                            continue

                shelter_dists.sort(key=lambda x: x[0])
                for _, s_node in shelter_dists[:top_k_shelters]:
                    try:
                        path = nx.shortest_path(valid_G, source=access_node, target=s_node, weight="weight")
                        for i in range(len(path) - 1):
                            route_edges.add((path[i], path[i + 1]))
                    except (nx.NetworkXNoPath, nx.NodeNotFound):
                        pass

            self.zone_escape_trees[zid] = route_edges

        # Compute capacity-weighted Jaccard overlap between zones
        N = self.num_zones
        eps = 1e-6
        self.A_route = np.zeros((N, N), dtype=np.float64)

        # Cache edge capacities for fast vector lookup
        edge_caps: Dict[Tuple[int, int], float] = {
            (u, v): d.get("effective_capacity", 0.0)
            for u, v, d in G.edges(data=True)
        }

        # Precompute capacity sum per zone tree
        tree_cap_sums = {
            zid: sum(edge_caps.get(e, 0.0) for e in tree)
            for zid, tree in self.zone_escape_trees.items()
        }

        for i in range(N):
            zid_u = self.zone_ids[i]
            tree_u = self.zone_escape_trees.get(zid_u, set())
            if not tree_u:
                continue

            sum_u = tree_cap_sums[zid_u]

            for j in range(i + 1, N):
                zid_v = self.zone_ids[j]
                tree_v = self.zone_escape_trees.get(zid_v, set())
                if not tree_v:
                    continue

                common_edges = tree_u.intersection(tree_v)
                if not common_edges:
                    continue

                inter_cap = sum(edge_caps.get(e, 0.0) for e in common_edges)
                sum_v = tree_cap_sums[zid_v]
                union_cap = sum_u + sum_v - inter_cap

                overlap = inter_cap / (union_cap + eps)
                self.A_route[i, j] = overlap
                self.A_route[j, i] = overlap

    def compute_composite_multiplex_tensor(self) -> np.ndarray:
        """
        Composite Multiplex Adjacency Tensor:
          W_uv^C(t) = A_uv^spat * ( theta_1 * A_uv^haz(t) + theta_2 * A_uv^mob(t) + theta_3 * A_uv^route(t) )
        """
        th1, th2, th3 = self.assumptions.multiplex_weights
        affinity_layer = th1 * self.A_haz + th2 * self.A_mob + th3 * self.A_route
        self.W_composite = self.A_spat * affinity_layer
        return self.W_composite

    def update_all_layers(self) -> np.ndarray:
        """Updates all dynamic multiplex layers and recomputes composite matrix."""
        self.update_hazard_layer()
        self.update_mobility_layer()
        self.update_route_affinity_layer()
        return self.compute_composite_multiplex_tensor()

    # --- Inter-Layer Coupling & Minimum s-t Cut Capacity Calculator E_TC(t) ---

    def compute_community_cut_capacity(self, community_zone_ids: List[int]) -> Dict[str, Any]:
        """
        Inter-Layer Coupling E_TC(t) & Minimum s-t Cut Capacity:
        Takes a subset of zones K_k subset V_C (e.g. an evacuation community cluster),
        maps them to their physical road access nodes in G_T(t),
        constructs a super-source s* and super-sink t*,
        and computes the exact residual bottleneck cut capacity CutCap(K_k, G_T(t))
        and bottleneck bridge/arterial cut edges del_T(K_k).
        """
        if not community_zone_ids:
            return {"cut_capacity_vpmin": 0.0, "cut_edges": [], "bottleneck_bridges": []}

        G = self.transport.G
        shelter_nodes = list(self.transport.shelter_nodes)

        # Build flow graph
        H = nx.DiGraph()
        s_star = "__SUPER_SOURCE__"
        t_star = "__SUPER_SINK__"

        H.add_node(s_star)
        H.add_node(t_star)

        # Map zones to access nodes and connect from s*
        community_access_nodes: Set[int] = set()
        for zid in community_zone_ids:
            if zid in self.zones:
                acc_nid = self.zones[zid].access_node_id
                community_access_nodes.add(acc_nid)
                # Zone demand outflow capacity
                H.add_edge(s_star, acc_nid, capacity=1000.0)

        # Add physical edges from G_T with their effective residual capacity
        for u, v, d in G.edges(data=True):
            eff_cap = float(d.get("effective_capacity", 0.0))
            if eff_cap > 1e-4:
                H.add_edge(u, v, capacity=eff_cap)

        # Connect reachable shelters to super-sink t*
        for s_nid in shelter_nodes:
            s_state = self.transport.shelters.get(s_nid)
            intake_cap = s_state.intake_rate_max if s_state else 100.0
            H.add_edge(s_nid, t_star, capacity=intake_cap)

        try:
            cut_value, partition = nx.minimum_cut(H, s_star, t_star, capacity="capacity")
            reachable, non_reachable = partition

            # Identify physical cut edges in G_T crossing the partition
            cut_edges = []
            bottleneck_bridges = []
            for u in reachable:
                if u == s_star:
                    continue
                for v in H.neighbors(u):
                    if v in non_reachable and v != t_star:
                        edge_data = G.get_edge_data(u, v, default={})
                        is_bridge = edge_data.get("is_bridge", False)
                        cut_edges.append((u, v))
                        if is_bridge:
                            bottleneck_bridges.append((u, v))

            return {
                "community_zones": community_zone_ids,
                "community_access_nodes": list(community_access_nodes),
                "cut_capacity_vpmin": float(cut_value),
                "cut_edges_count": len(cut_edges),
                "cut_edges": cut_edges,
                "bottleneck_bridges": bottleneck_bridges,
                "is_isolated": cut_value <= 1e-4
            }
        except (nx.NetworkXError, nx.NetworkXUnbounded):
            return {
                "community_zones": community_zone_ids,
                "community_access_nodes": list(community_access_nodes),
                "cut_capacity_vpmin": 0.0,
                "cut_edges_count": 0,
                "cut_edges": [],
                "bottleneck_bridges": [],
                "is_isolated": True
            }

    def get_multiplex_summary_statistics(self) -> Dict[str, Any]:
        """Returns diagnostic metrics across the 4 multiplex layers."""
        return {
            "num_zones": self.num_zones,
            "A_spat_density": float(np.count_nonzero(self.A_spat) / (self.num_zones * (self.num_zones - 1))),
            "A_spat_mean_non_zero": float(self.A_spat[self.A_spat > 0].mean()) if np.any(self.A_spat > 0) else 0.0,
            "A_haz_mean": float(self.A_haz.mean()),
            "A_haz_max": float(self.A_haz.max()),
            "A_mob_mean": float(self.A_mob.mean()),
            "A_mob_max": float(self.A_mob.max()),
            "A_route_density": float(np.count_nonzero(self.A_route) / (self.num_zones * (self.num_zones - 1))),
            "A_route_mean": float(self.A_route.mean()),
            "A_route_max": float(self.A_route.max()),
            "W_composite_density": float(np.count_nonzero(self.W_composite) / (self.num_zones * (self.num_zones - 1))),
            "W_composite_mean": float(self.W_composite.mean()),
            "W_composite_max": float(self.W_composite.max())
        }

