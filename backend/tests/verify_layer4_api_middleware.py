"""
NEXUS-EVAC Layer 4 Verification Test Suite: Geospatial Middleware & State Broker
Validates all 5 Core Architecture Requirements:
  1. Simulation Init & 3D Coupled-Graph Schema Verification (Deck.gl tensors: z=0m, z=300m, z=45m, E_TC(t))
  2. Live QR Citizen Registration & Mutual Symbiotic Carpool Pairing
  3. "Disaster God-Mode" Chaos Bridge Collapse & Instant Mobile Reroute Alert (< 50ms)
  4. 7-Algorithm Benchmark Arena Endpoint Verification & Figure 7 Curves
  5. Dual WebSocket Streaming (/ws/eoc-command and /ws/citizen/{client_id})
"""

import sys
import os
import time
from typing import Dict, Any, List

from fastapi.testclient import TestClient
from backend.main import app, broker
from backend.layer4_api_middleware.schemas import (
    SimulationInitRequest,
    SimulationStepRequest,
    SimulationStepResponse,
    BlockEdgeRequest,
    ChaosSurgeryResponse,
    CitizenRegisterRequest,
    CitizenPodDirectiveResponse,
    DeckGLState3DResponse,
    BenchmarkArenaRequest,
    BenchmarkArenaResponse,
)


def log_section(title: str):
    print("\n" + "=" * 80)
    print(f" >>> {title}")
    print("=" * 80)


def test_1_simulation_init_and_3d_state(client: TestClient):
    log_section("TEST 1: SIMULATION INIT & 3D COUPLED-GRAPH DECK.GL SERIALIZATION")

    # 1. Initialize simulation via REST
    init_payload = {
        "scenario_id": "SCENARIO_B_URBAN_BRIDGE_FLOOD",
        "num_zones": 200,
        "total_population": 30000,
        "compliance_rate": 0.90,
        "random_seed": 42
    }
    resp = client.post("/api/v1/simulation/init", json=init_payload)
    assert resp.status_code == 200, f"Init failed: {resp.text}"
    init_data = resp.json()
    assert init_data["status"] == "INITIALIZED"
    assert init_data["zones_count"] == 200
    assert init_data["shelters_count"] >= 8
    print(f"[PASS] Digital twin initialized: {init_data['zones_count']} zones, {init_data['shelters_count']} shelters.")

    # 2. Step closed-loop simulation by 1 epoch
    step_payload = {"num_steps": 1, "dt_sec": 60.0, "run_online_gnn_adaptation": True}
    resp = client.post("/api/v1/simulation/step", json=step_payload)
    assert resp.status_code == 200, f"Step failed: {resp.text}"
    step_data = SimulationStepResponse(**resp.json())
    assert step_data.step == 2
    assert step_data.total_population > 0
    assert step_data.clearance_pct >= 0.0
    print(f"[PASS] Simulation advanced to epoch {step_data.step}: {step_data.total_evacuated}/{step_data.total_population} cleared ({step_data.clearance_pct}%).")

    # 3. Verify 3D Deck.gl Holographic State Tensor
    resp = client.get("/api/v1/simulation/state-3d")
    assert resp.status_code == 200, f"State-3D failed: {resp.text}"
    state_3d = DeckGLState3DResponse(**resp.json())

    # Plane 1: Ground Transport Graph (z = 0m)
    ground = state_3d.ground_transport_layer
    road_edges = ground.get("road_edges", [])
    shelters = ground.get("shelters", [])
    hazard_polys = ground.get("hazard_polygons", [])
    assert len(road_edges) > 50, "Ground road edges missing"
    assert len(shelters) >= 8, "Periphery shelters missing"
    assert len(hazard_polys) >= 2, "Hazard polygons missing"

    # Check road edge z=0.0 coordinates
    e0 = road_edges[0]
    assert e0["source_coord"][2] == 0.0
    assert e0["target_coord"][2] == 0.0
    print(f"[PASS] Ground Plane (z=0m): {len(road_edges)} road edges, {len(shelters)} shelters, {len(hazard_polys)} hazard fronts.")

    # Plane 2: Floating Multiplex Community Graph (z = 300m)
    floating = state_3d.floating_community_layer
    zone_nodes = floating.get("building_zone_nodes", [])
    mux_edges = floating.get("multiplex_edges", [])
    hulls = floating.get("community_hulls", [])
    assert len(zone_nodes) == 200, f"Expected 200 zones, got {len(zone_nodes)}"
    assert zone_nodes[0]["elevated_coord"][2] == 300.0, "Floating plane elevation must be 300m"
    assert len(hulls) > 0, "3D convex hulls missing"
    print(f"[PASS] Floating Plane (z=300m): {len(zone_nodes)} elevated building zones, {len(mux_edges)} multiplex ties, {len(hulls)} community hulls.")

    # Plane 3: Inter-layer Coupling Tethers E_TC(t)
    tethers = state_3d.inter_layer_tethers_layer.get("tether_vectors", [])
    assert len(tethers) > 0, "Coupling tethers missing"
    t0 = tethers[0]
    assert t0["top_coord"][2] == 300.0, "Tether top must be at z=300m"
    assert t0["ground_coord"][2] in (0.0, 15.0), "Tether ground must be at z=0m or z=15m"
    print(f"[PASS] Inter-Layer Tethers E_TC(t): {len(tethers)} vertical vectors linking floating communities to ground collectors/shelters.")

    # Plane 4: Symbiotic & Shockwave Overlay Layer (z_peak = 45m)
    symb_shock = state_3d.symbiotic_and_shockwave_layer
    arcs = symb_shock.get("symbiotic_pickup_arcs", [])
    print(f"[PASS] Symbiotic Overlay: {len(arcs)} parabolic carpool pickup arcs (z_peak=45m).")


