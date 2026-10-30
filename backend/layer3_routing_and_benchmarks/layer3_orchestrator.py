"""
NEXUS-EVAC Layer 3 Master Orchestrator
Connects Layer 1 (Digital Twin & CTM Physics), Layer 2 (Coupled AI & Topological Optimization),
and Layer 3 (Symbiotic Mobility Matcher & Staggered Community D* Lite Router) into a unified
decision and execution loop:
  1. Layer 2: PI-EvolveGCN prediction, Causal Shockwave check, CCM-Leiden partitioning, Sinkhorn allocation
  2. Layer 3: Symbiotic Carpool Matching (>=80% rescue rate) & Emergency Shuttle Dispatching
  3. Layer 3: Capacity-Reserved Community D* Lite, Space-Time Reservations, Staggered Waves, Contraflow (+65%)
  4. Layer 1: CTM Physics propagation, shelter intake gate processing, BPR update
"""

from typing import Dict, List, Tuple, Optional, Any, Set
import math
import numpy as np
import networkx as nx

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine
from backend.layer1_digital_twin.multiplex_community_graph import CoupledMultiplexGraphEngine
from backend.layer1_digital_twin.traffic_sim_bridge import TrafficSimulationBridge

from backend.layer2_ai_optimization.layer2_orchestrator import Layer2OptimizationOrchestrator
from backend.layer3_routing_and_benchmarks.symbiotic_mobility_matcher import (
    SymbioticMobilityMatcher,
    SymbioticMatchResult
)
from backend.layer3_routing_and_benchmarks.staggered_community_dstar import (
    SpaceTimeReservationScheduler,
    CommunityRouteSchedule
)


