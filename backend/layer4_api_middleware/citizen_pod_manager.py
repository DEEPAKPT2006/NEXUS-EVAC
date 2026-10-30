"""
NEXUS-EVAC Live QR Citizen & Rescuer Pod Synchronization Engine
Powers the interactive mobile companion application.
When an evaluator scans the QR code on a mobile device, this engine dynamically
binds the device to an active building zone node u in V_C, assigns a mobility persona
(Vehicle Driver with surplus seats, Vulnerable/Mobility-Impaired Resident, or Pedestrian),
computes mutual symbiotic neighbor pairings, and delivers real-time staggered departure
countdowns, D* Lite turn-by-turn escape corridors, and sub-50ms causal reroute alerts.
"""

from typing import Dict, List, Tuple, Optional, Any, Union
import uuid
import math
import numpy as np

from backend.layer4_api_middleware.schemas import (
    CitizenRegisterRequest,
    CitizenPodDirectiveResponse
)
from backend.layer4_api_middleware.coupled_graph_3d_serializer import COMMUNITY_PALETTE_HEX, sanitize_numpy
from backend.layer3_routing_and_benchmarks.layer3_orchestrator import NexusEvacMasterController


class CitizenPodManager:
    """
    Manages active citizen companion sessions, persona role assignments,
    mutual symbiotic neighbor matching, and real-time personalized directives.
    """

    def __init__(self):
        # Maps client_id -> cached state dict
        self.active_citizens: Dict[str, Dict[str, Any]] = {}
        # Keeps registration order for pairing
        self.registration_order: List[str] = []

    def register_citizen(
        self,
        req: CitizenRegisterRequest,
        controller: NexusEvacMasterController
    ) -> CitizenPodDirectiveResponse:
        """
        Registers a new mobile QR citizen session, assigns a persona role,
        selects an active building zone, and returns their personalized evacuation directive.
        """
        client_id = req.client_id or f"citizen-{uuid.uuid4().hex[:8]}"

        # -------------------------------------------------------------
        # 1. ASSIGN MOBILITY PERSONA ROLE & BUILDING ZONE
        # -------------------------------------------------------------
        l2_snapshot = controller.latest_layer2_snapshot
        communities = l2_snapshot.get("communities", [])
        surgical_roles = l2_snapshot.get("surgical_split_roles", {})
        shelter_assignments = l2_snapshot.get("shelter_assignments", {})

        # Determine preferred role
        if req.preferred_role == "AUTO":
            # Odd index -> VEHICLE_DRIVER, Even index -> VULNERABLE_RESIDENT (mutual pairing)
            auto_count = sum(
                1 for cid in self.registration_order
                if self.active_citizens.get(cid, {}).get("preferred_role") == "AUTO"
            )
            if auto_count % 2 == 0:
                assigned_role = "VEHICLE_DRIVER"
            else:
                assigned_role = "VULNERABLE_RESIDENT"
        else:
            assigned_role = req.preferred_role

        # Determine zone
        if req.zone_id is not None and req.zone_id in controller.pop_gen.zones:
            assigned_zone = req.zone_id
        else:
            if assigned_role == "VULNERABLE_RESIDENT" and self.registration_order:
                # Pair with preceding registered driver if available
                prev_driver = next(
                    (self.active_citizens[cid] for cid in reversed(self.registration_order)
                     if self.active_citizens[cid]["persona_role"] == "VEHICLE_DRIVER"),
                    None
                )
                if prev_driver:
                    drv_cid = prev_driver["community_id"]
                    comm_obj = next((c for c in communities if c.get("community_id") == drv_cid), None)
                    if comm_obj and len(comm_obj.get("zones", [])) > 1:
                        diff_zones = [
                            z for z in comm_obj["zones"]
                            if z != prev_driver["assigned_zone_id"] and z in controller.pop_gen.zones
                        ]
                        assigned_zone = diff_zones[0] if diff_zones else prev_driver["assigned_zone_id"]
                    else:
                        assigned_zone = prev_driver["assigned_zone_id"]
                else:
                    assigned_zone = self._find_candidate_zone(controller, communities)
            else:
                assigned_zone = self._find_candidate_zone(controller, communities)

        # -------------------------------------------------------------
        # 2. LOCATE ZONE COMMUNITY & COLOR
        # -------------------------------------------------------------
        assigned_comm_id = 0
        for comm in communities:
            if assigned_zone in comm.get("zones", []):
                assigned_comm_id = comm.get("community_id", 0)
                break

        color_hex = COMMUNITY_PALETTE_HEX[assigned_comm_id % len(COMMUNITY_PALETTE_HEX)]

        # Zone coordinates
        z_obj = controller.pop_gen.zones.get(assigned_zone)
        coords = [float(z_obj.lon), float(z_obj.lat)] if z_obj else [-122.40, 37.79]

        # -------------------------------------------------------------
        # 3. ASSIGNED SHELTER
        # -------------------------------------------------------------
        raw_s = shelter_assignments.get(assigned_comm_id, 8000)
        if isinstance(raw_s, dict):
            shelter_id = int(raw_s.get("primary_shelter_id", 8000))
        else:
            shelter_id = int(raw_s)

        shelter_obj = controller.transport.shelters.get(shelter_id)
        if shelter_obj:
            cap_max = getattr(shelter_obj, "capacity_max", getattr(shelter_obj, "capacity", 1000.0))
            assigned_shelter = {
                "shelter_id": shelter_id,
                "name": shelter_obj.name,
                "coordinates": [float(shelter_obj.lon), float(shelter_obj.lat)],
                "occupancy_pct": round(float(shelter_obj.current_occupancy / max(1.0, cap_max)) * 100.0, 1),
                "residual_capacity": int(cap_max - shelter_obj.current_occupancy),
                "medical_triage_available": True
            }
        else:
            assigned_shelter = {
                "shelter_id": shelter_id,
                "name": f"Shelter {shelter_id}",
                "coordinates": [-122.40, 37.79],
                "occupancy_pct": 0.0,
                "residual_capacity": 1000,
                "medical_triage_available": True
            }

        # -------------------------------------------------------------
        # 4. MUTUAL SYMBIOTIC PAIRING LOGIC
        # -------------------------------------------------------------
        symbiotic_match = self._compute_symbiotic_match(
            client_id=client_id,
            assigned_zone=assigned_zone,
            assigned_role=assigned_role,
            community_id=assigned_comm_id,
            coords=coords,
            controller=controller
        )

        # Store in session registry
        citizen_record = {
            "client_id": client_id,
            "preferred_role": req.preferred_role,
            "persona_role": assigned_role,
            "assigned_zone_id": assigned_zone,
            "community_id": assigned_comm_id,
            "community_color_hex": color_hex,
            "coords": coords,
            "assigned_shelter": assigned_shelter,
            "symbiotic_match": symbiotic_match
        }
        self.active_citizens[client_id] = citizen_record
        if client_id not in self.registration_order:
            self.registration_order.append(client_id)

        # If this was a VULNERABLE_RESIDENT paired with a driver, update the driver's cached record too
        if assigned_role == "VULNERABLE_RESIDENT" and symbiotic_match.get("buddy_client_id"):
            driver_cid = symbiotic_match["buddy_client_id"]
            if driver_cid in self.active_citizens:
                self.active_citizens[driver_cid]["symbiotic_match"] = {
                    "matched": True,
                    "role": "PASSENGER",
                    "buddy_client_id": client_id,
                    "buddy_zone_id": assigned_zone,
                    "rendezvous_coords": coords,
                    "reserved_seats": 2,
                    "boarding_dwell_sec": 15.0,
                    "status": "BOARDING_SCHEDULED"
                }

        # Return synthesized directive
        return self.get_citizen_directive(client_id, controller)

    def get_citizen_directive(
        self,
        client_id: str,
        controller: NexusEvacMasterController
    ) -> CitizenPodDirectiveResponse:
        """
        Retrieves an updated, dynamic directive for an active registered citizen session.
        Calculates countdown timers, active corridor waypoints, and causal surgery alerts.
        """
        if client_id not in self.active_citizens:
            # Fallback auto-registration
            req = CitizenRegisterRequest(client_id=client_id, preferred_role="AUTO")
            return self.register_citizen(req, controller)

        record = self.active_citizens[client_id]
        assigned_zone = record["assigned_zone_id"]
        assigned_role = record["persona_role"]
        assigned_comm_id = record["community_id"]
        color_hex = record["community_color_hex"]

        # Dynamic simulation objects
        l2_snapshot = controller.latest_layer2_snapshot
        surgical_roles = l2_snapshot.get("surgical_split_roles", {})
        shelter_assignments = l2_snapshot.get("shelter_assignments", {})
        schedules = controller.latest_schedules

        # Refresh shelter
        raw_s = shelter_assignments.get(assigned_comm_id, 8000)
        if isinstance(raw_s, dict):
            shelter_id = int(raw_s.get("primary_shelter_id", 8000))
        else:
            shelter_id = int(raw_s)

        shelter_obj = controller.transport.shelters.get(shelter_id)
        if shelter_obj:
            cap_max = getattr(shelter_obj, "capacity_max", getattr(shelter_obj, "capacity", 1000.0))
            assigned_shelter = {
                "shelter_id": shelter_id,
                "name": shelter_obj.name,
                "coordinates": [float(shelter_obj.lon), float(shelter_obj.lat)],
                "occupancy_pct": round(float(shelter_obj.current_occupancy / max(1.0, cap_max)) * 100.0, 1),
                "residual_capacity": int(cap_max - shelter_obj.current_occupancy),
                "medical_triage_available": True
            }
        else:
            assigned_shelter = record.get("assigned_shelter", {})

        # Hazard & Panic
        z_obj = controller.pop_gen.zones.get(assigned_zone)
        local_hazard = float(z_obj.local_hazard) if z_obj else 0.0
        panic_index = float(z_obj.panic_state) if z_obj else 0.0

        # Departure countdown & route extraction
        sched = schedules.get(assigned_comm_id)
        if sched:
            dep_delay = sched.departure_delay_sec
            countdown_sec = max(0.0, dep_delay - (controller.sim_time_sec % 3600.0))
            if assigned_role == "PEDESTRIAN" and sched.pedestrian_corridor:
                corridor_nodes = sched.pedestrian_corridor
            else:
                corridor_nodes = sched.primary_corridor
        else:
            countdown_sec = 0.0
            corridor_nodes = []

        # Convert corridor nodes to 2D coordinates [lon, lat]
        route_coords: List[List[float]] = []
        for nid in corridor_nodes:
            if nid in controller.transport.G.nodes:
                nd = controller.transport.G.nodes[nid]
                route_coords.append([float(nd.get("x", 0.0)), float(nd.get("y", 0.0))])

        if not route_coords and z_obj:
            # Fallback direct path
            route_coords = [
                [float(z_obj.lon), float(z_obj.lat)],
                assigned_shelter.get("coordinates", [-122.40, 37.79])
            ]

        # -------------------------------------------------------------
        # 5. CAUSAL SHOCKWAVE ALERT & STATUS DETERMINATION
        # -------------------------------------------------------------
        emergency_alert: Optional[Union[str, Dict[str, Any]]] = None
        departure_status: str

        if assigned_zone in surgical_roles:
            role_info = surgical_roles[assigned_zone]
            subcomm = role_info.get("subcommunity_type", "MID_DIVERT")
            departure_status = "CAUSAL_REROUTE_ACTIVE"
            emergency_alert = {
                "level": "CRITICAL_SHOCKWAVE_ALERT",
                "message": f"Bridge disruption detected! Community split executed: You are in {subcomm} sub-community diverting to Shelter {shelter_id}.",
                "subcommunity_type": subcomm,
                "reassigned_shelter_id": shelter_id
            }
        elif z_obj and z_obj.total_remaining_population <= 0:
            departure_status = "SHELTERED_SAFE"
        elif countdown_sec <= 0.0:
            departure_status = "DEPART_NOW_GREEN_WAVE"
        elif record.get("symbiotic_match", {}).get("matched", False):
            departure_status = "BOARDING_SYMBIOTIC_NEIGHBOR"
        else:
            departure_status = "HOLD_IN_STAGING"

        # Update cache
        record["assigned_shelter"] = assigned_shelter

        esc_corridor = {
            "origin_zone": int(assigned_zone),
            "primary_shelter_id": int(shelter_id),
            "shelter_id": int(shelter_id),
            "waypoints_count": len(route_coords),
            "waypoints": route_coords,
            "total_distance_m": len(route_coords) * 200.0,
            "est_travel_time_min": round(len(route_coords) * 0.8, 1),
            "contraflow_links_active": 0
        }

        sw_alert = None
        if emergency_alert:
            sw_alert = {
                "active": True,
                "trigger_type": "CAUSAL_SURGERY",
                "message": emergency_alert.get("message", "Corridor disruption detected"),
                "diverge_junction": shelter_id
            }

        return CitizenPodDirectiveResponse(
            client_id=str(client_id),
            assigned_zone_id=int(assigned_zone),
            persona_role=str(assigned_role),
            community_id=int(assigned_comm_id),
            community_color_hex=str(color_hex),
            local_hazard_intensity=round(float(local_hazard), 3),
            panic_index=round(float(panic_index), 3),
            staggered_departure_countdown_sec=round(float(countdown_sec), 1),
            departure_status=departure_status,
            symbiotic_match=sanitize_numpy(record.get("symbiotic_match", {})),
            assigned_shelter=sanitize_numpy(assigned_shelter),
            active_escape_route_coords=sanitize_numpy(route_coords),
            escape_corridor=sanitize_numpy(esc_corridor),
            emergency_shockwave_alert=sanitize_numpy(emergency_alert) if emergency_alert is not None else None,
            shockwave_alert=sanitize_numpy(sw_alert)
        )

    def _find_candidate_zone(
        self,
        controller: NexusEvacMasterController,
        communities: List[Dict[str, Any]]
    ) -> int:
        """Finds an active populated building zone belonging to a community."""
        if communities and communities[0].get("zones"):
            return communities[0]["zones"][0]
        if controller.pop_gen.zones:
            return next(iter(controller.pop_gen.zones.keys()))
        return 0

    def _compute_symbiotic_match(
        self,
        client_id: str,
        assigned_zone: int,
        assigned_role: str,
        community_id: int,
        coords: List[float],
        controller: NexusEvacMasterController
    ) -> Dict[str, Any]:
        """Calculates symbiotic carpool buddy details for this mobile citizen."""
        sym_res = controller.latest_symbiotic_results.get(community_id)

        if assigned_role == "VEHICLE_DRIVER":
            # Check for mutual registered client
            buddy_client = next(
                (c for c in self.active_citizens.values()
                 if c["persona_role"] == "VULNERABLE_RESIDENT" and c.get("community_id") == community_id),
                None
            )
            if buddy_client:
                return {
                    "matched": True,
                    "role": "PASSENGER",
                    "buddy_client_id": buddy_client["client_id"],
                    "buddy_zone_id": buddy_client["assigned_zone_id"],
                    "rendezvous_coords": buddy_client.get("coords", coords),
                    "reserved_seats": 2,
                    "boarding_dwell_sec": 15.0,
                    "status": "BOARDING_SCHEDULED"
                }

            # Solver match
            if sym_res:
                pairing = next((p for p in sym_res.pairings if p.donor_zone == assigned_zone), None)
                if pairing:
                    rec_zone = controller.pop_gen.zones.get(pairing.recipient_zone)
                    r_coords = [float(rec_zone.lon), float(rec_zone.lat)] if rec_zone else coords
                    return {
                        "matched": True,
                        "role": "PASSENGER",
                        "buddy_zone_id": pairing.recipient_zone,
                        "rendezvous_coords": r_coords,
                        "reserved_seats": pairing.seats_matched,
                        "boarding_dwell_sec": pairing.boarding_dwell_sec,
                        "pickup_time_sec": round(pairing.pickup_time_sec, 1),
                        "status": "BOARDING_SCHEDULED"
                    }

            return {
                "matched": False,
                "role": "SOLO_DRIVER",
                "reserved_seats": 0,
                "boarding_dwell_sec": 0.0,
                "status": "PROCEED_TO_CORRIDOR"
            }

        elif assigned_role == "VULNERABLE_RESIDENT":
            # Check for mutual registered driver
            buddy_driver = next(
                (c for c in self.active_citizens.values()
                 if c["persona_role"] == "VEHICLE_DRIVER" and c.get("community_id") == community_id),
                None
            )
            if buddy_driver:
                return {
                    "matched": True,
                    "role": "DRIVER",
                    "buddy_client_id": buddy_driver["client_id"],
                    "driver_zone_id": buddy_driver["assigned_zone_id"],
                    "rendezvous_coords": buddy_driver.get("coords", coords),
                    "reserved_seats": 2,
                    "estimated_pickup_sec": 30.0,
                    "boarding_dwell_sec": 15.0,
                    "status": "AWAITING_DRIVER_PICKUP"
                }

            # Solver match
            if sym_res:
                pairing = next((p for p in sym_res.pairings if p.recipient_zone == assigned_zone), None)
                if pairing:
                    d_zone = controller.pop_gen.zones.get(pairing.donor_zone)
                    d_coords = [float(d_zone.lon), float(d_zone.lat)] if d_zone else coords
                    return {
                        "matched": True,
                        "role": "DRIVER",
                        "driver_zone_id": pairing.donor_zone,
                        "rendezvous_coords": d_coords,
                        "reserved_seats": pairing.seats_matched,
                        "estimated_pickup_sec": round(pairing.pickup_time_sec, 1),
                        "boarding_dwell_sec": pairing.boarding_dwell_sec,
                        "status": "AWAITING_DRIVER_PICKUP"
                    }

                # Check shuttle dispatch
                shuttle = next((s for s in sym_res.shuttle_dispatches if s.recipient_zone == assigned_zone), None)
                if shuttle:
                    return {
                        "matched": True,
                        "role": "EMERGENCY_SHUTTLE",
                        "driver_zone_id": -1,
                        "rendezvous_coords": coords,
                        "reserved_seats": shuttle.unmatched_vuln_count,
                        "estimated_pickup_sec": 45.0,
                        "boarding_dwell_sec": 30.0,
                        "status": "EMERGENCY_SHUTTLE_EN_ROUTE"
                    }

            return {
                "matched": False,
                "role": "UNMATCHED",
                "status": "AWAITING_SHUTTLE_DISPATCH"
            }

        else:  # PEDESTRIAN
            return {
                "matched": False,
                "role": "PEDESTRIAN_COHORT",
                "status": "PROCEED_ON_FOOT"
            }
