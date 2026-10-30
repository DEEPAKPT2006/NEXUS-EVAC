"""
NEXUS-EVAC Layer 2 Optimization Orchestrator
Unified Epoch Controller bridging Layer 1 Digital Twin with Layer 2 AI Optimization Core:
  - PI-EvolveGCN online prediction & LWR conservation training
  - Causal Shockwave monitoring & 3-way topological surgery
  - Capacity-Constrained Multiplex Leiden (CCM-Leiden) community detection
  - Differentiable log-domain Sinkhorn shelter allocation
  - Temporal stability quantification via Normalized Mutual Information (NMI)
"""

from typing import Dict, List, Tuple, Optional, Any, Set
import math
import numpy as np
import torch
import networkx as nx

try:
    from sklearn.metrics import normalized_mutual_info_score
except ImportError:
    normalized_mutual_info_score = None

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine
from backend.layer1_digital_twin.multiplex_community_graph import CoupledMultiplexGraphEngine
from backend.layer1_digital_twin.traffic_sim_bridge import TrafficSimulationBridge

from backend.layer2_ai_optimization.pi_evolvegcn import (
    LineGraphExtractor,
    PhysicsInformedEvolveGCN
)
from backend.layer2_ai_optimization.sinkhorn_optimal_transport import (
    DifferentiableSinkhornAllocator,
    get_primary_and_split_shelters
)
from backend.layer2_ai_optimization.ccm_leiden_partitioner import (
    CCMLeidenPartitioner
)
from backend.layer2_ai_optimization.causal_shockwave_surgery import (
    CausalShockwaveReconfigurator
)


def compute_pure_nmi(labels_a: List[int], labels_b: List[int]) -> float:
    """Calculates Normalized Mutual Information NMI(A, B) without external dependencies."""
    if len(labels_a) != len(labels_b) or len(labels_a) == 0:
        return 1.0

    if normalized_mutual_info_score is not None:
        return float(normalized_mutual_info_score(labels_a, labels_b))

    # Fallback pure python NMI
    N = len(labels_a)
    classes_a = np.unique(labels_a)
    classes_b = np.unique(labels_b)

    contingency = np.zeros((len(classes_a), len(classes_b)), dtype=np.float64)
    a_map = {c: i for i, c in enumerate(classes_a)}
    b_map = {c: i for i, c in enumerate(classes_b)}

    for a, b in zip(labels_a, labels_b):
        contingency[a_map[a], b_map[b]] += 1.0

    p_a = np.sum(contingency, axis=1) / N
    p_b = np.sum(contingency, axis=0) / N
    p_ab = contingency / N

    h_a = -np.sum(p_a * np.log(p_a + 1e-12))
    h_b = -np.sum(p_b * np.log(p_b + 1e-12))

    if h_a + h_b == 0.0:
        return 1.0

    # Mutual information
    mi = 0.0
    for i in range(len(classes_a)):
        for j in range(len(classes_b)):
            if p_ab[i, j] > 0.0:
                mi += p_ab[i, j] * np.log(p_ab[i, j] / (p_a[i] * p_b[j] + 1e-12))

    return float(2.0 * mi / (h_a + h_b + 1e-12))


