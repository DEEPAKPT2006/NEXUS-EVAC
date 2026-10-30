/**
 * NEXUS-EVAC Community Inspector Panel
 * Detailed forensic inspection table for detected evacuation communities K_k(t),
 * member building zones, vehicle donor seats, and Sinkhorn target shelter allocations.
 */

import React, { useState } from 'react';
import {
  Users,
  Building,
  Shield,
  HeartHandshake,
  Search,
  Filter,
  CheckCircle,
} from 'lucide-react';
import {
  CommunityHull3D,
  BuildingZone3D,
  ThemeMode,
} from '../types/nexusEvacTypes';

interface CommunityInspectorPanelProps {
  theme: ThemeMode;
  communityHulls: CommunityHull3D[];
  buildingZones: BuildingZone3D[];
  selectedCommunityId?: number | null;
  onSelectCommunity?: (communityId: number) => void;
}

export const CommunityInspectorPanel: React.FC<CommunityInspectorPanelProps> = ({
  theme,
  communityHulls,
  buildingZones,
  selectedCommunityId,
  onSelectCommunity,
}) => {
  const isBlueprint = theme === 'PATENT_BLUEPRINT';
  const [searchTerm, setSearchTerm] = useState('');

  const parseShelterId = (val: any): string | number => {
    if (val === null || val === undefined) return 8000;
    if (typeof val === 'object') {
      return val.primary_shelter_id ?? val.shelter_id ?? 8000;
    }
    return val;
  };

  // Group zones by community
  const filteredCommunities = (communityHulls || []).filter((h) => {
    if (!h) return false;
    const cidStr = `K-${h.community_id ?? ''}`.toLowerCase();
    const sId = parseShelterId(h.assigned_shelter_id);
    const shelterStr = `S${sId}`.toLowerCase();
    const term = (searchTerm || '').toLowerCase();
    return cidStr.includes(term) || shelterStr.includes(term);
  });

  return (
    <div className={`flex flex-col h-full select-none text-xs font-mono transition-colors ${
      isBlueprint ? 'bg-white text-slate-900' : 'bg-white text-[#0F172A]'
    }`}>
      {/* Search Header */}
      <div className={`p-2.5 border-b flex items-center justify-between gap-2 ${
        isBlueprint ? 'border-slate-900 bg-slate-50' : 'border-[#D9E8F5] bg-[#F0F7FF]'
      }`}>
        <div className="flex items-center gap-1.5 flex-1 bg-white rounded-lg px-2.5 py-1.5 border border-[#D9E8F5] shadow-sm">
          <Search className="w-3.5 h-3.5 text-[#64748B]" />
          <input
            type="text"
            placeholder="Filter Community (e.g. K-0, S8000)..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="bg-transparent border-none text-xs focus:outline-none text-[#0F172A] placeholder:text-[#94A3B8] w-full"
          />
        </div>
        <span className="text-[10px] text-[#64748B] font-bold shrink-0">
          {filteredCommunities.length} Active
        </span>
      </div>

      {/* Community Table */}
      <div className="flex-1 overflow-y-auto divide-y divide-[#D9E8F5]/60">
        {filteredCommunities.map((comm) => {
          const isSelected = selectedCommunityId === comm.community_id;
          const commZones = (buildingZones || []).filter((z) => z && z.community_id === comm.community_id);
          const totalSpareSeats = commZones.reduce((acc, z) => acc + (z.surplus_donor_seats || (z as any).surplus_seats || 0), 0);
          const shelterIdDisplay = parseShelterId(comm?.assigned_shelter_id);

          return (
            <div
              key={comm.community_id}
              onClick={() => onSelectCommunity?.(comm.community_id)}
              className={`p-2.5 cursor-pointer transition ${
                isSelected
                  ? (isBlueprint ? 'bg-slate-200' : 'bg-[#E0F2FE] border-l-4 border-l-[#0284C7]')
                  : (isBlueprint ? 'hover:bg-slate-100' : 'hover:bg-[#F0F7FF]')
              }`}
            >
              <div className="flex items-center justify-between mb-1.5">
                <div className="flex items-center gap-2">
                  <span
                    className="w-3 h-3 rounded-full shrink-0 border border-black/20"
                    style={{ backgroundColor: comm.color_hex || '#0284C7' }}
                  />
                  <span className="font-bold text-[#0F172A]">
                    Community Capsule K-{comm.community_id}
                  </span>
                </div>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#F0F7FF] text-[#0284C7] font-bold border border-[#D9E8F5]">
                  Target: Shelter S{shelterIdDisplay}
                </span>
              </div>

              {/* Metrics Grid */}
              <div className="grid grid-cols-3 gap-1.5 text-[10px] text-[#64748B] mt-1">
                <div className="flex items-center gap-1">
                  <Users className="w-3 h-3 text-[#64748B]" />
                  <span>{comm.total_population} Persons</span>
                </div>
                <div className="flex items-center gap-1">
                  <HeartHandshake className="w-3 h-3 text-[#DC2626]" />
                  <span>{comm.vulnerable_count} Vuln</span>
                </div>
                <div className="flex items-center gap-1">
                  <Shield className="w-3 h-3 text-[#16A34A]" />
                  <span>+{totalSpareSeats} Donor</span>
                </div>
              </div>

              {/* Member Zones Bar */}
              <div className="text-[10px] text-[#64748B] mt-1.5 truncate">
                <span className="font-semibold text-[#334155]">Zones: </span>
                {commZones.map((z) => z.zone_id).slice(0, 8).join(', ')}
                {commZones.length > 8 && ` +${commZones.length - 8} more`}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

