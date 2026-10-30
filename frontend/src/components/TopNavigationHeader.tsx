/**
 * NEXUS-EVAC Top Navigation Header
 * Provides real-time simulation controls, live KPI meters, view tab switches,
 * live QR code launcher, dual-phone simulator drawer, and Patent Blueprint theme toggle.
 */

import React from 'react';
import {
  Shield,
  Play,
  Pause,
  SkipForward,
  RotateCcw,
  QrCode,
  Smartphone,
  BarChart3,
  Globe,
  Radio,
  FileCode,
  Moon,
  Sun,
  Activity,
} from 'lucide-react';
import { ThemeMode } from '../types/nexusEvacTypes';

interface TopNavigationHeaderProps {
  currentTab: 'WORKBENCH' | 'BENCHMARK';
  onTabChange: (tab: 'WORKBENCH' | 'BENCHMARK') => void;
  epoch: number;
  simTimeSec: number;
  totalEvacuated: number;
  totalPopulation: number;
  clearancePct: number;
  isPlaying: boolean;
  onTogglePlay: () => void;
  onStep: (steps: number) => void;
  onReset: () => void;
  isWsConnected: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenQRModal: () => void;
  onOpenDualPhoneSimulator: () => void;
}

export const TopNavigationHeader: React.FC<TopNavigationHeaderProps> = ({
  currentTab,
  onTabChange,
  epoch,
  simTimeSec,
  totalEvacuated,
  totalPopulation,
  clearancePct,
  isPlaying,
  onTogglePlay,
  onStep,
  onReset,
  isWsConnected,
  theme,
  onToggleTheme,
  onOpenQRModal,
  onOpenDualPhoneSimulator,
}) => {
  const isBlueprint = theme === 'PATENT_BLUEPRINT';

  // Format sim time in mm:ss
  const formatTime = (sec: number) => {
    const mins = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${mins}m ${s < 10 ? '0' : ''}${s}s`;
  };

  return (
    <header className={`w-full h-14 border-b flex items-center justify-between px-4 z-30 select-none transition-colors ${
      isBlueprint
        ? 'bg-white border-slate-900 text-slate-900'
        : 'bg-white/95 backdrop-blur border-[#D9E8F5] text-[#0F172A] shadow-sm'
    }`}>
      {/* 1. Left Branding & Status */}
      <div className="flex items-center gap-3">
        <div className={`p-1.5 rounded-lg flex items-center justify-center ${
          isBlueprint ? 'bg-slate-900 text-white' : 'bg-[#E0F2FE] text-[#0284C7] border border-[#BAE6FD]'
        }`}>
          <Shield className="w-5 h-5" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="font-extrabold text-sm tracking-wider text-[#0F172A]">NEXUS-EVAC</span>
            <span className={`text-[10px] px-1.5 py-0.5 rounded uppercase font-semibold ${
              isBlueprint
                ? 'bg-slate-100 border border-slate-900 text-slate-900'
                : 'bg-[#E0F2FE] text-[#0284C7] border border-[#7DD3FC]/50'
            }`}>
              Layer 1–5 Live
            </span>
          </div>
          <div className="text-[11px] text-[#64748B] flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full ${isWsConnected ? 'bg-[#16A34A] animate-pulse' : 'bg-[#D97706]'}`} />
            <span>{isWsConnected ? 'Telemetry Synced' : 'Polling Bridge'}</span>
          </div>
        </div>
      </div>

      {/* 2. Center Simulation Controls & Live Telemetry Pill */}
      <div className="flex items-center gap-4">
        {/* Play/Pause & Step Controls */}
        <div className={`flex items-center gap-1 p-1 rounded-lg border shadow-sm ${
          isBlueprint ? 'bg-slate-50 border-slate-900' : 'bg-white border-[#D9E8F5]'
        }`}>
          <button
            onClick={onTogglePlay}
            className={`p-1.5 rounded text-xs font-semibold flex items-center gap-1 transition ${
              isPlaying
                ? 'bg-[#FEF3C7] text-[#D97706] border border-[#FDE68A]'
                : (isBlueprint ? 'bg-slate-900 text-white' : 'bg-[#0284C7] text-white hover:bg-[#0369A1] shadow-sm')
            }`}
            title={isPlaying ? 'Pause Simulation' : 'Auto-Play Simulation'}
          >
            {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            <span>{isPlaying ? 'PAUSE' : 'RUN'}</span>
          </button>

          <button
            onClick={() => onStep(1)}
            disabled={isPlaying}
            className="px-2 py-1 rounded text-xs font-medium text-[#334155] hover:text-[#0F172A] hover:bg-[#E0F2FE] transition disabled:opacity-40"
            title="Advance +1 Decision Epoch (60s)"
          >
            +1 Step
          </button>

          <button
            onClick={() => onStep(5)}
            disabled={isPlaying}
            className="px-2 py-1 rounded text-xs font-medium text-[#334155] hover:text-[#0F172A] hover:bg-[#E0F2FE] transition disabled:opacity-40"
            title="Advance +5 Decision Epochs (300s)"
          >
            +5
          </button>

          <button
            onClick={onReset}
            className="p-1.5 rounded text-[#64748B] hover:text-[#DC2626] hover:bg-[#FEE2E2] transition"
            title="Reset Digital Twin Environment"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Live Counters Pill (Monospace for Numbers) */}
        <div className={`flex items-center gap-3 px-3 py-1.5 rounded-lg border text-xs shadow-sm ${
          isBlueprint ? 'bg-slate-50 border-slate-900' : 'bg-white border-[#D9E8F5]'
        }`}>
          <div>
            <span className="text-[#64748B] mr-1.5 text-[10px] font-semibold">EPOCH:</span>
            <span className="font-mono font-bold text-[#0284C7]">#{epoch}</span>
          </div>
          <div className="h-3 w-px bg-[#D9E8F5]" />
          <div>
            <span className="text-[#64748B] mr-1.5 text-[10px] font-semibold">TIME:</span>
            <span className="font-mono font-bold text-[#0F172A]">{formatTime(simTimeSec)}</span>
          </div>
          <div className="h-3 w-px bg-[#D9E8F5]" />
          <div>
            <span className="text-[#64748B] mr-1.5 text-[10px] font-semibold">EVACUATED:</span>
            <span className="font-mono font-bold text-[#16A34A]">{clearancePct}%</span>
            <span className="text-[#64748B] text-[11px] font-mono ml-1">({totalEvacuated.toLocaleString()}/{totalPopulation.toLocaleString()})</span>
          </div>
        </div>
      </div>

      {/* 3. Right View Switchers & Modals */}
      <div className="flex items-center gap-2">
        {/* Navigation Tabs */}
        <div className={`flex p-0.5 rounded-lg border text-xs shadow-sm ${
          isBlueprint ? 'bg-slate-100 border-slate-900' : 'bg-white border-[#D9E8F5]'
        }`}>
          <button
            onClick={() => onTabChange('WORKBENCH')}
            className={`px-3 py-1 rounded-md transition flex items-center gap-1.5 font-medium ${
              currentTab === 'WORKBENCH'
                ? (isBlueprint ? 'bg-slate-900 text-white font-bold' : 'bg-[#0284C7] text-white shadow font-semibold')
                : 'text-[#64748B] hover:text-[#0F172A] hover:bg-[#F0F7FF]'
            }`}
          >
            <Globe className="w-3.5 h-3.5" />
            <span>3D EOC Workbench</span>
          </button>
          <button
            onClick={() => onTabChange('BENCHMARK')}
            className={`px-3 py-1 rounded-md transition flex items-center gap-1.5 font-medium ${
              currentTab === 'BENCHMARK'
                ? (isBlueprint ? 'bg-slate-900 text-white font-bold' : 'bg-[#0284C7] text-white shadow font-semibold')
                : 'text-[#64748B] hover:text-[#0F172A] hover:bg-[#F0F7FF]'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>7-Algorithm Arena</span>
          </button>
        </div>

        {/* Live QR Phone Companion Button */}
        <button
          onClick={onOpenQRModal}
          className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition shadow-sm ${
            isBlueprint
              ? 'border-slate-900 bg-white hover:bg-slate-100'
              : 'border-[#D9E8F5] bg-white text-[#334155] hover:text-[#0284C7] hover:bg-[#E0F2FE]'
          }`}
          title="Open Scannable QR Code for Phone Joining"
        >
          <QrCode className="w-3.5 h-3.5 text-[#0284C7]" />
          <span>Mobile QR</span>
        </button>

        {/* Dual Phone Split Simulator */}
        <button
          onClick={onOpenDualPhoneSimulator}
          className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition shadow-sm ${
            isBlueprint
              ? 'border-slate-900 bg-slate-900 text-white'
              : 'border-[#7DD3FC]/50 bg-[#E0F2FE] text-[#0284C7] hover:bg-[#BAE6FD] font-semibold'
          }`}
          title="Open Dual-Phone Symbiotic Simulator (Driver + Vulnerable Phone)"
        >
          <Smartphone className="w-3.5 h-3.5" />
          <span>Dual-Phone Sim</span>
        </button>

        {/* Patent Blueprint vs Sky Blue Theme Switcher */}
        <button
          onClick={onToggleTheme}
          className={`p-2 rounded-lg border transition shadow-sm ${
            isBlueprint
              ? 'border-slate-900 bg-slate-200 text-slate-900 hover:bg-slate-300'
              : 'border-[#D9E8F5] bg-white text-[#64748B] hover:text-[#0F172A] hover:bg-[#F0F7FF]'
          }`}
          title={isBlueprint ? 'Switch to Sky Blue & White Mode' : 'Switch to IEEE / Patent Monochrome Blueprint'}
        >
          {isBlueprint ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4 text-[#0284C7]" />}
        </button>
      </div>
    </header>
  );
};

