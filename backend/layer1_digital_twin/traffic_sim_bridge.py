"""
NEXUS-EVAC Unified SUMO TraCI + Macroscopic Cell-Transmission (CTM) Physics Bridge
Implements Daganzo Cell-Transmission Model (LWR mass conservation, finite link storage,
queue spillback, shelter gate intake throttling) with interchangeable live SUMO TraCI support.
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any, Set
import logging
import math
import numpy as np
import networkx as nx

try:
    import traci  # type: ignore[import-untyped, import-not-found]
except ImportError:
    traci = None  # type: ignore

from backend.config.simulation_assumptions import SimulationAssumptions, DEFAULT_ASSUMPTIONS
from backend.layer1_digital_twin.osm_network_builder import DynamicTransportationGraph, ShelterState
from backend.layer1_digital_twin.population_mobility_gen import PopulationMobilityGenerator, ZonePopulationDemand
from backend.layer1_digital_twin.hazard_engine import DynamicHazardEngine

logger = logging.getLogger(__name__)


class SimulationMode(str, Enum):
    SUMO_TRACI = "SUMO_TRACI"
    MACRO_CTM = "MACRO_CTM"


@dataclass
class FlowPacket:
    """Mesoscopic flow packet representing a cohort of evacuees in transit."""
    packet_id: int
    origin_zone: int
    mode: str                  # 'veh', 'ped', 'vuln'
    volume: float              # number of vehicles (for 'veh') or pedestrians (for 'ped'/'vuln')
    path_nodes: List[int]      # [n_0, n_1, ..., n_k]
    vuln_occupants: float = 0.0 # number of vulnerable persons carpooling in vehicle
    path_edges: List[Tuple[int, int]] = field(init=False)
    current_edge_idx: int = 0
    progress_on_edge_m: float = 0.0
    destination_shelter: int = 0
    arrived: bool = False

    def __post_init__(self):
        self.path_edges = [
            (self.path_nodes[i], self.path_nodes[i + 1])
            for i in range(len(self.path_nodes) - 1)
        ]


class TrafficSimulationBridge:
    """
    Unified Dual SUMO TraCI / Vectorized Macroscopic CTM Physics Engine.
    Provides identical step interface and exports state snapshots for downstream layers.
    """

    def __init__(
        self,
        transport_graph: DynamicTransportationGraph,
        population_gen: PopulationMobilityGenerator,
        hazard_engine: DynamicHazardEngine,
        assumptions: Optional[SimulationAssumptions] = None,
        mode: SimulationMode = SimulationMode.MACRO_CTM,
        sumo_cfg: Optional[str] = None
    ):
        self.transport = transport_graph
        self.pop_gen = population_gen
        self.hazard_engine = hazard_engine
        self.assumptions = assumptions or DEFAULT_ASSUMPTIONS
        self.requested_mode = mode
        self.current_mode = mode
        self.sumo_cfg = sumo_cfg

        # Simulation clock
        self.sim_time_sec: float = 0.0
        self.step_count: int = 0

        # Flow packets in transit (for MACRO_CTM)
        self.active_packets: List[FlowPacket] = []
        self.packet_counter: int = 0

        # Link accumulation storage for CTM
        # (u, v) -> current vehicle/ped count on link
        self.link_occupancy: Dict[Tuple[int, int], float] = {
            (u, v): 0.0 for u, v in self.transport.G.edges()
        }

        # Evacuation metrics
        self.total_evacuated_veh: float = 0.0
        self.total_evacuated_ped: float = 0.0
        self.total_evacuated_vuln: float = 0.0

        # Check SUMO availability if requested
        if self.requested_mode == SimulationMode.SUMO_TRACI:
            self._init_sumo_traci()

    def _init_sumo_traci(self) -> None:
        """Attempts connection to SUMO TraCI; falls back to MACRO_CTM if unavailable."""
        if traci is None:
            logger.info("SUMO TraCI package not installed or unavailable. Using MACRO_CTM.")
            self.current_mode = SimulationMode.MACRO_CTM
            return

        try:
            # If sumo config is provided and binary is available
            if self.sumo_cfg:
                traci.start(["sumo", "-c", self.sumo_cfg])
                logger.info("SUMO TraCI session initialized successfully.")
                self.current_mode = SimulationMode.SUMO_TRACI
            else:
                logger.warning("No SUMO config file specified. Defaulting to MACRO_CTM.")
                self.current_mode = SimulationMode.MACRO_CTM
        except Exception as e:
            logger.warning(f"SUMO TraCI initialization failed ({e}). Automatically falling back to MACRO_CTM.")
            self.current_mode = SimulationMode.MACRO_CTM

    def step_simulation(
        self,
        dt_sec: float = 10.0,
        route_directives: Optional[Dict[int, List[int]]] = None,
        departure_schedules: Optional[Dict[int, float]] = None,
        contraflow_edges: Optional[List[Tuple[int, int]]] = None,
        carpooled_zones: Optional[Set[int]] = None
    ) -> Dict[str, Any]:
        """
        Unified Step Interface:
          - Advances hazard propagation by dt_sec
          - Applies contraflow activations/deactivations
          - Injects newly departing evacuee flows into physical network
          - Propagates existing packets with Daganzo CTM physics / TraCI
          - Updates shelter intake throttling and occupancy
          - Updates network BPR travel times and queue spillbacks
        """
        self.sim_time_sec += dt_sec
        self.step_count += 1

        # 1. Update Hazard Physics and propagate to G_T(t)
        self.hazard_engine.step(dt_sec)
        self.hazard_engine.apply_to_network(self.transport)

        # 2. Update psychological panic and waiting stress on micro-zones
        self.pop_gen.update_hazard_and_panic(self.hazard_engine, dt_sec)

        # 3. Handle Contraflow directives
        if contraflow_edges:
            for u, v in contraflow_edges:
                self.transport.activate_contraflow(u, v)

        # 4. Dispatch Simulation Step via Active Backend
        if self.current_mode == SimulationMode.SUMO_TRACI:
            step_metrics = self._step_traci(dt_sec, route_directives, departure_schedules)
        else:
            step_metrics = self._step_ctm(dt_sec, route_directives, departure_schedules, carpooled_zones)

        return step_metrics

    def _step_ctm(
        self,
        dt_sec: float,
        route_directives: Optional[Dict[int, List[int]]],
        departure_schedules: Optional[Dict[int, float]],
        carpooled_zones: Optional[Set[int]] = None
    ) -> Dict[str, Any]:
        """
        Vectorized Macroscopic Cell-Transmission Model (CTM) Physics Step:
          - Enforces LWR mass conservation
          - Bounded by residual capacity c_tilde_e(t) and jam storage capacity N_e^max
          - Throttles arrivals at shelters by intake processing rate R_s^in(t)
          - Propagates queues and delays under hazard blockage
        """
        G = self.transport.G
        dt_min = dt_sec / 60.0

        # A. Departures: Inject evacuees into network from zones
        self._inject_departures(dt_sec, route_directives, departure_schedules, carpooled_zones)

        # B. Flow Propagation across Edges
        # Calculate maximum storage capacity per edge: N_e^max = lanes * L_e / 7.5m
        jam_space_m = 7.5
        edge_max_storage = {}
        for u, v, d in G.edges(data=True):
            lanes = max(1, d.get("lanes", 1))
            length = max(20.0, d.get("length_m", 100.0))
            edge_max_storage[(u, v)] = float(lanes * (length / jam_space_m))

        # Advance each active packet along its path
        arrived_packets = []
        for packet in self.active_packets:
            if packet.arrived or packet.current_edge_idx >= len(packet.path_edges):
                arrived_packets.append(packet)
                continue

            current_edge = packet.path_edges[packet.current_edge_idx]
            u, v = current_edge

            if not G.has_edge(u, v):
                arrived_packets.append(packet)
                continue

            edge_data = G[u][v]
            eff_cap = edge_data.get("effective_capacity", 0.0)

            # Check if edge is completely impassable due to flood or failure
            if eff_cap <= 1e-4:
                # Impassable: packet is held in queue / stuck
                edge_data["queue_length"] = edge_data.get("queue_length", 0.0) + packet.volume
                continue

            # Free flow vs congestion speed on edge based on cohort mode
            if packet.mode == "vuln":
                speed_mps = self.assumptions.walking_speed_vulnerable_mps
            elif packet.mode == "ped":
                speed_mps = self.assumptions.walking_speed_able_mps[0]
            else:
                speed_mps = edge_data.get("free_flow_speed_mps", 13.8)

            # Speed degrades if link is congested
            occ = self.link_occupancy.get((u, v), 0.0)
            max_occ = edge_max_storage.get((u, v), 100.0)
            density_ratio = min(1.0, occ / max(1.0, max_occ))
            actual_speed = max(0.4, speed_mps * (1.0 - 0.7 * density_ratio))

            # Move packet along current edge
            travel_dist = actual_speed * dt_sec
            edge_len = edge_data.get("length_m", 100.0)

            packet.progress_on_edge_m += travel_dist

            # Did packet reach end of current edge?
            if packet.progress_on_edge_m >= edge_len:
                # Attempt to transition to next edge in path
                if packet.current_edge_idx + 1 < len(packet.path_edges):
                    next_edge = packet.path_edges[packet.current_edge_idx + 1]
                    nu, nv = next_edge
                    next_edge_data = G.get_edge_data(nu, nv, default={})
                    next_cap = next_edge_data.get("effective_capacity", 0.0)
                    next_occ = self.link_occupancy.get((nu, nv), 0.0)
                    next_max = edge_max_storage.get((nu, nv), 100.0)

                    # Daganzo Receiving function check: is there space downstream?
                    if next_cap > 1e-4 and next_occ + packet.volume <= next_max:
                        # Transition to next edge
                        self.link_occupancy[(u, v)] = max(0.0, self.link_occupancy.get((u, v), 0.0) - packet.volume)
                        self.link_occupancy[(nu, nv)] = self.link_occupancy.get((nu, nv), 0.0) + packet.volume

                        packet.current_edge_idx += 1
                        packet.progress_on_edge_m = 0.0
                    else:
                        # Downstream bottleneck spillback: hold on current link
                        packet.progress_on_edge_m = edge_len
                        edge_data["queue_length"] = edge_data.get("queue_length", 0.0) + packet.volume
                else:
                    # Packet reached final destination (shelter access node)
                    dest_shelter_id = packet.destination_shelter
                    shelter = self.transport.shelters.get(dest_shelter_id)

                    if shelter and not shelter.is_full:
                        # Intake gate capacity constraint: R_s^in(t) * dt_min
                        max_intake = shelter.intake_rate_max * dt_min
                        persons_per_unit = 2.5 if packet.mode == "veh" else 1.0
                        persons_available = packet.volume * persons_per_unit

                        persons_accepted = min(persons_available, max_intake, shelter.residual_capacity)
                        vol_accepted = persons_accepted / persons_per_unit

                        shelter.current_occupancy += persons_accepted
                        packet.volume -= vol_accepted

                        if packet.mode == "veh":
                            if packet.vuln_occupants > 0:
                                vuln_arrived = min(packet.vuln_occupants, persons_accepted * 0.4)
                                self.total_evacuated_vuln += vuln_arrived
                                self.total_evacuated_veh += (persons_accepted - vuln_arrived)
                                packet.vuln_occupants -= vuln_arrived
                            else:
                                self.total_evacuated_veh += persons_accepted
                        elif packet.mode == "ped":
                            self.total_evacuated_ped += persons_accepted
                        else:
                            self.total_evacuated_vuln += persons_accepted

                        if packet.volume <= 0.2:
                            packet.arrived = True
                            arrived_packets.append(packet)
                            self.link_occupancy[(u, v)] = max(0.0, self.link_occupancy.get((u, v), 0.0) - vol_accepted)
                    else:
                        # Shelter full; queue outside
                        packet.progress_on_edge_m = edge_len

        # Remove arrived packets
        for ap in arrived_packets:
            if ap in self.active_packets:
                self.active_packets.remove(ap)

        # C. Update link flows, densities, and travel times for G_T(t)
        for u, v, d in G.edges(data=True):
            occ = self.link_occupancy.get((u, v), 0.0)
            length = d.get("length_m", 100.0)
            density = occ / max(1.0, length)
            flow = occ * (d.get("free_flow_speed_mps", 13.8) * 60.0 / max(1.0, length))

            self.transport.update_edge_physics(
                u, v,
                flow=flow,
                density=density
            )

        telemetry = self.transport.get_edge_telemetry()
        pop_status = self.pop_gen.get_aggregate_demand()

        return {
            "sim_time_sec": self.sim_time_sec,
            "step": self.step_count,
            "active_packets_in_transit": len(self.active_packets),
            "total_evacuated_veh": self.total_evacuated_veh,
            "total_evacuated_ped": self.total_evacuated_ped,
            "total_evacuated_vuln": self.total_evacuated_vuln,
            "total_evacuated_all": self.total_evacuated_veh + self.total_evacuated_ped + self.total_evacuated_vuln,
            "active_road_edges": telemetry["active_edges"],
            "blocked_road_edges": telemetry["blocked_edges"],
            "avg_bpr_travel_time_sec": telemetry["avg_active_bpr_travel_time_sec"],
            "shelter_total_occupancy": telemetry["total_shelter_occupancy"]
        }

    def _inject_departures(
        self,
        dt_sec: float,
        route_directives: Optional[Dict[int, List[int]]],
        departure_schedules: Optional[Dict[int, float]],
        carpooled_zones: Optional[Set[int]] = None
    ) -> None:
        """Injects scheduled and spontaneous evacuees into network flow packets."""
        compliance = self.assumptions.compliance_rate
        shelter_nodes = list(self.transport.shelter_nodes)

        # Pick candidate reachable shelter per zone
        for zid, zone in self.pop_gen.zones.items():
            if zone.total_remaining_population <= 0:
                continue

            # Determine fraction departing in this time step:
            # - Compliant population follows schedule or departs under high urgency
            # - Rogue selfish population (1 - compliance) departs at early timestamps
            is_scheduled = (departure_schedules is None) or (self.sim_time_sec >= departure_schedules.get(zid, 0.0))
            is_urgent = (zone.time_to_impact_sec < 600.0) or (zone.panic_state > 0.6)

            if not (is_scheduled or is_urgent):
                # Only rogue fraction departs early
                depart_rate_per_min = (1.0 - compliance) * 0.15
            else:
                depart_rate_per_min = 0.25  # 25% of zone evacuates per minute when departing

            depart_fraction = min(1.0, depart_rate_per_min * (dt_sec / 60.0))
            if depart_fraction <= 0.001:
                continue

            veh_depart = int(round(zone.p_veh * depart_fraction))
            ped_depart = int(round(zone.p_ped * depart_fraction))
            vuln_depart = int(round(zone.p_vuln * depart_fraction))

            # Determine route for zone evacuees
            path = None
            if route_directives and zid in route_directives:
                path = route_directives[zid]
            else:
                # Greedy shortest path to nearest shelter on current G_T
                path = self._find_shortest_escape_path(zone.access_node_id)

            if not path or len(path) < 2:
                continue

            dest_shelter = path[-1]

            # If zone has symbiotic carpool matching active, vulnerable evacuees ride in vehicles
            if carpooled_zones and zid in carpooled_zones:
                total_veh_passengers = veh_depart + vuln_depart
                if total_veh_passengers > 0:
                    zone.p_veh -= veh_depart
                    zone.p_vuln -= vuln_depart
                    zone.evacuated_veh += veh_depart
                    zone.evacuated_vuln += vuln_depart
                    num_veh = max(1.0, total_veh_passengers / 2.5)

                    self.packet_counter += 1
                    pkt = FlowPacket(
                        packet_id=self.packet_counter,
                        origin_zone=zid,
                        mode="veh",
                        volume=num_veh,
                        vuln_occupants=float(vuln_depart),
                        path_nodes=list(path),
                        destination_shelter=dest_shelter
                    )
                    self.active_packets.append(pkt)
                    first_edge = pkt.path_edges[0]
                    self.link_occupancy[first_edge] = self.link_occupancy.get(first_edge, 0.0) + num_veh

                if ped_depart > 0:
                    zone.p_ped -= ped_depart
                    zone.evacuated_ped += ped_depart

                    self.packet_counter += 1
                    pkt_ped = FlowPacket(
                        packet_id=self.packet_counter,
                        origin_zone=zid,
                        mode="ped",
                        volume=float(ped_depart),
                        path_nodes=list(path),
                        destination_shelter=dest_shelter
                    )
                    self.active_packets.append(pkt_ped)
                    first_edge = pkt_ped.path_edges[0]
                    self.link_occupancy[first_edge] = self.link_occupancy.get(first_edge, 0.0) + ped_depart

            else:
                # Unassisted separate packets (baseline behavior)
                if veh_depart > 0:
                    zone.p_veh -= veh_depart
                    zone.evacuated_veh += veh_depart
                    num_veh = max(1.0, veh_depart / 2.5)

                    self.packet_counter += 1
                    pkt = FlowPacket(
                        packet_id=self.packet_counter,
                        origin_zone=zid,
                        mode="veh",
                        volume=num_veh,
                        path_nodes=list(path),
                        destination_shelter=dest_shelter
                    )
                    self.active_packets.append(pkt)
                    first_edge = pkt.path_edges[0]
                    self.link_occupancy[first_edge] = self.link_occupancy.get(first_edge, 0.0) + num_veh

                if ped_depart > 0:
                    zone.p_ped -= ped_depart
                    zone.evacuated_ped += ped_depart

                    self.packet_counter += 1
                    pkt_ped = FlowPacket(
                        packet_id=self.packet_counter,
                        origin_zone=zid,
                        mode="ped",
                        volume=float(ped_depart),
                        path_nodes=list(path),
                        destination_shelter=dest_shelter
                    )
                    self.active_packets.append(pkt_ped)
                    first_edge = pkt_ped.path_edges[0]
                    self.link_occupancy[first_edge] = self.link_occupancy.get(first_edge, 0.0) + ped_depart

                if vuln_depart > 0:
                    zone.p_vuln -= vuln_depart
                    zone.evacuated_vuln += vuln_depart

                    self.packet_counter += 1
                    pkt_vuln = FlowPacket(
                        packet_id=self.packet_counter,
                        origin_zone=zid,
                        mode="vuln",
                        volume=float(vuln_depart),
                        path_nodes=list(path),
                        destination_shelter=dest_shelter
                    )
                    self.active_packets.append(pkt_vuln)
                    first_edge = pkt_vuln.path_edges[0]
                    self.link_occupancy[first_edge] = self.link_occupancy.get(first_edge, 0.0) + vuln_depart

    def _find_shortest_escape_path(self, access_node: int) -> Optional[List[int]]:
        """Finds shortest valid escape path on G_T(t) avoiding blocked edges."""
        G = self.transport.G
        shelter_nodes = list(self.transport.shelter_nodes)

        # Build subgraph with positive effective capacity
        valid_edges = [
            (u, v) for u, v, d in G.edges(data=True)
            if d.get("effective_capacity", 0.0) > 1e-4
        ]
        subG = G.edge_subgraph(valid_edges)

        if not subG.has_node(access_node):
            return None

        best_path = None
        min_time = 1e9

        for s_node in shelter_nodes:
            if subG.has_node(s_node):
                try:
                    time = nx.shortest_path_length(subG, source=access_node, target=s_node, weight="travel_time_sec")
                    if time < min_time:
                        min_time = time
                        best_path = nx.shortest_path(subG, source=access_node, target=s_node, weight="travel_time_sec")
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue

        return best_path

    def _step_traci(
        self,
        dt_sec: float,
        route_directives: Optional[Dict[int, List[int]]],
        departure_schedules: Optional[Dict[int, float]],
        carpooled_zones: Optional[Set[int]] = None
    ) -> Dict[str, Any]:
        """Interacts with live SUMO TraCI instance."""
        if traci is None:
            return self._step_ctm(dt_sec, route_directives, departure_schedules, carpooled_zones)

        # Advance SUMO simulation
        traci.simulationStep()

        # Update edge speeds in SUMO according to dynamic hazard h_e(t)
        for u, v, d in self.transport.G.edges(data=True):
            edge_id = f"{u}_{v}"
            eff_cap = d.get("effective_capacity", 0.0)
            try:
                if eff_cap <= 1e-4:
                    # Close edge
                    traci.edge.setMaxSpeed(edge_id, 0.001)
                else:
                    speed = d.get("free_flow_speed_mps", 13.8)
                    traci.edge.setMaxSpeed(edge_id, speed)
            except Exception:
                pass

        return {
            "sim_time_sec": traci.simulation.getTime(),
            "traci_active_vehicles": traci.vehicle.getIDCount(),
            "mode": "SUMO_TRACI"
        }

    def export_snapshot(self) -> Dict[str, Any]:
        """Exports a clean JSON-serializable snapshot of physical and community layers."""
        telemetry = self.transport.get_edge_telemetry()
        pop_status = self.pop_gen.get_aggregate_demand()

        # Edge state summaries
        edge_data = []
        for u, v, d in self.transport.G.edges(data=True):
            edge_data.append({
                "u": u,
                "v": v,
                "is_bridge": d.get("is_bridge", False),
                "hazard": round(d.get("hazard_intensity", 0.0), 3),
                "capacity": round(d.get("effective_capacity", 0.0), 1),
                "travel_time_sec": round(d.get("travel_time_sec", 0.0), 1),
                "occupancy": round(self.link_occupancy.get((u, v), 0.0), 1)
            })

        # Shelter states
        shelter_data = [
            {
                "id": s.shelter_id,
                "name": s.name,
                "capacity": s.capacity_max,
                "occupancy": round(s.current_occupancy, 1),
                "intake_rate": s.intake_rate_max,
                "is_full": s.is_full
            }
            for s in self.transport.shelters.values()
        ]

        return {
            "timestamp_sec": self.sim_time_sec,
            "step": self.step_count,
            "mode": self.current_mode.value,
            "network_telemetry": telemetry,
            "population_telemetry": pop_status,
            "shelters": shelter_data,
            "packets_in_transit": len(self.active_packets),
            "edge_samples_count": len(edge_data)
        }