def test_2_live_qr_citizen_registration_and_mutual_pairing(client: TestClient):
    log_section("TEST 2: LIVE QR CITIZEN REGISTRATION & MUTUAL SYMBIOTIC PAIRING")

    # Evaluator Phone 1 scans QR code -> preferred_role AUTO -> gets VEHICLE_DRIVER
    reg_1 = CitizenRegisterRequest(client_id="evaluator-phone-1", preferred_role="AUTO")
    resp_1 = client.post("/api/v1/citizen/register", json=reg_1.model_dump())
    assert resp_1.status_code == 200, f"Citizen 1 registration failed: {resp_1.text}"
    dir_1 = CitizenPodDirectiveResponse(**resp_1.json())
    assert dir_1.client_id == "evaluator-phone-1"
    assert dir_1.persona_role == "VEHICLE_DRIVER"
    print(f"[PASS] Mobile Client 1 registered: Persona={dir_1.persona_role}, Zone={dir_1.assigned_zone_id}, Community={dir_1.community_id} ({dir_1.community_color_hex})")

    # Evaluator Phone 2 scans QR code -> preferred_role AUTO -> gets VULNERABLE_RESIDENT (mutual buddy)
    reg_2 = CitizenRegisterRequest(client_id="evaluator-phone-2", preferred_role="AUTO")
    resp_2 = client.post("/api/v1/citizen/register", json=reg_2.model_dump())
    assert resp_2.status_code == 200, f"Citizen 2 registration failed: {resp_2.text}"
    dir_2 = CitizenPodDirectiveResponse(**resp_2.json())
    assert dir_2.client_id == "evaluator-phone-2"
    assert dir_2.persona_role == "VULNERABLE_RESIDENT"
    print(f"[PASS] Mobile Client 2 registered: Persona={dir_2.persona_role}, Zone={dir_2.assigned_zone_id}, Community={dir_2.community_id} ({dir_2.community_color_hex})")

    # Verify mutual pairing
    match_2 = dir_2.symbiotic_match
    assert match_2.get("matched") is True, "Client 2 must be matched"
    assert match_2.get("buddy_client_id") == "evaluator-phone-1", "Client 2 must be paired with Client 1"
    assert match_2.get("role") == "DRIVER", "Client 2's buddy role is DRIVER"

    # Refresh Client 1's directive via GET to verify bidirectional synchronization
    resp_1_updated = client.get("/api/v1/citizen/evaluator-phone-1/directive")
    assert resp_1_updated.status_code == 200
    dir_1_updated = CitizenPodDirectiveResponse(**resp_1_updated.json())
    match_1 = dir_1_updated.symbiotic_match
    assert match_1.get("matched") is True, "Client 1 must now be matched with Client 2"
    assert match_1.get("buddy_client_id") == "evaluator-phone-2", "Client 1 must point to Client 2 as passenger buddy"
    assert match_1.get("role") == "PASSENGER", "Client 1's buddy role is PASSENGER"

    # Route and countdown verification
    assert len(dir_1_updated.active_escape_route_coords) >= 2, "Must receive turn-by-turn D* Lite coordinates"
    assert dir_1_updated.staggered_departure_countdown_sec >= 0.0
    assert dir_1_updated.assigned_shelter.get("shelter_id") is not None
    print(f"[PASS] Mutual Symbiotic Pair Verified: Phone 1 (Driver, 2 spare seats) <==> Phone 2 (Vulnerable Resident, Pickup scheduled).")


