#!/usr/bin/env python3
"""
NEXUS-EVAC Layer 1 End-to-End Verification & Diagnostic Suite
Tests:
  1. Multimodal Transportation Graph G_T(t) initialization & physics
  2. Spatio-temporal hazard propagation & BPR travel time degradation
  3. 200-zone synthetic population & 3-tier mobility distribution
  4. 4-Layer Multiplex Community Graph G_C(t) construction
  5. Inter-layer minimum s-t cut capacity drop under sudden bridge collapse
  6. Dual SUMO TraCI / Macroscopic CTM traffic simulation step execution
"""

import sys
import os
import time
import numpy as np

# Ensure backend package is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.config.simulation_assumptions import DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator
from backend.layer1_digital_twin.multiplex_community_graph import CoupledMultiplexGraphEngine
from backend.layer1_digital_twin.traffic_sim_bridge import TrafficSimulationBridge, SimulationMode


def print_header(title: str) -> None:
    print("\n" + "=" * 80)
    print(f"  {title.upper()}")
    print("=" * 80)


def print_table_row(cols: list, widths: list) -> None:
    row = " | ".join(str(c).ljust(w) for c, w in zip(cols, widths))
    print(f"| {row} |")


def print_table_divider(widths: list) -> None:
    row = "-+-".join("-" * w for w in widths)
    print(f"+-{row}-+")