class NexusEvacMasterController:
    """
    Unified NEXUS-EVAC Controller orchestrating Layers 1, 2, and 3.
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        population_gen: PopulationMobilityGenerator,
        hazard_engine: DynamicHazardEngine,
        multiplex_engine: CoupledMultiplexGraphEngine,
        traffic_sim: TrafficSimulationBridge,
        assumptions: Optional[SimulationAssumptions] = None,
        learning_rate: float = 1e-3
    ):
        self.transport = transport_graph
        self.pop_gen = population_gen
        self.hazard = hazard_engine
        self.multiplex = multiplex_engine
        self.traffic_sim = traffic_sim
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS

        # Layer 2 Optimization Orchestrator
        self.layer2 = Layer2OptimizationOrchestrator(
            transport_graph=self.transport,
            population_gen=self.pop_gen,
            hazard_engine=self.hazard,
            multiplex_engine=self.multiplex,
            traffic_sim=self.traffic_sim,
            assumptions=self.assumptions,
            learning_rate=learning_rate
        )

        # Layer 3 Symbiotic Mobility Matcher
        self.symbiotic_matcher = SymbioticMobilityMatcher(
            assumptions=self.assumptions
        )

        # Layer 3 Space-Time Reservation Scheduler
        self.scheduler = SpaceTimeReservationScheduler(
            transport_graph=self.transport,
            horizon_sec=7200.0,
            dt_bin_sec=60.0,
            assumptions=self.assumptions
        )

        # Simulation clock and telemetry tracking
        self.epoch_count: int = 0
        self.sim_time_sec: float = 0.0
        self.latest_symbiotic_results: Dict[int, SymbioticMatchResult] = {}
        self.latest_schedules: Dict[int, CommunityRouteSchedule] = {}
        self.latest_layer2_snapshot: Dict[str, Any] = {}
        self.cumulative_hazard_exposure: float = 0.0
        self.shelter_overflow_count: int = 0
        self.route_switch_count: int = 0
        self.prev_zone_routes: Dict[int, List[int]] = {}
        self.scheduled_zone_departures: Dict[int, float] = {}

    def step(self, dt_sec: float = 60.0, enable_online_adaptation: bool = True) -> Dict[str, Any]:
        """Convenience alias for step_nexus_evac_epoch."""
        return self.step_nexus_evac_epoch(dt_sec=dt_sec, enable_online_adaptation=enable_online_adaptation)

    def step_nexus_evac_epoch(
        self,
        dt_sec: float = 60.0,
        enable_online_adaptation: bool = True
    ) -> Dict[str, Any]:
        """
        Executes one complete NEXUS-EVAC decision epoch:
          1. Run Layer 2 AI Optimization
          2. Run Layer 3 Symbiotic Bipartite Matching
          3. Run Layer 3 Community D* Lite & Space-Time Wave Scheduling
          4. Convert Community Capsules into Physical Zone Directives
          5. Step Layer 1 Simulation Bridge
          6. Gather Unified IEEE Evaluation Telemetry
        """
        self.epoch_count += 1
        t_step = self.epoch_count

        # -------------------------------------------------------------
        # STEP 1: LAYER 2 OPTIMIZATION PIPELINE
        # -------------------------------------------------------------
        l2_snapshot = self.layer2.run_optimization_epoch(
            t_step=t_step,
            dt_sec=dt_sec,
            enable_online_adaptation=enable_online_adaptation
        )
        self.latest_layer2_snapshot = l2_snapshot

        communities = l2_snapshot["communities"]
        shelter_assignments = l2_snapshot["shelter_assignments"]

        # Extract predicted edge travel times from PI-EvolveGCN
        x_edges = self.layer2.line_extractor.extract_edge_features()
        a_hat = self.layer2.line_extractor.A_L_norm
        free_times = self.layer2.line_extractor.extract_free_flow_travel_times()
        predictions = self.layer2.evolve_gcn(x_edges, a_hat, free_times)
        pred_tau = predictions["travel_time"][:, 0].detach().cpu().numpy()

        predicted_edge_times = {
            edge: float(pred_tau[i])
            for i, edge in enumerate(self.layer2.line_extractor.edge_list)
        }

        # -------------------------------------------------------------
        # STEP 2: LAYER 3 SYMBIOTIC MOBILITY MATCHING
        # -------------------------------------------------------------
        symbiotic_results = self.symbiotic_matcher.match_all_communities(
            communities=communities,
            pop_gen=self.pop_gen,
            transport_graph=self.transport
        )
        self.latest_symbiotic_results = symbiotic_results

        total_vuln_demand = sum(r.total_vulnerable_demand for r in symbiotic_results.values())
        total_vuln_matched = sum(r.matched_vulnerable_count for r in symbiotic_results.values())
        total_shuttle_dispatches = sum(len(r.shuttle_dispatches) for r in symbiotic_results.values())
        overall_symbiotic_rescue_rate = (
            (total_vuln_matched / total_vuln_demand) if total_vuln_demand > 0 else 1.0
        )

        # -------------------------------------------------------------
        # STEP 3: LAYER 3 STAGGERED COMMUNITY D* LITE SCHEDULING
        # -------------------------------------------------------------
        schedules = self.scheduler.schedule_all_communities(
            communities=communities,
            shelter_assignments=shelter_assignments,
            pop_gen=self.pop_gen,
            sim_time_sec=self.sim_time_sec,
            predicted_edge_times=predicted_edge_times
        )
        self.latest_schedules = schedules

        # Compile contraflow directives
        all_contraflow: List[Tuple[int, int]] = []
        for sched in schedules.values():
            all_contraflow.extend(sched.contraflow_activated_edges)

        # -------------------------------------------------------------
        # STEP 4: ZONE ROUTE & DEPARTURE TRANSLATION
        # -------------------------------------------------------------
        zone_routes: Dict[int, List[int]] = {}
        zone_deps: Dict[int, float] = {}

        for comm in communities:
            cid = comm["community_id"]
            sched = schedules.get(cid)
            if not sched:
                continue

            primary_path = sched.primary_corridor
            sec_path = sched.secondary_corridor
            split_ratio = sched.flow_split_primary_ratio
            dep_delay = sched.departure_delay_sec

            # Dwell delay from symbiotic boarding
            dwell_delay = 0.0
            if cid in symbiotic_results and symbiotic_results[cid].matched_vulnerable_count > 0:
                dwell_delay = 15.0

            # Assign routes to zones in community
            zones = comm["zones"]
            num_zones = len(zones)
            split_cutoff = int(math.ceil(num_zones * split_ratio))

            for idx, zid in enumerate(zones):
                if zid not in self.pop_gen.zones:
                    continue
                z_node = self.pop_gen.zones[zid].access_node_id

                # Select primary vs secondary path
                if sec_path and idx >= split_cutoff:
                    chosen_corridor = sec_path
                else:
                    chosen_corridor = primary_path

                # Connect zone access node to community corridor if not already at origin
                if chosen_corridor and chosen_corridor[0] == z_node:
                    full_route = list(chosen_corridor)
                else:
                    try:
                        connector = nx.shortest_path(
                            self.transport.G,
                            source=z_node,
                            target=chosen_corridor[0],
                            weight="travel_time_sec"
                        )
                        full_route = connector[:-1] + chosen_corridor
                    except (nx.NetworkXNoPath, nx.NodeNotFound, IndexError):
                        full_route = list(chosen_corridor) if chosen_corridor else [z_node]

                zone_routes[zid] = full_route

                if zid not in self.scheduled_zone_departures:
                    self.scheduled_zone_departures[zid] = dep_delay + dwell_delay

                zone_deps[zid] = self.scheduled_zone_departures[zid]

                # Check route switching oscillation
                if zid in self.prev_zone_routes and self.prev_zone_routes[zid] != full_route:
                    self.route_switch_count += 1

        self.prev_zone_routes = dict(zone_routes)

        # Collect zones with active symbiotic carpool matching
        carpooled_zones: Set[int] = set()
        for res in symbiotic_results.values():
            if res.matched_vulnerable_count > 0:
                for p in res.pairings:
                    carpooled_zones.add(p.recipient_zone)
                    carpooled_zones.add(p.donor_zone)

        # -------------------------------------------------------------
        # STEP 5: LAYER 1 CTM SIMULATION STEP
        # -------------------------------------------------------------
        sim_step_metrics = self.traffic_sim.step_simulation(
            dt_sec=dt_sec,
            route_directives=zone_routes,
            departure_schedules=zone_deps,
            contraflow_edges=all_contraflow,
            carpooled_zones=carpooled_zones
        )
        self.sim_time_sec = self.traffic_sim.sim_time_sec

        # -------------------------------------------------------------
        # STEP 6: PERFORMANCE METRICS & IEEE COMPLIANCE
        # -------------------------------------------------------------
        # Cumulative hazard exposure on packets currently in transit
        for pkt in self.traffic_sim.active_packets:
            if pkt.current_edge_idx < len(pkt.path_edges):
                u, v = pkt.path_edges[pkt.current_edge_idx]
                haz = float(self.transport.G[u][v].get("hazard_intensity", 0.0))
                if haz > 0.3:
                    # person-minutes exposed
                    self.cumulative_hazard_exposure += pkt.volume * (dt_sec / 60.0) * haz

        # Check shelter overflow (SORR)
        total_overflow = 0.0
        for sid, s in self.transport.shelters.items():
            if s.current_occupancy > s.capacity_max:
                total_overflow += (s.current_occupancy - s.capacity_max)
        self.shelter_overflow_count = int(total_overflow)

        # Evacuation Equity Ratio (VEER)
        # Average clearance progression of vulnerable vs general veh
        tot_evac_all = sim_step_metrics["total_evacuated_all"]
        tot_evac_vuln = sim_step_metrics["total_evacuated_vuln"]
        tot_evac_veh = sim_step_metrics["total_evacuated_veh"]

        rate_veh = (tot_evac_veh / max(1.0, self.pop_gen.aggregate_p_veh))
        rate_vuln = (tot_evac_vuln / max(1.0, self.pop_gen.aggregate_p_vuln))
        veer = (rate_veh / max(1e-4, rate_vuln)) if rate_vuln > 0 else 1.0

        return {
            "epoch": self.epoch_count,
            "sim_time_sec": self.sim_time_sec,
            "sim_step_metrics": sim_step_metrics,
            "layer2_snapshot": l2_snapshot,
            "symbiotic_overall_rescue_rate": round(overall_symbiotic_rescue_rate, 4),
            "symbiotic_matched_vuln_count": total_vuln_matched,
            "symbiotic_total_vuln_demand": total_vuln_demand,
            "shuttle_dispatches_count": total_shuttle_dispatches,
            "contraflow_edges_active": len(all_contraflow),
            "staggered_communities_count": len(schedules),
            "cumulative_hazard_exposure_person_min": round(self.cumulative_hazard_exposure, 1),
            "shelter_overflow_evacuees": self.shelter_overflow_count,
            "route_switches_total": self.route_switch_count,
            "vulnerable_equity_ratio": round(veer, 3)
        }