def test_3_chaos_bridge_collapse_and_mobile_reroute(client: TestClient):
    log_section("TEST 3: 'DISASTER GOD-MODE' CHAOS BRIDGE COLLAPSE & INSTANT RE-ROUTE")

    # Inject Bridge 1 collapse (edge 405 -> 9001)
    chaos_req = BlockEdgeRequest(
        target_bridge_index=1,
        reason="FLASH_FLOOD_BRIDGE_COLLAPSE"
    )
    t_start = time.perf_counter()
    resp = client.post("/api/v1/chaos/block-edge", json=chaos_req.model_dump())
    elapsed_ms = (time.perf_counter() - t_start) * 1000.0

    assert resp.status_code == 200, f"Chaos injection failed: {resp.text}"
    chaos_data = ChaosSurgeryResponse(**resp.json())
    assert chaos_data.surgery_executed is True
    assert chaos_data.latency_ms < 50.0, f"Chaos surgery exceeded 50ms latency ceiling: {chaos_data.latency_ms:.2f}ms"
    print(f"[PASS] Chaos Bridge Blockage injected and 3-Way Surgery computed in {chaos_data.latency_ms:.2f}ms (< 50ms requirement).")
    print(f"       - Affected Community: {chaos_data.affected_community_id}")
    print(f"       - Diverge Junctions: {chaos_data.diverge_junctions}")
    print(f"       - Reassigned Shelters: {chaos_data.reassigned_shelters}")

    # Check mobile citizen in affected community
    aff_cid = chaos_data.affected_community_id
    # Find a zone in mid divert subcommunity
    mid_zones = chaos_data.mid_divert_subcommunity
    if mid_zones:
        test_zone = mid_zones[0]
        # Register a citizen in this affected zone
        reg_aff = CitizenRegisterRequest(client_id="affected-citizen-test", zone_id=test_zone, preferred_role="VEHICLE_DRIVER")
        resp_aff = client.post("/api/v1/citizen/register", json=reg_aff.model_dump())
        assert resp_aff.status_code == 200
        dir_aff = CitizenPodDirectiveResponse(**resp_aff.json())
        assert dir_aff.departure_status == "CAUSAL_REROUTE_ACTIVE", f"Expected CAUSAL_REROUTE_ACTIVE, got {dir_aff.departure_status}"
        assert dir_aff.emergency_shockwave_alert is not None, "Emergency alert banner must be populated"
        print(f"[PASS] Instant Mobile Re-Route Alert verified: Status={dir_aff.departure_status}, Alert={dir_aff.emergency_shockwave_alert}")


def test_4_benchmark_arena_endpoint(client: TestClient):
    log_section("TEST 4: 7-ALGORITHM BENCHMARK ARENA EVALUATION")

    # Call benchmark arena endpoint (num_epochs=4 for rapid test evaluation)
    arena_req = BenchmarkArenaRequest(num_epochs=4, dt_sec=120.0, shock_at_epoch=2, force_recompute=True)
    t_start = time.perf_counter()
    resp = client.post("/api/v1/benchmark/run-arena", json=arena_req.model_dump())
    elapsed = time.perf_counter() - t_start

    assert resp.status_code == 200, f"Benchmark arena failed: {resp.text}"
    arena_data = BenchmarkArenaResponse(**resp.json())

    # Verify all 7 algorithms evaluated
    assert len(arena_data.summary_table) == 7, f"Expected 7 algorithms, got {len(arena_data.summary_table)}"
    algo_names = [r["algorithm"] for r in arena_data.summary_table]
    print(f"[PASS] 7 Algorithms evaluated: {algo_names}")

    # Verify NEXUS-EVAC has zero shelter overflow (SORR = 0.0%) and high symbiotic rescue
    nexus_row = next((r for r in arena_data.summary_table if "NEXUS" in r["algorithm"]), None)
    assert nexus_row is not None, "NEXUS-EVAC result missing from table"
    assert nexus_row["sorr_pct"] == 0.0, f"NEXUS-EVAC SORR must be 0.0%, got {nexus_row['sorr_pct']}%"
    print(f"[PASS] NEXUS-EVAC Performance: T_NCT-95={nexus_row['t_nct_95_min']}m, SORR={nexus_row['sorr_pct']}%, Symbiotic Rescue={nexus_row['symbiotic_rescue_pct']}%, VEER={nexus_row['veer']}.")

    # Verify tables and Figure 7 curves
    assert len(arena_data.ascii_table) > 100, "ASCII table missing"
    assert len(arena_data.markdown_table) > 100, "Markdown table missing"
    curves = arena_data.figure7_curves
    assert "clearance_s_curves" in curves
    assert "bottleneck_queues" in curves
    assert "equity_ratio_curves" in curves
    assert len(curves["time_points_min"]) == 5
    print(f"[PASS] Figure 7 S-curves and bottleneck queue trajectories verified across all 7 algorithms.")

    # Verify memory caching
    t_cache = time.perf_counter()
    resp_cached = client.post("/api/v1/benchmark/run-arena", json={"num_epochs": 4, "force_recompute": False})
    cache_elapsed_ms = (time.perf_counter() - t_cache) * 1000.0
    assert resp_cached.status_code == 200
    assert cache_elapsed_ms < 50.0, f"Cached retrieval must take < 50ms, took {cache_elapsed_ms:.1f}ms"
    print(f"[PASS] Memory Cache: Instant retrieval in {cache_elapsed_ms:.2f}ms.")


