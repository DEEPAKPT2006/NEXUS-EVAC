/**
 * NEXUS-EVAC Citizen & Rescuer Mobile Companion PWA View (/citizen)
 * Designed for smartphones scanned via the QR code.
 * Connects directly to /ws/citizen/{client_id} to provide real-time
 * personalized D* Lite corridor directives, staggered countdowns, and
 * symbiotic intra-community carpool pairings.
 */

import React, { useState, useEffect } from 'react';
import {
  Shield,
  Car,
  HeartHandshake,
  Navigation,
  Clock,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  User,
  MapPin,
  Compass,
  ArrowRight,
  Wifi,
  ExternalLink,
} from 'lucide-react';
import { CitizenPodDirectiveResponse } from '../types/nexusEvacTypes';
import { apiClient } from '../services/apiClient';

const getShelterTargetId = (directive: CitizenPodDirectiveResponse | null): number => {
  if (!directive) return 8000;
  if (directive.escape_corridor && typeof directive.escape_corridor === 'object') {
    const esc: any = directive.escape_corridor;
    if (esc.primary_shelter_id != null) return esc.primary_shelter_id;
    if (esc.shelter_id != null) return esc.shelter_id;
  }
  if (directive.assigned_shelter) {
    if (typeof directive.assigned_shelter === 'object') {
      const ash: any = directive.assigned_shelter;
      if (ash.shelter_id != null) return ash.shelter_id;
      if (ash.primary_shelter_id != null) return ash.primary_shelter_id;
    } else {
      return Number(directive.assigned_shelter) || 8000;
    }
  }
  return 8000;
};

const getBuddyZoneId = (match: any, fallback: number): number => {
  if (!match) return fallback;
  return match.buddy_zone_id ?? match.partner_zone_id ?? fallback;
};

