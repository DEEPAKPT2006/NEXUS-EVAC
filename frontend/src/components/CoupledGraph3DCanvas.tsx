/**
 * NEXUS-EVAC 3D Holographic & Architectural Coupled-Graph Canvas
 * High-performance hardware-accelerated 3D WebGL/Canvas digital twin:
 *   - Ground Plane Urban City Blocks, River Channel with animated ripples, & Green Parks
 *   - Real 3D Extruded Buildings (skyscrapers, multi-story apartments, shaded facades, lit window grids, rooftop beacons)
 *   - Real 3D Suspension Bridges (twin steel pylon towers, parabolic cables, vertical suspenders, concrete piers, asphalt decks)
 *   - 3D Civic Dome / Stadium Shelters with medical emblems & capacity status pills
 *   - Animated 3D Moving Vehicles driving smoothly across corridors and bridges
 *   - Backward Kinematic Shockwave Cones and Causal Diversion Pathways
 *   - Elevated Community Multiplex Graph G_C(t) at z = 300m with vertical laser tethers E_TC(t)
 *   - Collapsible clean layer controls & bottom docked HUD inspector
 */

import React, { useRef, useEffect, useState, useMemo, useCallback } from 'react';
import {
  DeckGLState3DResponse,
  ThemeMode,
  GodModeBrushTool,
  CameraState,
  RoadEdge3D,
  Shelter3D,
  BuildingZone3D,
} from '../types/nexusEvacTypes';
import {
  Eye,
  Layers,
  RotateCcw,
  Compass,
  Zap,
  Sliders,
  ChevronDown,
  ChevronUp,
  Building2,
  Waves,
  Crosshair,
  ShieldCheck,
  CheckCircle2,
  Navigation,
  Car,
} from 'lucide-react';

interface CoupledGraph3DCanvasProps {
  state3D: DeckGLState3DResponse | null;
  theme: ThemeMode;
  activeTool: GodModeBrushTool;
  onBlockEdge: (u: number, v: number) => void;
  onInjectHazard: (lon: number, lat: number) => void;
  onSaturateShelter: (shelterId: number) => void;
  onSelectCommunity?: (communityId: number) => void;
}

