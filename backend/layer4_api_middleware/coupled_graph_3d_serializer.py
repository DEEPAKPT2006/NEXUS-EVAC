"""
NEXUS-EVAC 3D Coupled-Graph & Deck.gl Holographic Serializer
Transforms the Ground Transportation Graph G_T(t) (z=0m), Floating Community Multiplex G_C(t) (z=300m),
and Inter-Layer Coupling Tethers E_TC(t) into high-throughput 3D WebGL / Deck.gl tensors.
"""

from typing import Dict, List, Tuple, Optional, Any, Set
import math
import numpy as np
from shapely.geometry import MultiPoint, Polygon

from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator, ZonePopulationDemand
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine
from backend.layer1_digital_twin.multiplex_community_graph import CoupledMultiplexGraphEngine
from backend.layer3_routing_and_benchmarks.layer3_orchestrator import NexusEvacMasterController


def sanitize_numpy(obj: Any) -> Any:
    """Recursively converts NumPy types and tuple keys into standard Python types for pure JSON serialization."""
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    elif isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return [sanitize_numpy(x) for x in obj.tolist()]
    elif isinstance(obj, dict):
        clean_dict = {}
        for k, v in obj.items():
            if isinstance(k, tuple):
                k_clean = f"{k[0]}_{k[1]}"
            elif isinstance(k, (np.integer, int)):
                k_clean = int(k)
            else:
                k_clean = str(k)
            clean_dict[k_clean] = sanitize_numpy(v)
        return clean_dict
    elif isinstance(obj, (list, tuple, set)):
        return [sanitize_numpy(x) for x in obj]
    return obj


# Distinct high-contrast color palette for Deck.gl 3D community hulls and nodes
COMMUNITY_PALETTE_HEX = [
    "#FF5722", "#00BCD4", "#4CAF50", "#E91E63", "#9C27B0",
    "#3F51B5", "#FFC107", "#009688", "#795548", "#607D8B",
    "#F44336", "#2196F3", "#8BC34A", "#FF9800", "#673AB7",
    "#03A9F4", "#CDDC39", "#FFEB3B", "#9E9E9E", "#00E676"
]


