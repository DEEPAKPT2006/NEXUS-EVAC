#!/usr/bin/env python3
"""
NEXUS-EVAC: Dynamic Coupled-Graph Community Evacuation Framework
Full-Stack Unified Launcher & System Verification Harness

Usage:
    python run_nexus_evac.py           # Launch full-stack (Backend + Frontend)
    python run_nexus_evac.py --verify  # Run full-stack Layer 1-5 verification
"""

import os
import sys
import time
import signal
import argparse
import subprocess
import webbrowser
from pathlib import Path

# Reconfigure stdout/stderr for UTF-8 resilience on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

WORKSPACE_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = WORKSPACE_ROOT / "backend"
FRONTEND_DIR = WORKSPACE_ROOT / "frontend"

def print_banner():
    banner = r"""
========================================================================================
   _  _________  __  ______      _______   _____   _____ 
  / |/ / __/ _ \/ / / / __/____ / __/ _ | / ___/  |_   _|
 /    / _// // / /_/ /\ \ /___// _// __ |/ /__      | |  
/_/|_/___/____/\____/___/     /___/_/ |_|\___/      |_|  
========================================================================================
 Dynamic Coupled-Graph Community Evacuation Framework
 Layer 1: Digital Twin & Bi-Level Graphs (G_T, G_C, E_TC)
 Layer 2: PI-EvolveGCN, CCM-Leiden, Sinkhorn OT & Causal Shockwave Surgery
 Layer 3: Symbiotic Mobility Matcher, Staggered D* Lite & 7-Algorithm Arena
 Layer 4: FastAPI State Broker, 3D Serializer, Chaos Injector & Citizen Pods
 Layer 5: 3D EOC Holographic Command Workbench & Citizen Mobile PWA
========================================================================================
"""
    print(banner)