export const CoupledGraph3DCanvas: React.FC<CoupledGraph3DCanvasProps> = ({
  state3D,
  theme,
  activeTool,
  onBlockEdge,
  onInjectHazard,
  onSaturateShelter,
  onSelectCommunity,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Camera State with optimal 3D perspective angle
  const [camera, setCamera] = useState<CameraState>({
    pitch: 52,            // degrees
    yaw: 42,              // degrees
    zoom: 1.05,
    panX: 0,
    panY: -15,
    layerSeparationZ: 300, // meters
  });

  // Layer Visibility Toggles
  const [showGroundGT, setShowGroundGT] = useState(true);
  const [showMultiplexGC, setShowMultiplexGC] = useState(false); // Default to pure 3D city mode
  const [showTethersETC, setShowTethersETC] = useState(false);
  const [showSymbioticArcs, setShowSymbioticArcs] = useState(true);
  const [showHazardLayer, setShowHazardLayer] = useState(true);
  const [showVehicles, setShowVehicles] = useState(true);
  const [show3DBuildings, setShow3DBuildings] = useState(true);

  // UI state for collapsible layers menu
  const [isLayersOpen, setIsLayersOpen] = useState(false);

  // Dragging and interaction
  const isDraggingRef = useRef(false);
  const isPanningRef = useRef(false);
  const dragStartRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const [hoveredEntity, setHoveredEntity] = useState<string | null>(null);

  // Animation frame loop
  const animFrameRef = useRef<number | null>(null);
  const animTimeRef = useRef<number>(0);

  // Dynamic reference geographic center
  const refCenter = useMemo(() => {
    if (!state3D || !state3D.ground_transport_layer?.road_edges?.length) {
      return { lon: -90.0715, lat: 29.9511 };
    }
    const edges = state3D.ground_transport_layer.road_edges;
    let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
    let found = false;
    for (const e of edges) {
      if (!e) continue;
      const coords = Array.isArray(e.coordinates)
        ? e.coordinates
        : ((e as any).source_coord && (e as any).target_coord ? [(e as any).source_coord, (e as any).target_coord] : []);
      if (!Array.isArray(coords)) continue;
      for (const pt of coords) {
        if (Array.isArray(pt) && pt.length >= 2) {
          if (pt[0] < minLon) minLon = pt[0];
          if (pt[0] > maxLon) maxLon = pt[0];
          if (pt[1] < minLat) minLat = pt[1];
          if (pt[1] > maxLat) maxLat = pt[1];
          found = true;
        }
      }
    }
    if (!found) return { lon: -90.0715, lat: 29.9511 };
    return {
      lon: (minLon + maxLon) / 2.0,
      lat: (minLat + maxLat) / 2.0,
    };
  }, [state3D]);

  // ---------------------------------------------------------------------------
  // 3D Isometric & Perspective Coordinate Transformation
  // ---------------------------------------------------------------------------
  const project3D = useCallback(
    (
      lon: number,
      lat: number,
      zMeters: number,
      width: number,
      height: number
    ): { screenX: number; screenY: number; depth: number; scale: number } => {
      const cosLat = Math.cos((refCenter.lat * Math.PI) / 180.0);
      const xMeters = (lon - refCenter.lon) * 111320.0 * cosLat;
      const yMeters = (lat - refCenter.lat) * 110540.0;

      // Adjust Z by user layer separation ratio
      const adjustedZ = zMeters * (camera.layerSeparationZ / 300.0);

      const radYaw = (camera.yaw * Math.PI) / 180.0;
      const radPitch = (camera.pitch * Math.PI) / 180.0;

      // Rotate around Z (Yaw)
      const xRot = xMeters * Math.cos(radYaw) - yMeters * Math.sin(radYaw);
      const yRot = xMeters * Math.sin(radYaw) + yMeters * Math.cos(radYaw);

      // Rotate around X (Pitch)
      const yPitch = yRot * Math.cos(radPitch) - adjustedZ * Math.sin(radPitch);
      const zPitch = yRot * Math.sin(radPitch) + adjustedZ * Math.cos(radPitch);

      // Perspective Scale
      const focalDist = 2400.0;
      const depth = focalDist + zPitch;
      const perspScale = Math.max(0.2, (focalDist / Math.max(200.0, depth))) * camera.zoom;

      const screenScale = 0.165 * perspScale;
      const screenX = width / 2.0 + camera.panX + xRot * screenScale;
      const screenY = height / 2.0 + camera.panY - yPitch * screenScale;

      return { screenX, screenY, depth, scale: perspScale };
    },
    [refCenter, camera]
  );

  // ---------------------------------------------------------------------------
  // Inverse Screen to Map Coordinates (for Map Clicks)
  // ---------------------------------------------------------------------------
  const screenToGroundCoords = useCallback(
    (screenX: number, screenY: number, width: number, height: number): [number, number] => {
      const cosLat = Math.cos((refCenter.lat * Math.PI) / 180.0);
      const radYaw = (-camera.yaw * Math.PI) / 180.0;
      const radPitch = (camera.pitch * Math.PI) / 180.0;

      const normX = (screenX - (width / 2.0 + camera.panX)) / (0.165 * camera.zoom);
      const normY = -(screenY - (height / 2.0 + camera.panY)) / (0.165 * camera.zoom);

      const yRot = normY / Math.max(0.1, Math.cos(radPitch));
      const xMeters = normX * Math.cos(radYaw) - yRot * Math.sin(radYaw);
      const yMeters = normX * Math.sin(radYaw) + yRot * Math.cos(radYaw);

      const lon = refCenter.lon + xMeters / (111320.0 * cosLat);
      const lat = refCenter.lat + yMeters / 110540.0;
      return [lon, lat];
    },
    [refCenter, camera]
  );

  // ---------------------------------------------------------------------------
  // Camera Presets (Including 1-Click Pure 3D City View & 3D Bi-Level View)
  // ---------------------------------------------------------------------------
  const applyPresetView = (preset: 'CITY_3D' | 'BI_LEVEL' | 'TOP_DOWN' | 'SIDE_CUT') => {
    switch (preset) {
      case 'CITY_3D':
        setShowMultiplexGC(false);
        setShowTethersETC(false);
        setCamera({ pitch: 50, yaw: 42, zoom: 1.15, panX: 0, panY: -15, layerSeparationZ: 300 });
        break;
      case 'BI_LEVEL':
        setShowMultiplexGC(true);
        setShowTethersETC(true);
        setCamera({ pitch: 54, yaw: 40, zoom: 1.0, panX: 0, panY: -25, layerSeparationZ: 320 });
        break;
      case 'TOP_DOWN':
        setCamera({ pitch: 86, yaw: 0, zoom: 1.15, panX: 0, panY: 0, layerSeparationZ: 80 });
        break;
      case 'SIDE_CUT':
        setCamera({ pitch: 18, yaw: 88, zoom: 0.95, panX: 0, panY: 20, layerSeparationZ: 340 });
        break;
    }
  };

  // ---------------------------------------------------------------------------
  // Mouse and Touch Event Handlers
  // ---------------------------------------------------------------------------
  const handleMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (e.button === 2 || e.shiftKey) {
      isPanningRef.current = true;
    } else {
      isDraggingRef.current = true;
    }
    dragStartRef.current = { x: e.clientX, y: e.clientY };
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const dx = e.clientX - dragStartRef.current.x;
    const dy = e.clientY - dragStartRef.current.y;

    if (isDraggingRef.current) {
      setCamera((prev) => ({
        ...prev,
        yaw: (prev.yaw + dx * 0.4 + 360) % 360,
        pitch: Math.max(12, Math.min(88, prev.pitch + dy * 0.3)),
      }));
      dragStartRef.current = { x: e.clientX, y: e.clientY };
    } else if (isPanningRef.current) {
      setCamera((prev) => ({
        ...prev,
        panX: prev.panX + dx,
        panY: prev.panY + dy,
      }));
      dragStartRef.current = { x: e.clientX, y: e.clientY };
    } else {
      detectHover(e.clientX, e.clientY);
    }
  };

  const handleMouseUp = () => {
    isDraggingRef.current = false;
    isPanningRef.current = false;
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const zoomDelta = e.deltaY > 0 ? 0.9 : 1.1;
    setCamera((prev) => ({
      ...prev,
      zoom: Math.max(0.3, Math.min(3.5, prev.zoom * zoomDelta)),
    }));
  };

  const detectHover = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current;
    if (!canvas || !state3D) return;
    const rect = canvas.getBoundingClientRect();
    const mx = clientX - rect.left;
    const my = clientY - rect.top;

    const dw = canvas.clientWidth || canvas.width;
    const dh = canvas.clientHeight || canvas.height;

    // 1. Check Shelters
    for (const s of (state3D.ground_transport_layer?.shelters || [])) {
      if (!s) continue;
      const sc = Array.isArray(s.coordinate) ? s.coordinate : (Array.isArray((s as any).coord) ? (s as any).coord : [0, 0, 0]);
      if (!sc || sc.length < 2) continue;
      const p = project3D(sc[0], sc[1], 0, dw, dh);
      if (Math.hypot(mx - p.screenX, my - p.screenY) < 26) {
        setHoveredEntity(`🏥 Civic Shelter S${s.shelter_id} (${s.name}): ${s.current_occupancy}/${s.capacity_max} evacuees [${Math.round(s.occupancy_ratio * 100)}% capacity]`);
        return;
      }
    }

    // 2. Check Suspension Bridges
    for (const e of (state3D.ground_transport_layer?.road_edges || [])) {
      if (!e || !e.is_bridge) continue;
      const coords = Array.isArray(e.coordinates)
        ? e.coordinates
        : ((e as any).source_coord && (e as any).target_coord ? [(e as any).source_coord, (e as any).target_coord] : null);
      if (!Array.isArray(coords) || coords.length < 2 || !coords[0] || !coords[1]) continue;
      const p1 = project3D(coords[0][0], coords[0][1], 12, dw, dh);
      const p2 = project3D(coords[1][0], coords[1][1], 12, dw, dh);
      const midX = (p1.screenX + p2.screenX) / 2;
      const midY = (p1.screenY + p2.screenY) / 2;
      if (Math.hypot(mx - midX, my - midY) < 22) {
        setHoveredEntity(`🌉 River Suspension Bridge (${e.u} ↔ ${e.v}): ${e.is_blocked ? 'SEVERED / BLOCKED' : 'OPERATIONAL'} | Cap: ${e.effective_capacity_vpmin || 120} vpmin`);
        return;
      }
    }

    // 3. Check 3D Buildings
    const bzones = state3D.floating_community_layer?.building_zones || (state3D.floating_community_layer as any)?.building_zone_nodes || [];
    for (const z of bzones) {
      if (!z) continue;
      const zCoord = Array.isArray(z.coordinate) ? z.coordinate : (Array.isArray((z as any).elevated_coord) ? (z as any).elevated_coord : [0, 0, 300]);
      if (!zCoord || zCoord.length < 2) continue;
      const p = project3D(zCoord[0], zCoord[1], 0, dw, dh);
      if (Math.hypot(mx - p.screenX, my - p.screenY) < 18) {
        const popTot = z.population_total ?? (z as any).total_pop ?? 0;
        const spare = z.surplus_donor_seats ?? (z as any).surplus_seats ?? 0;
        setHoveredEntity(`🏢 Building Zone #${z.zone_id} [Community K-${z.community_id}]: Pop=${popTot} (Veh: ${z.population_veh || 0}, Vuln: ${z.population_vuln || 0}) | Spare Seats: ${spare}`);
        return;
      }
    }

    setHoveredEntity(null);
  };

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas || !state3D) return;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;

    const dw = canvas.clientWidth || canvas.width;
    const dh = canvas.clientHeight || canvas.height;

    if (activeTool === 'BLOCK_BRIDGE') {
      let nearestEdge: any = null;
      let minDist = 35;
      for (const edge of (state3D.ground_transport_layer?.road_edges || [])) {
        if (!edge) continue;
        const coords = Array.isArray(edge.coordinates)
          ? edge.coordinates
          : ((edge as any).source_coord && (edge as any).target_coord ? [(edge as any).source_coord, (edge as any).target_coord] : null);
        if (!Array.isArray(coords) || coords.length < 2 || !coords[0] || !coords[1]) continue;
        const p1 = project3D(coords[0][0], coords[0][1], edge.is_bridge ? 12 : 0, dw, dh);
        const p2 = project3D(coords[1][0], coords[1][1], edge.is_bridge ? 12 : 0, dw, dh);
        const midX = (p1.screenX + p2.screenX) / 2;
        const midY = (p1.screenY + p2.screenY) / 2;
        const d = Math.hypot(mx - midX, my - midY);
        if (d < minDist) {
          minDist = d;
          nearestEdge = edge;
        }
      }
      if (nearestEdge) {
        onBlockEdge(nearestEdge.u ?? nearestEdge.source_node, nearestEdge.v ?? nearestEdge.target_node);
      }
    } else if (activeTool === 'SATURATE_SHELTER') {
      let nearestShelter: any = null;
      let minDist = 40;
      for (const s of (state3D.ground_transport_layer?.shelters || [])) {
        const sc = s.coordinate || (s as any).coord || [0, 0, 0];
        const p = project3D(sc[0], sc[1], 0, dw, dh);
        const d = Math.hypot(mx - p.screenX, my - p.screenY);
        if (d < minDist) {
          minDist = d;
          nearestShelter = s;
        }
      }
      if (nearestShelter) {
        onSaturateShelter(nearestShelter.shelter_id);
      }
    } else if (activeTool === 'INJECT_FLOOD') {
      const [lon, lat] = screenToGroundCoords(mx, my, dw, dh);
      onInjectHazard(lon, lat);
    } else if (activeTool === 'INSPECT') {
      const bzones = state3D.floating_community_layer?.building_zones || (state3D.floating_community_layer as any)?.building_zone_nodes || [];
      for (const z of bzones) {
        const zCoord = z.coordinate || (z as any).elevated_coord || [0, 0, 300];
        const p = project3D(zCoord[0], zCoord[1], 0, dw, dh);
        if (Math.hypot(mx - p.screenX, my - p.screenY) < 18) {
          onSelectCommunity?.(z.community_id);
          break;
        }
      }
    }
  };

  // ---------------------------------------------------------------------------
  // MAIN 60 FPS 3D RENDER LOOP
  // ---------------------------------------------------------------------------
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let isRunning = true;

    const render = () => {
      if (!isRunning) return;
      animTimeRef.current += 0.018;
      const t = animTimeRef.current;

      const dpr = window.devicePixelRatio || 1;
      const displayWidth = canvas.clientWidth;
      const displayHeight = canvas.clientHeight;

      if (canvas.width !== displayWidth * dpr || canvas.height !== displayHeight * dpr) {
        canvas.width = displayWidth * dpr;
        canvas.height = displayHeight * dpr;
      }

      ctx.save();
      ctx.scale(dpr, dpr);

      const w = displayWidth;
      const h = displayHeight;
      const isBlueprint = theme === 'PATENT_BLUEPRINT';

      // 1. Background Clearing
      ctx.fillStyle = isBlueprint ? '#FFFFFF' : '#F0F7FF';
      ctx.fillRect(0, 0, w, h);

      if (isBlueprint) {
        // Blueprint Crosshatch Grid
        ctx.strokeStyle = '#E2E8F0';
        ctx.lineWidth = 1;
        for (let gx = 0; gx < w; gx += 40) {
          ctx.beginPath();
          ctx.moveTo(gx, 0);
          ctx.lineTo(gx, h);
          ctx.stroke();
        }
        for (let gy = 0; gy < h; gy += 40) {
          ctx.beginPath();
          ctx.moveTo(0, gy);
          ctx.lineTo(w, gy);
          ctx.stroke();
        }
      } else {
        // Soft architectural radar alignment rings
        ctx.strokeStyle = 'rgba(2, 132, 199, 0.06)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(w / 2 + camera.panX, h / 2 + camera.panY, 320, 0, Math.PI * 2);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(w / 2 + camera.panX, h / 2 + camera.panY, 560, 0, Math.PI * 2);
        ctx.stroke();
      }

      if (!state3D) {
        ctx.fillStyle = isBlueprint ? '#0F172A' : '#0284C7';
        ctx.font = '600 13px Inter, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('INITIALIZING 3D COUPLED DIGITAL TWIN TENSORS...', w / 2, h / 2);
        ctx.restore();
        animFrameRef.current = requestAnimationFrame(render);
        return;
      }

      try {
        // ---------------------------------------------------------------------
        // 2. URBAN CITY PARCELS & GREEN PARKS (z = 0m)
        // ---------------------------------------------------------------------
        if (!isBlueprint) {
          // Soft green park buffer zones along the river
          const parkPolys = [
            [[-90.095, 29.947], [-90.075, 29.947], [-90.075, 29.949], [-90.095, 29.949]],
            [[-90.065, 29.954], [-90.045, 29.954], [-90.045, 29.956], [-90.065, 29.956]],
          ];
          for (const poly of parkPolys) {
            ctx.beginPath();
            const p0 = project3D(poly[0][0], poly[0][1], 0, w, h);
            ctx.moveTo(p0.screenX, p0.screenY);
            for (let pi = 1; pi < poly.length; pi++) {
              const pp = project3D(poly[pi][0], poly[pi][1], 0, w, h);
              ctx.lineTo(pp.screenX, pp.screenY);
            }
            ctx.closePath();
            ctx.fillStyle = 'rgba(220, 252, 231, 0.75)'; // Soft park grass #DCFCE7
            ctx.fill();
            ctx.strokeStyle = 'rgba(187, 247, 208, 0.9)';
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 3. 3D CENTRAL RIVER CHANNEL WITH ANIMATED CURRENT WAVES
        // ---------------------------------------------------------------------
        const riverPts = [
          [-90.108, 29.950],
          [-90.088, 29.952],
          [-90.068, 29.9495],
          [-90.048, 29.953],
          [-90.030, 29.951],
        ];

        // Draw River Channel Polygon
        ctx.beginPath();
        const pR0 = project3D(riverPts[0][0], riverPts[0][1] - 0.0035, 0, w, h);
        ctx.moveTo(pR0.screenX, pR0.screenY);
        for (let ri = 1; ri < riverPts.length; ri++) {
          const pr = project3D(riverPts[ri][0], riverPts[ri][1] - 0.0035, 0, w, h);
          ctx.lineTo(pr.screenX, pr.screenY);
        }
        for (let ri = riverPts.length - 1; ri >= 0; ri--) {
          const pr = project3D(riverPts[ri][0], riverPts[ri][1] + 0.0035, 0, w, h);
          ctx.lineTo(pr.screenX, pr.screenY);
        }
        ctx.closePath();

        if (isBlueprint) {
          ctx.fillStyle = '#F1F5F9';
          ctx.strokeStyle = '#94A3B8';
          ctx.lineWidth = 2;
          ctx.fill();
          ctx.stroke();
        } else {
          // Rich water gradient
          const waterGrad = ctx.createLinearGradient(0, h * 0.4, 0, h * 0.65);
          waterGrad.addColorStop(0, '#38BDF8');
          waterGrad.addColorStop(0.5, '#0284C7');
          waterGrad.addColorStop(1, '#0369A1');
          ctx.fillStyle = waterGrad;
          ctx.fill();
          ctx.strokeStyle = '#0284C7';
          ctx.lineWidth = 1.5;
          ctx.stroke();

          // Animated downstream wave ripples
          ctx.strokeStyle = 'rgba(255, 255, 255, 0.45)';
          ctx.lineWidth = 1.2;
          for (let wi = 0; wi < 6; wi++) {
            const waveProg = ((t * 0.35 + wi * 0.16) % 1.0);
            const wLon = riverPts[0][0] + waveProg * (riverPts[riverPts.length - 1][0] - riverPts[0][0]);
            const wLat = 29.951 + Math.sin(wLon * 300 + t) * 0.0012;
            const wp1 = project3D(wLon, wLat - 0.0018, 0, w, h);
            const wp2 = project3D(wLon + 0.003, wLat + 0.0018, 0, w, h);
            ctx.beginPath();
            ctx.moveTo(wp1.screenX, wp1.screenY);
            ctx.quadraticCurveTo((wp1.screenX + wp2.screenX) / 2, wp1.screenY - 3, wp2.screenX, wp2.screenY);
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 4. NOAA/FEMA DYNAMIC HAZARD INUNDATION LAYER (z = 2m)
        // ---------------------------------------------------------------------
        if (showHazardLayer && state3D.ground_transport_layer?.hazard_polygons?.length) {
          for (const haz of state3D.ground_transport_layer.hazard_polygons) {
            if (!haz) continue;
            const coords = Array.isArray(haz.coordinates)
              ? haz.coordinates
              : (Array.isArray((haz as any).polygon_ring_3d) ? (haz as any).polygon_ring_3d : []);
            if (!Array.isArray(coords) || coords.length < 3 || !coords[0]) continue;
            ctx.beginPath();
            const start = project3D(coords[0][0], coords[0][1], 2, w, h);
            ctx.moveTo(start.screenX, start.screenY);
            for (let hi = 1; hi < coords.length; hi++) {
              if (!coords[hi]) continue;
              const hp = project3D(coords[hi][0], coords[hi][1], 2, w, h);
              ctx.lineTo(hp.screenX, hp.screenY);
            }
            ctx.closePath();
            const grad = ctx.createRadialGradient(start.screenX, start.screenY, 15, start.screenX, start.screenY, 140);
            grad.addColorStop(0, 'rgba(56, 189, 248, 0.45)');
            grad.addColorStop(1, 'rgba(2, 132, 199, 0.08)');
            ctx.fillStyle = grad;
            ctx.strokeStyle = 'rgba(2, 132, 199, 0.9)';
            ctx.lineWidth = 2;
            ctx.fill();
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 5. ASPHALT ROAD ARTERIALS G_T(t) & 3D SUSPENSION BRIDGES
        // ---------------------------------------------------------------------
        const roadEdges = state3D.ground_transport_layer?.road_edges || [];

        // 5a. Regular Asphalt Roads
        for (const e of roadEdges) {
          if (!e || e.is_bridge) continue; // bridges handled separately in 3D
          const coords = Array.isArray(e.coordinates)
            ? e.coordinates
            : ((e as any).source_coord && (e as any).target_coord ? [(e as any).source_coord, (e as any).target_coord] : null);
          if (!Array.isArray(coords) || coords.length < 2 || !coords[0] || !coords[1]) continue;
          const p1 = project3D(coords[0][0], coords[0][1], 0, w, h);
          const p2 = project3D(coords[1][0], coords[1][1], 0, w, h);

          // Dark asphalt road bed
          ctx.beginPath();
          ctx.moveTo(p1.screenX, p1.screenY);
          ctx.lineTo(p2.screenX, p2.screenY);
          ctx.strokeStyle = isBlueprint ? '#0F172A' : '#334155';
          ctx.lineWidth = Math.max(3.5, (e.width_px || 4) * p1.scale);
          ctx.lineCap = 'round';
          ctx.stroke();

          // Status & Congestion Glow
          ctx.beginPath();
          ctx.moveTo(p1.screenX, p1.screenY);
          ctx.lineTo(p2.screenX, p2.screenY);
          if (e.is_blocked) {
            ctx.strokeStyle = '#DC2626';
            ctx.lineWidth = 2.5;
            ctx.setLineDash([4, 4]);
            ctx.stroke();
            ctx.setLineDash([]);
          } else if (e.is_contraflow) {
            ctx.strokeStyle = '#10B981';
            ctx.lineWidth = 2.5;
            ctx.stroke();
          } else {
            const cong = e.congestion_ratio || 0.1;
            ctx.strokeStyle = cong > 0.75 ? '#E11D48' : (cong > 0.45 ? '#F59E0B' : '#0EA5E9');
            ctx.lineWidth = 1.4;
            ctx.stroke();
          }
        }

        // 5b. REAL 3D STRUCTURAL SUSPENSION BRIDGES ACROSS THE RIVER
        const renderedBridgeCorridors = new Set<string>();

        for (const e of roadEdges) {
          if (!e || !e.is_bridge) continue;
          const coords = Array.isArray(e.coordinates)
            ? e.coordinates
            : ((e as any).source_coord && (e as any).target_coord ? [(e as any).source_coord, (e as any).target_coord] : null);
          if (!Array.isArray(coords) || coords.length < 2 || !coords[0] || !coords[1]) continue;

          const uC = coords[0];
          const vC = coords[1];

          // 1. Concrete Water Support Piers (z = 0m -> 12m deck)
          const pier1Pt = [uC[0] * 0.75 + vC[0] * 0.25, uC[1] * 0.75 + vC[1] * 0.25];
          const pier2Pt = [uC[0] * 0.25 + vC[0] * 0.75, uC[1] * 0.25 + vC[1] * 0.75];

          const p1Base = project3D(pier1Pt[0], pier1Pt[1], 0, w, h);
          const p1Deck = project3D(pier1Pt[0], pier1Pt[1], 12, w, h);
          const p2Base = project3D(pier2Pt[0], pier2Pt[1], 0, w, h);
          const p2Deck = project3D(pier2Pt[0], pier2Pt[1], 12, w, h);

          // Draw Concrete Piers
          ctx.strokeStyle = '#94A3B8';
          ctx.lineWidth = 6 * p1Base.scale;
          ctx.beginPath();
          ctx.moveTo(p1Base.screenX, p1Base.screenY);
          ctx.lineTo(p1Deck.screenX, p1Deck.screenY);
          ctx.moveTo(p2Base.screenX, p2Base.screenY);
          ctx.lineTo(p2Deck.screenX, p2Deck.screenY);
          ctx.stroke();

          // 2. Elevated Asphalt Bridge Highway Deck (z = 12m)
          const d1 = project3D(uC[0], uC[1], 12, w, h);
          const d2 = project3D(vC[0], vC[1], 12, w, h);

          // Deck shadow on water
          ctx.beginPath();
          const ds1 = project3D(uC[0], uC[1], 0, w, h);
          const ds2 = project3D(vC[0], vC[1], 0, w, h);
          ctx.moveTo(ds1.screenX, ds1.screenY);
          ctx.lineTo(ds2.screenX, ds2.screenY);
          ctx.strokeStyle = 'rgba(15, 23, 42, 0.25)';
          ctx.lineWidth = 7 * ds1.scale;
          ctx.stroke();

          // Deck Asphalt Surface
          ctx.beginPath();
          ctx.moveTo(d1.screenX, d1.screenY);
          ctx.lineTo(d2.screenX, d2.screenY);
          ctx.strokeStyle = e.is_blocked ? '#991B1B' : '#1E293B';
          ctx.lineWidth = 8 * d1.scale;
          ctx.lineCap = 'butt';
          ctx.stroke();

          // Deck Steel Guardrails (White/Alabaster)
          ctx.strokeStyle = '#F8FAFC';
          ctx.lineWidth = 1.2;
          ctx.stroke();

          // Center dashed line
          ctx.strokeStyle = '#FACC15';
          ctx.lineWidth = 1;
          ctx.setLineDash([4, 4]);
          ctx.stroke();
          ctx.setLineDash([]);

          // 3. Twin 3D Steel Suspension Towers (H-Frame Pylons: z = 0m -> 65m)
          const t1Top = project3D(pier1Pt[0], pier1Pt[1], 65, w, h);
          const t2Top = project3D(pier2Pt[0], pier2Pt[1], 65, w, h);

          // Tower 1 Left & Right Legs
          ctx.strokeStyle = isBlueprint ? '#0F172A' : '#475569';
          ctx.lineWidth = 3.5 * t1Top.scale;
          ctx.beginPath();
          ctx.moveTo(p1Base.screenX - 4 * t1Top.scale, p1Base.screenY);
          ctx.lineTo(t1Top.screenX - 3 * t1Top.scale, t1Top.screenY);
          ctx.moveTo(p1Base.screenX + 4 * t1Top.scale, p1Base.screenY);
          ctx.lineTo(t1Top.screenX + 3 * t1Top.scale, t1Top.screenY);
          // Crossbeam
          ctx.moveTo(t1Top.screenX - 4 * t1Top.scale, t1Top.screenY + 12);
          ctx.lineTo(t1Top.screenX + 4 * t1Top.scale, t1Top.screenY + 12);
          ctx.stroke();

          // Tower 2 Left & Right Legs
          ctx.beginPath();
          ctx.moveTo(p2Base.screenX - 4 * t2Top.scale, p2Base.screenY);
          ctx.lineTo(t2Top.screenX - 3 * t2Top.scale, t2Top.screenY);
          ctx.moveTo(p2Base.screenX + 4 * t2Top.scale, p2Base.screenY);
          ctx.lineTo(t2Top.screenX + 3 * t2Top.scale, t2Top.screenY);
          // Crossbeam
          ctx.moveTo(t2Top.screenX - 4 * t2Top.scale, t2Top.screenY + 12);
          ctx.lineTo(t2Top.screenX + 4 * t2Top.scale, t2Top.screenY + 12);
          ctx.stroke();

          // 4. Parabolic Main Suspension Cable
          const dMid = project3D((uC[0] + vC[0]) / 2, (uC[1] + vC[1]) / 2, 14, w, h);
          ctx.beginPath();
          ctx.moveTo(d1.screenX, d1.screenY);
          ctx.lineTo(t1Top.screenX, t1Top.screenY);
          ctx.quadraticCurveTo(dMid.screenX, dMid.screenY + 6, t2Top.screenX, t2Top.screenY);
          ctx.lineTo(d2.screenX, d2.screenY);
          ctx.strokeStyle = isBlueprint ? '#0F172A' : '#0284C7';
          ctx.lineWidth = 2.2 * t1Top.scale;
          ctx.stroke();

          // Vertical Suspender Wire Cables
          ctx.strokeStyle = 'rgba(2, 132, 199, 0.65)';
          ctx.lineWidth = 0.8;
          for (let si = 1; si <= 8; si++) {
            const spProg = si / 9.0;
            const sLon = pier1Pt[0] * (1 - spProg) + pier2Pt[0] * spProg;
            const sLat = pier1Pt[1] * (1 - spProg) + pier2Pt[1] * spProg;
            const sDeck = project3D(sLon, sLat, 12, w, h);
            const sCableZ = 65 - Math.sin(spProg * Math.PI) * 48;
            const sCable = project3D(sLon, sLat, sCableZ, w, h);
            ctx.beginPath();
            ctx.moveTo(sCable.screenX, sCable.screenY);
            ctx.lineTo(sDeck.screenX, sDeck.screenY);
            ctx.stroke();
          }

          // 5. Severed Blockade Barricades & Flashing Beacon
          const corridorKey = `${Math.min(e.u, e.v)}_${Math.max(e.u, e.v)}`;
          const isCorridorBlocked = e.is_blocked || roadEdges.some(
            other => other && other.is_bridge &&
            ((other.u === e.u && other.v === e.v) || (other.u === e.v && other.v === e.u)) &&
            other.is_blocked
          );

          if (isCorridorBlocked) {
            // 3D Crimson barricades & flashing emergency beacon
            ctx.fillStyle = '#DC2626';
            ctx.beginPath();
            ctx.arc(dMid.screenX, dMid.screenY, 7 * dMid.scale, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 1.5;
            ctx.stroke();

            // Sever cross
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(dMid.screenX - 3.5, dMid.screenY - 3.5);
            ctx.lineTo(dMid.screenX + 3.5, dMid.screenY + 3.5);
            ctx.moveTo(dMid.screenX + 3.5, dMid.screenY - 3.5);
            ctx.lineTo(dMid.screenX - 3.5, dMid.screenY + 3.5);
            ctx.stroke();
          }

          // 6. Floating High-Contrast Bridge Status Pill (Deduplicated per corridor)
          if (!renderedBridgeCorridors.has(corridorKey)) {
            renderedBridgeCorridors.add(corridorKey);

            // Flow percentage calculation
            const flowPct = Math.round(Math.max(10, Math.min(100, (1 - (e.congestion_ratio || 0.18)) * 100)));
            const labelText = isCorridorBlocked
              ? '⚡ BRIDGE SEVERED'
              : `🌉 Bridge #${Math.min(e.u, e.v)} [${flowPct}% Flow]`;

            // Elevation projection: place pill at z = 28m floating cleanly above the deck
            const pillProj = project3D((uC[0] + vC[0]) / 2, (uC[1] + vC[1]) / 2, 28, w, h);

            ctx.save();
            ctx.font = '700 10px Inter, sans-serif';
            const textW = ctx.measureText(labelText).width || 80;
            const pillW = textW + 16;
            const pillH = 18;
            const pillX = pillProj.screenX - pillW / 2;
            const pillY = pillProj.screenY - pillH / 2;

            // Pill Drop Shadow
            ctx.shadowColor = 'rgba(15, 23, 42, 0.22)';
            ctx.shadowBlur = 5;
            ctx.shadowOffsetY = 1.5;

            // Pill Background & Border
            ctx.fillStyle = isCorridorBlocked ? '#FEF2F2' : 'rgba(255, 255, 255, 0.96)';
            ctx.strokeStyle = isCorridorBlocked ? '#DC2626' : '#38BDF8';
            ctx.lineWidth = 1.2;

            ctx.beginPath();
            ctx.roundRect(pillX, pillY, pillW, pillH, 5);
            ctx.fill();
            ctx.stroke();

            // Clear shadow for crisp text rendering
            ctx.shadowColor = 'transparent';
            ctx.shadowBlur = 0;
            ctx.shadowOffsetY = 0;

            // High-Contrast Centered Text
            ctx.fillStyle = isCorridorBlocked ? '#DC2626' : '#0F172A';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(labelText, pillProj.screenX, pillProj.screenY);
            ctx.restore();
          }
        }

        // ---------------------------------------------------------------------
        // 6. REAL 3D EXTRUDED SKYSCRAPERS & APARTMENTS (z = 0m -> 75m)
        // ---------------------------------------------------------------------
        if (show3DBuildings) {
          const bzones = state3D.floating_community_layer?.building_zones || (state3D.floating_community_layer as any)?.building_zone_nodes || [];
          
          for (const bz of bzones) {
            if (!bz) continue;
            const zCoord = Array.isArray(bz.coordinate) ? bz.coordinate : (Array.isArray((bz as any).elevated_coord) ? (bz as any).elevated_coord : null);
            if (!zCoord || zCoord.length < 2) continue;

            const bLon = zCoord[0];
            const bLat = zCoord[1];
            const popTot = bz.population_total || 60;
            const popVuln = bz.population_vuln || 0;

            // Height scales dynamically with building population
            const bHeight = Math.min(75, Math.max(20, 18 + Math.sqrt(popTot) * 3.6));
            const wM = 0.00034;
            const dM = 0.00030;

            // Project 4 Base Footprint points at z = 0m
            const B0 = project3D(bLon - wM / 2, bLat - dM / 2, 0, w, h);
            const B1 = project3D(bLon + wM / 2, bLat - dM / 2, 0, w, h);
            const B2 = project3D(bLon + wM / 2, bLat + dM / 2, 0, w, h);
            const B3 = project3D(bLon - wM / 2, bLat + dM / 2, 0, w, h);

            // Project 4 Roof Footprint points at z = bHeight
            const R0 = project3D(bLon - wM / 2, bLat - dM / 2, bHeight, w, h);
            const R1 = project3D(bLon + wM / 2, bLat - dM / 2, bHeight, w, h);
            const R2 = project3D(bLon + wM / 2, bLat + dM / 2, bHeight, w, h);
            const R3 = project3D(bLon - wM / 2, bLat + dM / 2, bHeight, w, h);

            // 1. Building Ground Cast Shadow
            if (!isBlueprint) {
              const sunDx = 0.00035 * (bHeight / 35);
              const sunDy = -0.00028 * (bHeight / 35);
              const S1 = project3D(bLon + wM / 2 + sunDx, bLat - dM / 2 + sunDy, 0, w, h);
              const S2 = project3D(bLon + wM / 2 + sunDx, bLat + dM / 2 + sunDy, 0, w, h);

              ctx.beginPath();
              ctx.moveTo(B1.screenX, B1.screenY);
              ctx.lineTo(S1.screenX, S1.screenY);
              ctx.lineTo(S2.screenX, S2.screenY);
              ctx.lineTo(B2.screenX, B2.screenY);
              ctx.closePath();
              ctx.fillStyle = 'rgba(15, 23, 42, 0.09)';
              ctx.fill();
            }

            // Community Color
            const col = Array.isArray(bz.color_rgba) ? bz.color_rgba : [2, 132, 199];
            const r = col[0] ?? 2;
            const g = col[1] ?? 132;
            const b = col[2] ?? 199;

            // 2. Left Illuminated Architectural Facade Wall (B0 -> B1 -> R1 -> R0)
            ctx.beginPath();
            ctx.moveTo(B0.screenX, B0.screenY);
            ctx.lineTo(B1.screenX, B1.screenY);
            ctx.lineTo(R1.screenX, R1.screenY);
            ctx.lineTo(R0.screenX, R0.screenY);
            ctx.closePath();
            ctx.fillStyle = isBlueprint ? '#FFFFFF' : `rgba(${Math.min(255, 230 + r * 0.1)}, ${Math.min(255, 235 + g * 0.1)}, ${Math.min(255, 245 + b * 0.1)}, 0.95)`;
            ctx.fill();
            ctx.strokeStyle = isBlueprint ? '#0F172A' : '#CBD5E1';
            ctx.lineWidth = 0.8;
            ctx.stroke();

            // 3. Right Shaded Architectural Facade Wall (B1 -> B2 -> R2 -> R1)
            ctx.beginPath();
            ctx.moveTo(B1.screenX, B1.screenY);
            ctx.lineTo(B2.screenX, B2.screenY);
            ctx.lineTo(R2.screenX, R2.screenY);
            ctx.lineTo(R1.screenX, R1.screenY);
            ctx.closePath();
            ctx.fillStyle = isBlueprint ? '#E2E8F0' : `rgba(${Math.min(255, 195 + r * 0.15)}, ${Math.min(255, 205 + g * 0.15)}, ${Math.min(255, 215 + b * 0.15)}, 0.95)`;
            ctx.fill();
            ctx.strokeStyle = isBlueprint ? '#0F172A' : '#94A3B8';
            ctx.lineWidth = 0.8;
            ctx.stroke();

            // 4. Architectural Lit Window Rows
            if (!isBlueprint) {
              const floors = Math.max(3, Math.floor(bHeight / 12));
              ctx.strokeStyle = 'rgba(255, 255, 255, 0.75)';
              ctx.lineWidth = 0.7;
              for (let fl = 1; fl < floors; fl++) {
                const fRatio = fl / floors;
                const w1X = B0.screenX * (1 - fRatio) + R0.screenX * fRatio;
                const w1Y = B0.screenY * (1 - fRatio) + R0.screenY * fRatio;
                const w2X = B1.screenX * (1 - fRatio) + R1.screenX * fRatio;
                const w2Y = B1.screenY * (1 - fRatio) + R1.screenY * fRatio;
                ctx.beginPath();
                ctx.moveTo(w1X, w1Y);
                ctx.lineTo(w2X, w2Y);
                ctx.stroke();
              }
            }

            // 5. 3D Rooftop & Community Beacon (R0 -> R1 -> R2 -> R3)
            ctx.beginPath();
            ctx.moveTo(R0.screenX, R0.screenY);
            ctx.lineTo(R1.screenX, R1.screenY);
            ctx.lineTo(R2.screenX, R2.screenY);
            ctx.lineTo(R3.screenX, R3.screenY);
            ctx.closePath();
            ctx.fillStyle = isBlueprint ? '#CBD5E1' : `rgba(${r}, ${g}, ${b}, 0.85)`;
            ctx.fill();
            ctx.strokeStyle = '#0F172A';
            ctx.lineWidth = 1.0;
            ctx.stroke();

            // 6. Vulnerable Resident Medical Beacon on Roof
            if (popVuln > 0) {
              const rMidX = (R0.screenX + R2.screenX) / 2;
              const rMidY = (R0.screenY + R2.screenY) / 2;
              ctx.fillStyle = '#EF4444';
              ctx.beginPath();
              ctx.arc(rMidX, rMidY - 3, 3.5 * R0.scale, 0, Math.PI * 2);
              ctx.fill();
              ctx.strokeStyle = '#FFFFFF';
              ctx.lineWidth = 1;
              ctx.stroke();
            }
          }
        }

        // ---------------------------------------------------------------------
        // 7. 3D CIVIC STADIUM SHELTER DOMES (S8000–S8007)
        // ---------------------------------------------------------------------
        for (const s of (state3D.ground_transport_layer?.shelters || [])) {
          if (!s) continue;
          const sc = Array.isArray(s.coordinate) ? s.coordinate : [0, 0, 0];
          const sp0 = project3D(sc[0], sc[1], 0, w, h);
          const spDome = project3D(sc[0], sc[1], 36, w, h);
          const domeR = Math.max(12, 16 * sp0.scale);

          // Stadium Base Concourse
          ctx.beginPath();
          ctx.arc(sp0.screenX, sp0.screenY, domeR, 0, Math.PI * 2);
          ctx.fillStyle = isBlueprint ? '#F1F5F9' : '#FFFFFF';
          ctx.fill();
          ctx.strokeStyle = s.is_saturated ? '#DC2626' : '#0284C7';
          ctx.lineWidth = 2.5;
          ctx.stroke();

          // Geodesic Vaulted Dome
          ctx.beginPath();
          ctx.ellipse(sp0.screenX, sp0.screenY - 6, domeR * 0.9, domeR * 0.65, 0, 0, Math.PI * 2);
          ctx.fillStyle = s.is_saturated ? 'rgba(239, 68, 68, 0.25)' : 'rgba(16, 185, 129, 0.25)';
          ctx.fill();
          ctx.strokeStyle = s.is_saturated ? '#DC2626' : '#10B981';
          ctx.lineWidth = 1.8;
          ctx.stroke();

          // Medical Cross [+] Emblem on Apex
          ctx.fillStyle = s.is_saturated ? '#DC2626' : '#10B981';
          ctx.fillRect(sp0.screenX - 1.5, sp0.screenY - 9, 3, 6);
          ctx.fillRect(sp0.screenX - 3, sp0.screenY - 7.5, 6, 3);

          // Floating White & Sky-Blue Status Pill
          const pillY = sp0.screenY - domeR - 10;
          ctx.fillStyle = 'rgba(255, 255, 255, 0.95)';
          ctx.strokeStyle = '#D9E8F5';
          ctx.lineWidth = 1;
          const labelText = `🏥 S${s.shelter_id} [${Math.round(s.occupancy_ratio * 100)}%]`;
          const textW = ctx.measureText(labelText).width || 60;
          ctx.beginPath();
          ctx.roundRect(sp0.screenX - textW / 2 - 4, pillY - 10, textW + 8, 14, 4);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#0F172A';
          ctx.font = '600 9px Inter, sans-serif';
          ctx.textAlign = 'center';
          ctx.fillText(labelText, sp0.screenX, pillY);
        }

        // ---------------------------------------------------------------------
        // 8. ANIMATED 3D MOVING VEHICLES ACROSS ROAD CORRIDORS & BRIDGES
        // ---------------------------------------------------------------------
        if (showVehicles && !isBlueprint && roadEdges.length) {
          for (let ei = 0; ei < roadEdges.length; ei += 2) {
            const edge = roadEdges[ei];
            if (!edge || edge.is_blocked) continue;
            const coords = Array.isArray(edge.coordinates)
              ? edge.coordinates
              : ((edge as any).source_coord && (edge as any).target_coord ? [(edge as any).source_coord, (edge as any).target_coord] : null);
            if (!Array.isArray(coords) || coords.length < 2 || !coords[0] || !coords[1]) continue;

            const carSpeed = edge.is_contraflow ? 0.45 : (edge.is_bridge ? 0.35 : 0.28);
            const carProg = (t * carSpeed + ei * 0.17) % 1.0;
            const cLon = coords[0][0] + carProg * (coords[1][0] - coords[0][0]);
            const cLat = coords[0][1] + carProg * (coords[1][1] - coords[0][1]);
            const cZ = edge.is_bridge ? 12 : 0;

            const cp = project3D(cLon, cLat, cZ, w, h);

            // Draw 3D Car Body Rectangle
            ctx.fillStyle = edge.is_contraflow ? '#10B981' : (ei % 4 === 0 ? '#F59E0B' : '#0284C7');
            ctx.beginPath();
            ctx.roundRect(cp.screenX - 3.5 * cp.scale, cp.screenY - 2 * cp.scale, 7 * cp.scale, 4 * cp.scale, 1.5);
            ctx.fill();
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 9. SYMBIOTIC PARABOLIC CARPOOL ARCS (z_peak = 45m)
        // ---------------------------------------------------------------------
        const arcsList = state3D.symbiotic_and_shockwave_layer?.symbiotic_pickup_arcs || [];
        if (showSymbioticArcs && arcsList.length) {
          for (const arc of arcsList) {
            if (!arc) continue;
            const pts = Array.isArray(arc.coordinates_3d) ? arc.coordinates_3d : null;
            if (!Array.isArray(pts) || pts.length < 2 || !pts[0]) continue;
            ctx.beginPath();
            const a0 = project3D(pts[0][0], pts[0][1], pts[0][2] ?? 0, w, h);
            ctx.moveTo(a0.screenX, a0.screenY);
            for (let ai = 1; ai < pts.length; ai++) {
              const ap = project3D(pts[ai][0], pts[ai][1], pts[ai][2] ?? 0, w, h);
              ctx.lineTo(ap.screenX, ap.screenY);
            }
            ctx.strokeStyle = isBlueprint ? '#16A34A' : 'rgba(16, 185, 129, 0.85)';
            ctx.lineWidth = 2.2;
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 10. BACKWARD KINEMATIC SHOCKWAVE CONES (z = 0m -> 30m)
        // ---------------------------------------------------------------------
        const conesList = state3D.symbiotic_and_shockwave_layer?.shockwave_cones || [];
        if (conesList.length) {
          for (const cone of conesList) {
            if (!cone) continue;
            const conePts = Array.isArray(cone.cone_polygon_3d) ? cone.cone_polygon_3d : null;
            if (!Array.isArray(conePts) || conePts.length < 3 || !conePts[0]) continue;
            ctx.beginPath();
            const cp0 = project3D(conePts[0][0], conePts[0][1], conePts[0][2] ?? 0, w, h);
            ctx.moveTo(cp0.screenX, cp0.screenY);
            for (let cpi = 1; cpi < conePts.length; cpi++) {
              const cpiPt = project3D(conePts[cpi][0], conePts[cpi][1], conePts[cpi][2] ?? 0, w, h);
              ctx.lineTo(cpiPt.screenX, cpiPt.screenY);
            }
            ctx.closePath();
            ctx.fillStyle = 'rgba(239, 68, 68, 0.28)';
            ctx.strokeStyle = '#EF4444';
            ctx.lineWidth = 1.8;
            ctx.fill();
            ctx.stroke();
          }
        }

        // ---------------------------------------------------------------------
        // 11. UPPER MULTIPLEX GRAPH G_C(t) (z = 300m) & TETHERS E_TC
        // ---------------------------------------------------------------------
        if (showMultiplexGC && state3D.floating_community_layer) {
          const gc = state3D.floating_community_layer;

          // 11a. Floating Community Convex Hulls at z = 300m
          for (const hull of (gc.community_hulls || [])) {
            if (!hull) continue;
            const polyCoords = Array.isArray(hull.polygon_coordinates) ? hull.polygon_coordinates : [];
            if (!Array.isArray(polyCoords) || polyCoords.length < 3 || !polyCoords[0]) continue;

            ctx.beginPath();
            const h0 = project3D(polyCoords[0][0], polyCoords[0][1], polyCoords[0][2] ?? 300, w, h);
            ctx.moveTo(h0.screenX, h0.screenY);
            for (let hi = 1; hi < polyCoords.length; hi++) {
              const hp = project3D(polyCoords[hi][0], polyCoords[hi][1], polyCoords[hi][2] ?? 300, w, h);
              ctx.lineTo(hp.screenX, hp.screenY);
            }
            ctx.closePath();
            ctx.fillStyle = 'rgba(14, 165, 233, 0.16)';
            ctx.strokeStyle = 'rgba(2, 132, 199, 0.85)';
            ctx.lineWidth = 1.6;
            ctx.fill();
            ctx.stroke();

            // Centroid Badge
            const centroid = hull.centroid || [polyCoords[0][0], polyCoords[0][1], 300];
            const cp = project3D(centroid[0], centroid[1], centroid[2] ?? 300, w, h);
            ctx.fillStyle = '#0F172A';
            ctx.font = '700 9px Inter, sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(`K-${hull.community_id}`, cp.screenX, cp.screenY);
          }

          // 11b. Vertical Laser Tethers E_TC(t)
          if (showTethersETC) {
            const tethers = state3D.inter_layer_tethers_layer?.tethers || [];
            for (const tet of tethers) {
              if (!tet) continue;
              const sCoord = Array.isArray(tet.source_coordinate_3d) ? tet.source_coordinate_3d : null;
              const tCoord = Array.isArray(tet.target_coordinate_3d) ? tet.target_coordinate_3d : null;
              if (!sCoord || !tCoord) continue;

              const pTop = project3D(sCoord[0], sCoord[1], sCoord[2] ?? 300, w, h);
              const pBot = project3D(tCoord[0], tCoord[1], tCoord[2] ?? 0, w, h);

              ctx.beginPath();
              ctx.moveTo(pTop.screenX, pTop.screenY);
              ctx.lineTo(pBot.screenX, pBot.screenY);
              ctx.strokeStyle = tet.is_severed ? 'rgba(239, 68, 68, 0.7)' : 'rgba(2, 132, 199, 0.35)';
              ctx.lineWidth = 1.2;
              ctx.setLineDash([3, 5]);
              ctx.stroke();
              ctx.setLineDash([]);
            }
          }
        }
      } catch (renderError) {
        console.error('CoupledGraph3DCanvas render caught error:', renderError);
      } finally {
        ctx.restore();
      }

      animFrameRef.current = requestAnimationFrame(render);
    };

    animFrameRef.current = requestAnimationFrame(render);

    return () => {
      isRunning = false;
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    };
  }, [state3D, theme, camera, showGroundGT, showMultiplexGC, showTethersETC, showSymbioticArcs, showHazardLayer, showVehicles, show3DBuildings, project3D]);

  return (
    <div className="relative w-full h-full overflow-hidden select-none bg-[#F0F7FF]">
      {/* 3D WebGL / Canvas Target */}
      <canvas
        ref={canvasRef}
        className="w-full h-full block cursor-grab active:cursor-grabbing"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onWheel={handleWheel}
        onClick={handleCanvasClick}
        onContextMenu={(e) => e.preventDefault()}
      />

      {/* Floating View Presets & Camera Toolbar (Top Left) */}
      <div className="absolute top-3 left-3 z-10 flex flex-wrap gap-1.5 items-center bg-white/95 backdrop-blur border border-[#D9E8F5] rounded-xl p-1.5 shadow-sky">
        <button
          onClick={() => applyPresetView('CITY_3D')}
          className={`px-2.5 py-1 text-xs font-medium rounded-lg transition border ${
            !showMultiplexGC
              ? 'bg-[#0284C7] text-white border-[#0284C7] shadow-xs'
              : 'bg-[#F0F7FF] hover:bg-[#E0F2FE] text-[#0F172A] border-[#D9E8F5]'
          }`}
          title="Pure Realistic 3D City View (Skyscrapers, Suspension Bridges, Water, Cars)"
        >
          🏙️ 3D City
        </button>
        <button
          onClick={() => applyPresetView('BI_LEVEL')}
          className={`px-2.5 py-1 text-xs font-medium rounded-lg transition border ${
            showMultiplexGC
              ? 'bg-[#0284C7] text-white border-[#0284C7] shadow-xs'
              : 'bg-[#F0F7FF] hover:bg-[#E0F2FE] text-[#0F172A] border-[#D9E8F5]'
          }`}
          title="3D Bi-Level Coupled View with Elevated Multiplex G_C(t)"
        >
          🔗 3D Bi-Level
        </button>
        <button
          onClick={() => applyPresetView('TOP_DOWN')}
          className="px-2 py-1 text-xs font-medium rounded-lg bg-[#F0F7FF] hover:bg-[#E0F2FE] text-[#0F172A] transition border border-[#D9E8F5]"
        >
          Top G_T
        </button>
        <button
          onClick={() => applyPresetView('SIDE_CUT')}
          className="px-2 py-1 text-xs font-medium rounded-lg bg-[#F0F7FF] hover:bg-[#E0F2FE] text-[#0F172A] transition border border-[#D9E8F5]"
        >
          Side Profile
        </button>
        <div className="h-4 w-px bg-[#D9E8F5] mx-0.5" />
        <button
          onClick={() => setCamera((prev) => ({ ...prev, yaw: 42, pitch: 52, panX: 0, panY: -15, zoom: 1.05 }))}
          className="p-1 text-[#64748B] hover:text-[#0F172A] hover:bg-[#F0F7FF] rounded transition"
          title="Reset Camera Orientation"
        >
          <RotateCcw className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Collapsible Layer Toggle Drawer (Top Right) */}
      <div className="absolute top-3 right-3 z-10 flex flex-col items-end">
        <button
          onClick={() => setIsLayersOpen(!isLayersOpen)}
          className="px-3 py-1.5 rounded-xl bg-white/95 backdrop-blur border border-[#D9E8F5] text-xs font-semibold text-[#0F172A] shadow-sky flex items-center gap-1.5 transition hover:bg-[#F0F7FF]"
        >
          <Layers className="w-3.5 h-3.5 text-[#0284C7]" />
          <span>Layers & 3D View</span>
          {isLayersOpen ? <ChevronUp className="w-3.5 h-3.5 text-[#64748B]" /> : <ChevronDown className="w-3.5 h-3.5 text-[#64748B]" />}
        </button>

        {isLayersOpen && (
          <div className="mt-1.5 w-64 bg-white/95 backdrop-blur border border-[#D9E8F5] rounded-xl p-3 shadow-sky text-xs flex flex-col gap-2 animate-in fade-in slide-in-from-top-2 duration-150">
            <div className="font-semibold text-[#0F172A] text-[11px] uppercase tracking-wider text-slate-500 border-b border-[#D9E8F5] pb-1">
              Holographic Map Layers
            </div>
            <label className="flex items-center gap-2 cursor-pointer text-[#334155] hover:text-[#0F172A]">
              <input
                type="checkbox"
                checked={show3DBuildings}
                onChange={(e) => setShow3DBuildings(e.target.checked)}
                className="rounded border-[#D9E8F5] text-[#0284C7] focus:ring-0"
              />
              <span className="w-2.5 h-2.5 rounded-sm bg-[#0284C7] inline-block" />
              <span>3D Extruded Buildings (0–75m)</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer text-[#334155] hover:text-[#0F172A]">
              <input
                type="checkbox"
                checked={showVehicles}
                onChange={(e) => setShowVehicles(e.target.checked)}
                className="rounded border-[#D9E8F5] text-[#0284C7] focus:ring-0"
              />
              <span className="w-2.5 h-2.5 rounded-sm bg-[#10B981] inline-block" />
              <span>Animated Moving Vehicles</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer text-[#334155] hover:text-[#0F172A]">
              <input
                type="checkbox"
                checked={showMultiplexGC}
                onChange={(e) => setShowMultiplexGC(e.target.checked)}
                className="rounded border-[#D9E8F5] text-[#0284C7] focus:ring-0"
              />
              <span className="w-2.5 h-2.5 rounded-full bg-[#38BDF8] inline-block" />
              <span>Floating Multiplex G_C (300m)</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer text-[#334155] hover:text-[#0F172A]">
              <input
                type="checkbox"
                checked={showTethersETC}
                onChange={(e) => setShowTethersETC(e.target.checked)}
                className="rounded border-[#D9E8F5] text-[#0284C7] focus:ring-0"
              />
              <span className="w-2.5 h-2.5 rounded-full bg-[#94A3B8] inline-block" />
              <span>Vertical Capacity Tethers E_TC</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer text-[#334155] hover:text-[#0F172A]">
              <input
                type="checkbox"
                checked={showHazardLayer}
                onChange={(e) => setShowHazardLayer(e.target.checked)}
                className="rounded border-[#D9E8F5] text-[#0284C7] focus:ring-0"
              />
              <span className="w-2.5 h-2.5 rounded-full bg-[#0284C7] inline-block" />
              <span>NOAA Surge Front (2m)</span>
            </label>

            {/* Layer Elevation Separation Slider */}
            <div className="mt-1 pt-2 border-t border-[#D9E8F5]">
              <div className="flex justify-between text-[11px] text-[#64748B] mb-1">
                <span>Multiplex Elevation (Δz)</span>
                <span className="text-[#0284C7] font-semibold">{camera.layerSeparationZ}m</span>
              </div>
              <input
                type="range"
                min="100"
                max="500"
                step="10"
                value={camera.layerSeparationZ}
                onChange={(e) => setCamera((prev) => ({ ...prev, layerSeparationZ: Number(e.target.value) }))}
                className="w-full accent-[#0284C7] h-1.5 bg-[#F0F7FF] border border-[#D9E8F5] rounded cursor-pointer"
              />
            </div>
          </div>
        )}
      </div>

      {/* Docked Bottom HUD Bar (Tool Indicator + Live Node/Entity Inspector) */}
      <div className="absolute bottom-3 left-3 right-3 z-10 flex items-center justify-between pointer-events-none">
        {/* Active Tool Badge (Left) */}
        <div className="pointer-events-auto flex items-center gap-2 bg-white/95 backdrop-blur border border-[#D9E8F5] rounded-xl px-3 py-1.5 text-xs shadow-sky">
          <span className="text-slate-500 text-[11px] font-medium">Tool:</span>
          {activeTool === 'INSPECT' && <span className="text-[#0284C7] font-semibold flex items-center gap-1">🔍 Inspector Active</span>}
          {activeTool === 'BLOCK_BRIDGE' && <span className="text-[#DC2626] font-semibold animate-pulse flex items-center gap-1">⚡ Click Bridge to Sever</span>}
          {activeTool === 'INJECT_FLOOD' && <span className="text-[#0284C7] font-semibold flex items-center gap-1">🌊 Click Map to Spawn Surge</span>}
          {activeTool === 'SATURATE_SHELTER' && <span className="text-[#D97706] font-semibold flex items-center gap-1">🏥 Click Shelter to Force 98%</span>}
        </div>

        {/* Live Entity Inspector / Navigation Hint (Right) */}
        <div className="pointer-events-auto max-w-xl bg-white/95 backdrop-blur border border-[#D9E8F5] rounded-xl px-3.5 py-1.5 text-xs shadow-sky">
          {hoveredEntity ? (
            <span className="text-[#0F172A] font-medium truncate inline-block">
              {hoveredEntity}
            </span>
          ) : (
            <span className="text-slate-500 text-[11px]">
              💡 Drag to rotate 3D city • Right-click / Shift to pan • Scroll to zoom
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
