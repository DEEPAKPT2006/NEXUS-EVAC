"""
NEXUS-EVAC Physics-Informed EvolveGCN (PI-EvolveGCN)
Evolves Graph Convolutional Network weights over the Directed Line Graph L(G_T(t))
via a Gated Recurrent Unit (GRU) with macroscopic LWR flow conservation,
hard capacity ceiling penalties, and BPR travel time consistency.
"""

from typing import Dict, List, Tuple, Optional, Any
import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph


class LineGraphExtractor:
    """
    Extracts the directed line-graph L(G_T(t)) from the transportation graph G_T(t).
    Edges e in E_T become line-graph nodes (N_E = |E_T|).
    Directed edges in L(G_T) connect e_1 = (u, v) to e_2 = (v, w) at shared intersection v.
    """

    def __init__(self, transport_graph: DynamicTransportationGraph):
        self.transport = transport_graph
        self.edge_list: List[Tuple[int, int]] = sorted(list(self.transport.G.edges()))
        self.edge_to_idx: Dict[Tuple[int, int], int] = {e: idx for idx, e in enumerate(self.edge_list)}
        self.num_edges: int = len(self.edge_list)

        # Intersection nodes
        self.intersection_nodes: List[int] = sorted([
            n for n, d in self.transport.G.nodes(data=True)
            if d.get("node_type") != "shelter"
        ])
        self.node_to_idx: Dict[int, int] = {n: idx for idx, n in enumerate(self.intersection_nodes)}
        self.num_intersections: int = len(self.intersection_nodes)

        # Build Line Graph Adjacency and Incidences
        self.A_L, self.A_L_norm = self._build_line_graph_adjacency()
        self.B_in, self.B_out = self._build_intersection_incidences()

    def _build_line_graph_adjacency(self) -> Tuple[torch.Tensor, torch.Tensor]:
        """Constructs unnormalized and symmetrically normalized line graph adjacency."""
        N_E = self.num_edges
        A = np.zeros((N_E, N_E), dtype=np.float32)

        # For every edge e1 = (u, v), find all e2 = (v, w)
        for idx1, (u, v) in enumerate(self.edge_list):
            for w in self.transport.G.successors(v):
                if (v, w) in self.edge_to_idx:
                    idx2 = self.edge_to_idx[(v, w)]
                    A[idx1, idx2] = 1.0

        # Self-loops for GCN
        A_tilde = A + np.eye(N_E, dtype=np.float32)
        deg = np.sum(A_tilde, axis=1)
        deg_inv_sqrt = np.zeros_like(deg)
        pos_mask = (deg > 0)
        deg_inv_sqrt[pos_mask] = 1.0 / np.sqrt(deg[pos_mask])
        D_inv_sqrt = np.diag(deg_inv_sqrt)

        # Symmetric normalization: D^(-1/2) * A_tilde * D^(-1/2)
        A_norm = D_inv_sqrt @ A_tilde @ D_inv_sqrt

        return torch.from_numpy(A), torch.from_numpy(A_norm)

    def _build_intersection_incidences(self) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        B_in[i, e] = 1 if edge e ends at intersection node i
        B_out[i, e] = 1 if edge e starts at intersection node i
        """
        N_I = self.num_intersections
        N_E = self.num_edges

        B_in = np.zeros((N_I, N_E), dtype=np.float32)
        B_out = np.zeros((N_I, N_E), dtype=np.float32)

        for e_idx, (u, v) in enumerate(self.edge_list):
            if v in self.node_to_idx:
                B_in[self.node_to_idx[v], e_idx] = 1.0
            if u in self.node_to_idx:
                B_out[self.node_to_idx[u], e_idx] = 1.0

        return torch.from_numpy(B_in), torch.from_numpy(B_out)

    def extract_edge_features(self) -> torch.Tensor:
        """
        Extracts 8-dimensional normalized edge feature tensor X_T in R^(N_E x 8):
          [length_norm, free_speed_norm, base_cap_norm, current_flow_norm,
           current_density_norm, hazard_intensity, residual_cap_ratio, is_bridge_flag]
        """
        feats = []
        for u, v in self.edge_list:
            d = self.transport.G[u][v]
            length_norm = float(d.get("length_m", 100.0)) / 1000.0
            speed_norm = float(d.get("free_flow_speed_mps", 13.8)) / 30.0
            base_cap = float(d.get("base_capacity_vpmin", 50.0))
            base_cap_norm = base_cap / 150.0
            flow_norm = float(d.get("current_flow", 0.0)) / 150.0
            density_norm = float(d.get("current_density", 0.0)) / 0.2
            hazard = float(d.get("hazard_intensity", 0.0))
            eff_cap = float(d.get("effective_capacity", base_cap))
            res_ratio = eff_cap / max(1.0, base_cap)
            is_bridge = 1.0 if d.get("is_bridge", False) else 0.0

            feats.append([
                length_norm, speed_norm, base_cap_norm, flow_norm,
                density_norm, hazard, res_ratio, is_bridge
            ])

        return torch.tensor(feats, dtype=torch.float32)

    def extract_free_flow_travel_times(self) -> torch.Tensor:
        """Extracts free flow travel times tau_e^free for all edges."""
        times = []
        for u, v in self.edge_list:
            d = self.transport.G[u][v]
            length = float(d.get("length_m", 100.0))
            free_speed = float(d.get("free_flow_speed_mps", 13.8))
            times.append(length / max(0.5, free_speed))
        return torch.tensor(times, dtype=torch.float32)

    def extract_residual_capacities(self) -> torch.Tensor:
        """Extracts current effective residual capacities c_tilde_e(t) for all edges."""
        caps = []
        for u, v in self.edge_list:
            d = self.transport.G[u][v]
            caps.append(float(d.get("effective_capacity", 0.0)))
        return torch.tensor(caps, dtype=torch.float32)


class MatrixGRU(nn.Module):
    """
    Gated Recurrent Unit evolving matrix weights Theta^(t) in R^(d_in x d_out).
    Flattens Theta into a vector, executes standard GRU cell equations, and restores matrix shape.
    """

    def __init__(self, in_features: int, out_features: int):
        super().__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.matrix_dim = in_features * out_features

        # Projection from pooled summary vector to GRU input dimension
        self.input_proj = nn.Linear(in_features, self.matrix_dim)
        self.gru_cell = nn.GRUCell(self.matrix_dim, self.matrix_dim)

    def forward(self, z_summary: torch.Tensor, prev_weight: torch.Tensor) -> torch.Tensor:
        """
        Args:
          z_summary: Attention pooled vector in R^(d_in)
          prev_weight: Previous weight matrix Theta^(t-1) in R^(d_in x d_out)
        Returns:
          next_weight: Evolved weight matrix Theta^(t) in R^(d_in x d_out)
        """
        # Project summary to matrix dimension
        gru_in = self.input_proj(z_summary)  # (matrix_dim,)
        prev_flat = prev_weight.reshape(-1)  # (matrix_dim,)

        next_flat = self.gru_cell(gru_in.unsqueeze(0), prev_flat.unsqueeze(0)).squeeze(0)
        return next_flat.reshape(self.in_features, self.out_features)


class EvolveGCNHLayer(nn.Module):
    """
    EvolveGCN-H Layer with Attention-Pooled Weight Recurrence.
    At each step t:
      1. Attention pooling z^(t) = Softmax(X p)^T X
      2. Theta^(t) = MatrixGRU(z^(t), Theta^(t-1))
      3. H^(t) = LeakyReLU(A_hat X^(t) Theta^(t))
    """

    def __init__(self, in_features: int, out_features: int):
        super().__init__()
        self.in_features = in_features
        self.out_features = out_features

        # Attention pooling vector p in R^(d_in)
        self.attn_vector = nn.Parameter(torch.randn(in_features) * 0.02)

        # Initial weight matrix Theta^(0) in R^(d_in x d_out)
        self.initial_weight = nn.Parameter(
            nn.init.xavier_uniform_(torch.empty(in_features, out_features))
        )

        # Matrix GRU
        self.matrix_gru = MatrixGRU(in_features, out_features)

        # Current recurrent weight matrix
        self.register_buffer("current_weight", self.initial_weight.clone())

    def reset_recurrent_weights(self) -> None:
        """Resets recurrent weight to initial parameter state."""
        self.current_weight = self.initial_weight.clone()

    def forward(self, x: torch.Tensor, a_hat: torch.Tensor) -> torch.Tensor:
        """
        Args:
          x: Edge feature matrix in R^(N_E x d_in)
          a_hat: Symmetrically normalized line graph adjacency in R^(N_E x N_E)
        Returns:
          h: Line graph embedding matrix in R^(N_E x d_out)
        """
        # 1. Attention Pooling over informative edges
        # attn_scores: (N_E,)
        attn_scores = torch.matmul(x, self.attn_vector)
        attn_weights = F.softmax(attn_scores, dim=0)  # (N_E,)
        z_summary = torch.matmul(attn_weights.unsqueeze(0), x).squeeze(0)  # (d_in,)

        # 2. Recurrent Weight Evolution via Matrix GRU
        new_weight = self.matrix_gru(z_summary, self.current_weight)
        self.current_weight = new_weight.detach()

        # 3. Symmetrically Normalized Graph Convolution
        # H = A_hat * X * Theta
        ax = torch.matmul(a_hat, x)
        h = torch.matmul(ax, new_weight)
        return F.leaky_relu(h, negative_slope=0.1)


class PhysicsInformedEvolveGCN(nn.Module):
    """
    Physics-Informed EvolveGCN (PI-EvolveGCN) Architecture.
    Stacks two EvolveGCN-H layers and multi-horizon projection heads predicting:
      - Future flow f_hat^(t+h) >= 0 (Softplus)
      - Future density rho_hat^(t+h) >= 0 (Softplus)
      - Future travel time tau_hat^(t+h) >= tau_free (Softplus + free_flow)
      - Route accessibility probability p_hat^acc(t+h) in (0, 1) (Sigmoid)
    Enforces Macroscopic LWR flow conservation loss, capacity ceiling penalty,
    and BPR travel time consistency.
    """

    def __init__(
        self,
        in_features: int = 8,
        hidden_dim: int = 32,
        num_horizons: int = 3,  # h = {+5m, +15m, +30m}
        assumptions: Optional[SimulationAssumptions] = None
    ):
        super().__init__()
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.num_horizons = num_horizons

        # 2 EvolveGCN-H blocks
        self.evolve1 = EvolveGCNHLayer(in_features, hidden_dim)
        self.evolve2 = EvolveGCNHLayer(hidden_dim, hidden_dim)

        # Multi-Horizon Heads for (flow, density, travel_time, accessibility)
        self.head_flow = nn.ModuleList([
            nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Softplus()
            ) for _ in range(num_horizons)
        ])

        self.head_density = nn.ModuleList([
            nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Softplus()
            ) for _ in range(num_horizons)
        ])

        self.head_travel_time = nn.ModuleList([
            nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Softplus()
            ) for _ in range(num_horizons)
        ])

        self.head_access_prob = nn.ModuleList([
            nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Sigmoid()
            ) for _ in range(num_horizons)
        ])

    def reset_temporal_state(self) -> None:
        """Resets recurrent matrix weights across all layers."""
        self.evolve1.reset_recurrent_weights()
        self.evolve2.reset_recurrent_weights()

    def forward(
        self,
        x: torch.Tensor,
        a_hat: torch.Tensor,
        free_flow_times: torch.Tensor
    ) -> Dict[str, torch.Tensor]:
        """
        Forward Pass:
        Args:
          x: Input edge feature tensor in R^(N_E x 8)
          a_hat: Symmetrically normalized line graph adjacency in R^(N_E x N_E)
          free_flow_times: Free flow travel times in R^(N_E,)
        Returns:
          Dictionary with predictions per horizon:
            'flow': (N_E, H)
            'density': (N_E, H)
            'travel_time': (N_E, H) (strictly >= free_flow_times)
            'access_prob': (N_E, H)
        """
        # Two-layer recurrent line-graph convolution
        h1 = self.evolve1(x, a_hat)
        h2 = self.evolve2(h1, a_hat)

        pred_flows = []
        pred_densities = []
        pred_travel_times = []
        pred_access_probs = []

        free_times_col = free_flow_times.unsqueeze(1)  # (N_E, 1)

        for h in range(self.num_horizons):
            f_h = self.head_flow[h](h2)
            rho_h = self.head_density[h](h2)
            tau_delta = self.head_travel_time[h](h2)
            # Guarantee tau_hat >= tau_free
            tau_h = free_times_col + tau_delta
            p_h = self.head_access_prob[h](h2)

            pred_flows.append(f_h)
            pred_densities.append(rho_h)
            pred_travel_times.append(tau_h)
            pred_access_probs.append(p_h)

        return {
            "flow": torch.cat(pred_flows, dim=1),               # (N_E, H)
            "density": torch.cat(pred_densities, dim=1),         # (N_E, H)
            "travel_time": torch.cat(pred_travel_times, dim=1), # (N_E, H)
            "access_prob": torch.cat(pred_access_probs, dim=1)  # (N_E, H)
        }

    def compute_physics_informed_loss(
        self,
        predictions: Dict[str, torch.Tensor],
        ground_truth: Dict[str, torch.Tensor],
        b_in: torch.Tensor,
        b_out: torch.Tensor,
        residual_capacities: torch.Tensor,
        free_flow_times: torch.Tensor,
        lambda_cons: float = 0.5,
        lambda_cap: float = 1.0,
        lambda_bpr: float = 0.3
    ) -> Dict[str, torch.Tensor]:
        """
        Loss = L_MSE + lambda_cons * L_LWR_cons + lambda_cap * L_cap_ceiling + lambda_bpr * L_BPR_consistency
        """
        # 1. Supervised MSE on available ground truth flow and travel time
        pred_flow = predictions["flow"]
        pred_tau = predictions["travel_time"]

        true_flow = ground_truth.get("flow", pred_flow.detach())
        true_tau = ground_truth.get("travel_time", pred_tau.detach())

        l_mse = F.mse_loss(pred_flow, true_flow) + 0.1 * F.mse_loss(pred_tau, true_tau)

        # 2. Macroscopic LWR Flow Conservation Loss across Intersections:
        # For each intersection i in V_int: sum(f_in) - sum(f_out) + delta_q ~ 0
        # Evaluated across all horizons
        f_h0 = pred_flow[:, 0]  # immediate horizon (N_E,)
        in_flow = torch.matmul(b_in, f_h0)    # (N_I,)
        out_flow = torch.matmul(b_out, f_h0)  # (N_I,)
        # Conservation residual per intersection
        l_cons = torch.mean(torch.abs(in_flow - out_flow))

        # 3. Capacity Ceiling Loss: penalize predicted flow exceeding residual capacity
        # ReLU(f_hat - c_tilde_e)^2
        res_caps = residual_capacities.unsqueeze(1)  # (N_E, 1)
        cap_violations = F.relu(pred_flow - res_caps)
        l_cap = torch.mean(cap_violations ** 2)

        # 4. BPR Consistency Loss:
        # Compare pred_tau with analytical BPR formula evaluated on predicted flow
        alpha_0 = self.assumptions.bpr_alpha
        beta_0 = self.assumptions.bpr_beta
        eps = 1e-3

        ratio = pred_flow / (res_caps + eps)
        bpr_expected_tau = free_flow_times.unsqueeze(1) * (1.0 + alpha_0 * torch.clamp(ratio, max=4.0) ** beta_0)
        l_bpr = F.mse_loss(pred_tau, bpr_expected_tau.detach())

        total_loss = l_mse + lambda_cons * l_cons + lambda_cap * l_cap + lambda_bpr * l_bpr

        return {
            "total_loss": total_loss,
            "loss_mse": l_mse,
            "loss_lwr_cons": l_cons,
            "loss_cap_ceiling": l_cap,
            "loss_bpr_consistency": l_bpr
        }

    def online_adaptation_step(
        self,
        optimizer: torch.optim.Optimizer,
        x: torch.Tensor,
        a_hat: torch.Tensor,
        free_flow_times: torch.Tensor,
        b_in: torch.Tensor,
        b_out: torch.Tensor,
        residual_capacities: torch.Tensor,
        observed_flow: Optional[torch.Tensor] = None
    ) -> Dict[str, float]:
        """
        Executes a 1-step online gradient adaptation during live simulation.
        Adapts neural weights to immediate real-time network conditions.
        """
        self.train()
        optimizer.zero_grad()

        preds = self.forward(x, a_hat, free_flow_times)

        gt = {}
        if observed_flow is not None:
            # Replicate observed flow across horizons for baseline guidance
            gt["flow"] = observed_flow.unsqueeze(1).repeat(1, self.num_horizons)

        loss_dict = self.compute_physics_informed_loss(
            predictions=preds,
            ground_truth=gt,
            b_in=b_in,
            b_out=b_out,
            residual_capacities=residual_capacities,
            free_flow_times=free_flow_times
        )

        loss_dict["total_loss"].backward()
        # Gradient clipping for stability
        torch.nn.utils.clip_grad_norm_(self.parameters(), max_norm=2.0)
        optimizer.step()

        return {k: float(v.item()) for k, v in loss_dict.items()}