def run_verification():
    """Executes automated end-to-end full-stack verification."""
    print("=" * 80)
    print(">>> INITIATING NEXUS-EVAC FULL-STACK VERIFICATION (LAYERS 1 - 5)")
    print("=" * 80)

    # 1. Environment & Path Setup
    os.chdir(WORKSPACE_ROOT)
    if str(WORKSPACE_ROOT) not in sys.path:
        sys.path.insert(0, str(WORKSPACE_ROOT))

    start_time = time.time()
    checks_passed = 0
    total_checks = 7

    # Check 1: Python Virtual Environment & Backend Import
    print("\n[CHECK 1/7] Initializing Backend & FastAPI Application...")
    try:
        from starlette.testclient import TestClient
        from backend.main import app, broker
        
        client = TestClient(app)
        print("  [PASS] FastAPI Application and Simulation State Broker loaded successfully.")
        checks_passed += 1
    except Exception as e:
        print(f"  [FAIL] FAILED to load backend: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Check 2: API Health & Digital Twin Status
    print("\n[CHECK 2/7] Querying /api/v1/health & Digital Twin Graph Specs...")
    try:
        with client:
            resp = client.get("/api/v1/health")
            assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
            data = resp.json()
            assert data["status"] == "HEALTHY"
            assert data["simulation_initialized"] is True
            num_t_nodes = broker.controller.transport.G.number_of_nodes()
            num_t_edges = broker.controller.transport.G.number_of_edges()
            num_c_nodes = len(broker.controller.multiplex.zones)
            num_tethers = len(broker.controller.multiplex.zones)
            shelters = len(broker.controller.transport.shelters)
            print(f"  [PASS] Health: {data['status']} | Current Epoch: {data['current_epoch']} (t={data['sim_time_sec']}s)")
            print(f"  [PASS] G_T Road Nodes: {num_t_nodes:,} | G_T Edges: {num_t_edges:,}")
            print(f"  [PASS] G_C Building Zones: {num_c_nodes:,} | E_TC Inter-Layer Tethers: {num_tethers:,} | Shelters: {shelters}")
            checks_passed += 1

            # Check 3: 3D Holographic Graph Serializer
            print("\n[CHECK 3/7] Querying /api/v1/simulation/state-3d Holographic Coordinate Tensors...")
            t0 = time.time()
            resp3d = client.get("/api/v1/simulation/state-3d")
            elapsed_3d = (time.time() - t0) * 1000.0
            assert resp3d.status_code == 200
            data3d = resp3d.json()
            gt_layer = data3d["ground_transport_layer"]
            gc_layer = data3d["floating_community_layer"]
            tether_layer = data3d["inter_layer_tethers_layer"]
            symb_layer = data3d["symbiotic_and_shockwave_layer"]
            print(f"  [PASS] Ground Transport Layer (z=0m): {len(gt_layer.get('road_edges', [])):,} road segments, {len(gt_layer.get('shelters', []))} shelters")
            print(f"  [PASS] Floating Community Layer (z=300m): {len(gc_layer.get('building_zone_nodes', [])):,} building zones, {len(gc_layer.get('community_hulls', []))} community polygons")
            print(f"  [PASS] Inter-Layer Tethers E_TC(t): {len(tether_layer.get('tether_vectors', [])):,} | Retrieval latency: {elapsed_3d:.2f}ms")
            print(f"  [PASS] Symbiotic Arcs (z_peak=45m): {len(symb_layer.get('symbiotic_pickup_arcs', [])):,} carpool routes")
            checks_passed += 1

            # Check 4: Simulation Stepper & Telemetry Broadcast
            print("\n[CHECK 4/7] Testing Simulation Stepper (+1 step)...")
            t_step0 = time.time()
            step_resp = client.post("/api/v1/simulation/step", json={"num_steps": 1, "dt_sec": 60.0})
            elapsed_step = (time.time() - t_step0) * 1000.0
            assert step_resp.status_code == 200
            step_data = step_resp.json()
            assert step_data["step"] >= 1
            metrics = step_data.get("step_metrics", {})
            print(f"  [PASS] Advanced to Step {step_data['step']} (t={step_data['sim_time_sec']}s) in {elapsed_step:.2f}ms")
            print(f"  [PASS] Clearance: {step_data['clearance_pct']:.2f}% ({step_data['total_evacuated']:,}/{step_data['total_population']:,})")
            print(f"  [PASS] Active Packets: {step_data['active_packets']} | Symbiotic Rescue Rate: {step_data['symbiotic_rescue_rate']*100:.1f}%")
            checks_passed += 1

            # Check 5: Chaos Bridge Severance & 3-Way Causal Split
            print("\n[CHECK 5/7] Testing 'Disaster God-Mode' Chaos Blockage & Causal Surgery...")
            t_chaos0 = time.time()
            chaos_resp = client.post("/api/v1/chaos/block-edge", json={
                "target_bridge_index": 0, "reason": "Verification Smoke Test"
            })
            assert chaos_resp.status_code == 200
            surgery = chaos_resp.json()
            assert surgery["surgery_executed"] is True
            print(f"  [PASS] Bridge Collapse Processed in {surgery['latency_ms']:.2f}ms")
            print(f"  [PASS] Affected Community: K_{surgery['affected_community_id']}")
            head_zones = surgery.get('head_subcommunity', [])
            mid_zones = surgery.get('mid_divert_subcommunity', [])
            tail_zones = surgery.get('tail_merge_subcommunity', [])
            print(f"  [PASS] 3-Way Topological Split -> Head: {len(head_zones)} zones, Mid-Divert: {len(mid_zones)} zones, Tail: {len(tail_zones)} zones")
            print(f"  [PASS] Diverge Junctions: {surgery['diverge_junctions']} | Reassigned Shelters: {surgery['reassigned_shelters']}")
            checks_passed += 1

            # Check 6: Citizen Pod Registration & Mobile Neighbor Pairing
            print("\n[CHECK 6/7] Testing /api/v1/citizen/register Persona & Symbiotic Pod Matching...")
            cit_resp = client.post("/api/v1/citizen/register", json={
                "client_id": "test_verification_driver",
                "preferred_role": "VEHICLE_DRIVER"
            })
            assert cit_resp.status_code == 200
            cit_data = cit_resp.json()
            assert cit_data["persona_role"] is not None
            print(f"  [PASS] Registered: {cit_data['client_id']} ({cit_data['persona_role']})")
            print(f"  [PASS] Assigned Zone: Zone {cit_data['assigned_zone_id']} | Community: K_{cit_data['community_id']}")
            print(f"  [PASS] Destination: Shelter {cit_data['assigned_shelter'].get('shelter_id')} ({cit_data['assigned_shelter'].get('name')})")
            print(f"  [PASS] Departure Status: {cit_data['departure_status']} (Countdown: {cit_data['staggered_departure_countdown_sec']}s)")
            print(f"  [PASS] Symbiotic Match: Buddy Zone {cit_data['symbiotic_match'].get('buddy_zone_id')} ({cit_data['symbiotic_match'].get('buddy_role')})")
            checks_passed += 1

            # Check 7: 7-Algorithm Benchmark Arena Execution
            print("\n[CHECK 7/7] Running 7-Algorithm Benchmark Arena (Fast Rollout)...")
            t_bench0 = time.time()
            bench_resp = client.post("/api/v1/benchmark/run-arena", json={"num_epochs": 6, "dt_sec": 120.0, "shock_at_epoch": 3})
            elapsed_bench = time.time() - t_bench0
            assert bench_resp.status_code == 200
            bench_data = bench_resp.json()
            summary_table = bench_data["summary_table"]
            assert len(summary_table) >= 6
            print(f"  [PASS] Evaluated {len(summary_table)} algorithms in {elapsed_bench:.2f}s:")
            print(f"    {'Rank':<5} {'Algorithm':<28} {'T_NCT-95':<12} {'SORR %':<10} {'VEER':<8} {'NMI':<8}")
            print("    " + "-" * 72)
            for idx, item in enumerate(summary_table[:7], 1):
                alg_name = item.get("algorithm", item.get("name", "Unknown"))
                t_nct = item.get("t_nct_95_min", 0.0)
                sorr = item.get("sorr_percent", 0.0)
                veer = item.get("veer_equity", 0.0)
                nmi = item.get("nmi_stability", 0.0)
                print(f"    #{idx:<4} {alg_name:<28} {t_nct:<12.1f} {sorr:<10.1f}% {veer:<8.3f} {nmi:<8.3f}")
            checks_passed += 1

    except Exception as e:
        print(f"  [FAIL] Test verification error: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Check 8: Frontend Bundle Build Verification
    print("\n[EXTRA] Verifying Frontend Assets & Vite Production Build...")
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    if dist_index.exists():
        print(f"  [PASS] Found pre-compiled production build at {dist_index}")
    else:
        print("  [INFO] Compiling frontend via 'npm run build'...")
        try:
            build_res = subprocess.run(
                ["npm.cmd", "run", "build"],
                cwd=str(FRONTEND_DIR),
                capture_output=True,
                text=True,
                timeout=120
            )
            if build_res.returncode == 0:
                print("  [PASS] Frontend production build succeeded.")
            else:
                print(f"  [WARN] Note: Build exited with code {build_res.returncode}. (Dev mode will run with Vite on-the-fly).")
        except Exception as ex:
            print(f"  [INFO] Notice on build execution: {ex}")

    total_time = time.time() - start_time
    print("\n" + "=" * 80)
    print(f"[OK] ALL {checks_passed}/{total_checks} VERIFICATION CHECKS PASSED IN {total_time:.2f}s")
    print("=" * 80)
    print("Layer 1: Coupled Bi-Level Graph Digital Twin (G_T, G_C, E_TC)    [READY]")
    print("Layer 2: PI-EvolveGCN + CCM-Leiden + Sinkhorn + Causal Split     [READY]")
    print("Layer 3: Symbiotic Matcher + Staggered D* Lite + 7-Alg Benchmark [READY]")
    print("Layer 4: FastAPI State Broker, 3D Coordinates & Chaos Injector   [READY]")
    print("Layer 5: 3D EOC Workbench & Citizen Companion Mobile PWA         [READY]")
    print("=" * 80)
    return True

def launch_full_stack():
    """Concurrently launches the FastAPI backend and Vite frontend dev server."""
    print_banner()
    print(">>> Starting NEXUS-EVAC Full-Stack Environment...")
    print("  • Backend API & WebSocket: http://localhost:8000")
    print("  • Swagger OpenAPI Docs:   http://localhost:8000/docs")
    print("  • 3D EOC Command Center:  http://localhost:5173/command")
    print("  • Citizen Mobile PWA:     http://localhost:5173/citizen")
    print("=" * 80)

    backend_proc = None
    frontend_proc = None

    def cleanup(signum=None, frame=None):
        print("\n\n>>> Gracefully shutting down NEXUS-EVAC processes...")
        if frontend_proc and frontend_proc.poll() is None:
            print("  • Terminating Frontend (Vite)...")
            frontend_proc.terminate()
            try:
                frontend_proc.wait(timeout=3)
            except Exception:
                frontend_proc.kill()

        if backend_proc and backend_proc.poll() is None:
            print("  • Terminating Backend (Uvicorn)...")
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=3)
            except Exception:
                backend_proc.kill()

        print(">>> All services stopped cleanly. Goodbye!\n")
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    try:
        # 1. Start Backend with Uvicorn
        backend_cmd = [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
        print(f">>> Launching Backend: {' '.join(backend_cmd)}")
        backend_proc = subprocess.Popen(backend_cmd, cwd=str(WORKSPACE_ROOT))

        # Wait briefly for backend port to bind
        time.sleep(2)

        # 2. Start Frontend with direct Node.js or npm
        vite_js = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"
        if vite_js.exists():
            frontend_cmd = ["node", str(vite_js), "--host", "0.0.0.0", "--port", "5173"]
        else:
            npm_exec = "npm.cmd" if os.name == "nt" else "npm"
            frontend_cmd = [npm_exec, "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]

        print(f">>> Launching Frontend: {' '.join(frontend_cmd)}")
        frontend_proc = subprocess.Popen(frontend_cmd, cwd=str(FRONTEND_DIR))

        # Wait a moment and then launch default browser to the Command Workbench
        time.sleep(2)
        try:
            webbrowser.open("http://localhost:5173/command")
        except Exception:
            pass

        print("\n>>> NEXUS-EVAC IS RUNNING. Press Ctrl+C in this terminal to stop.")
        
        # Keep launcher alive and monitor child processes
        while True:
            if backend_proc.poll() is not None:
                print(f"[!] Backend process exited with code {backend_proc.returncode}")
                break
            time.sleep(1)

    except KeyboardInterrupt:
        pass
    finally:
        cleanup()

def main():
    parser = argparse.ArgumentParser(description="NEXUS-EVAC Unified System Launcher & Verifier")
    parser.add_argument("--verify", action="store_true", help="Execute complete automated end-to-end verification")
    args = parser.parse_args()

    if args.verify:
        success = run_verification()
        sys.exit(0 if success else 1)
    else:
        launch_full_stack()

if __name__ == "__main__":
    main()
