import type { QueryClient } from '@tanstack/react-query';
import { getApiBaseUrl } from '../api/client';
import { useAuthStore } from '../store/authStore';
import { useWarRoomStore } from '../store/warRoomStore';
import type { SSEEventEnvelope, SSEEventType } from '../types/contracts';

export function isMockMode(): boolean {
  return import.meta.env.VITE_USE_MOCKS === 'true';
}

const ALL_SSE_EVENT_TYPES: SSEEventType[] = [
  'incident.created',
  'incident.updated',
  'investigation.started',
  'agent.started',
  'agent.completed',
  'agent.failed',
  'evidence.discovered',
  'rca.generated',
  'remediation.proposed',
  'approval.requested',
  'approval.decided',
  'execution.started',
  'execution.completed',
  'recovery.verified',
  'communication.generated',
  'incident.resolved',
];

type MockListener = (envelope: SSEEventEnvelope) => void;
const mockListeners = new Set<MockListener>();

export function emitMockSseEvent(envelope: SSEEventEnvelope): void {
  for (const listener of mockListeners) {
    listener(envelope);
  }
}

export interface EventSourceLike {
  onopen: ((ev: Event) => void) | null;
  onerror: ((ev: Event) => void) | null;
  addEventListener: (type: string, listener: (ev: MessageEvent) => void) => void;
  close: () => void;
}

export interface SSEClientOptions {
  queryClient: QueryClient;
  incidentId?: string;
  eventSourceFactory?: (url: string) => EventSourceLike;
  mockMode?: boolean;
}

const BACKOFF_STEPS_MS = [1000, 2000, 4000, 8000, 15000];

export function invalidateQueriesForEvent(
  queryClient: QueryClient,
  envelope: SSEEventEnvelope,
): void {
  const id = envelope.incident_id;
  void queryClient.invalidateQueries({ queryKey: ['incidents'] });
  if (id) {
    void queryClient.invalidateQueries({ queryKey: ['incident', id] });
  }

  switch (envelope.event_type) {
    case 'incident.created':
    case 'incident.updated':
      if (id) void queryClient.invalidateQueries({ queryKey: ['incident-events', id] });
      break;
    case 'investigation.started':
    case 'agent.started':
    case 'agent.completed':
    case 'agent.failed':
      if (id) void queryClient.invalidateQueries({ queryKey: ['investigations', id] });
      break;
    case 'evidence.discovered':
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ['evidence', id] });
        void queryClient.invalidateQueries({ queryKey: ['investigations', id] });
      }
      break;
    case 'rca.generated':
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ['hypotheses', id] });
        void queryClient.invalidateQueries({ queryKey: ['investigations', id] });
      }
      break;
    case 'remediation.proposed':
    case 'approval.requested':
    case 'approval.decided':
      if (id) void queryClient.invalidateQueries({ queryKey: ['remediations', id] });
      break;
    case 'execution.started':
    case 'execution.completed':
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ['executions', id] });
        void queryClient.invalidateQueries({ queryKey: ['remediations', id] });
      }
      break;
    case 'recovery.verified':
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ['verifications', id] });
        void queryClient.invalidateQueries({ queryKey: ['remediations', id] });
      }
      break;
    case 'communication.generated':
      if (id) void queryClient.invalidateQueries({ queryKey: ['comms', id] });
      break;
    case 'incident.resolved':
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ['verifications', id] });
        void queryClient.invalidateQueries({ queryKey: ['audit', id] });
      }
      void queryClient.invalidateQueries({ queryKey: ['knowledge'] });
      break;
  }

  if (id) {
    void queryClient.invalidateQueries({ queryKey: ['audit', id] });
  }
  void queryClient.invalidateQueries({ queryKey: ['audit-global'] });
}

export class WarRoomSSEClient {
  private queryClient: QueryClient;
  private incidentId?: string;
  private eventSourceFactory: (url: string) => EventSourceLike;
  private mockMode: boolean;

  private source: EventSourceLike | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private mockUnsubscribe: (() => void) | null = null;
  private stopped = false;
  private attempt = 0;
  private hasConnectedOnce = false;
  private lastEventId: string | null = null;

