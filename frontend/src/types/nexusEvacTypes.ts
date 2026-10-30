/**
 * NEXUS-EVAC Type Definitions
 * Complete TypeScript interfaces matching Layer 4 schemas.py,
 * coupled_graph_3d_serializer.py, and state broker responses.
 */

// =============================================================================
// 1. 3D DECK.GL / CANVAS COMPONENT SCHEMAS
// =============================================================================

export interface RoadEdge3D {
  edge_id: string;
  u: number;
  v: number;
  coordinates: [number, number, number][]; // [lon, lat, z_meters]
  is_bridge: boolean;
  is_blocked: boolean;
  is_contraflow: boolean;
  effective_capacity_vpmin: number;
  base_capacity_vpmin: number;
  current_volume_vph: number;
  congestion_ratio: number;
  hazard_intensity: number;
  color_rgba: [number, number, number, number];
  width_px: number;
}

export interface Shelter3D {
  shelter_id: number;
  coordinate: [number, number, number];
  name: string;
  capacity_max: number;
  current_occupancy: number;
  occupancy_ratio: number;
  is_saturated: boolean;
  color_rgba: [number, number, number, number];
  height_m: number;
}

export interface HazardPolygon3D {
  hazard_id: string;
  front_type: 'STORM_SURGE' | 'FLASH_FLOOD' | 'WILDFIRE' | string;
  coordinates: [number, number, number][]; // closed polygon [lon, lat, z_meters]
  intensity: number;
  spread_velocity_mps: number;
  color_rgba: [number, number, number, number];
}

export interface GroundTransportLayer {
  elevation_m: number;
  road_edges: RoadEdge3D[];
  shelters: Shelter3D[];
  hazard_polygons: HazardPolygon3D[];
}

export interface BuildingZone3D {
  zone_id: number;
  coordinate: [number, number, number]; // [lon, lat, z=300m]
  population_total: number;
  population_veh: number;
  population_ped: number;
  population_vuln: number;
  surplus_donor_seats: number;
  dominant_tier: 'VEHICULAR' | 'PEDESTRIAN' | 'VULNERABLE' | string;
  community_id: number;
  color_rgba: [number, number, number, number];
  radius_px: number;
  surgical_role?: 'HEAD' | 'MID_DIVERT' | 'TAIL_MERGE' | 'NORMAL';
}

export interface MultiplexEdge3D {
  edge_id: string;
  u: number;
  v: number;
  coordinates: [number, number, number][];
  composite_weight: number;
  spatial_affinity: number;
  hazard_similarity: number;
  mobility_similarity: number;
  route_overlap: number;
  color_rgba: [number, number, number, number];
  width_px: number;
}

export interface CommunityHull3D {
  community_id: number;
  color_hex: string;
  color_rgba: [number, number, number, number];
  centroid: [number, number, number];
  assigned_shelter_id: number;
  total_population: number;
  vulnerable_count: number;
  polygon_coordinates: [number, number, number][];
}

export interface FloatingCommunityLayer {
  elevation_m: number;
  building_zones: BuildingZone3D[];
  multiplex_edges: MultiplexEdge3D[];
  community_hulls: CommunityHull3D[];
}

export interface InterLayerTether3D {
  tether_id: string;
  community_id: number;
  source_coordinate_3d: [number, number, number]; // [lon, lat, z=300m]
  target_coordinate_3d: [number, number, number]; // [lon, lat, z=0m]
  target_type: 'ACCESS_NODE' | 'CUT_EDGE_BOTTLENECK' | 'TARGET_SHELTER' | string;
  is_severed: boolean;
  color_rgba: [number, number, number, number];
  dash_array?: [number, number];
}

export interface InterLayerTethersLayer {
  elevation_top_m: number;
  elevation_bottom_m: number;
  tethers: InterLayerTether3D[];
}

export interface SymbioticPickupArc3D {
  arc_id: string;
  donor_zone_id: number;
  recipient_zone_id: number;
  matched_seats: number;
  pickup_distance_m: number;
  coordinates_3d: [number, number, number][]; // Parabolic arc [lon, lat, z]
  color_rgba: [number, number, number, number];
}

export interface ShockwaveCone3D {
  cone_id: string;
  blocked_edge: [number, number];
  diverge_junction: number;
  affected_community_id: number;
  speed_kmh: number;
  cone_polygon_3d: [number, number, number][];
  color_rgba: [number, number, number, number];
}

export interface SymbioticAndShockwaveLayer {
  elevation_m: number;
  symbiotic_pickup_arcs: SymbioticPickupArc3D[];
  shockwave_cones: ShockwaveCone3D[];
}

export interface DeckGLState3DResponse {
  epoch: number;
  sim_time_sec: number;
  ground_transport_layer: GroundTransportLayer;
  floating_community_layer: FloatingCommunityLayer;
  inter_layer_tethers_layer: InterLayerTethersLayer;
  symbiotic_and_shockwave_layer: SymbioticAndShockwaveLayer;
  telemetry: Record<string, any>;
}

// =============================================================================
// 2. SIMULATION CONTROL & STEP SCHEMAS
// =============================================================================

export interface SimulationInitRequest {
  scenario_id?: string;
  total_population?: number;
  num_zones?: number;
  compliance_rate?: number;
  random_seed?: number;
}

export interface SimulationStepRequest {
  num_steps?: number;
  dt_sec?: number;
  run_online_gnn_adaptation?: boolean;
}