class Layer2OptimizationOrchestrator:
    """
    Unified Pipeline Manager for Layer 2:
      1. Line-graph extraction & PI-EvolveGCN online prediction
      2. Disruption trigger detection & kinematic shockwave cone tracing
      3. Persistence gate adaptation
      4. CCM-Leiden partition update
      5. Differentiable Sinkhorn shelter allocation
      6. Telemetry aggregation & NMI tracking
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        population_gen: PopulationMobilityGenerator,
        hazard_engine: DynamicHazardEngine,
        multiplex_engine: CoupledMultiplexGraphEngine,
        traffic_sim: Optional[TrafficSimulationBridge] = None,
        assumptions: Optional[SimulationAssumptions] = None,
        learning_rate: float = 1e-3
    ):
        self.transport = transport_graph
        self.pop_gen = population_gen
        self.hazard_engine = hazard_engine
        self.multiplex = multiplex_engine
        self.traffic_sim = traffic_sim
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

        # 1. Line Graph & EvolveGCN Model
        self.line_extractor = LineGraphExtractor(self.transport)
        self.evolve_gcn = PhysicsInformedEvolveGCN(
            in_features=8,
            hidden_dim=32,
            num_horizons=3,
            assumptions=self.assumptions
        )
        self.optimizer = torch.optim.Adam(self.evolve_gcn.parameters(), lr=learning_rate)

        # 2. CCM-Leiden Partitioner
        self.partitioner = CCMLeidenPartitioner(
            coupled_multiplex=self.multiplex,
            assumptions=self.assumptions
        )

        # 3. Sinkhorn Allocator
        self.sinkhorn = DifferentiableSinkhornAllocator(
            epsilon=0.05,
            max_iterations=50,
            assumptions=self.assumptions
        )

        # 4. Causal Shockwave Reconfigurator
        self.shockwave_surgeon = CausalShockwaveReconfigurator(
            transport_graph=self.transport,
            assumptions=self.assumptions
        )

        # State tracking across steps
        self.prev_node_partition: Optional[Dict[int, int]] = None
        self.current_communities: List[Dict[str, Any]] = []
        self.current_shelter_assignments: Dict[int, Dict[str, Any]] = {}
        self.step_count: int = 0

    def run_optimization_epoch(
        self,
        t_step: int,
        dt_sec: float = 60.0,
        enable_online_adaptation: bool = True
    ) -> Dict[str, Any]:
        """
        Executes one complete Layer 2 optimization cycle.
        """
        self.step_count = t_step
        zone_ids = self.multiplex.zone_ids

        # -------------------------------------------------------------
        # STEP 1: Line Graph Extraction & PI-EvolveGCN Forward Pass
        # -------------------------------------------------------------
        x_edges = self.line_extractor.extract_edge_features()
        a_hat = self.line_extractor.A_L_norm
        b_in = self.line_extractor.B_in
        b_out = self.line_extractor.B_out
        free_times = self.line_extractor.extract_free_flow_travel_times()
        res_caps = self.line_extractor.extract_residual_capacities()

        # Predictions: flow, density, travel_time, access_prob
        predictions = self.evolve_gcn(x_edges, a_hat, free_times)

        # 1-Step Online Adaptation to physical conditions
        adaptation_metrics = {}
        if enable_online_adaptation:
            # Observed flows from current physical edges
            obs_flow = torch.tensor([
                float(self.transport.G[u][v].get("current_flow", 0.0))
                for u, v in self.line_extractor.edge_list
            ], dtype=torch.float32)

            adaptation_metrics = self.evolve_gcn.online_adaptation_step(
                optimizer=self.optimizer,
                x=x_edges,
                a_hat=a_hat,
                free_flow_times=free_times,
                b_in=b_in,
                b_out=b_out,
                residual_capacities=res_caps,
                observed_flow=obs_flow
            )

        # Map predicted travel times to edge pairs for downstream routing
        pred_tau_h0 = predictions["travel_time"][:, 0].detach().cpu().numpy()
        pred_edge_times = {
            edge: float(pred_tau_h0[idx])
            for idx, edge in enumerate(self.line_extractor.edge_list)
        }

        # -------------------------------------------------------------
        # STEP 2: Causal Shockwave & Anomaly Detection
        # -------------------------------------------------------------
        triggers = self.shockwave_surgeon.detect_disruption_triggers(
            active_communities=self.current_communities,
            shelters=self.transport.shelters,
            shelter_assignments=self.current_shelter_assignments
        )

        shockwave_events = []
        affected_zones: Set[int] = set()

        for trig in triggers:
            if trig["type"] in ["CORRIDOR_BLOCKAGE", "CORRIDOR_SEVERED"]:
                blocked_edge = trig["blocked_edge"]
                cone_info = self.shockwave_surgeon.compute_causal_shockwave_cone(blocked_edge)
                aff_cid = trig.get("affected_community_id")

                # Find affected zones in this community
                for comm in self.current_communities:
                    if comm["community_id"] == aff_cid:
                        for z in comm["zones"]:
                            affected_zones.add(z)

                        # Determine viable diverge junction
                        j_div = cone_info["diverge_junctions"][0] if cone_info["diverge_junctions"] else comm.get("access_node_id", blocked_edge[0])
                        # Alternate shelter
                        orig_s = trig.get("dest_shelter_id", 8000)
                        shelter_candidates = [sid for sid in self.transport.shelters if sid != orig_s]
                        sec_s = shelter_candidates[0] if shelter_candidates else orig_s

                        in_transit = self.traffic_sim.active_packets if self.traffic_sim else []
                        surgery = self.shockwave_surgeon.execute_three_way_community_surgery(
                            impacted_community=comm,
                            diverge_junction=j_div,
                            secondary_shelter_id=sec_s,
                            in_transit_packets=in_transit,
                            pop_gen=self.pop_gen
                        )
                        shockwave_events.append({
                            "trigger": trig,
                            "cone": cone_info,
                            "surgery": surgery
                        })

            elif trig["type"] == "SHELTER_SATURATION":
                sat_s = trig.get("saturated_shelter_id", 8000)
                shelter_candidates = [sid for sid in self.transport.shelters if sid != sat_s]
                sec_s = shelter_candidates[0] if shelter_candidates else sat_s

                for cid in trig.get("affected_communities", []):
                    for comm in self.current_communities:
                        if comm["community_id"] == cid:
                            for z in comm["zones"]:
                                affected_zones.add(z)
                            j_div = comm.get("access_node_id", 1)
                            in_transit = self.traffic_sim.active_packets if self.traffic_sim else []
                            surgery = self.shockwave_surgeon.execute_three_way_community_surgery(
                                impacted_community=comm,
                                diverge_junction=j_div,
                                secondary_shelter_id=sec_s,
                                in_transit_packets=in_transit,
                                pop_gen=self.pop_gen
                            )
                            shockwave_events.append({"trigger": trig, "cone": None, "surgery": surgery})

        # -------------------------------------------------------------
        # STEP 3: Adaptive Persistence Gates & CCM-Leiden Partitioning
        # -------------------------------------------------------------
        persistence_gates = self.shockwave_surgeon.update_persistence_gates(
            all_zones=zone_ids,
            affected_zones=affected_zones
        )

        partition_res = self.partitioner.partition(
            prev_partition=self.prev_node_partition,
            persistence_gates=persistence_gates
        )

        new_partition = partition_res["node_to_community"]
        new_communities = partition_res["communities"]

        # Compute Temporal Normalized Mutual Information (NMI)
        if self.prev_node_partition is not None:
            labels_prev = [self.prev_node_partition[z] for z in zone_ids]
            labels_new = [new_partition[z] for z in zone_ids]
            nmi_score = compute_pure_nmi(labels_prev, labels_new)
        else:
            nmi_score = 1.0

        self.prev_node_partition = new_partition
        self.current_communities = new_communities

        # -------------------------------------------------------------
        # STEP 4: Differentiable Sinkhorn Optimal Transport Allocation
        # -------------------------------------------------------------
        M = len(new_communities)
        shelters = self.transport.shelters
        shelter_ids = sorted(list(shelters.keys()))

        cost_mat = self.sinkhorn.compute_cost_matrix(
            communities=new_communities,
            shelters=shelters,
            transport_graph=self.transport,
            predicted_travel_times=pred_edge_times
        )

        comm_pops = torch.tensor(
            [comm["total_population"] for comm in new_communities],
            dtype=torch.float32
        )

        shelter_residual_caps = torch.tensor(
            [shelters[sid].residual_capacity for sid in shelter_ids],
            dtype=torch.float32
        )

        F_physical, F_slack = self.sinkhorn(
            cost_matrix=cost_mat,
            community_populations=comm_pops,
            shelter_residual_capacities=shelter_residual_caps
        )

        shelter_assignments = get_primary_and_split_shelters(
            F_physical=F_physical,
            communities=new_communities,
            shelters=shelters,
            split_threshold=0.15
        )
        self.current_shelter_assignments = shelter_assignments

        # Check total shelter overflow: physical intake sum vs residual capacity
        phys_inflow = F_physical.sum(dim=0)
        overflow_per_shelter = torch.relu(phys_inflow - shelter_residual_caps)
        max_shelter_overflow = float(overflow_per_shelter.max().item())

        return {
            "step": self.step_count,
            "temporal_nmi_score": round(nmi_score, 4),
            "adaptation_losses": adaptation_metrics,
            "num_communities": len(new_communities),
            "communities": new_communities,
            "disruption_triggers_count": len(triggers),
            "shockwave_events": shockwave_events,
            "unlocked_zones_count": len(affected_zones),
            "shelter_assignments": shelter_assignments,
            "max_shelter_overflow_evacuees": max_shelter_overflow,
            "overflow_guarantee_satisfied": max_shelter_overflow <= 1e-4,
            "virtual_slack_staging_evacuees": float(F_slack.sum().item()),
            "predicted_edge_times_sample": {
                f"{u}->{v}": round(pred_edge_times[(u, v)], 1)
                for u, v in self.line_extractor.edge_list[:5]
            }
        }
