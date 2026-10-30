/**
 * NEXUS-EVAC Master EOC Command Workbench View
 * Orchestrates the full 3D Holographic digital twin, real-time WebSocket state synchronization,
 * Chaos God-Mode triggers, Community Inspector, and the 7-Algorithm Benchmark Arena.
 */

import React, { useState, useEffect, useCallback } from 'react';
import {
  TopNavigationHeader,
} from '../components/TopNavigationHeader';
import {
  CoupledGraph3DCanvas,
} from '../components/CoupledGraph3DCanvas';
import {
  ChaosGodModePanel,
} from '../components/ChaosGodModePanel';
import {
  TelemetryAndShockwaveFeed,
} from '../components/TelemetryAndShockwaveFeed';
import {
  CommunityInspectorPanel,
} from '../components/CommunityInspectorPanel';
import {
  BenchmarkArenaView,
} from '../components/BenchmarkArenaView';
import {
  DualPhoneSimulatorModal,
} from '../components/DualPhoneSimulatorModal';
import {
  DeckGLState3DResponse,
  ThemeMode,
  GodModeBrushTool,
  ChaosSurgeryResponse,
  BenchmarkArenaResponse,
} from '../types/nexusEvacTypes';
import { apiClient } from '../services/apiClient';

export const CommandWorkbenchView: React.FC = () => {
  // Navigation & Theme
  const [currentTab, setCurrentTab] = useState<'WORKBENCH' | 'BENCHMARK'>('WORKBENCH');
  const [theme, setTheme] = useState<ThemeMode>('DARK_TACTICAL');

  // Simulation State
  const [state3D, setState3D] = useState<DeckGLState3DResponse | null>(null);
  const [epoch, setEpoch] = useState<number>(0);
  const [simTimeSec, setSimTimeSec] = useState<number>(0);
  const [totalEvacuated, setTotalEvacuated] = useState<number>(0);
  const [totalPopulation, setTotalPopulation] = useState<number>(29899);
  const [clearancePct, setClearancePct] = useState<number>(0.0);
  const [stepMetrics, setStepMetrics] = useState<Record<string, any>>({});
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [isWsConnected, setIsWsConnected] = useState<boolean>(false);

  // Chaos & Tools
  const [activeTool, setActiveTool] = useState<GodModeBrushTool>('INSPECT');
  const [lastSurgery, setLastSurgery] = useState<ChaosSurgeryResponse | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<number | null>(null);

  // Modals
  const [isDualPhoneModalOpen, setIsDualPhoneModalOpen] = useState(false);

  // Right sidebar drawer toggle
  const [isRightDrawerOpen, setIsRightDrawerOpen] = useState(true);

  // ---------------------------------------------------------------------------
  // 1. Initial State Fetch & WebSocket Subscription
  // ---------------------------------------------------------------------------
  const refresh3DState = useCallback(async () => {
    try {
      const data = await apiClient.getState3D();
      setState3D(data);
      setEpoch(data.epoch);
      setSimTimeSec(data.sim_time_sec);
      const tel = data.telemetry || {};
      setClearancePct(tel.clearance_pct ?? 0.0);
      setTotalEvacuated(tel.total_evacuated ?? 0);
      setTotalPopulation(tel.total_population ?? 29899);
      setStepMetrics(tel.step_metrics || {});
    } catch (e) {
      console.error('Error fetching 3D state:', e);
    }
  }, []);

  useEffect(() => {
    // Initial fetch
    refresh3DState();

    // Subscribe to EOC WebSocket
    const cleanupWs = apiClient.connectEOC(
      (data) => {
        if (data.type === 'INITIAL_STATE_SYNC' || data.type === 'STATE_UPDATE') {
          if (data.state_3d) setState3D(data.state_3d);
          if (data.epoch !== undefined) setEpoch(data.epoch);
          if (data.sim_time_sec !== undefined) setSimTimeSec(data.sim_time_sec);
        } else if (data.type === 'SIMULATION_STEP') {
          if (data.state_3d) setState3D(data.state_3d);
          if (data.epoch !== undefined) setEpoch(data.epoch);
          if (data.sim_time_sec !== undefined) setSimTimeSec(data.sim_time_sec);
          if (data.clearance_pct !== undefined) setClearancePct(data.clearance_pct);
          if (data.total_evacuated !== undefined) setTotalEvacuated(data.total_evacuated);
          if (data.total_population !== undefined) setTotalPopulation(data.total_population);
        } else if (data.type === 'CHAOS_SURGERY_RESULT' && data.surgery) {
          setLastSurgery(data.surgery);
          refresh3DState();
        } else if (data.type === 'CHAOS_EDGE_BLOCKED') {
          refresh3DState();
        }
      },
      (connected) => {
        setIsWsConnected(connected);
      }
    );

    return () => {
      cleanupWs();
    };
  }, [refresh3DState]);

  // ---------------------------------------------------------------------------
  // 2. Auto-Play Interval
  // ---------------------------------------------------------------------------
  useEffect(() => {
    if (!isPlaying) return;

    const interval = setInterval(async () => {
      try {
        const resp = await apiClient.stepSimulation({ num_steps: 1, dt_sec: 60.0 });
        setEpoch(resp.step);
        setSimTimeSec(resp.sim_time_sec);
        setTotalEvacuated(resp.total_evacuated);
        setTotalPopulation(resp.total_population);
        setClearancePct(resp.clearance_pct);
        setStepMetrics(resp.step_metrics);
        setState3D(resp.state_3d);
      } catch (e) {
        console.error('Auto-play step error:', e);
        setIsPlaying(false);
      }
    }, 2500);

    return () => clearInterval(interval);
  }, [isPlaying]);

  // ---------------------------------------------------------------------------
  // 3. User Actions
  // ---------------------------------------------------------------------------
  const handleStep = async (steps = 1) => {
    try {
      const resp = await apiClient.stepSimulation({ num_steps: steps, dt_sec: 60.0 });
      setEpoch(resp.step);
      setSimTimeSec(resp.sim_time_sec);
      setTotalEvacuated(resp.total_evacuated);
      setTotalPopulation(resp.total_population);
      setClearancePct(resp.clearance_pct);
      setStepMetrics(resp.step_metrics);
      setState3D(resp.state_3d);
    } catch (e) {
      console.error('Step execution error:', e);
    }
  };

  const handleReset = async () => {
    try {
      await apiClient.initSimulation({ total_population: 29899, num_zones: 200 });
      refresh3DState();
      setLastSurgery(null);
    } catch (e) {
      console.error('Reset error:', e);
    }
  };

  const handleBlockEdge = async (u: number, v: number) => {
    try {
      const surgery = await apiClient.blockEdge({ edge_u: u, edge_v: v, reason: 'Physical Sever Obstruction' });
      setLastSurgery(surgery);
      refresh3DState();
    } catch (e) {
      console.error('Block edge error:', e);
    }
  };

  const handleSeverPrimaryBridge = async () => {
    try {
      const surgery = await apiClient.blockEdge({ target_bridge_index: 0, reason: 'Structural Bridge Collapse' });
      setLastSurgery(surgery);
      refresh3DState();
    } catch (e) {
      console.error('Sever bridge error:', e);
    }
  };

  const handleSpawnStormSurge = async () => {
    try {
      await apiClient.injectHazard({
        front_type: 'STORM_SURGE',
        center_lon: -90.0715,
        center_lat: 29.945,
        radius_m: 900,
        hazard_intensity: 0.95,
      });
      refresh3DState();
    } catch (e) {
      console.error('Storm surge error:', e);
    }
  };

  const handleSaturatePrimaryShelter = async () => {
    try {
      await apiClient.saturateShelter({ shelter_id: 8000, occupancy_ratio: 0.98 });
      refresh3DState();
    } catch (e) {
      console.error('Saturate shelter error:', e);
    }
  };

  const handleToggleContraflow = async () => {
    try {
      await apiClient.toggleContraflow({ edge_u: 405, edge_v: 305, activate: true });
      refresh3DState();
    } catch (e) {
      console.error('Contraflow toggle error:', e);
    }
  };

  const handleToggleTheme = () => {
    const nextTheme: ThemeMode = theme === 'DARK_TACTICAL' ? 'PATENT_BLUEPRINT' : 'DARK_TACTICAL';
    setTheme(nextTheme);
    if (nextTheme === 'PATENT_BLUEPRINT') {
      document.documentElement.classList.add('blueprint-mode');
      document.documentElement.classList.remove('dark');
    } else {
      document.documentElement.classList.remove('blueprint-mode');
      document.documentElement.classList.add('dark');
    }
  };

  return (
    <div className={`w-screen h-screen flex flex-col overflow-hidden select-none ${
      theme === 'PATENT_BLUEPRINT' ? 'bg-white text-slate-900' : 'bg-[#F0F7FF] text-[#0F172A]'
    }`}>
      {/* 1. Master Top Navigation Bar */}
      <TopNavigationHeader
        currentTab={currentTab}
        onTabChange={setCurrentTab}
        epoch={epoch}
        simTimeSec={simTimeSec}
        totalEvacuated={totalEvacuated}
        totalPopulation={totalPopulation}
        clearancePct={clearancePct}
        isPlaying={isPlaying}
        onTogglePlay={() => setIsPlaying(!isPlaying)}
        onStep={handleStep}
        onReset={handleReset}
        isWsConnected={isWsConnected}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        onOpenQRModal={() => setIsDualPhoneModalOpen(true)}
        onOpenDualPhoneSimulator={() => setIsDualPhoneModalOpen(true)}
      />

      {/* 2. Main Workbench Body */}
      <div className="flex-1 flex overflow-hidden relative">
        {currentTab === 'BENCHMARK' ? (
          /* TAB 2: 7-Algorithm Benchmark Arena */
          <BenchmarkArenaView theme={theme} />
        ) : (
          /* TAB 1: 3D Holographic EOC Workbench */
          <>
            {/* Left Sidebar: Chaos Controls & Real-Time Telemetry Feed */}
            <div className={`w-[320px] h-full flex flex-col justify-between shrink-0 z-20 overflow-hidden border-r shadow-sky-lg transition-colors ${
              theme === 'PATENT_BLUEPRINT' ? 'bg-white border-slate-900 text-slate-900' : 'bg-white border-[#D9E8F5] text-[#0F172A]'
            }`}>
              <ChaosGodModePanel
                theme={theme}
                activeTool={activeTool}
                onSelectTool={setActiveTool}
                onSeverPrimaryBridge={handleSeverPrimaryBridge}
                onSpawnStormSurge={handleSpawnStormSurge}
                onSaturatePrimaryShelter={handleSaturatePrimaryShelter}
                onToggleContraflow={handleToggleContraflow}
                lastSurgeryLatencyMs={lastSurgery?.latency_ms}
              />

              <div className="flex-1 overflow-hidden">
                <TelemetryAndShockwaveFeed
                  theme={theme}
                  stepMetrics={stepMetrics}
                  clearancePct={clearancePct}
                  totalEvacuated={totalEvacuated}
                  totalPopulation={totalPopulation}
                  activeCommunitiesCount={state3D?.floating_community_layer?.community_hulls?.length || 60}
                  lastSurgery={lastSurgery}
                />
              </div>
            </div>

            {/* Center Canvas: Interactive 3D Bi-Level Coupled Graph */}
            <div className="flex-1 h-full relative overflow-hidden bg-[#F0F7FF]">
              <CoupledGraph3DCanvas
                state3D={state3D}
                theme={theme}
                activeTool={activeTool}
                onBlockEdge={handleBlockEdge}
                onInjectHazard={(lon, lat) => apiClient.injectHazard({ center_lon: lon, center_lat: lat, radius_m: 600 })}
                onSaturateShelter={(sId) => apiClient.saturateShelter({ shelter_id: sId, occupancy_ratio: 0.98 })}
                onSelectCommunity={(cid) => {
                  setSelectedCommunityId(cid);
                  setIsRightDrawerOpen(true);
                }}
              />
            </div>

            {/* Right Drawer: Community Inspector */}
            {isRightDrawerOpen && (
              <div className={`w-72 md:w-80 flex flex-col border-l shrink-0 z-20 overflow-hidden shadow-sky-lg transition-colors ${
                theme === 'PATENT_BLUEPRINT' ? 'bg-white border-slate-900 text-slate-900' : 'bg-white border-[#D9E8F5] text-[#0F172A]'
              }`}>
                <div className={`p-2.5 border-b flex items-center justify-between font-bold text-xs font-mono ${
                  theme === 'PATENT_BLUEPRINT' ? 'border-slate-900 bg-slate-50' : 'border-[#D9E8F5] bg-[#F0F7FF] text-[#0F172A]'
                }`}>
                  <span className="tracking-wide">COMMUNITY ROSTER K_k(t)</span>
                  <button
                    onClick={() => setIsRightDrawerOpen(false)}
                    className="text-[#64748B] hover:text-[#0284C7] p-1 rounded transition"
                  >
                    ✕
                  </button>
                </div>
                <div className="flex-1 overflow-hidden">
                  <CommunityInspectorPanel
                    theme={theme}
                    communityHulls={state3D?.floating_community_layer?.community_hulls || []}
                    buildingZones={state3D?.floating_community_layer?.building_zones || (state3D?.floating_community_layer as any)?.building_zone_nodes || []}
                    selectedCommunityId={selectedCommunityId}
                    onSelectCommunity={setSelectedCommunityId}
                  />
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* 3. Live Dual-Phone Simulator / QR Modal */}
      <DualPhoneSimulatorModal
        isOpen={isDualPhoneModalOpen}
        onClose={() => setIsDualPhoneModalOpen(false)}
        theme={theme}
      />
    </div>
  );
};