class CoupledGraph3DSerializer:
    """
    Serializes multi-layer coupled digital twin states into 3D Deck.gl coordinate tensors.
    Plane 1: Ground Transportation Graph (z = 0m)
    Plane 2: Floating Evacuation Community Multiplex Graph (z = 300m)
    Plane 3: Inter-Layer Coupling Tethers E_TC(t) (3D vectors connecting z=300m to z=0m)
    Overlay: Symbiotic Carpool Arcs (z_peak = 45m) and Backward Shockwave Cones
    """

    def __init__(self, elevation_floating_m: float = 300.0):
        self.z_floating = elevation_floating_m
        self.z_ground = 0.0

    def serialize_controller_state_3d(
        self,
        controller: NexusEvacMasterController,
        predicted_edge_times: Optional[Dict[Tuple[int, int], float]] = None
    ) -> Dict[str, Any]:
        """
        Complete 3D Deck.gl serialization from the active closed-loop Master Controller.
        """
        transport = controller.transport
        pop_gen = controller.pop_gen
        hazard = controller.hazard
        multiplex = controller.multiplex
        traffic_sim = controller.traffic_sim

        l2_snapshot = controller.latest_layer2_snapshot
        communities = l2_snapshot.get("communities", [])
        shelter_assignments = l2_snapshot.get("shelter_assignments", {})
        shockwave_events = l2_snapshot.get("shockwave_events", [])
        surgical_roles = l2_snapshot.get("surgical_split_roles", {})

        symbiotic_results = controller.latest_symbiotic_results
        schedules = controller.latest_schedules

        return self.serialize_raw_components_3d(
            transport=transport,
            pop_gen=pop_gen,
            hazard=hazard,
            multiplex=multiplex,
            communities=communities,
            shelter_assignments=shelter_assignments,
            symbiotic_results=symbiotic_results,
            schedules=schedules,
            shockwave_events=shockwave_events,
            surgical_roles=surgical_roles,
            epoch=controller.epoch_count,
            sim_time_sec=controller.sim_time_sec,
            predicted_edge_times=predicted_edge_times,
            telemetry={
                "epoch": controller.epoch_count,
                "sim_time_sec": controller.sim_time_sec,
                "cumulative_hazard_exposure": controller.cumulative_hazard_exposure,
                "shelter_overflow_count": controller.shelter_overflow_count,
                "route_switch_count": controller.route_switch_count,
                "total_evacuated": traffic_sim.total_evacuated_veh + traffic_sim.total_evacuated_ped + traffic_sim.total_evacuated_vuln,
                "total_population": pop_gen.aggregate_total_population,
                "active_packets": len(traffic_sim.active_packets)
            }
        )

    def serialize_raw_components_3d(
        self,
        transport: DynamicTransportationGraph,
        pop_gen: PopulationMobilityGenerator,
        hazard: DynamicHazardEngine,
        multiplex: CoupledMultiplexGraphEngine,
        communities: List[Dict[str, Any]],
        shelter_assignments: Dict[int, Dict[str, Any]],
        symbiotic_results: Dict[int, Any],
        schedules: Dict[int, Any],
        shockwave_events: List[Dict[str, Any]],
        surgical_roles: Dict[int, str],
        epoch: int = 1,
        sim_time_sec: float = 0.0,
        predicted_edge_times: Optional[Dict[Tuple[int, int], float]] = None,
        telemetry: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Transforms components into the complete 4-layer 3D Deck.gl JSON representation.
        """
        G = transport.G

        # Map zones to their active community id and community color
        zone_to_comm: Dict[int, int] = {}
        comm_color_map: Dict[int, str] = {}
        for comm in communities:
            cid = comm["community_id"]
            comm_color_map[cid] = COMMUNITY_PALETTE_HEX[cid % len(COMMUNITY_PALETTE_HEX)]
            for zid in comm["zones"]:
                zone_to_comm[zid] = cid

        # Map edge to active primary corridor if scheduled
        corridor_edge_comm: Dict[Tuple[int, int], int] = {}
        for cid, sched in schedules.items():
            if hasattr(sched, "primary_corridor") and sched.primary_corridor:
                path = sched.primary_corridor
                for i in range(len(path) - 1):
                    corridor_edge_comm[(path[i], path[i + 1])] = cid

        # -------------------------------------------------------------
        # 1. LOWER PLANE: GROUND TRANSPORTATION GRAPH LAYER (z = 0m)
        # -------------------------------------------------------------
        road_edges = []
        for u, v, d in G.edges(data=True):
            u_node = G.nodes[u]
            v_node = G.nodes[v]
            flow = float(d.get("current_flow", 0.0))
            cap = float(d.get("effective_capacity", 50.0))
            is_blocked = (cap <= 1e-4)

            pred_t = predicted_edge_times.get((u, v), d.get("travel_time_sec", 60.0)) if predicted_edge_times else d.get("travel_time_sec", 60.0)

            c_u = [float(u_node["lon"]), float(u_node["lat"]), self.z_ground]
            c_v = [float(v_node["lon"]), float(v_node["lat"]), self.z_ground]
            is_br = bool(d.get("is_bridge", False))
            is_cf = bool(d.get("contraflow_active", 0) > 0)

            road_edges.append({
                "edge_id": f"{u}_{v}",
                "u": u,
                "v": v,
                "source_node": u,
                "target_node": v,
                "source_coord": c_u,
                "target_coord": c_v,
                "coordinates": [c_u, c_v],
                "mode": d.get("mode", "mixed"),
                "is_bridge": is_br,
                "is_contraflow": is_cf,
                "contraflow_active": int(d.get("contraflow_active", 0)),
                "current_flow": round(flow, 2),
                "effective_capacity": round(cap, 2),
                "effective_capacity_vpmin": round(cap, 2),
                "congestion_ratio": round(min(3.0, flow / max(1.0, cap)), 3),
                "hazard_intensity": round(float(d.get("hazard_intensity", 0.0)), 3),
                "predicted_travel_time_sec": round(float(pred_t), 1),
                "free_flow_travel_time_sec": round(float(d.get("free_flow_travel_time_sec", 60.0)), 1),
                "is_blocked": is_blocked,
                "width_px": 4.0 if is_br else 1.5,
                "color_rgba": [239, 68, 68, 230] if is_blocked else ([56, 189, 248, 220] if is_br else [100, 116, 139, 130]),
                "active_community_corridor_id": corridor_edge_comm.get((u, v))
            })

        shelters = []
        for sid, s in transport.shelters.items():
            occ = float(s.current_occupancy)
            cap_max = float(s.capacity_max)
            occ_pct = round((occ / max(1.0, cap_max)) * 100.0, 1)
            coord_3d = [float(s.lon), float(s.lat), 15.0]
            is_sat = (occ_pct >= 95.0)
            shelters.append({
                "shelter_id": sid,
                "name": s.name,
                "coord": coord_3d,
                "coordinate": coord_3d,
                "max_capacity": int(cap_max),
                "capacity_max": float(cap_max),
                "current_occupancy": int(round(occ)),
                "occupancy_ratio": round(occ / max(1.0, cap_max), 3),
                "occupancy_pct": occ_pct,
                "intake_rate_vpmin": float(s.intake_rate_max),
                "medical_capable": bool(s.medical_capable),
                "elevation_m": float(s.elevation_m),
                "height_m": float(s.elevation_m),
                "color_rgba": [239, 68, 68, 200] if is_sat else [16, 185, 129, 200],
                "is_saturated": is_sat
            })

        hazard_polygons = []
        ref_lon = getattr(transport, "ref_lon", -90.0715)
        ref_lat = getattr(transport, "ref_lat", 29.9511)

        # Dynamic active hazard fronts
        for f in hazard.fronts:
            # Generate 24-point circle approximation in lat/lon
            poly_ring = []
            m_per_lat = 111000.0
            m_per_lon = 96000.0
            num_pts = 24
            for i in range(num_pts):
                angle = 2.0 * math.pi * (i / num_pts)
                x_p = f.current_x + f.current_radius * math.cos(angle)
                y_p = f.current_y + f.current_radius * math.sin(angle)
                lon_p = ref_lon + (x_p - 2200.0) / m_per_lon
                lat_p = ref_lat + (y_p - 2200.0) / m_per_lat
                poly_ring.append([round(lon_p, 6), round(lat_p, 6), 2.0])
            poly_ring.append(poly_ring[0])

            hazard_polygons.append({
                "front_id": f.front_id,
                "hazard_id": f"hazard_{f.front_id}",
                "name": f.name,
                "front_type": f.hazard_type,
                "peak_intensity": round(f.peak_intensity, 2),
                "intensity": round(f.peak_intensity, 2),
                "radius_m": round(f.current_radius, 1),
                "polygon_ring_3d": poly_ring,
                "coordinates": poly_ring
            })

        # Manual injected polygons
        for idx, (poly, inten) in enumerate(hazard.manual_polygons):
            coords_3d = []
            m_per_lat = 111000.0
            m_per_lon = 96000.0
            for x, y in poly.exterior.coords:
                lon = ref_lon + (x - 2200.0) / m_per_lon
                lat = ref_lat + (y - 2200.0) / m_per_lat
                coords_3d.append([round(lon, 6), round(lat, 6), 2.0])
            hazard_polygons.append({
                "front_id": 900 + idx,
                "hazard_id": f"hazard_manual_{900+idx}",
                "name": f"Manual Surge Chaos #{idx+1}",
                "front_type": "flash_flood",
                "peak_intensity": round(inten, 2),
                "intensity": round(inten, 2),
                "radius_m": 450.0,
                "polygon_ring_3d": coords_3d,
                "coordinates": coords_3d
            })

        ground_transport_layer = {
            "road_edges": road_edges,
            "shelters": shelters,
            "hazard_polygons": hazard_polygons
        }

        # -------------------------------------------------------------
        # 2. UPPER PLANE: FLOATING MULTIPLEX COMMUNITY GRAPH (z = 300m)
        # -------------------------------------------------------------
        building_zone_nodes = []
        for zid, z in pop_gen.zones.items():
            cid = zone_to_comm.get(zid, 0)
            color = comm_color_map.get(cid, "#FF5722")
            omega = 0.0 if zid in surgical_roles else 0.85
            if hasattr(multiplex, "omega_persistence") and zid in multiplex.omega_persistence:
                omega = float(multiplex.omega_persistence[zid])

            r_val = int(color[1:3], 16) if len(color) >= 7 else 255
            g_val = int(color[3:5], 16) if len(color) >= 7 else 87
            b_val = int(color[5:7], 16) if len(color) >= 7 else 34

            # Dominant mobility tier
            if z.p_vuln > z.p_veh and z.p_vuln > z.p_ped:
                dom_tier = "VULNERABLE"
            elif z.p_ped > z.p_veh:
                dom_tier = "PEDESTRIAN"
            else:
                dom_tier = "VEHICULAR"

            building_zone_nodes.append({
                "zone_id": zid,
                "coordinate": [float(z.lon), float(z.lat), self.z_floating],
                "ground_coord": [float(z.lon), float(z.lat), self.z_ground],
                "elevated_coord": [float(z.lon), float(z.lat), self.z_floating],
                "community_id": cid,
                "color_hex": color,
                "color_rgba": [r_val, g_val, b_val, 255],
                "dominant_tier": dom_tier,
                "radius_px": 5.0,
                "pop_veh": z.p_veh,
                "pop_ped": z.p_ped,
                "pop_vuln": z.p_vuln,
                "population_total": z.total_remaining_population,
                "population_veh": z.p_veh,
                "population_ped": z.p_ped,
                "population_vuln": z.p_vuln,
                "total_pop": z.total_remaining_population,
                "surplus_seats": z.calculate_surplus_seats(transport.assumptions.avg_spare_seats_per_vehicle),
                "surplus_donor_seats": z.calculate_surplus_seats(transport.assumptions.avg_spare_seats_per_vehicle),
                "hazard_intensity": round(float(z.local_hazard), 3),
                "panic_index": round(float(z.panic_state), 3),
                "persistence_gate_omega": round(omega, 3)
            })

        # Top significant multiplex edges at z=300m
        multiplex_edges = []
        W = multiplex.W_composite
        zone_ids = multiplex.zone_ids

        if W is not None:
            if hasattr(W, "tocoo"):
                cx = W.tocoo()
                sorted_indices = np.argsort(cx.data)[::-1][:200]
                for idx in sorted_indices:
                    i = cx.row[idx]
                    j = cx.col[idx]
                    if i >= j:
                        continue
                    zi = zone_ids[i]
                    zj = zone_ids[j]
                    if zi not in pop_gen.zones or zj not in pop_gen.zones:
                        continue
                    zi_node = pop_gen.zones[zi]
                    zj_node = pop_gen.zones[zj]
                    intra = (zone_to_comm.get(zi) == zone_to_comm.get(zj))
                    c_src = [float(zi_node.lon), float(zi_node.lat), self.z_floating]
                    c_tgt = [float(zj_node.lon), float(zj_node.lat), self.z_floating]
                    multiplex_edges.append({
                        "edge_id": f"m_edge_{zi}_{zj}",
                        "source_zone": zi,
                        "target_zone": zj,
                        "u": zi,
                        "v": zj,
                        "source_coord": c_src,
                        "target_coord": c_tgt,
                        "coordinates": [c_src, c_tgt],
                        "weight_composite": round(float(cx.data[idx]), 4),
                        "composite_weight": round(float(cx.data[idx]), 4),
                        "color_rgba": [148, 163, 184, 150],
                        "width_px": 0.8,
                        "intra_community": intra
                    })
            elif isinstance(W, np.ndarray) and W.shape[0] > 1:
                rows, cols = np.triu_indices(W.shape[0], k=1)
                weights = W[rows, cols]
                top_k = min(200, len(weights))
                if top_k > 0:
                    sorted_idx = np.argsort(weights)[::-1][:top_k]
                    for idx in sorted_idx:
                        w_val = float(weights[idx])
                        if w_val <= 1e-4:
                            continue
                        i = rows[idx]
                        j = cols[idx]
                        zi = zone_ids[i]
                        zj = zone_ids[j]
                        if zi not in pop_gen.zones or zj not in pop_gen.zones:
                            continue
                        zi_node = pop_gen.zones[zi]
                        zj_node = pop_gen.zones[zj]
                        intra = (zone_to_comm.get(zi) == zone_to_comm.get(zj))
                        c_src = [float(zi_node.lon), float(zi_node.lat), self.z_floating]
                        c_tgt = [float(zj_node.lon), float(zj_node.lat), self.z_floating]
                        multiplex_edges.append({
                            "edge_id": f"m_edge_{zi}_{zj}",
                            "source_zone": zi,
                            "target_zone": zj,
                            "u": zi,
                            "v": zj,
                            "source_coord": c_src,
                            "target_coord": c_tgt,
                            "coordinates": [c_src, c_tgt],
                            "weight_composite": round(w_val, 4),
                            "composite_weight": round(w_val, 4),
                            "color_rgba": [148, 163, 184, 150],
                            "width_px": 0.8,
                            "intra_community": intra
                        })

        # 3D Community Convex Hulls (on ground z=5m and floating z=295m)
        community_hulls = []
        m_per_lat = 111000.0
        m_per_lon = 96000.0

        for comm in communities:
            cid = comm["community_id"]
            zids = comm["zones"]
            if not zids:
                continue

            zone_pts = []
            for zid in zids:
                if zid in pop_gen.zones:
                    z = pop_gen.zones[zid]
                    zone_pts.append((z.lon, z.lat))

            if len(zone_pts) == 0:
                continue

            # Compute 2D hull via Shapely
            mp = MultiPoint(zone_pts)
            if len(zone_pts) < 3:
                hull_geom = mp.buffer(0.003)  # buffer ~300m for small clusters
            else:
                hull_geom = mp.convex_hull
                if hull_geom.geom_type != "Polygon":
                    hull_geom = hull_geom.buffer(0.002)

            coords_ground = []
            coords_floating = []
            for lon_h, lat_h in hull_geom.exterior.coords:
                coords_ground.append([round(lon_h, 6), round(lat_h, 6), 5.0])
                coords_floating.append([round(lon_h, 6), round(lat_h, 6), self.z_floating - 5.0])

            # Centroid in 3D
            c_lon = float(hull_geom.centroid.x)
            c_lat = float(hull_geom.centroid.y)

            # Extract community metadata
            total_p = sum(pop_gen.zones[zid].total_remaining_population for zid in zids if zid in pop_gen.zones)
            vuln_p = sum(pop_gen.zones[zid].p_vuln for zid in zids if zid in pop_gen.zones)
            sched = schedules.get(cid)
            dep_delay = getattr(sched, "departure_delay_sec", 0.0) if sched else 0.0
            raw_s = shelter_assignments.get(cid, 8000)
            if isinstance(raw_s, dict):
                assigned_s = int(raw_s.get("primary_shelter_id", 8000))
            else:
                assigned_s = int(raw_s) if raw_s is not None else 8000
            role = surgical_roles.get(cid, "NORMAL")

            c_hex = comm_color_map.get(cid, "#FF5722")
            # Parse hex to rgba
            r_val = int(c_hex[1:3], 16) if len(c_hex) >= 7 else 255
            g_val = int(c_hex[3:5], 16) if len(c_hex) >= 7 else 87
            b_val = int(c_hex[5:7], 16) if len(c_hex) >= 7 else 34

            community_hulls.append({
                "community_id": cid,
                "color_hex": c_hex,
                "color_rgba": [r_val, g_val, b_val, 255],
                "centroid": [c_lon, c_lat, self.z_floating],
                "centroid_3d": [c_lon, c_lat, self.z_floating],
                "ground_centroid_3d": [c_lon, c_lat, self.z_ground],
                "polygon_coordinates": coords_floating,
                "hull_coords_ground": coords_ground,
                "hull_coords_floating": coords_floating,
                "total_population": total_p,
                "vulnerable_population": vuln_p,
                "vulnerable_count": vuln_p,
                "assigned_shelter_id": assigned_s,
                "staggered_offset_sec": round(dep_delay, 1),
                "surgical_split_role": role,
                "zone_count": len(zids)
            })

        floating_community_layer = {
            "elevation_m": self.z_floating,
            "building_zones": building_zone_nodes,
            "building_zone_nodes": building_zone_nodes,
            "multiplex_edges": multiplex_edges,
            "community_hulls": community_hulls
        }

        # -------------------------------------------------------------
        # 3. INTER-LAYER COUPLING TETHERS LAYER (E_TC(t))
        # -------------------------------------------------------------
        tethers = []
        for comm in communities:
            cid = comm["community_id"]
            zids = comm["zones"]
            if not zids:
                continue

            # Centroid of community
            c_lon = float(np.mean([pop_gen.zones[z].lon for z in zids if z in pop_gen.zones]))
            c_lat = float(np.mean([pop_gen.zones[z].lat for z in zids if z in pop_gen.zones]))
            top_coord = [c_lon, c_lat, self.z_floating]

            # A. Access Node Tether (down to arterial collector node)
            acc_node = comm.get("access_node_id")
            if acc_node and transport.G.has_node(acc_node):
                an = transport.G.nodes[acc_node]
                tethers.append({
                    "tether_id": f"tether_acc_c{cid}_n{acc_node}",
                    "type": "COLLECTOR_ACCESS",
                    "target_type": "ACCESS_NODE",
                    "community_id": cid,
                    "top_coord": top_coord,
                    "ground_coord": [float(an["lon"]), float(an["lat"]), self.z_ground],
                    "source_coordinate_3d": top_coord,
                    "target_coordinate_3d": [float(an["lon"]), float(an["lat"]), self.z_ground],
                    "status": "INTACT",
                    "is_severed": False,
                    "color_rgba": [147, 197, 253, 100],
                    "flow_allocated": float(comm.get("p_veh", 50))
                })

            # B. Target Shelter Assignment Tether
            raw_s = shelter_assignments.get(cid, 8000)
            if isinstance(raw_s, dict):
                target_s = int(raw_s.get("primary_shelter_id", 8000))
                allocated_flow = float(raw_s.get("flow_allocated", 100.0))
            else:
                target_s = int(raw_s) if raw_s is not None else 8000
                allocated_flow = 100.0

            if target_s and target_s in transport.shelters:
                sh = transport.shelters[target_s]
                is_sev = sh.is_full
                tethers.append({
                    "tether_id": f"tether_shelter_c{cid}_s{target_s}",
                    "type": "TARGET_SHELTER",
                    "target_type": "TARGET_SHELTER",
                    "community_id": cid,
                    "top_coord": top_coord,
                    "ground_coord": [float(sh.lon), float(sh.lat), 15.0],
                    "source_coordinate_3d": top_coord,
                    "target_coordinate_3d": [float(sh.lon), float(sh.lat), 15.0],
                    "status": "SEVERED_SHOCKWAVE" if is_sev else "INTACT",
                    "is_severed": is_sev,
                    "color_rgba": [239, 68, 68, 180] if is_sev else [147, 197, 253, 100],
                    "flow_allocated": allocated_flow
                })

        inter_layer_tethers_layer = {
            "elevation_top_m": self.z_floating,
            "elevation_bottom_m": self.z_ground,
            "tethers": tethers,
            "tether_vectors": tethers,
            "total_tethers": len(tethers)
        }

        # -------------------------------------------------------------
        # 4. SYMBIOTIC & SHOCKWAVE OVERLAY LAYER
        # -------------------------------------------------------------
        symbiotic_pickup_arcs = []
        for cid, res in symbiotic_results.items():
            if hasattr(res, "pairings") and res.pairings:
                for p in res.pairings:
                    if p.donor_zone in pop_gen.zones and p.recipient_zone in pop_gen.zones:
                        dz = pop_gen.zones[p.donor_zone]
                        rz = pop_gen.zones[p.recipient_zone]
                        # 9-point parabolic 3D arc
                        arc_pts = []
                        for step_i in range(9):
                            frac = step_i / 8.0
                            lon_i = dz.lon + frac * (rz.lon - dz.lon)
                            lat_i = dz.lat + frac * (rz.lat - dz.lat)
                            z_i = 4.0 * 45.0 * frac * (1.0 - frac)
                            arc_pts.append([round(float(lon_i), 6), round(float(lat_i), 6), round(float(z_i), 2)])

                        symbiotic_pickup_arcs.append({
                            "arc_id": f"arc_c{cid}_{p.donor_zone}_{p.recipient_zone}",
                            "community_id": int(cid),
                            "donor_zone": int(p.donor_zone),
                            "donor_zone_id": int(p.donor_zone),
                            "recipient_zone": int(p.recipient_zone),
                            "recipient_zone_id": int(p.recipient_zone),
                            "source_coord": [float(dz.lon), float(dz.lat), self.z_ground],
                            "target_coord": [float(rz.lon), float(rz.lat), self.z_ground],
                            "coordinates_3d": arc_pts,
                            "color_rgba": [0, 230, 118, 190],
                            "peak_height_m": 45.0,
                            "matched_seats": int(p.seats_matched),
                            "seats_matched": int(p.seats_matched),
                            "boarding_dwell_sec": float(p.boarding_dwell_sec),
                            "color_hex": "#00E676"  # Vibrant green for carpool rescue
                        })

        shockwave_cones = []
        for ev in shockwave_events:
            blocked_edge = ev.get("blocked_edge")
            if blocked_edge and transport.G.has_edge(blocked_edge[0], blocked_edge[1]):
                u, v = blocked_edge
                u_n = transport.G.nodes[u]
                v_n = transport.G.nodes[v]
                ap = [float(u_n["lon"]), float(u_n["lat"]), self.z_ground]
                bp = [float(v_n["lon"]), float(v_n["lat"]), 50.0]
                cone_poly = [ap, bp, [bp[0] + 0.002, bp[1] - 0.001, bp[2]], ap]
                shockwave_cones.append({
                    "cone_id": f"shockwave_{u}_{v}",
                    "event_type": ev.get("type", "CORRIDOR_BLOCKAGE"),
                    "blocked_edge": [u, v],
                    "apex_coord": ap,
                    "base_coord": bp,
                    "cone_polygon_3d": cone_poly,
                    "color_rgba": [213, 0, 0, 150],
                    "affected_community": ev.get("affected_community_id"),
                    "affected_community_id": ev.get("affected_community_id", 0),
                    "diverge_junctions": ev.get("diverge_junctions", []),
                    "speed_kmh": 25.0,
                    "color_hex": "#D50000"  # Crimson alert
                })

        symbiotic_and_shockwave_layer = {
            "elevation_m": 0.0,
            "symbiotic_pickup_arcs": symbiotic_pickup_arcs,
            "shockwave_cones": shockwave_cones
        }

        raw_dict = {
            "epoch": int(epoch),
            "sim_time_sec": float(sim_time_sec),
            "ground_transport_layer": ground_transport_layer,
            "floating_community_layer": floating_community_layer,
            "inter_layer_tethers_layer": inter_layer_tethers_layer,
            "symbiotic_and_shockwave_layer": symbiotic_and_shockwave_layer,
            "telemetry": telemetry or {}
        }
        return sanitize_numpy(raw_dict)
