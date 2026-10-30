/**
 * NEXUS-EVAC Live QR Code Modal & Dual-Phone Symbiotic Simulator Drawer
 * Renders a scannable QR code for live phone joining, PLUS a built-in
 * dual smartphone simulator (Phone A: Driver Donor <==> Phone B: Vulnerable Recipient)
 * for seamless single-laptop live demonstrations.
 */

import React, { useState, useEffect, useRef } from 'react';
import {
  X,
  QrCode,
  Smartphone,
  Car,
  HeartHandshake,
  Compass,
  Clock,
  AlertTriangle,
  CheckCircle2,
  Share2,
  ExternalLink,
  Wifi,
  Navigation,
} from 'lucide-react';
import QRCode from 'qrcode';
import { CitizenPodDirectiveResponse, ThemeMode } from '../types/nexusEvacTypes';
import { apiClient } from '../services/apiClient';

interface DualPhoneSimulatorModalProps {
  isOpen: boolean;
  onClose: () => void;
  theme: ThemeMode;
}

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

export const DualPhoneSimulatorModal: React.FC<DualPhoneSimulatorModalProps> = ({
  isOpen,
  onClose,
  theme,
}) => {
  const [qrDataUrl, setQrDataUrl] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'SIMULATOR' | 'QR_CODE'>('SIMULATOR');

  // Pre-configured default directives for instant render
  const defaultPhoneA: CitizenPodDirectiveResponse = {
    client_id: 'sim-phone-driver-1',
    assigned_zone_id: 1001,
    persona_role: 'VEHICLE_DRIVER',
    community_id: 0,
    community_color_hex: '#0284C7',
    local_hazard_intensity: 0.15,
    panic_index: 0.12,
    staggered_departure_countdown_sec: 180,
    departure_status: 'HOLD_IN_STAGING',
    symbiotic_match: {
      matched: true,
      partner_zone_id: 1083,
      spare_seats: 2,
      pickup_distance_m: 210,
      boarding_dwell_sec: 180,
      status: 'BOARDING_SCHEDULED',
    },
    assigned_shelter: {
      shelter_id: 8004,
      name: 'Uptown Regional Shelter',
      occupancy_pct: 0.42,
    },
    escape_corridor: {
      origin_zone: 1001,
      primary_shelter_id: 8004,
      waypoints_count: 8,
      total_distance_m: 3200,
      est_travel_time_min: 4.2,
      contraflow_links_active: 1,
    },
    shockwave_alert: null,
  };

  const defaultPhoneB: CitizenPodDirectiveResponse = {
    client_id: 'sim-phone-vuln-2',
    assigned_zone_id: 1083,
    persona_role: 'VULNERABLE_RESIDENT',
    community_id: 0,
    community_color_hex: '#0284C7',
    local_hazard_intensity: 0.15,
    panic_index: 0.12,
    staggered_departure_countdown_sec: 180,
    departure_status: 'BOARDING_SYMBIOTIC_NEIGHBOR',
    symbiotic_match: {
      matched: true,
      partner_zone_id: 1001,
      spare_seats: 1,
      pickup_distance_m: 210,
      boarding_dwell_sec: 180,
      status: 'BOARDING_SCHEDULED',
    },
    assigned_shelter: {
      shelter_id: 8004,
      name: 'Uptown Regional Shelter',
      occupancy_pct: 0.42,
    },
    escape_corridor: {
      origin_zone: 1083,
      primary_shelter_id: 8004,
      waypoints_count: 8,
      total_distance_m: 3200,
      est_travel_time_min: 4.2,
      contraflow_links_active: 1,
    },
    shockwave_alert: null,
  };

  // Phone A: Vehicle Driver
  const [phoneADirective, setPhoneADirective] = useState<CitizenPodDirectiveResponse>(defaultPhoneA);
  const [phoneAConfirmed, setPhoneAConfirmed] = useState(false);

  // Phone B: Vulnerable Resident
  const [phoneBDirective, setPhoneBDirective] = useState<CitizenPodDirectiveResponse>(defaultPhoneB);

  const [isLoading, setIsLoading] = useState(true);

  // Generate QR Code data URL
  useEffect(() => {
    const origin = window.location.origin;
    const citizenUrl = `${origin}/citizen`;

    QRCode.toDataURL(citizenUrl, {
      width: 260,
      margin: 1.5,
      color: {
        dark: '#000000',
        light: '#FFFFFF',
      },
    })
      .then((url) => setQrDataUrl(url))
      .catch((err) => console.error('Error generating QR code:', err));
  }, []);

  // Initialize and register both simulated phones
  useEffect(() => {
    if (!isOpen) return;

    let cleanupPhoneA: (() => void) | null = null;
    let cleanupPhoneB: (() => void) | null = null;

    const initPhones = async () => {
      setIsLoading(true);
      try {
        // Register Driver Phone
        const dirA = await apiClient.registerCitizen({
          client_id: 'sim-phone-driver-1',
          preferred_role: 'VEHICLE_DRIVER',
          zone_id: 1001,
        });
        setPhoneADirective(dirA);

        // Register Vulnerable Phone in same community
        const dirB = await apiClient.registerCitizen({
          client_id: 'sim-phone-vuln-2',
          preferred_role: 'VULNERABLE_RESIDENT',
          zone_id: 1083,
        });
        setPhoneBDirective(dirB);

        // Connect WebSockets for both phones
        cleanupPhoneA = apiClient.connectCitizen('sim-phone-driver-1', (updated) => {
          setPhoneADirective(updated);
        });

        cleanupPhoneB = apiClient.connectCitizen('sim-phone-vuln-2', (updated) => {
          setPhoneBDirective(updated);
        });
      } catch (e) {
        console.error('Error registering simulated phones:', e);
      } finally {
        setIsLoading(false);
      }
    };

    initPhones();

    return () => {
      cleanupPhoneA?.();
      cleanupPhoneB?.();
    };
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm select-none font-mono p-4">
      <div className="relative w-full max-w-5xl bg-[#F0F7FF] border border-[#D9E8F5] rounded-2xl shadow-sky-lg flex flex-col max-h-[92vh] overflow-hidden text-[#0F172A]">
        {/* Modal Top Header */}
        <div className="px-5 py-3.5 border-b border-[#D9E8F5] bg-white flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-1.5 rounded-lg bg-[#E0F2FE] text-[#0284C7] border border-[#BAE6FD]">
              <Smartphone className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold tracking-wider text-[#0F172A] uppercase">
                Citizen Mobile Companion & Live Dual-Phone Simulator
              </h2>
              <p className="text-[11px] text-[#64748B]">
                Demonstrates real-time intra-community symbiotic carpool pairing and shockwave rerouting
              </p>
            </div>
          </div>

          {/* Tab Switcher & Close */}
          <div className="flex items-center gap-3">
            <div className="flex p-0.5 rounded-lg bg-[#F0F7FF] border border-[#D9E8F5] text-xs">
              <button
                onClick={() => setActiveTab('SIMULATOR')}
                className={`px-3 py-1 rounded-md transition font-medium ${
                  activeTab === 'SIMULATOR' ? 'bg-[#0284C7] text-white shadow-sm font-semibold' : 'text-[#64748B] hover:text-[#0F172A]'
                }`}
              >
                Dual-Phone Simulator
              </button>
              <button
                onClick={() => setActiveTab('QR_CODE')}
                className={`px-3 py-1 rounded-md transition font-medium ${
                  activeTab === 'QR_CODE' ? 'bg-[#0284C7] text-white shadow-sm font-semibold' : 'text-[#64748B] hover:text-[#0F172A]'
                }`}
              >
                Scan Mobile QR
              </button>
            </div>

            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-[#64748B] hover:text-[#0F172A] hover:bg-[#E0F2FE] transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Modal Content */}
        <div className="flex-1 overflow-y-auto p-5">
          {activeTab === 'QR_CODE' ? (
            /* TAB 1: Real Scannable QR Code */
            <div className="flex flex-col items-center justify-center py-6 text-center">
              <div className="p-4 bg-white rounded-2xl shadow-sky border-2 border-[#D9E8F5] inline-block mb-4">
                {qrDataUrl ? (
                  <img src={qrDataUrl} alt="Citizen PWA QR Code" className="w-64 h-64" />
                ) : (
                  <div className="w-64 h-64 flex items-center justify-center text-[#64748B]">
                    Generating QR...
                  </div>
                )}
              </div>
              <h3 className="text-base font-bold text-[#0F172A] mb-1">
                Scan with Smartphone to Join Live Evacuation Pod
              </h3>
              <p className="text-xs text-[#64748B] max-w-md mb-3">
                Your device will be dynamically assigned a building zone node in G_C(t), paired with an adjacent neighbor, and streamed real-time D* Lite directives.
              </p>
              <a
                href="/citizen"
                target="_blank"
                rel="noreferrer"
                className="text-xs font-mono text-[#0284C7] hover:text-[#0369A1] flex items-center gap-1.5 underline font-semibold"
              >
                <span>Or open companion app directly in new browser tab</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          ) : (
            /* TAB 2: Live Dual-Phone Simulator Drawer */
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-4xl mx-auto">
              {/* PHONE A: Vehicle Driver */}
              <div className="flex flex-col items-center">
                <div className="text-xs font-bold text-[#0284C7] mb-2 flex items-center gap-1.5">
                  <Car className="w-4 h-4" />
                  PHONE A: VEHICLE DRIVER (DONOR)
                </div>

                {/* Smartphone Device Frame */}
                <div className="w-72 bg-white border-4 border-[#CBD5E1] rounded-[36px] p-3 shadow-sky-lg relative flex flex-col text-[#0F172A] min-h-[520px]">
                  {/* Speaker Notch */}
                  <div className="w-20 h-3.5 bg-[#E2E8F0] rounded-full mx-auto mb-2.5 flex items-center justify-center">
                    <div className="w-2.5 h-2.5 rounded-full bg-[#94A3B8]" />
                  </div>

                  {phoneADirective ? (
                    <div className="flex-1 flex flex-col text-[11px] space-y-2.5">
                      {/* Status Header */}
                      <div className="p-2 rounded-xl bg-[#E0F2FE] border border-[#BAE6FD]">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-[#0284C7]">POD: K-{phoneADirective.community_id}</span>
                          <span className="text-[9px] bg-white text-[#0284C7] px-1.5 py-0.5 rounded font-bold border border-[#BAE6FD]">
                            DRIVER (2 SEATS)
                          </span>
                        </div>
                        <div className="text-[10px] text-[#334155] mt-0.5">
                          Zone #{phoneADirective.assigned_zone_id} | Target: S{getShelterTargetId(phoneADirective)}
                        </div>
                      </div>

                      {/* Shockwave Emergency Alert (If active) */}
                      {phoneADirective.shockwave_alert?.active && (
                        <div className="p-2 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B] animate-pulse text-[10px]">
                          <div className="font-bold flex items-center gap-1 text-[#B91C1C]">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            CAUSAL SHOCKWAVE ALERT
                          </div>
                          <div className="mt-0.5">{phoneADirective.shockwave_alert?.message || 'Emergency diversion active'}</div>
                        </div>
                      )}

                      {/* Staggered Countdown Ring */}
                      <div className="p-2.5 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-center">
                        <div className="text-[10px] text-[#64748B] uppercase font-semibold">Departure Window</div>
                        <div className="text-xl font-bold text-[#0284C7] mt-0.5">
                          {(phoneADirective.staggered_departure_countdown_sec ?? 0) > 0
                            ? `+${phoneADirective.staggered_departure_countdown_sec.toFixed(0)}s HOLD`
                            : 'DEPART NOW'}
                        </div>
                        <span className="text-[9px] px-2 py-0.5 rounded bg-[#E0F2FE] text-[#0284C7] font-bold border border-[#BAE6FD] inline-block mt-1">
                          {phoneADirective.departure_status}
                        </span>
                      </div>

                      {/* Symbiotic Pair Card */}
                      <div className="p-2.5 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0]">
                        <div className="font-bold text-[#15803D] flex items-center justify-between">
                          <span className="flex items-center gap-1">
                            <HeartHandshake className="w-3.5 h-3.5" />
                            Matched Vulnerable Neighbor
                          </span>
                          <span className="text-[9px] bg-white px-1.5 py-0.5 rounded text-[#15803D] border border-[#BBF7D0]">
                            210m away
                          </span>
                        </div>
                        <p className="text-[10px] text-[#334155] mt-1">
                          Pickup neighbor at Zone #{getBuddyZoneId(phoneADirective.symbiotic_match, 1083)} (Est. Dwell: 180s)
                        </p>

                        <button
                          onClick={() => setPhoneAConfirmed(true)}
                          className={`w-full mt-2 py-1.5 rounded-lg text-xs font-bold transition flex items-center justify-center gap-1.5 shadow-sm ${
                            phoneAConfirmed
                              ? 'bg-[#15803D] text-white'
                              : 'bg-white text-[#15803D] border border-[#BBF7D0] hover:bg-[#F0FDF4]'
                          }`}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>{phoneAConfirmed ? 'Neighbor Onboard' : 'Confirm Neighbor Onboard'}</span>
                        </button>
                      </div>

                      {/* Escape Route Waypoints */}
                      <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-[10px]">
                        <div className="font-bold text-[#0F172A] flex items-center gap-1">
                          <Navigation className="w-3 h-3 text-[#0284C7]" />
                          D* Lite Corridor: {phoneADirective.escape_corridor?.waypoints_count ?? phoneADirective.active_escape_route_coords?.length ?? 0} Nodes
                        </div>
                        <div className="text-[#64748B] mt-0.5">
                          Dist: {(((phoneADirective.escape_corridor?.total_distance_m ?? 3200)) / 1000).toFixed(1)}km | Est: {(phoneADirective.escape_corridor?.est_travel_time_min ?? 4.2).toFixed(1)}m
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="flex-1 flex items-center justify-center text-[#64748B]">
                      Syncing Phone A...
                    </div>
                  )}

                  {/* Home Bar */}
                  <div className="w-24 h-1 bg-[#CBD5E1] rounded-full mx-auto mt-2" />
                </div>
              </div>

              {/* PHONE B: Vulnerable Resident */}
              <div className="flex flex-col items-center">
                <div className="text-xs font-bold text-[#B91C1C] mb-2 flex items-center gap-1.5">
                  <HeartHandshake className="w-4 h-4" />
                  PHONE B: VULNERABLE RESIDENT (RECIPIENT)
                </div>

                {/* Smartphone Device Frame */}
                <div className="w-72 bg-white border-4 border-[#CBD5E1] rounded-[36px] p-3 shadow-sky-lg relative flex flex-col text-[#0F172A] min-h-[520px]">
                  {/* Speaker Notch */}
                  <div className="w-20 h-3.5 bg-[#E2E8F0] rounded-full mx-auto mb-2.5 flex items-center justify-center">
                    <div className="w-2.5 h-2.5 rounded-full bg-[#94A3B8]" />
                  </div>

                  {phoneBDirective ? (
                    <div className="flex-1 flex flex-col text-[11px] space-y-2.5">
                      {/* Status Header */}
                      <div className="p-2 rounded-xl bg-[#FEF2F2] border border-[#FECACA]">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-[#B91C1C]">POD: K-{phoneBDirective.community_id}</span>
                          <span className="text-[9px] bg-white text-[#B91C1C] px-1.5 py-0.5 rounded font-bold border border-[#FECACA]">
                            ASSISTANCE REQUIRED
                          </span>
                        </div>
                        <div className="text-[10px] text-[#334155] mt-0.5">
                          Zone #{phoneBDirective.assigned_zone_id} | Mobility Impaired Cohort
                        </div>
                      </div>

                      {/* Shockwave Emergency Alert */}
                      {phoneBDirective.shockwave_alert?.active && (
                        <div className="p-2 rounded-lg bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B] animate-pulse text-[10px]">
                          <div className="font-bold flex items-center gap-1 text-[#B91C1C]">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            ROUTE RE-ROUTED
                          </div>
                          <div className="mt-0.5">{phoneBDirective.shockwave_alert?.message || 'Secondary route assigned'}</div>
                        </div>
                      )}

                      {/* Driver Partner Card */}
                      <div className="p-2.5 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0] text-center">
                        <div className="text-[10px] text-[#15803D] font-bold uppercase">Assigned Neighbor Driver</div>
                        <div className="text-base font-bold text-[#0F172A] mt-0.5">
                          Neighbor in Zone #{getBuddyZoneId(phoneBDirective.symbiotic_match, 1001)}
                        </div>
                        <div className="text-[10px] text-[#334155] mt-1">
                          Vehicle Arrival ETA: <span className="font-bold text-[#15803D]">~2.5 mins</span>
                        </div>
                        <div className="mt-2 text-[10px] text-[#64748B]">
                          Reserved Seating: <span className="text-[#0F172A] font-bold">1 Seat Secured</span>
                        </div>
                      </div>

                      {/* Boarding Instructions */}
                      <div className="p-2.5 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-[10px] space-y-1">
                        <div className="font-bold text-[#0F172A]">Curbside Pickup Directive:</div>
                        <div className="text-[#334155]">• Stand by building entrance ground vestibule</div>
                        <div className="text-[#334155]">• Driver will sound emergency horn upon arrival</div>
                        <div className="text-[#334155]">• Destination: Shelter S{getShelterTargetId(phoneBDirective)}</div>
                      </div>

                      {/* Panic / Helbing Compliance Meter */}
                      <div className="p-2 rounded-xl bg-[#F0F7FF] border border-[#D9E8F5] text-[10px]">
                        <div className="flex justify-between text-[#64748B] mb-1">
                          <span>Panic Index (Helbing):</span>
                          <span className="text-[#15803D] font-bold">ψ = {(phoneBDirective.panic_index ?? 0.12).toFixed(2)} (Calm)</span>
                        </div>
                        <div className="w-full bg-[#E2E8F0] h-1.5 rounded-full overflow-hidden">
                          <div
                            className="bg-[#15803D] h-full rounded-full"
                            style={{ width: `${Math.min(100, (phoneBDirective.panic_index ?? 0.12) * 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="flex-1 flex items-center justify-center text-[#64748B]">
                      Syncing Phone B...
                    </div>
                  )}

                  {/* Home Bar */}
                  <div className="w-24 h-1 bg-[#CBD5E1] rounded-full mx-auto mt-2" />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