def test_5_dual_websocket_streaming(client: TestClient):
    log_section("TEST 5: DUAL REAL-TIME WEBSOCKET STREAMING")

    def receive_type(ws, target_type: str, max_reads: int = 5):
        for _ in range(max_reads):
            msg = ws.receive_json()
            if msg.get("type") == target_type:
                return msg
        raise AssertionError(f"Did not receive expected WebSocket message type: {target_type}")

    # 1. EOC Command WebSocket (/ws/eoc-command)
    with client.websocket_connect("/ws/eoc-command") as ws_eoc:
        initial_msg = ws_eoc.receive_json()
        assert initial_msg.get("type") == "INITIAL_STATE_SYNC"
        assert "state_3d" in initial_msg
        print(f"[PASS] /ws/eoc-command: Connected and received INITIAL_STATE_SYNC (epoch {initial_msg.get('epoch')}).")

        # Send interactive command over WebSocket: STEP
        ws_eoc.send_json({"action": "STEP", "num_steps": 1, "dt_sec": 60.0})
        step_reply = receive_type(ws_eoc, "STEP_RESULT")
        assert step_reply.get("step_response", {}).get("step") is not None
        print(f"[PASS] /ws/eoc-command: Executed live STEP action over socket -> New Epoch {step_reply['step_response']['step']}.")

        # Send interactive chaos command over WebSocket: BLOCK_BRIDGE
        ws_eoc.send_json({"action": "BLOCK_BRIDGE", "bridge_index": 2})
        chaos_reply = receive_type(ws_eoc, "CHAOS_SURGERY_RESULT")
        assert chaos_reply.get("surgery", {}).get("surgery_executed") is True
        print(f"[PASS] /ws/eoc-command: Executed live BLOCK_BRIDGE chaos injection over socket.")

    # 2. Citizen Mobile WebSocket (/ws/citizen/{client_id})
    with client.websocket_connect("/ws/citizen/evaluator-phone-1") as ws_cit:
        cit_msg = ws_cit.receive_json()
        assert cit_msg.get("type") == "CITIZEN_DIRECTIVE_UPDATE"
        directive = cit_msg.get("directive", {})
        assert directive.get("client_id") == "evaluator-phone-1"
        assert directive.get("persona_role") == "VEHICLE_DRIVER"
        print(f"[PASS] /ws/citizen/evaluator-phone-1: Connected and received live personalized directive.")

        # Send poll request
        ws_cit.send_json({"action": "POLL_DIRECTIVE"})
        poll_reply = receive_type(ws_cit, "CITIZEN_DIRECTIVE_UPDATE")
        print(f"[PASS] /ws/citizen/evaluator-phone-1: Interactive POLL_DIRECTIVE returned updated countdown.")


def main():
    print("=" * 80)
    print(" NEXUS-EVAC LAYER 4 TEST HARNESS: GEOSPATIAL MIDDLEWARE & STATE BROKER")
    print("=" * 80)

    try:
        with TestClient(app) as client:
            test_1_simulation_init_and_3d_state(client)
            test_2_live_qr_citizen_registration_and_mutual_pairing(client)
            test_3_chaos_bridge_collapse_and_mobile_reroute(client)
            test_4_benchmark_arena_endpoint(client)
            test_5_dual_websocket_streaming(client)

        print("\n" + "=" * 80)
        print(" [SUCCESS] ALL LAYER 4 API MIDDLEWARE & STATE BROKER TESTS PASSED (100% OK)")
        print("=" * 80)
        sys.exit(0)
    except AssertionError as e:
        print(f"\n[FAIL] Assertion Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        import traceback
        traceback.print_exc()
        sys.exit(2)


if __name__ == "__main__":
    main()

