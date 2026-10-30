"""
NEXUS-EVAC Intra-Community Symbiotic Mobility Matcher
Solves minimum-time capacitated bipartite matching inside each community K_k(t):
pairs household vehicles having surplus seating capacity S_u^surplus with adjacent
vulnerable residents P_v^vuln within a 250-400m catchment radius prior to arterial entry,
and dispatches emergency transit shuttles for residual unmatched evacuees.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Set
import math
import numpy as np
from scipy.optimize import linprog

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator, ZonePopulationDemand


@dataclass
class SymbioticPairing:
    """Represents a matched donor vehicle zone and recipient vulnerable zone."""
    donor_zone: int
    recipient_zone: int
    seats_matched: int
    pickup_dist_m: float
    pickup_time_sec: float
    boarding_dwell_sec: float


@dataclass
class ShuttleDispatch:
    """Represents an emergency shuttle dispatch for unmatched vulnerable residents."""
    recipient_zone: int
    unmatched_vuln_count: int
    priority_score: float
    required_shuttles: int  # e.g., 1 shuttle per 15-20 vulnerable persons


@dataclass
class SymbioticMatchResult:
    """Complete bipartite matching solution for a community K_k."""
    community_id: int
    total_vulnerable_demand: int
    total_surplus_seats: int
    matched_vulnerable_count: int
    unmatched_vulnerable_count: int
    symbiotic_rescue_rate: float  # matched / total_vulnerable
    effective_boarding_delay_sec: float
    pairings: List[SymbioticPairing] = field(default_factory=list)
    shuttle_dispatches: List[ShuttleDispatch] = field(default_factory=list)


class SymbioticMobilityMatcher:
    """
    Intra-Community Symbiotic Bipartite Matcher.
    Solves the minimum-time capacitated matching problem:
      min sum_{u, v} (tau_pickup(u, v) + tau_board) * x_uv + M_shuttle * sum_v u_v^shuttle
    Subject to:
      sum_v x_uv <= S_u^surplus(t)
      sum_u x_uv + u_v^shuttle = P_v^vuln(t)
      x_uv = 0 if d(u, v) > r_pickup_max
    """

    def __init__(
        self,
        assumptions: Optional[SimulationAssumptions] = None,
        local_driving_speed_mps: float = 8.33,  # 30 km/h local residential speed
        shuttle_penalty_cost: float = 10000.0,
        shuttle_capacity: int = 16
    ):
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.v_local = local_driving_speed_mps
        self.m_shuttle = shuttle_penalty_cost
        self.shuttle_cap = shuttle_capacity

    def solve_community_symbiotic_matching(
        self,
        community: Dict[str, Any],
        pop_gen: PopulationMobilityGenerator,
        transport_graph: DynamicTransportationGraph,
        urgency_factor: float = 1.0
    ) -> SymbioticMatchResult:
        """
        Solves capacitated matching inside community dict:
          community = {'community_id': int, 'zones': [z_1, z_2, ...]}
        """
        cid = community.get("community_id", 0)
        zone_ids = community.get("zones", [])

        # 1. Identify Donors (S_u^surplus > 0) and Recipients (P_v^vuln > 0)
        donors: List[Tuple[int, int]] = []      # (zone_id, surplus_seats)
        recipients: List[Tuple[int, int]] = []  # (zone_id, vuln_demand)

        kappa = self.assumptions.avg_spare_seats_per_vehicle

        for zid in zone_ids:
            if zid in pop_gen.zones:
                z = pop_gen.zones[zid]
                s_u = z.calculate_surplus_seats(kappa)
                p_v = z.p_vuln
                if s_u > 0:
                    donors.append((zid, s_u))
                if p_v > 0:
                    recipients.append((zid, p_v))

        total_vuln = sum(r[1] for r in recipients)
        total_surplus = sum(d[1] for d in donors)

        if total_vuln == 0:
            return SymbioticMatchResult(
                community_id=cid,
                total_vulnerable_demand=0,
                total_surplus_seats=total_surplus,
                matched_vulnerable_count=0,
                unmatched_vulnerable_count=0,
                symbiotic_rescue_rate=1.0,
                effective_boarding_delay_sec=0.0
            )

        if not donors:
            # All vulnerable require shuttles
            dispatches = [
                ShuttleDispatch(
                    recipient_zone=zid,
                    unmatched_vuln_count=demand,
                    priority_score=pop_gen.zones[zid].local_hazard + 0.5 * pop_gen.zones[zid].panic_state,
                    required_shuttles=int(math.ceil(demand / self.shuttle_cap))
                )
                for zid, demand in recipients
            ]
            return SymbioticMatchResult(
                community_id=cid,
                total_vulnerable_demand=total_vuln,
                total_surplus_seats=0,
                matched_vulnerable_count=0,
                unmatched_vulnerable_count=total_vuln,
                symbiotic_rescue_rate=0.0,
                effective_boarding_delay_sec=0.0,
                shuttle_dispatches=dispatches
            )

        # 2. Curbside pickup radius threshold
        base_radius = self.assumptions.symbiotic_pickup_radius_m  # 250m
        # Under high urgency/panic, expand pickup radius up to 400m
        r_pickup_max = min(400.0, base_radius * max(1.0, urgency_factor))

        num_d = len(donors)
        num_r = len(recipients)

        # Number of variables:
        # num_d * num_r (carpool variables x_uv) + num_r (shuttle variables u_v)
        num_vars = num_d * num_r + num_r

        # Objective vector c:
        # c_uv = tau_pickup(u, v) + tau_board
        # c_shuttle_v = M_shuttle
        c_obj = np.zeros(num_vars, dtype=np.float64)
        bounds = []

        dwell_mean = self.assumptions.symbiotic_boarding_dwell_mean_sec  # 180s

        dist_matrix = np.zeros((num_d, num_r), dtype=np.float64)
        time_matrix = np.zeros((num_d, num_r), dtype=np.float64)

        for i, (u_id, s_u) in enumerate(donors):
            u_zone = pop_gen.zones[u_id]
            for j, (v_id, p_v) in enumerate(recipients):
                v_zone = pop_gen.zones[v_id]
                dist = math.hypot(u_zone.x - v_zone.x, u_zone.y - v_zone.y)
                dist_matrix[i, j] = dist

                var_idx = i * num_r + j

                if dist <= r_pickup_max:
                    pickup_time = dist / self.v_local
                    time_matrix[i, j] = pickup_time
                    c_obj[var_idx] = pickup_time + dwell_mean
                    # Upper bound on flow on this edge
                    bounds.append((0.0, min(s_u, p_v)))
                else:
                    # Infeasible: exceed catchment radius
                    c_obj[var_idx] = self.m_shuttle * 2.0
                    bounds.append((0.0, 0.0))

        # Shuttle fallback variables u_v for each recipient j
        for j, (v_id, p_v) in enumerate(recipients):
            shuttle_idx = num_d * num_r + j
            c_obj[shuttle_idx] = self.m_shuttle
            bounds.append((0.0, p_v))

        # 3. Constraint Formulation:
        # A_ub * x <= b_ub (Donor capacity constraints: sum_j x_ij <= S_i)
        A_ub = np.zeros((num_d, num_vars), dtype=np.float64)
        b_ub = np.zeros(num_d, dtype=np.float64)

        for i, (u_id, s_u) in enumerate(donors):
            for j in range(num_r):
                A_ub[i, i * num_r + j] = 1.0
            b_ub[i] = float(s_u)

        # A_eq * x == b_eq (Vulnerable coverage constraints: sum_i x_ij + u_j == P_j)
        A_eq = np.zeros((num_r, num_vars), dtype=np.float64)
        b_eq = np.zeros(num_r, dtype=np.float64)

        for j, (v_id, p_v) in enumerate(recipients):
            for i in range(num_d):
                A_eq[j, i * num_r + j] = 1.0
            A_eq[j, num_d * num_r + j] = 1.0  # shuttle variable
            b_eq[j] = float(p_v)

        # 4. Solve with SciPy HiGHS Solver
        res = linprog(
            c=c_obj,
            A_ub=A_ub,
            b_ub=b_ub,
            A_eq=A_eq,
            b_eq=b_eq,
            bounds=bounds,
            method="highs"
        )

        pairings: List[SymbioticPairing] = []
        shuttle_dispatches: List[ShuttleDispatch] = []
        matched_count = 0
        max_dwell_delay = 0.0

        if res.success:
            sol = res.x
            # Extract pairings
            for i, (u_id, s_u) in enumerate(donors):
                for j, (v_id, p_v) in enumerate(recipients):
                    val = sol[i * num_r + j]
                    matched_seats = int(round(val))
                    if matched_seats > 0:
                        dist_m = float(dist_matrix[i, j])
                        p_time = float(time_matrix[i, j])
                        pairings.append(SymbioticPairing(
                            donor_zone=u_id,
                            recipient_zone=v_id,
                            seats_matched=matched_seats,
                            pickup_dist_m=round(dist_m, 1),
                            pickup_time_sec=round(p_time, 1),
                            boarding_dwell_sec=round(dwell_mean, 1)
                        ))
                        matched_count += matched_seats
                        delay = p_time + dwell_mean
                        if delay > max_dwell_delay:
                            max_dwell_delay = delay

            # Extract residual shuttle dispatches
            for j, (v_id, p_v) in enumerate(recipients):
                unmatched = int(round(sol[num_d * num_r + j]))
                if unmatched > 0:
                    v_zone = pop_gen.zones[v_id]
                    p_score = v_zone.local_hazard + 0.5 * v_zone.panic_state
                    shuttle_dispatches.append(ShuttleDispatch(
                        recipient_zone=v_id,
                        unmatched_vuln_count=unmatched,
                        priority_score=round(p_score, 3),
                        required_shuttles=int(math.ceil(unmatched / self.shuttle_cap))
                    ))
        else:
            # Fallback greedy heuristic if LP solver fails
            for j, (v_id, p_v) in enumerate(recipients):
                shuttle_dispatches.append(ShuttleDispatch(
                    recipient_zone=v_id,
                    unmatched_vuln_count=p_v,
                    priority_score=0.5,
                    required_shuttles=int(math.ceil(p_v / self.shuttle_cap))
                ))

        unmatched_count = max(0, total_vuln - matched_count)
        rescue_rate = (matched_count / total_vuln) if total_vuln > 0 else 1.0

        return SymbioticMatchResult(
            community_id=cid,
            total_vulnerable_demand=total_vuln,
            total_surplus_seats=total_surplus,
            matched_vulnerable_count=matched_count,
            unmatched_vulnerable_count=unmatched_count,
            symbiotic_rescue_rate=round(rescue_rate, 4),
            effective_boarding_delay_sec=round(max_dwell_delay, 1),
            pairings=pairings,
            shuttle_dispatches=shuttle_dispatches
        )

    def match_all_communities(
        self,
        communities: List[Dict[str, Any]],
        pop_gen: PopulationMobilityGenerator,
        transport_graph: DynamicTransportationGraph
    ) -> Dict[int, SymbioticMatchResult]:
        """Runs symbiotic matching across all detected evacuation communities."""
        results = {}
        for comm in communities:
            cid = comm.get("community_id", 0)
            res = self.solve_community_symbiotic_matching(
                community=comm,
                pop_gen=pop_gen,
                transport_graph=transport_graph
            )
            results[cid] = res
        return results