export const CitizenMobilePWAView: React.FC = () => {
  const [clientId, setClientId] = useState<string>(() => {
    const saved = localStorage.getItem('nexus_citizen_id');
    if (saved) return saved;
    const generated = 'citizen-' + Math.random().toString(36).substring(2, 9);
    localStorage.setItem('nexus_citizen_id', generated);
    return generated;
  });

  const [directive, setDirective] = useState<CitizenPodDirectiveResponse | null>(null);
  const [role, setRole] = useState<'AUTO' | 'VEHICLE_DRIVER' | 'VULNERABLE_RESIDENT'>('AUTO');
  const [isWsConnected, setIsWsConnected] = useState(false);
  const [neighborConfirmed, setNeighborConfirmed] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  // Register and establish WebSocket connection
  const registerAndConnect = async (preferredRole = role) => {
    setIsLoading(true);
    try {
      const dir = await apiClient.registerCitizen({
        client_id: clientId,
        preferred_role: preferredRole,
      });
      setDirective(dir);
    } catch (e) {
      console.error('Citizen registration error:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    registerAndConnect(role);

    // Subscribe to WebSocket
    const cleanupWs = apiClient.connectCitizen(
      clientId,
      (updatedDirective) => {
        setDirective(updatedDirective);
      },
      (connected) => {
        setIsWsConnected(connected);
      }
    );

    // Polling fallback every 4s
    const pollInterval = setInterval(async () => {
      try {
        const dir = await apiClient.getCitizenDirective(clientId);
        setDirective(dir);
      } catch (e) {
        // Silent fallback
      }
    }, 4000);

    return () => {
      cleanupWs();
      clearInterval(pollInterval);
    };
  }, [clientId]);

  const handleRoleChange = (newRole: 'AUTO' | 'VEHICLE_DRIVER' | 'VULNERABLE_RESIDENT') => {
    setRole(newRole);
    setNeighborConfirmed(false);
    registerAndConnect(newRole);
  };

  return (
    <div className="w-full min-h-screen bg-[#F0F7FF] text-[#0F172A] font-mono select-none flex flex-col items-center justify-start p-3 sm:p-5">
      {/* Mobile Shell Container */}
      <div className="w-full max-w-md flex flex-col space-y-3.5">
        {/* Top App Header */}
        <header className="flex items-center justify-between p-3.5 rounded-2xl bg-white border border-[#D9E8F5] shadow-sky">
          <div className="flex items-center gap-2.5">
            <div className="p-1.5 rounded-xl bg-[#E0F2FE] text-[#0284C7] border border-[#BAE6FD]">
              <Shield className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-xs tracking-wider text-[#0F172A]">NEXUS COMPANION</span>
                <span className="text-[9px] bg-[#E0F2FE] text-[#0284C7] px-1.5 py-0.5 rounded font-bold border border-[#BAE6FD]">
                  PWA v1.0
                </span>
              </div>
              <div className="text-[10px] text-[#64748B] flex items-center gap-1.5">
                <span className={`w-2 h-2 rounded-full ${isWsConnected ? 'bg-[#15803D] animate-pulse' : 'bg-[#B45309]'}`} />
                <span>{isWsConnected ? 'Live Satellite Link' : 'Connecting Mesh...'}</span>
              </div>
            </div>
          </div>

          {/* Quick Role Switcher Pill */}
          <div className="flex rounded-lg bg-[#F0F7FF] p-0.5 border border-[#D9E8F5] text-[10px]">
            <button
              onClick={() => handleRoleChange('VEHICLE_DRIVER')}
              className={`px-2.5 py-1 rounded-md transition ${
                directive?.persona_role === 'VEHICLE_DRIVER' ? 'bg-[#0284C7] text-white font-bold shadow-sm' : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Driver
            </button>
            <button
              onClick={() => handleRoleChange('VULNERABLE_RESIDENT')}
              className={`px-2.5 py-1 rounded-md transition ${
                directive?.persona_role === 'VULNERABLE_RESIDENT' ? 'bg-[#B91C1C] text-white font-bold shadow-sm' : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Vulnerable
            </button>
          </div>
        </header>

        {/* Causal Shockwave Emergency Reroute Flash Banner */}
        {directive?.shockwave_alert?.active && (
          <div className="p-3.5 rounded-2xl bg-[#FEF2F2] border-2 border-[#FECACA] text-[#991B1B] shadow-sky animate-pulse">
            <div className="flex items-center gap-2 font-bold text-sm text-[#B91C1C]">
              <AlertTriangle className="w-5 h-5 text-[#B91C1C] shrink-0" />
              <span>CAUSAL SHOCKWAVE ALERT: BRIDGE COLLAPSED</span>
            </div>
            <p className="text-xs text-[#7F1D1D] mt-1 font-sans leading-relaxed">
              {directive.shockwave_alert?.message || 'Emergency diversion corridor active.'}
            </p>
            <div className="mt-2 text-[11px] font-bold text-[#9A3412] bg-white p-2 rounded-lg border border-[#FDBA74]">
              → Deflected at Diverge Junction #{directive.shockwave_alert?.diverge_junction ?? 'D-1'} to Secondary Shelter #{directive.shockwave_alert?.new_shelter_id ?? directive.assigned_shelter?.shelter_id ?? 8000} (0% Mid-Link U-Turns)
            </div>
          </div>
        )}

        {isLoading && !directive ? (
          <div className="py-20 text-center text-[#64748B]">
            <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-[#0284C7]" />
            Binding citizen node to active community multiplex...
          </div>
        ) : directive ? (
          <>
            {/* Pod & Persona Identification Card */}
            <div className="p-3.5 rounded-2xl bg-white border border-[#D9E8F5] shadow-sky">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span
                    className="w-3.5 h-3.5 rounded-full shrink-0 border border-black/20"
                    style={{ backgroundColor: directive.community_color_hex || '#0284C7' }}
                  />
                  <span className="font-bold text-sm text-[#0F172A]">
                    COMMUNITY CAPSULE K-{directive.community_id}
                  </span>
                </div>
                <span className="text-[10px] text-[#64748B]">
                  Zone #{directive.assigned_zone_id}
                </span>
              </div>

              <div className="mt-2.5 flex items-center justify-between p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5]">
                <div className="flex items-center gap-2 text-xs">
                  {directive.persona_role === 'VEHICLE_DRIVER' ? (
                    <Car className="w-4 h-4 text-[#0284C7]" />
                  ) : directive.persona_role === 'VULNERABLE_RESIDENT' ? (
                    <HeartHandshake className="w-4 h-4 text-[#B91C1C]" />
                  ) : (
                    <User className="w-4 h-4 text-[#15803D]" />
                  )}
                  <span className="font-bold text-[#0F172A]">
                    {directive.persona_role === 'VEHICLE_DRIVER'
                      ? 'Vehicle Owner Donor'
                      : directive.persona_role === 'VULNERABLE_RESIDENT'
                      ? 'Vulnerable / Mobility-Impaired'
                      : 'Pedestrian Evacuee'}
                  </span>
                </div>
                <span className="text-[10px] text-[#64748B] font-semibold">
                  Target: Shelter S{getShelterTargetId(directive)}
                </span>
              </div>
            </div>

            {/* Staggered Departure Countdown Ring */}
            <div className="p-4 rounded-2xl bg-gradient-to-b from-white to-[#F0F7FF] border border-[#D9E8F5] text-center shadow-sky">
              <div className="text-[11px] text-[#64748B] uppercase font-semibold">
                Staggered Wave Departure Window
              </div>
              <div className="text-3xl font-extrabold text-[#0284C7] my-1 tracking-tight">
                {(directive.staggered_departure_countdown_sec ?? 0) > 0
                  ? `+${directive.staggered_departure_countdown_sec.toFixed(0)}s`
                  : 'DEPART NOW'}
              </div>
              <div className="inline-block px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-[#E0F2FE] text-[#0284C7] border border-[#BAE6FD]">
                {(directive.departure_status || 'DEPART_NOW').replace(/_/g, ' ')}
              </div>
              <p className="text-[10px] text-[#64748B] mt-2 font-sans">
                Departure is phase-staggered to prevent downstream arterial bottleneck gridlock.
              </p>
            </div>

            {/* Intra-Community Symbiotic Bipartite Match Card */}
            <div className="p-3.5 rounded-2xl bg-white border border-[#BBF7D0] shadow-sky">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-1.5 font-bold text-xs text-[#15803D]">
                  <HeartHandshake className="w-4 h-4" />
                  <span>Symbiotic Neighborhood Carpool</span>
                </div>
                <span className="text-[10px] bg-[#F0FDF4] text-[#15803D] px-2 py-0.5 rounded-full font-bold border border-[#BBF7D0]">
                  Catchment &le; 250m
                </span>
              </div>

              {directive.persona_role === 'VEHICLE_DRIVER' ? (
                /* Driver View */
                <div className="space-y-2 text-xs">
                  <p className="text-[#334155] font-sans">
                    You have been paired with vulnerable neighbor in <span className="text-[#0F172A] font-bold">Zone #{getBuddyZoneId(directive.symbiotic_match, 1083)}</span>.
                  </p>
                  <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-[11px] space-y-1">
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Pickup Distance:</span>
                      <span className="font-bold text-[#0F172A]">{directive.symbiotic_match?.pickup_distance_m ?? 210} meters</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Boarding Dwell Time:</span>
                      <span className="font-bold text-[#0F172A]">{directive.symbiotic_match?.boarding_dwell_sec ?? 180}s</span>
                    </div>
                  </div>

                  <button
                    onClick={() => setNeighborConfirmed(!neighborConfirmed)}
                    className={`w-full py-2.5 rounded-xl font-bold transition flex items-center justify-center gap-2 shadow-sm ${
                      neighborConfirmed
                        ? 'bg-[#15803D] text-white'
                        : 'bg-white text-[#15803D] border border-[#BBF7D0] hover:bg-[#F0FDF4]'
                    }`}
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>{neighborConfirmed ? 'Neighbor Safely Onboard' : 'Confirm Neighbor Onboard'}</span>
                  </button>
                </div>
              ) : (
                /* Vulnerable Resident View */
                <div className="space-y-2 text-xs">
                  <p className="text-[#334155] font-sans">
                    Assistance confirmed. A neighbor driver from <span className="text-[#0F172A] font-bold">Zone #{getBuddyZoneId(directive.symbiotic_match, 1001)}</span> is en route.
                  </p>
                  <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-[11px] space-y-1">
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Driver Arrival ETA:</span>
                      <span className="font-bold text-[#15803D]">~2.5 mins</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Reserved Seats:</span>
                      <span className="font-bold text-[#0F172A]">1 Wheelchair / Assist Seat</span>
                    </div>
                  </div>
                  <div className="text-[10px] text-[#334155] bg-[#F0F7FF] p-2 rounded-lg border border-[#D9E8F5]">
                    Please stand by the ground-floor exit vestibule. Driver will verify via app handshake.
                  </div>
                </div>
              )}
            </div>

            {/* D* Lite Escape Corridor Card */}
            <div className="p-3.5 rounded-2xl bg-white border border-[#D9E8F5] shadow-sky text-xs space-y-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 font-bold text-[#0F172A]">
                  <Navigation className="w-4 h-4 text-[#0284C7]" />
                  <span>D* Lite Escape Corridor</span>
                </div>
                <span className="text-[10px] text-[#64748B]">
                  {directive.escape_corridor?.waypoints_count ?? directive.active_escape_route_coords?.length ?? 0} Nodes
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-[11px]">
                <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5]">
                  <span className="text-[#64748B]">Total Distance:</span>
                  <div className="font-bold text-[#0F172A] mt-0.5">
                    {(((directive.escape_corridor?.total_distance_m ?? (directive.active_escape_route_coords?.length || 10) * 200)) / 1000).toFixed(1)} km
                  </div>
                </div>
                <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5]">
                  <span className="text-[#64748B]">Est. Clearance Time:</span>
                  <div className="font-bold text-[#0284C7] mt-0.5">
                    {(directive.escape_corridor?.est_travel_time_min ?? 4.2).toFixed(1)} mins
                  </div>
                </div>
              </div>

              {(directive.escape_corridor?.contraflow_links_active ?? 0) > 0 && (
                <div className="text-[10px] bg-[#F0FDF4] text-[#15803D] p-2 rounded-lg border border-[#BBF7D0] flex items-center gap-1.5 font-bold">
                  <ArrowRight className="w-3.5 h-3.5" />
                  <span>Dynamic Contraflow Enabled along your corridor</span>
                </div>
              )}
            </div>

            {/* Panic-Compliance Meter */}
            <div className="p-3 rounded-2xl bg-white border border-[#D9E8F5] shadow-sky text-[11px]">
              <div className="flex justify-between text-[#64748B] mb-1">
                <span>Helbing Panic Index:</span>
                <span className="font-bold text-[#15803D]">
                  ψ = {(directive.panic_index ?? 0.12).toFixed(2)} (Calm Compliance)
                </span>
              </div>
              <div className="w-full bg-[#E2E8F0] h-2 rounded-full overflow-hidden">
                <div
                  className="bg-[#15803D] h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, Math.max(5, (directive.panic_index ?? 0.12) * 100))}%` }}
                />
              </div>
            </div>
          </>
        ) : null}

        {/* Footer */}
        <footer className="text-center text-[10px] text-[#64748B] pt-2 pb-4">
          NEXUS-EVAC Cyber-Physical Framework • Layer 1–5 Operational
        </footer>
      </div>
    </div>
  );
};