export interface SimulationStepResponse {
  step: number;
  sim_time_sec: number;
  total_evacuated: number;
  total_population: number;
  clearance_pct: number;
  active_packets: number;
  contraflow_edges_active: number;
  symbiotic_rescue_rate: number;
  route_switches_total: number;
  cumulative_hazard_exposure: number;
  step_metrics: Record<string, any>;
  state_3d: DeckGLState3DResponse;
}

// =============================================================================
// 3. CHAOS & SURGERY SCHEMAS
// =============================================================================

export interface BlockEdgeRequest {
  edge_u?: number;
  edge_v?: number;
  target_bridge_index?: number;
  reason?: string;
}

export interface HazardPolygonInjectRequest {
  front_type?: 'STORM_SURGE' | 'FLASH_FLOOD' | 'WILDFIRE';
  center_lon: number;
  center_lat: number;
  radius_m?: number;
  hazard_intensity?: number;
}

export interface SaturateShelterRequest {
  shelter_id?: number;
  occupancy_ratio?: number;
}

export interface ContraflowToggleRequest {
  edge_u: number;
  edge_v: number;
  activate: boolean;
}

export interface ChaosSurgeryResponse {
  disruption_type: string;
  affected_community_id?: number | null;
  surgery_executed: boolean;
  head_subcommunity: number[];
  mid_divert_subcommunity: number[];
  tail_merge_subcommunity: number[];
  diverge_junctions: number[];
  reassigned_shelters: Record<string, number>;
  latency_ms: number;
}

// =============================================================================
// 4. CITIZEN MOBILE DIRECTIVES
// =============================================================================

export interface CitizenRegisterRequest {
  client_id?: string;
  preferred_role?: 'AUTO' | 'VEHICLE_DRIVER' | 'VULNERABLE_RESIDENT' | 'PEDESTRIAN';
  zone_id?: number;
}

export interface CitizenPodDirectiveResponse {
  client_id: string;
  assigned_zone_id: number;
  persona_role: 'VEHICLE_DRIVER' | 'VULNERABLE_RESIDENT' | 'PEDESTRIAN' | string;
  community_id: number;
  community_color_hex: string;
  local_hazard_intensity: number;
  panic_index: number;
  staggered_departure_countdown_sec: number;
  departure_status:
    | 'HOLD_IN_STAGING'
    | 'BOARDING_SYMBIOTIC_NEIGHBOR'
    | 'DEPART_NOW_GREEN_WAVE'
    | 'CAUSAL_REROUTE_ACTIVE'
    | 'SHELTERED_SAFE';
  symbiotic_match: {
    matched: boolean;
    partner_client_id?: string | null;
    partner_zone_id?: number | null;
    spare_seats?: number;
    pickup_distance_m?: number;
    boarding_dwell_sec?: number;
    pickup_coords?: [number, number];
    status?: string;
    is_shuttle_dispatch?: boolean;
  };
  assigned_shelter?: {
    shelter_id?: number;
    name?: string;
    coordinates?: [number, number];
    occupancy_pct?: number;
    residual_capacity?: number;
    medical_triage_available?: boolean;
  };
  active_escape_route_coords?: [number, number][];
  emergency_shockwave_alert?: any;
  escape_corridor?: {
    origin_zone?: number;
    primary_shelter_id?: number;
    shelter_id?: number;
    waypoints_count?: number;
    waypoints?: [number, number][];
    total_distance_m?: number;
    est_travel_time_min?: number;
    contraflow_links_active?: number;
  } | null;
  shockwave_alert?: {
    active: boolean;
    trigger_type?: string;
    message?: string;
    diverge_junction?: number;
    new_shelter_id?: number;
    divert_corridor_waypoints?: [number, number][];
  } | null;
}

// =============================================================================
// 5. BENCHMARK ARENA SCHEMAS
// =============================================================================

export interface AlgorithmComparisonRow {
  algorithm: string;
  t_nct_95_min: number;
  t_nct_100_min: number;
  e_haz_person_hrs: number;
  veer: number;
  g_delay_min: number;
  sorr_pct: number;
  r_switch: number;
  t_cpu_epoch_sec: number;
  final_clearance_pct: number;
  total_evacuated: number;
  total_population: number;
  contraflow_activated: boolean;
  symbiotic_rescue_pct: number;
}

export interface Figure7Curves {
  time_points_min: number[];
  clearance_s_curves: Record<string, number[]>;
  bottleneck_queues: Record<string, number[]>;
  equity_ratio_curves: Record<string, number[]>;
}

export interface BenchmarkArenaRequest {
  num_epochs?: number;
  dt_sec?: number;
  shock_at_epoch?: number;
  force_recompute?: boolean;
}

export interface BenchmarkArenaResponse {
  summary_table: AlgorithmComparisonRow[];
  ascii_table: string;
  markdown_table: string;
  figure7_curves: Figure7Curves;
  execution_time_sec: number;
}

// =============================================================================
// 6. UI & VISUAL STATE TYPES
// =============================================================================

export type ThemeMode = 'DARK_TACTICAL' | 'PATENT_BLUEPRINT';

export type GodModeBrushTool = 'INSPECT' | 'BLOCK_BRIDGE' | 'INJECT_FLOOD' | 'SATURATE_SHELTER';

export interface CameraState {
  pitch: number;          // deg: 15 to 85
  yaw: number;            // deg: 0 to 360
  zoom: number;           // 0.3 to 3.0
  panX: number;           // screen px
  panY: number;           // screen px
  layerSeparationZ: number; // 100 to 500m
}

