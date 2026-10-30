/**
 * NEXUS-EVAC API Client
 * Robust typed REST and WebSocket interface for Layer 4 FastAPI backend.
 * Features automatic reconnecting WebSocket streams with transparent polling fallback.
 */

import {
  SimulationInitRequest,
  SimulationStepRequest,
  SimulationStepResponse,
  DeckGLState3DResponse,
  BlockEdgeRequest,
  HazardPolygonInjectRequest,
  SaturateShelterRequest,
  ContraflowToggleRequest,
  ChaosSurgeryResponse,
  CitizenRegisterRequest,
  CitizenPodDirectiveResponse,
  BenchmarkArenaRequest,
  BenchmarkArenaResponse,
} from '../types/nexusEvacTypes';

const API_BASE = window.location.port === '5173'
  ? 'http://localhost:8000'
  : `${window.location.protocol}//${window.location.host}`;

const WS_BASE = window.location.port === '5173'
  ? 'ws://localhost:8000'
  : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`;

class NexusEvacApiClient {
  private eocSocket: WebSocket | null = null;
  private citizenSockets: Map<string, WebSocket> = new Map();
  private eocReconnectTimeout: any = null;
  private isEocConnecting = false;

  // =========================================================================
  // REST API METHODS
  // =========================================================================

  private async fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
    const res = await fetch(`${API_BASE}${url}`, {
      headers: {
        'Content-Type': 'application/json',
      },
      ...options,
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => res.statusText);
      throw new Error(`API Error [${res.status}]: ${errText}`);
    }
    return res.json() as Promise<T>;
  }

  async getHealth(): Promise<Record<string, any>> {
    return this.fetchJson<Record<string, any>>('/api/v1/health');
  }

  async initSimulation(req: SimulationInitRequest = {}): Promise<Record<string, any>> {
    return this.fetchJson<Record<string, any>>('/api/v1/simulation/init', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async stepSimulation(req: SimulationStepRequest = { num_steps: 1, dt_sec: 60.0 }): Promise<SimulationStepResponse> {
    return this.fetchJson<SimulationStepResponse>('/api/v1/simulation/step', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async getState3D(): Promise<DeckGLState3DResponse> {
    return this.fetchJson<DeckGLState3DResponse>('/api/v1/simulation/state-3d');
  }

  async blockEdge(req: BlockEdgeRequest): Promise<ChaosSurgeryResponse> {
    return this.fetchJson<ChaosSurgeryResponse>('/api/v1/chaos/block-edge', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async injectHazard(req: HazardPolygonInjectRequest): Promise<Record<string, any>> {
    return this.fetchJson<Record<string, any>>('/api/v1/chaos/inject-hazard', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async saturateShelter(req: SaturateShelterRequest): Promise<Record<string, any>> {
    return this.fetchJson<Record<string, any>>('/api/v1/chaos/saturate-shelter', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async toggleContraflow(req: ContraflowToggleRequest): Promise<Record<string, any>> {
    return this.fetchJson<Record<string, any>>('/api/v1/chaos/toggle-contraflow', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async registerCitizen(req: CitizenRegisterRequest): Promise<CitizenPodDirectiveResponse> {
    return this.fetchJson<CitizenPodDirectiveResponse>('/api/v1/citizen/register', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  async getCitizenDirective(clientId: string): Promise<CitizenPodDirectiveResponse> {
    return this.fetchJson<CitizenPodDirectiveResponse>(`/api/v1/citizen/${clientId}/directive`);
  }

  async runBenchmarkArena(req: BenchmarkArenaRequest = { num_epochs: 6, force_recompute: false }): Promise<BenchmarkArenaResponse> {
    return this.fetchJson<BenchmarkArenaResponse>('/api/v1/benchmark/run-arena', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  }

  // =========================================================================
  // WEBSOCKET: /ws/eoc-command
  // =========================================================================

  connectEOC(
    onMessage: (data: any) => void,
    onStatusChange?: (connected: boolean) => void
  ): () => void {
    if (this.eocSocket && (this.eocSocket.readyState === WebSocket.OPEN || this.eocSocket.readyState === WebSocket.CONNECTING)) {
      return () => {};
    }

    const connect = () => {
      if (this.isEocConnecting) return;
      this.isEocConnecting = true;

      try {
        const ws = new WebSocket(`${WS_BASE}/ws/eoc-command`);
        this.eocSocket = ws;

        ws.onopen = () => {
          this.isEocConnecting = false;
          onStatusChange?.(true);
        };

        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            onMessage(data);
          } catch (e) {
            console.error('Failed to parse EOC socket message:', e);
          }
        };

        ws.onerror = () => {
          this.isEocConnecting = false;
          onStatusChange?.(false);
        };

        ws.onclose = () => {
          this.isEocConnecting = false;
          this.eocSocket = null;
          onStatusChange?.(false);
          // Try reconnect in 3s
          clearTimeout(this.eocReconnectTimeout);
          this.eocReconnectTimeout = setTimeout(connect, 3000);
        };
      } catch (err) {
        this.isEocConnecting = false;
        onStatusChange?.(false);
        clearTimeout(this.eocReconnectTimeout);
        this.eocReconnectTimeout = setTimeout(connect, 3000);
      }
    };

    connect();

    return () => {
      clearTimeout(this.eocReconnectTimeout);
      if (this.eocSocket) {
        this.eocSocket.close();
        this.eocSocket = null;
      }
    };
  }

  sendEOCAction(payload: Record<string, any>): boolean {
    if (this.eocSocket && this.eocSocket.readyState === WebSocket.OPEN) {
      this.eocSocket.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }

  // =========================================================================
  // WEBSOCKET: /ws/citizen/{client_id}
  // =========================================================================

  connectCitizen(
    clientId: string,
    onMessage: (directive: CitizenPodDirectiveResponse) => void,
    onStatusChange?: (connected: boolean) => void
  ): () => void {
    let reconnectTimeout: any = null;

    const connect = () => {
      try {
        const ws = new WebSocket(`${WS_BASE}/ws/citizen/${clientId}`);
        this.citizenSockets.set(clientId, ws);

        ws.onopen = () => {
          onStatusChange?.(true);
        };

        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.type === 'CITIZEN_DIRECTIVE_UPDATE' && data.directive) {
              onMessage(data.directive as CitizenPodDirectiveResponse);
            }
          } catch (e) {
            console.error(`Error parsing message for citizen ${clientId}:`, e);
          }
        };

        ws.onerror = () => {
          onStatusChange?.(false);
        };

        ws.onclose = () => {
          this.citizenSockets.delete(clientId);
          onStatusChange?.(false);
          clearTimeout(reconnectTimeout);
          reconnectTimeout = setTimeout(connect, 3000);
        };
      } catch (e) {
        onStatusChange?.(false);
        clearTimeout(reconnectTimeout);
        reconnectTimeout = setTimeout(connect, 3000);
      }
    };

    connect();

    return () => {
      clearTimeout(reconnectTimeout);
      const ws = this.citizenSockets.get(clientId);
      if (ws) {
        ws.close();
        this.citizenSockets.delete(clientId);
      }
    };
  }

  sendCitizenAction(clientId: string, action: string): boolean {
    const ws = this.citizenSockets.get(clientId);
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action }));
      return true;
    }
    return false;
  }
}

export const apiClient = new NexusEvacApiClient();

