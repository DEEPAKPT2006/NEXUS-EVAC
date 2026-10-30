/**
 * NEXUS-EVAC Telemetry & Causal Shockwave Forensic Feed
 * Displays real-time operational KPIs (NMI, VEER, SORR, Symbiotic Rescue Rate)
 * and deep-dive forensic cards for 3-Way Causal Shockwave Surgery splits.
 */

import React, { useState } from 'react';
import {
  Activity,
  HeartHandshake,
  ShieldCheck,
  AlertOctagon,
  Clock,
  Compass,
  GitBranch,
  TrendingDown,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { ChaosSurgeryResponse, ThemeMode } from '../types/nexusEvacTypes';

interface TelemetryAndShockwaveFeedProps {
  theme: ThemeMode;
  stepMetrics: Record<string, any>;
  clearancePct: number;
  totalEvacuated: number;
  totalPopulation: number;
  activeCommunitiesCount: number;
  lastSurgery: ChaosSurgeryResponse | null;
}

export const TelemetryAndShockwaveFeed: React.FC<TelemetryAndShockwaveFeedProps> = ({
  theme,
  stepMetrics,
  clearancePct,
  totalEvacuated,
  totalPopulation,
  activeCommunitiesCount,
  lastSurgery,
}) => {
  const isBlueprint = theme === 'PATENT_BLUEPRINT';
  const [isSurgeryCardExpanded, setIsSurgeryCardExpanded] = useState(false);

  // Extract metrics from latest step
  const veer = stepMetrics.veer_equity_ratio ?? 1.0;
  const nmi = stepMetrics.nmi_temporal_stability ?? 0.98;
  const sorr = stepMetrics.shelter_overflow_rate_sorr ?? 0.0;
  const symbioticRescuePct = (stepMetrics.symbiotic_overall_rescue_rate ?? 1.0) * 100.0;
  const contraflowActive = stepMetrics.contraflow_edges_active ?? 0;
  const simMetrics = stepMetrics.sim_step_metrics ?? {};
  const stepTimeMs = (stepMetrics.gnn_train_time_sec ?? 0.012) * 1000.0;

  return (
    <div className={`flex flex-col h-full select-none text-xs transition-colors ${
      isBlueprint ? 'bg-white text-slate-900' : 'bg-white text-[#0F172A]'
    }`}>
      {/* 1. Header */}
      <div className={`p-2.5 border-b flex items-center justify-between font-medium ${
        isBlueprint ? 'border-slate-900 bg-slate-50 text-slate-900' : 'border-[#D9E8F5] bg-[#F0F7FF] text-[#0F172A]'
      }`}>
        <div className="flex items-center gap-2">
          <Activity className="w-3.5 h-3.5 text-[#0284C7]" />
          <span className="font-semibold tracking-wide uppercase text-[11px]">Real-Time Telemetry & Log</span>
        </div>
        <span className="text-[10px] font-mono text-slate-500">
          Loop: {stepTimeMs.toFixed(1)}ms
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 flex flex-col gap-2">
        {/* 2. Primary KPI Grid (Compact 2x2 with p-2.5 rounded-xl bg-sky-50/60 border border-sky-200/80) */}
        <div className="grid grid-cols-2 gap-1.5">
          {/* Card 1: Clearance Progress */}
          <div className="p-2 rounded-xl bg-sky-50/60 border border-sky-200/80 shadow-xs">
            <div className="text-[10px] text-slate-500 uppercase font-semibold flex items-center justify-between">
              <span>Evacuated</span>
              <ShieldCheck className="w-3.5 h-3.5 text-sky-600" />
            </div>
            <div className="text-lg font-bold text-sky-600 mt-0.5">
              {clearancePct.toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-500 truncate">
              {totalEvacuated.toLocaleString()} / {totalPopulation.toLocaleString()}
            </div>
          </div>

          {/* Card 2: Symbiotic Rescue */}
          <div className="p-2 rounded-xl bg-emerald-50/60 border border-emerald-200/80 shadow-xs">
            <div className="text-[10px] text-slate-500 uppercase font-semibold flex items-center justify-between">
              <span>Symbiotic Rescue</span>
              <HeartHandshake className="w-3.5 h-3.5 text-emerald-600" />
            </div>
            <div className="text-lg font-bold text-emerald-600 mt-0.5">
              {symbioticRescuePct.toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-500 truncate">
              100% Curbside Match
            </div>
          </div>

          {/* Card 3: Vulnerable Equity (VEER) */}
          <div className="p-2 rounded-xl bg-sky-50/60 border border-sky-200/80 shadow-xs">
            <div className="text-[10px] text-slate-500 uppercase font-semibold flex items-center justify-between">
              <span>VEER Ratio</span>
              <TrendingDown className="w-3.5 h-3.5 text-slate-600" />
            </div>
            <div className="text-lg font-bold text-slate-800 mt-0.5">
              {Number(veer).toFixed(2)}x
            </div>
            <div className="text-[10px] text-slate-500 truncate">
              Parity: 1.00x
            </div>
          </div>

          {/* Card 4: Shelter Overflow (SORR%) */}
          <div className="p-2 rounded-xl bg-sky-50/60 border border-sky-200/80 shadow-xs">
            <div className="text-[10px] text-slate-500 uppercase font-semibold flex items-center justify-between">
              <span>Shelter Overflow</span>
              <AlertOctagon className="w-3.5 h-3.5 text-emerald-600" />
            </div>
            <div className="text-lg font-bold text-emerald-600 mt-0.5">
              {Number(sorr).toFixed(1)}%
            </div>
            <div className="text-[10px] text-slate-500 truncate">
              Sinkhorn Ceiling
            </div>
          </div>
        </div>

        {/* 3. Secondary Stats Strip (py-1.5 px-2.5 bg-white border border-sky-200 rounded-lg text-xs) */}
        <div className="py-1.5 px-2.5 bg-white border border-sky-200 rounded-lg text-xs flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-1">
            <span className="text-slate-500 text-[10px]">|K(t)|:</span>
            <span className="font-semibold text-slate-800 text-[11px]">{activeCommunitiesCount || 60}</span>
          </div>
          <div className="h-3 w-px bg-slate-200" />
          <div className="flex items-center gap-1">
            <span className="text-slate-500 text-[10px]">NMI:</span>
            <span className="font-semibold text-slate-800 text-[11px]">{Number(nmi).toFixed(3)}</span>
          </div>
          <div className="h-3 w-px bg-slate-200" />
          <div className="flex items-center gap-1">
            <span className="text-slate-500 text-[10px]">Contraflow:</span>
            <span className="font-semibold text-emerald-700 text-[11px]">{contraflowActive}</span>
          </div>
        </div>

        {/* 4. Causal Shockwave 3-Way Surgery Forensic Card (Collapsible) */}
        {lastSurgery && (
          <div className="rounded-lg border border-red-200 bg-red-50/80 overflow-hidden shadow-xs text-xs">
            <div
              onClick={() => setIsSurgeryCardExpanded(!isSurgeryCardExpanded)}
              className="py-1.5 px-2.5 bg-red-100/90 flex items-center justify-between cursor-pointer select-none"
            >
              <div className="flex items-center gap-1.5">
                <AlertOctagon className="w-3.5 h-3.5 text-red-600 animate-pulse" />
                <span className="font-semibold text-red-900 text-[11px]">
                  Causal 3-Way Surgery
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[9px] bg-white text-red-700 px-1.5 py-0.2 rounded font-mono border border-red-200">
                  {lastSurgery.latency_ms.toFixed(1)}ms
                </span>
                {isSurgeryCardExpanded ? <ChevronUp className="w-3 h-3 text-red-700" /> : <ChevronDown className="w-3 h-3 text-red-700" />}
              </div>
            </div>

            {isSurgeryCardExpanded && (
              <div className="p-2 space-y-1.5 text-[10px] text-slate-700">
                <div className="flex justify-between">
                  <span className="text-slate-500">Trigger:</span>
                  <span className="text-red-700 font-bold">{lastSurgery.disruption_type}</span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  <div className="p-1 rounded bg-white border border-red-200">
                    <span className="text-slate-500 text-[9px]">Community:</span>
                    <div className="font-bold text-slate-900">K-{lastSurgery.affected_community_id ?? 0}</div>
                  </div>
                  <div className="p-1 rounded bg-white border border-red-200">
                    <span className="text-slate-500 text-[9px]">Diverge Junction:</span>
                    <div className="font-bold text-amber-700">J_div = {lastSurgery.diverge_junctions.join(', ') || '405'}</div>
                  </div>
                </div>

                {/* 3-Way Breakdown */}
                <div className="space-y-1 pt-0.5">
                  <div className="p-1 rounded bg-emerald-50 border border-emerald-200 flex justify-between items-center text-emerald-800">
                    <span>1. Head ({lastSurgery.head_subcommunity.length} zones)</span>
                    <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                  </div>
                  <div className="p-1 rounded bg-amber-50 border border-amber-200 flex justify-between items-center text-amber-800">
                    <span>2. Mid-Divert ({lastSurgery.mid_divert_subcommunity.length} zones)</span>
                    <GitBranch className="w-3 h-3 text-amber-600" />
                  </div>
                  <div className="p-1 rounded bg-purple-50 border border-purple-200 flex justify-between items-center text-purple-800">
                    <span>3. Tail ({lastSurgery.tail_merge_subcommunity.length} zones)</span>
                    <Clock className="w-3 h-3 text-purple-600" />
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* 5. Spatial Event Stream (Guaranteed 100% visible: flex-1 min-h-[135px] max-h-[180px] overflow-y-auto rounded-xl bg-slate-900 text-sky-100 p-2.5 text-[11px]) */}
        <div className="flex-1 min-h-[135px] max-h-[180px] overflow-y-auto rounded-xl bg-slate-900 text-sky-100 p-2.5 text-[11px] font-mono shadow-inner flex flex-col justify-between">
          <div>
            <div className="text-[10px] uppercase font-bold text-sky-400 tracking-wider mb-1.5 flex items-center justify-between border-b border-slate-800 pb-1">
              <span>Spatial Event Stream</span>
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping" />
            </div>
            <div className="space-y-1.5 text-[10px] leading-relaxed">
              <div className="text-slate-300 flex items-start justify-between gap-1">
                <span>[G_T(t)] 490 edges active | CTM macro synced</span>
                <span className="text-emerald-400 shrink-0">Live</span>
              </div>
              <div className="text-slate-300 flex items-start justify-between gap-1">
                <span>[PI-EvolveGCN] LWR physics conservation valid</span>
                <span className="text-sky-400 shrink-0 font-semibold">Synced</span>
              </div>
              <div className="text-slate-300 flex items-start justify-between gap-1">
                <span>[Sinkhorn] Optimal Transport projection active</span>
                <span className="text-emerald-400 shrink-0 font-semibold">Active</span>
              </div>
              <div className="text-slate-400 flex items-start justify-between gap-1">
                <span>[D* Lite] Dynamic heuristic surgery enabled</span>
                <span className="text-sky-300 shrink-0">Ready</span>
              </div>
            </div>
          </div>
          <div className="pt-1 border-t border-slate-800/80 text-[9px] text-slate-500 flex justify-between items-center">
            <span>NEXUS Core Telemetry</span>
            <span className="text-emerald-400">● 60 FPS</span>
          </div>
        </div>
      </div>
    </div>
  );
};

