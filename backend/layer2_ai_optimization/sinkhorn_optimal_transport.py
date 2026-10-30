"""
NEXUS-EVAC Differentiable Log-Domain Sinkhorn Optimal Transport
Solves entropic optimal transport projecting communities K(t) onto shelters S
with log-domain stabilization (torch.logsumexp), virtual staging slack sinks,
and strict zero-overflow capacity ceiling guarantees.
"""

from typing import Dict, List, Tuple, Optional, Any
import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState


class DifferentiableSinkhornAllocator(nn.Module):
    """
    Log-domain stabilized Entropic Optimal Transport solver for community-to-shelter assignment.
    Solves:
      min_{F >= 0} <C_cost, F> + eps_S * sum_{k,s} F_ks (ln F_ks - 1)
    Subject to:
      sum_s F_ks = p_k (all community population evacuated)
      sum_k F_ks <= C_s^max - O_s(t) (0% hard shelter overflow guarantee)
    """

    def __init__(
        self,
        epsilon: float = 0.05,
        max_iterations: int = 50,
        assumptions: Optional[SimulationAssumptions] = None
    ):
        super().__init__()
        self.epsilon = epsilon
        self.max_iterations = max_iterations
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

    def compute_cost_matrix(
        self,
        communities: List[Dict[str, Any]],
        shelters: Dict[int, ShelterState],
        transport_graph: DynamicTransportationGraph,
        predicted_travel_times: Optional[Dict[Tuple[int, int], float]] = None
    ) -> torch.Tensor:
        """
        Constructs cost matrix C_cost in R^(M x |S|):
          C_ks = w_tau * (tau_hat / tau_norm) + w_h * H_corridor + w_med * I(P_vuln > 0 and Med_s == 0) * 10.0
        """
        M = len(communities)
        shelter_ids = sorted(list(shelters.keys()))
        S_count = len(shelter_ids)

        G = transport_graph.G
        C = np.zeros((M, S_count), dtype=np.float32)

        w_tau = 0.45
        w_h = 0.35
        w_med = 0.20
        tau_norm = 600.0  # 10 minutes

        for k, comm in enumerate(communities):
            access_node = comm.get("access_node_id", comm.get("centroid_access_node", 1))
            has_vulnerable = comm.get("p_vuln", 0) > 0

            for s_idx, s_id in enumerate(shelter_ids):
                shelter = shelters[s_id]

                # Estimated travel time on G_T
                path_time = 1200.0
                corridor_hazard = 0.0

                if G.has_node(access_node) and G.has_node(s_id):
                    try:
                        # Dijkstra on valid edges
                        import networkx as nx
                        path = nx.shortest_path(G, source=access_node, target=s_id, weight="travel_time_sec")
                        edge_times = []
                        edge_hazards = []
                        for i in range(len(path) - 1):
                            u, v = path[i], path[i + 1]
                            d = G[u][v]
                            # Use predicted travel time if available
                            if predicted_travel_times and (u, v) in predicted_travel_times:
                                edge_times.append(predicted_travel_times[(u, v)])
                            else:
                                edge_times.append(d.get("travel_time_sec", 60.0))
                            edge_hazards.append(d.get("hazard_intensity", 0.0))

                        path_time = sum(edge_times)
                        corridor_hazard = max(edge_hazards) if edge_hazards else 0.0
                    except (nx.NetworkXNoPath, nx.NodeNotFound):
                        path_time = 5000.0
                        corridor_hazard = 1.0

                med_penalty = 10.0 if (has_vulnerable and shelter.medical_capable == 0) else 0.0

                cost = (
                    w_tau * (path_time / tau_norm) +
                    w_h * corridor_hazard * 5.0 +
                    w_med * med_penalty
                )
                C[k, s_idx] = max(0.1, cost)

        return torch.tensor(C, dtype=torch.float32)

    def forward(
        self,
        cost_matrix: torch.Tensor,
        community_populations: torch.Tensor,
        shelter_residual_capacities: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Log-Domain Stabilized Sinkhorn-Knopp with Virtual Slack Staging Sink.

        Args:
          cost_matrix: (M, |S|)
          community_populations: (M,)
          shelter_residual_capacities: (|S|,)

        Returns:
          transport_plan: (M, |S|) physical allocation (satisfying sum_k F_ks <= c_s)
          slack_allocation: (M,) emergency overflow routed to virtual staging
        """
        device = cost_matrix.device
        M, S_num = cost_matrix.shape

        eps = self.epsilon
        pop = community_populations.clamp(min=1e-3)
        c_phys = shelter_residual_capacities.clamp(min=0.0)

        total_pop = pop.sum()
        total_phys_cap = c_phys.sum()

        # Virtual Slack Staging Sink: absorbs any excess population or creates buffer
        # High penalty so physical shelters are prioritized first
        slack_cap = torch.clamp(total_pop - total_phys_cap + 100.0, min=100.0)
        c_aug = torch.cat([c_phys, slack_cap.unsqueeze(0)], dim=0)  # (|S| + 1,)

        slack_cost = cost_matrix.max() + 25.0
        slack_cost_col = torch.full((M, 1), slack_cost, dtype=cost_matrix.dtype, device=device)
        C_aug = torch.cat([cost_matrix, slack_cost_col], dim=1)  # (M, |S| + 1)

        # Normalize marginal distributions to sum to 1.0
        tot_supply = pop.sum()
        tot_demand = c_aug.sum()

        # Balanced scaling factor
        p_norm = pop / tot_supply
        c_norm = c_aug / tot_demand

        # Scaling Gibbs kernel in log space: K_log = -C_aug / eps
        K_log = -C_aug / eps

        # Log dual variables u and v
        u = torch.zeros(M, dtype=torch.float32, device=device)
        v = torch.zeros(S_num + 1, dtype=torch.float32, device=device)

        log_p = torch.log(p_norm + 1e-12)
        log_c = torch.log(c_norm + 1e-12)

        # 50 Stabilized Log-Space Iterations using torch.logsumexp
        for _ in range(self.max_iterations):
            # u = log_p - logsumexp_s (K_log + v_s)
            u = log_p - torch.logsumexp(K_log + v.unsqueeze(0), dim=1)
            # v = log_c - logsumexp_k (K_log + u_k)
            v = log_c - torch.logsumexp(K_log + u.unsqueeze(1), dim=0)

        # Transport plan in normalized space: P = exp(u + K_log + v)
        log_P = u.unsqueeze(1) + K_log + v.unsqueeze(0)
        P_norm = torch.exp(log_P)

        # Rescale plan to physical population counts
        # Total flow from community k equals pop[k]
        F_aug = P_norm * tot_supply

        # Slice into physical shelters and virtual slack
        F_physical = F_aug[:, :S_num]
        F_slack = F_aug[:, S_num]

        # Strict Hard-Capacity Enforcement Projection:
        # Guarantee sum_k F_ks <= c_phys[s] with 0.0% shelter overflow
        phys_inflow = F_physical.sum(dim=0)
        overflow_mask = phys_inflow > c_phys
        if torch.any(overflow_mask):
            scale_factors = torch.where(
                overflow_mask,
                c_phys / (phys_inflow + 1e-9),
                torch.ones_like(c_phys)
            )
            # Re-scale physical columns that exceed capacity
            F_physical_adjusted = F_physical * scale_factors.unsqueeze(0)
            # Divert shaved overflow to slack staging column
            shaved = (F_physical - F_physical_adjusted).sum(dim=1)
            F_slack = F_slack + shaved
            F_physical = F_physical_adjusted

        return F_physical, F_slack


def get_primary_and_split_shelters(
    F_physical: torch.Tensor,
    communities: List[Dict[str, Any]],
    shelters: Dict[int, ShelterState],
    split_threshold: float = 0.15
) -> Dict[int, Dict[str, Any]]:
    """
    Extracts primary shelter assignment s_k^* and split-flow secondary shelters.

    Returns:
      Mapping from community_id -> {
        'primary_shelter_id': int,
        'primary_volume': float,
        'split_allocations': [(shelter_id, volume, ratio), ...],
        'is_split': bool
      }
    """
    shelter_ids = sorted(list(shelters.keys()))
    results = {}

    F_np = F_physical.detach().cpu().numpy()

    for k, comm in enumerate(communities):
        comm_id = comm.get("community_id", k)
        row = F_np[k]
        total_comm_flow = np.sum(row)

        if total_comm_flow <= 1e-4:
            results[comm_id] = {
                "primary_shelter_id": shelter_ids[0],
                "primary_volume": 0.0,
                "split_allocations": [],
                "is_split": False
            }
            continue

        ratios = row / total_comm_flow
        best_s_idx = int(np.argmax(ratios))
        primary_s_id = shelter_ids[best_s_idx]
        primary_vol = float(row[best_s_idx])

        # Check for secondary shelters exceeding split threshold (e.g. >15% of community)
        splits = []
        for s_idx, r in enumerate(ratios):
            if r >= split_threshold and s_idx != best_s_idx:
                splits.append((shelter_ids[s_idx], float(row[s_idx]), float(r)))

        results[comm_id] = {
            "primary_shelter_id": primary_s_id,
            "primary_volume": primary_vol,
            "primary_ratio": float(ratios[best_s_idx]),
            "split_allocations": splits,
            "is_split": len(splits) > 0
        }

    return results

