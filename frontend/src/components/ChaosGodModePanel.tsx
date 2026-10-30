/**
 * NEXUS-EVAC "Disaster God-Mode" Chaos Control Deck
 * Provides one-click presentation triggers and interactive map brush tools
 * to sever bridges, spawn storm surges, saturate shelters, and activate contraflow lanes.
 */

import React, { useState } from 'react';
import {
  Flame,
  AlertTriangle,
  Waves,
  Building2,
  RefreshCw,
  Zap,
  MousePointer,
  Crosshair,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { GodModeBrushTool, ThemeMode } from '../types/nexusEvacTypes';

interface ChaosGodModePanelProps {
  theme: ThemeMode;
  activeTool: GodModeBrushTool;
  onSelectTool: (tool: GodModeBrushTool) => void;
  onSeverPrimaryBridge: () => void;
  onSpawnStormSurge: () => void;
  onSaturatePrimaryShelter: () => void;
  onToggleContraflow: () => void;
  lastSurgeryLatencyMs?: number | null;
}

export const ChaosGodModePanel: React.FC<ChaosGodModePanelProps> = ({
  theme,
  activeTool,
  onSelectTool,
  onSeverPrimaryBridge,
  onSpawnStormSurge,
  onSaturatePrimaryShelter,
  onToggleContraflow,
  lastSurgeryLatencyMs,
}) => {
  const isBlueprint = theme === 'PATENT_BLUEPRINT';
  const [isContraflowOn, setIsContraflowOn] = useState(false);

  const handleContraflowClick = () => {
    setIsContraflowOn(!isContraflowOn);
    onToggleContraflow();
  };

  return (
    <div className={`p-3 border-b select-none transition-colors ${
      isBlueprint ? 'bg-white border-slate-900 text-slate-900' : 'bg-white border-[#D9E8F5] text-[#0F172A]'
    }`}>
      {/* Header */}
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5">
          <div className="p-1 rounded-md bg-[#E0F2FE] text-[#0284C7] border border-[#BAE6FD]">
            <Flame className="w-3.5 h-3.5" />
          </div>
          <span className="font-semibold text-xs tracking-wide uppercase text-[#0F172A]">
            Disaster God-Mode
          </span>
        </div>
        {lastSurgeryLatencyMs !== undefined && lastSurgeryLatencyMs !== null && (
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#F0FDF4] text-[#16A34A] border border-[#BBF7D0] font-semibold">
            ⚡ {lastSurgeryLatencyMs.toFixed(1)}ms
          </span>
        )}
      </div>

      {/* Sleek Segmented Brush Bar (h-9) */}
      <div className="h-9 p-0.5 rounded-lg bg-slate-100 border border-slate-200/80 flex items-center gap-0.5 mb-2.5">
        <button
          onClick={() => onSelectTool('INSPECT')}
          className={`h-full flex-1 rounded-md flex items-center justify-center gap-1 text-[11px] transition ${
            activeTool === 'INSPECT'
              ? 'bg-sky-600 text-white shadow-xs font-semibold'
              : 'text-slate-600 hover:text-sky-700 hover:bg-white/60'
          }`}
          title="Inspect Node & Entity"
        >
          <MousePointer className="w-3 h-3" />
          <span>Inspect</span>
        </button>

        <button
          onClick={() => onSelectTool('BLOCK_BRIDGE')}
          className={`h-full flex-1 rounded-md flex items-center justify-center gap-1 text-[11px] transition ${
            activeTool === 'BLOCK_BRIDGE'
              ? 'bg-red-600 text-white shadow-xs font-semibold animate-pulse'
              : 'text-slate-600 hover:text-red-600 hover:bg-white/60'
          }`}
          title="Click River Bridge to Sever"
        >
          <Crosshair className="w-3 h-3 text-red-500" />
          <span>Sever Road</span>
        </button>

        <button
          onClick={() => onSelectTool('INJECT_FLOOD')}
          className={`h-full flex-1 rounded-md flex items-center justify-center gap-1 text-[11px] transition ${
            activeTool === 'INJECT_FLOOD'
              ? 'bg-sky-700 text-white shadow-xs font-semibold animate-pulse'
              : 'text-slate-600 hover:text-sky-600 hover:bg-white/60'
          }`}
          title="Paint Flood Inundation Surge"
        >
          <Waves className="w-3 h-3 text-sky-500" />
          <span>Paint Surge</span>
        </button>

        <button
          onClick={() => onSelectTool('SATURATE_SHELTER')}
          className={`h-full flex-1 rounded-md flex items-center justify-center gap-1 text-[11px] transition ${
            activeTool === 'SATURATE_SHELTER'
              ? 'bg-amber-600 text-white shadow-xs font-semibold animate-pulse'
              : 'text-slate-600 hover:text-amber-600 hover:bg-white/60'
          }`}
          title="Force Shelter Capacity to 98%"
        >
          <Building2 className="w-3 h-3 text-amber-500" />
          <span>Saturate S</span>
        </button>
      </div>

      {/* One-Click Crisis Presentation Triggers (Compact py-1.5 px-2.5) */}
      <div className="flex flex-col gap-1.5 text-xs">
        <button
          onClick={onSeverPrimaryBridge}
          className="w-full py-1.5 px-2.5 rounded-lg border flex items-center justify-between text-left transition bg-red-50/80 hover:bg-red-100/80 border-red-200 text-red-900 font-medium shadow-xs"
        >
          <div className="flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" />
            <span className="truncate">Sever River Bridge #1</span>
          </div>
          <span className="text-[9px] uppercase font-bold text-red-600 bg-white px-1.5 py-0.2 rounded border border-red-200 shrink-0">
            3-Way Split
          </span>
        </button>

        <button
          onClick={onSpawnStormSurge}
          className="w-full py-1.5 px-2.5 rounded-lg border flex items-center justify-between text-left transition bg-sky-50/80 hover:bg-sky-100/80 border-sky-200 text-sky-900 font-medium shadow-xs"
        >
          <div className="flex items-center gap-1.5">
            <Waves className="w-3.5 h-3.5 text-sky-600 shrink-0" />
            <span className="truncate">Spawn Cat-4 Surge Front</span>
          </div>
          <span className="text-[9px] uppercase font-bold text-sky-600 bg-white px-1.5 py-0.2 rounded border border-sky-200 shrink-0">
            NOAA Flood
          </span>
        </button>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            onClick={onSaturatePrimaryShelter}
            className="py-1.5 px-2 rounded-lg border flex items-center justify-center gap-1 text-center transition bg-amber-50/80 hover:bg-amber-100/80 border-amber-200 text-amber-900 font-medium text-[11px] shadow-xs"
          >
            <Building2 className="w-3 h-3 text-amber-600 shrink-0" />
            <span className="truncate">Saturate S8000</span>
          </button>

          <button
            onClick={handleContraflowClick}
            className={`py-1.5 px-2 rounded-lg border flex items-center justify-center gap-1 text-center transition font-medium text-[11px] shadow-xs ${
              isContraflowOn
                ? 'bg-emerald-50 border-emerald-300 text-emerald-800 font-semibold'
                : 'bg-white border-slate-200 text-slate-700 hover:bg-emerald-50 hover:text-emerald-700'
            }`}
          >
            <RefreshCw className="w-3 h-3 text-emerald-600 shrink-0" />
            <span className="truncate">Contraflow: {isContraflowOn ? 'ON' : 'OFF'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};