def run_layer1_verification() -> bool:
    print_header("NEXUS-EVAC LAYER 1: DIGITAL TWIN & COUPLED GRAPH VERIFICATION")
    start_total_time = time.time()

    # ---------------------------------------------------------
    # STEP 1: Initialize Multimodal Transportation Graph G_T(0)
    # ---------------------------------------------------------
    print("\n[STEP 1] Initializing Transportation Graph G_T(0)...")
    transport = DynamicTransportationGraph(assumptions=DEFAULT_ASSUMPTIONS)
    t_init = transport.get_edge_telemetry()

    print(f"  -> Total Nodes:            {t_init['total_nodes']}")
    print(f"  -> Total Edges:            {t_init['total_edges']}")
    print(f"  -> River Crossing Bridges: {t_init['total_bridges']}")
    print(f"  -> Shelters Configured:    {t_init['shelters_count']} (Total Capacity: {t_init['total_shelter_capacity']:,} evacuees)")
    print(f"  -> Base Avg Travel Time:   {t_init['avg_active_bpr_travel_time_sec']}s")

    # Assertions
    assert t_init["total_nodes"] > 100, "Node count below expected minimum"
    assert t_init["total_edges"] > 200, "Edge count below expected minimum"
    assert t_init["total_bridges"] >= 8, "Expected at least 8 bridge segments (4 bidirectional bridges)"
    assert t_init["shelters_count"] == 8, "Expected exactly 8 emergency shelters"
    assert t_init["blocked_edges"] == 0, "No edges should be blocked at t=0"
    print("  [PASS] Transportation Graph G_T(0) initialized with full topological integrity.")

    # ---------------------------------------------------------
    # STEP 2: Initialize NOAA/FEMA Dynamic Hazard Engine
    # ---------------------------------------------------------
    print("\n[STEP 2] Initializing NOAA/FEMA Dynamic Hazard Engine...")
    hazard_engine = DynamicHazardEngine(assumptions=DEFAULT_ASSUMPTIONS, random_seed=42)
    print(f"  -> Active Hazard Fronts:   {len(hazard_engine.fronts)}")
    for front in hazard_engine.fronts:
        print(f"     * [{front.hazard_type.upper()}] {front.name} (Origin: ({front.origin_x}, {front.origin_y}), Speed: {front.speed} m/s)")

    # Assertions
    assert len(hazard_engine.fronts) >= 2, "Expected at least 2 active hazard fronts"
    print("  [PASS] Hazard Engine initialized.")

    # ---------------------------------------------------------
    # STEP 3: Initialize 200-Zone Synthetic Population & Mobility
    # ---------------------------------------------------------
    print("\n[STEP 3] Generating MATSim-Style Synthetic Population & Mobility Tiers...")
    pop_gen = PopulationMobilityGenerator(
        transport_graph=transport,
        assumptions=DEFAULT_ASSUMPTIONS,
        num_zones=200,
        target_total_population=30000,
        random_seed=42
    )
    p_init = pop_gen.get_aggregate_demand()

    print(f"  -> Generated Micro-Zones:  {p_init['total_zones']}")
    print(f"  -> Total Evacuee Demand:   {p_init['initial_population']:,}")
    print(f"     * Vehicular Tier (P_veh):   {p_init['remaining_vehicular']:,} ({p_init['remaining_vehicular']/p_init['initial_population']*100:.1f}%)")
    print(f"     * Pedestrian Tier (P_ped):  {p_init['remaining_pedestrian']:,} ({p_init['remaining_pedestrian']/p_init['initial_population']*100:.1f}%)")
    print(f"     * Vulnerable Tier (P_vuln): {p_init['remaining_vulnerable']:,} ({p_init['remaining_vulnerable']/p_init['initial_population']*100:.1f}%)")
    print(f"  -> Total Surplus Seats:    {p_init['total_surplus_seats']:,}")

    # Assertions
    assert p_init["total_zones"] == 200, "Zone count must equal 200"
    assert 25000 <= p_init["initial_population"] <= 35000, "Population should be ~30,000"
    assert p_init["remaining_vulnerable"] > 0, "Vulnerable evacuee count must be positive"
    assert p_init["total_surplus_seats"] > p_init["remaining_vulnerable"], "Surplus seats should cover vulnerable population"
    print("  [PASS] Synthetic population generated with correct 3-tier stratification.")

    # ---------------------------------------------------------
    # STEP 4: Build 4-Layer Multiplex Community Graph G_C(t)
    # ---------------------------------------------------------
    print("\n[STEP 4] Constructing 4-Layer Multiplex Community Graph G_C(0)...")
    multiplex_engine = CoupledMultiplexGraphEngine(
        transport_graph=transport,
        population_gen=pop_gen,
        assumptions=DEFAULT_ASSUMPTIONS
    )
    W_0 = multiplex_engine.update_all_layers()
    stats_0 = multiplex_engine.get_multiplex_summary_statistics()

    print(f"  -> Multiplex Dimensions:   {stats_0['num_zones']} x {stats_0['num_zones']}")
    print(f"  -> Layer 1 (Spatial) Density:     {stats_0['A_spat_density']:.4f} (Mean non-zero: {stats_0['A_spat_mean_non_zero']:.4f})")
    print(f"  -> Layer 2 (Hazard) Mean:        {stats_0['A_haz_mean']:.4f}")
    print(f"  -> Layer 3 (Mobility) Mean:      {stats_0['A_mob_mean']:.4f} (Max: {stats_0['A_mob_max']:.4f})")
    print(f"  -> Layer 4 (Route Overlap) Mean: {stats_0['A_route_mean']:.4f} (Density: {stats_0['A_route_density']:.4f})")
    print(f"  -> Composite W^C(0) Density:     {stats_0['W_composite_density']:.4f} (Max: {stats_0['W_composite_max']:.4f})")

    # Assertions
    assert multiplex_engine.A_spat.shape == (200, 200), "A_spat shape mismatch"
    assert multiplex_engine.A_haz.shape == (200, 200), "A_haz shape mismatch"
    assert multiplex_engine.A_mob.shape == (200, 200), "A_mob shape mismatch"
    assert multiplex_engine.A_route.shape == (200, 200), "A_route shape mismatch"
    assert W_0.shape == (200, 200), "Composite W shape mismatch"
    assert np.all(W_0 >= 0.0), "Composite affinity tensor must be non-negative"
    print("  [PASS] 4-Layer Multiplex Community Graph G_C(0) verified.")

    # ---------------------------------------------------------
    # STEP 5: Initialize Traffic Simulation Bridge (CTM Mode)
    # ---------------------------------------------------------
    print("\n[STEP 5] Initializing Unified Traffic Simulation Bridge (MACRO_CTM)...")
    sim_bridge = TrafficSimulationBridge(
        transport_graph=transport,
        population_gen=pop_gen,
        hazard_engine=hazard_engine,
        assumptions=DEFAULT_ASSUMPTIONS,
        mode=SimulationMode.MACRO_CTM
    )
    print(f"  -> Active Simulator Backend: {sim_bridge.current_mode.value}")
    assert sim_bridge.current_mode == SimulationMode.MACRO_CTM
    print("  [PASS] Traffic simulation bridge ready.")

    # ---------------------------------------------------------
    # STEP 6: Run 10 Dynamic Time Steps with Bridge Collapse at Step 5
    # ---------------------------------------------------------
    print_header("STEP 6: RUNNING 10 DYNAMIC SIMULATION STEPS WITH SUDDEN BRIDGE COLLAPSE")

    # South bank community subset for minimum cut monitoring
    # Zones in South Bank with IDs 1000 to 1040
    monitored_south_zones = [zid for zid in pop_gen.zones.keys() if pop_gen.zones[zid].y < 2000.0][:25]
    print(f"Monitoring Inter-Layer Cut Capacity E_TC(t) for {len(monitored_south_zones)} South-Bank micro-zones...")

    cut_cap_initial = multiplex_engine.compute_community_cut_capacity(monitored_south_zones)
    print(f"  -> Initial Bottleneck Cut Capacity (Step 0): {cut_cap_initial['cut_capacity_vpmin']:.1f} evacuees/min")
    print(f"  -> Initial Identified Bottleneck Cut Edges:  {cut_cap_initial['cut_edges_count']}")

    col_widths = [6, 10, 14, 14, 18, 16, 16]
    headers = ["Step", "Sim Time", "Active Edges", "Blocked Edges", "Avg BPR Time (s)", "Cut Cap (v/min)", "Evacuated"]
    print_table_divider(col_widths)
    print_table_row(headers, col_widths)
    print_table_divider(col_widths)

    cut_capacities = []
    blocked_edges_history = []
    bpr_times = []

    dt_sec = 60.0  # 1 minute per step

    for step in range(1, 11):
        # AT STEP 5: INJECT SUDDEN BRIDGE COLLAPSE ON BRIDGE 1 AND BRIDGE 2
        if step == 5:
            print("\n  >>> [CHAOS INJECTION @ STEP 5] Severe storm surge triggers structural collapse of Bridge 1 & 2! <<<")
            # Bridge 1 & 2 midpoints: 9000, 9001
            hazard_engine.inject_road_blockage(402, 9000)
            hazard_engine.inject_road_blockage(9000, 602)
            hazard_engine.inject_road_blockage(405, 9001)
            hazard_engine.inject_road_blockage(9001, 605)

        # Advance simulation step
        step_metrics = sim_bridge.step_simulation(dt_sec=dt_sec)

        # Update multiplex layers
        multiplex_engine.update_all_layers()

        # Measure cut capacity for monitored community
        cut_info = multiplex_engine.compute_community_cut_capacity(monitored_south_zones)
        cut_cap = cut_info["cut_capacity_vpmin"]
        cut_capacities.append(cut_cap)

        blocked_edges_history.append(step_metrics["blocked_road_edges"])
        bpr_times.append(step_metrics["avg_bpr_travel_time_sec"])

        row = [
            f"#{step}",
            f"{step_metrics['sim_time_sec']:.0f}s",
            f"{step_metrics['active_road_edges']}",
            f"{step_metrics['blocked_road_edges']}",
            f"{step_metrics['avg_bpr_travel_time_sec']:.1f}",
            f"{cut_cap:.1f}",
            f"{int(step_metrics['total_evacuated_all']):,}"
        ]
        print_table_row(row, col_widths)

    print_table_divider(col_widths)

    # ---------------------------------------------------------
    # STEP 7: Comprehensive Mathematical & Topological Assertions
    # ---------------------------------------------------------
    print_header("STEP 7: COMPREHENSIVE MATHEMATICAL & TOPOLOGICAL ASSERTIONS")

    # 1. Edge blockage growth verification
    print("  Assertion 1: Hazard propagation correctly blocks inundated and failed edges...")
    assert blocked_edges_history[-1] > blocked_edges_history[0], (
        f"Blocked edges should increase: {blocked_edges_history[0]} -> {blocked_edges_history[-1]}"
    )
    print(f"  [PASS] Blocked edges grew from {blocked_edges_history[0]} to {blocked_edges_history[-1]}.")

    # 2. Bridge failure impact verification
    print("  Assertion 2: Sudden bridge failure at Step 5 creates an immediate jump in blocked edges...")
    assert blocked_edges_history[4] > blocked_edges_history[3], (
        f"Step 5 blocked edges ({blocked_edges_history[4]}) must exceed Step 4 ({blocked_edges_history[3]})"
    )
    print(f"  [PASS] Step 5 blockage detected: {blocked_edges_history[3]} -> {blocked_edges_history[4]} edges.")

    # 3. Minimum s-t Cut Capacity Drop Verification
    print("  Assertion 3: Inter-layer minimum s-t cut capacity drops when river crossing bridges fail...")
    cut_before_collapse = cut_capacities[3]  # Step 4
    cut_after_collapse = cut_capacities[4]   # Step 5
    assert cut_after_collapse < cut_before_collapse, (
        f"Cut capacity must strictly drop after bridge collapse: {cut_before_collapse} -> {cut_after_collapse}"
    )
    print(f"  [PASS] Cut capacity dropped from {cut_before_collapse:.1f} to {cut_after_collapse:.1f} vpmin (-{100*(1 - cut_after_collapse/cut_before_collapse):.1f}% reduction).")

    # 4. Travel Time Degradation
    print("  Assertion 4: Average BPR travel time increases under hazard and bottleneck constriction...")
    assert bpr_times[-1] >= bpr_times[0], f"Travel times should degrade: {bpr_times[0]} -> {bpr_times[-1]}"
    print(f"  [PASS] Average BPR travel time degraded from {bpr_times[0]:.1f}s to {bpr_times[-1]:.1f}s.")

    # 5. Evacuation Progress
    print("  Assertion 5: Macroscopic CTM engine moves evacuees into shelters...")
    total_evacuated = step_metrics["total_evacuated_all"]
    assert total_evacuated > 0, "Total evacuated count must be greater than zero"
    print(f"  [PASS] Successfully evacuated {int(total_evacuated):,} citizens across tiers into safe shelters.")

    # 6. Multiplex G_C(t) Dynamic Evolution
    print("  Assertion 6: Multiplex matrices dynamically evolve with time...")
    stats_final = multiplex_engine.get_multiplex_summary_statistics()
    assert stats_final["A_haz_mean"] > stats_0["A_haz_mean"], "Hazard layer mean must increase as storm surge expands"
    print(f"  [PASS] Layer 2 (Hazard) mean affinity increased from {stats_0['A_haz_mean']:.4f} to {stats_final['A_haz_mean']:.4f}.")

    # 7. Snapshot Export Integrity
    print("  Assertion 7: Verify GeoJSON/JSON snapshot export...")
    snapshot = sim_bridge.export_snapshot()
    assert "timestamp_sec" in snapshot
    assert "network_telemetry" in snapshot
    assert "population_telemetry" in snapshot
    assert len(snapshot["shelters"]) == 8
    print("  [PASS] Snapshot export verified with valid schema.")

    total_duration = time.time() - start_total_time
    print_header(f"ALL LAYER 1 VERIFICATION TESTS PASSED SUCCESSFULLY (Duration: {total_duration:.2f}s)")
    return True


if __name__ == "__main__":
    success = run_layer1_verification()
    sys.exit(0 if success else 1)