  constructor(options: SSEClientOptions) {
    this.queryClient = options.queryClient;
    this.incidentId = options.incidentId;
    this.eventSourceFactory =
      options.eventSourceFactory ?? ((url: string) => new EventSource(url) as unknown as EventSourceLike);
    this.mockMode = options.mockMode ?? isMockMode();
  }

  start(): void {
    this.stopped = false;
    if (this.mockMode) {
      useWarRoomStore.getState().setSseStatus('connected', 0);
      const handler: MockListener = (envelope) => {
        if (this.incidentId && envelope.incident_id !== this.incidentId) {
          return;
        }
        this.handleEnvelope(envelope);
      };
      mockListeners.add(handler);
      this.mockUnsubscribe = () => {
        mockListeners.delete(handler);
      };
      return;
    }

    this.connect();
  }

  stop(): void {
    this.stopped = true;
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.source) {
      this.source.close();
      this.source = null;
    }
    if (this.mockUnsubscribe) {
      this.mockUnsubscribe();
      this.mockUnsubscribe = null;
    }
    useWarRoomStore.getState().setSseStatus('disconnected', 0);
  }

  getLastEventId(): string | null {
    return this.lastEventId;
  }

  private buildStreamUrl(): string {
    const base = getApiBaseUrl();
    const params = new URLSearchParams();
    const token = useAuthStore.getState().token;
    if (token) {
      params.set('token', token);
    }
    if (this.incidentId) {
      params.set('incident_id', this.incidentId);
    }
    if (this.lastEventId) {
      params.set('last_event_id', this.lastEventId);
    }
    const qs = params.toString();
    return `${base}/api/v1/stream/incidents${qs ? `?${qs}` : ''}`;
  }

  private connect(): void {
    if (this.stopped) return;
    if (this.source) {
      this.source.close();
      this.source = null;
    }

    const url = this.buildStreamUrl();
    const es = this.eventSourceFactory(url);
    this.source = es;

    es.onopen = () => {
      const wasReconnect = this.hasConnectedOnce || this.attempt > 0;
      this.hasConnectedOnce = true;
      this.attempt = 0;
      useWarRoomStore.getState().setSseStatus('connected', 0);

      if (wasReconnect) {
        if (this.incidentId) {
          void this.queryClient.invalidateQueries({ queryKey: ['incident', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['investigations', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['evidence', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['hypotheses', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['remediations', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['executions', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['verifications', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['comms', this.incidentId] });
          void this.queryClient.invalidateQueries({ queryKey: ['audit', this.incidentId] });
        } else {
          void this.queryClient.invalidateQueries({ queryKey: ['incidents'] });
        }
      }
    };

    es.onerror = () => {
      if (this.stopped) return;
      es.close();
      if (this.source === es) {
        this.source = null;
      }
      this.scheduleReconnect();
    };

    const onMessage = (event: MessageEvent) => {
      try {
        const envelope = JSON.parse(String(event.data)) as SSEEventEnvelope;
        if (event.lastEventId) {
          this.lastEventId = event.lastEventId;
        }
        this.handleEnvelope(envelope);
      } catch {
        // Ignore malformed SSE frames
      }
    };

    for (const eventType of ALL_SSE_EVENT_TYPES) {
      es.addEventListener(eventType, onMessage);
    }
    es.addEventListener('message', onMessage);
  }

  private scheduleReconnect(): void {
    if (this.stopped || this.reconnectTimer !== null) return;
    const delayMs = BACKOFF_STEPS_MS[Math.min(this.attempt, BACKOFF_STEPS_MS.length - 1)];
    this.attempt += 1;
    useWarRoomStore.getState().setSseStatus('reconnecting', this.attempt);

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delayMs);
  }

  private handleEnvelope(envelope: SSEEventEnvelope): void {
    if (!envelope?.event_id) return;
    this.lastEventId = envelope.event_id;
    const isNew = useWarRoomStore.getState().recordEvent(envelope);
    if (!isNew) {
      return;
    }
    invalidateQueriesForEvent(this.queryClient, envelope);
  }
}
