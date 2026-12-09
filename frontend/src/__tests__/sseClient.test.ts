import { QueryClient } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { WarRoomSSEClient, type EventSourceLike } from '../sse/sseClient';
import { useAuthStore } from '../store/authStore';
import { useWarRoomStore } from '../store/warRoomStore';
import type { SSEEventEnvelope } from '../types/contracts';

class MockEventSource implements EventSourceLike {
  url: string;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  listeners: Record<string, Array<(ev: MessageEvent) => void>> = {};
  closed = false;

  constructor(url: string) {
    this.url = url;
  }

  addEventListener(type: string, listener: (ev: MessageEvent) => void): void {
    if (!this.listeners[type]) {
      this.listeners[type] = [];
    }
    this.listeners[type].push(listener);
  }

  close(): void {
    this.closed = true;
  }

  emitOpen(): void {
    this.onopen?.(new Event('open'));
  }

  emitError(): void {
    this.onerror?.(new Event('error'));
  }

  emitFrame(envelope: SSEEventEnvelope): void {
    const msg = new MessageEvent(envelope.event_type, {
      data: JSON.stringify(envelope),
      lastEventId: envelope.event_id,
    });
    for (const cb of this.listeners[envelope.event_type] ?? []) {
      cb(msg);
    }
  }
}

describe('WarRoomSSEClient', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    useWarRoomStore.getState().clearFeed();
    useWarRoomStore.getState().setSseStatus('disconnected', 0);
    useAuthStore.getState().setAuth('jwt-test-token', {
      id: 'u1',
      email: 'approver@warroom.local',
      full_name: 'Approver',
      role: 'approver',
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    useAuthStore.getState().clearAuth();
  });

  it('deduplicates frames by event_id and updates lastEventId', () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries');
    const created: MockEventSource[] = [];

    const client = new WarRoomSSEClient({
      queryClient,
      incidentId: 'inc-1',
      mockMode: false,
      eventSourceFactory: (url) => {
        const es = new MockEventSource(url);
        created.push(es);
        return es;
      },
    });

    client.start();
    expect(created).toHaveLength(1);
    expect(created[0].url).toContain('token=jwt-test-token');
    expect(created[0].url).toContain('incident_id=inc-1');

    created[0].emitOpen();
    expect(useWarRoomStore.getState().sseStatus).toBe('connected');

    const envelope: SSEEventEnvelope = {
      event_id: 'inc-1:1',
      event_type: 'agent.completed',
      incident_id: 'inc-1',
      sequence_no: 1,
      timestamp: new Date().toISOString(),
      actor: 'monitoring_agent',
      payload: { agent_name: 'monitoring_agent' },
    };

    created[0].emitFrame(envelope);
    created[0].emitFrame(envelope); // duplicate

    expect(useWarRoomStore.getState().liveFeed).toHaveLength(1);
    expect(client.getLastEventId()).toBe('inc-1:1');
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['investigations', 'inc-1'] });

    client.stop();
  });

  it('transitions to reconnecting on error and sends last_event_id on reconnect', () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries');
    const created: MockEventSource[] = [];

    const client = new WarRoomSSEClient({
      queryClient,
      incidentId: 'inc-42',
      mockMode: false,
      eventSourceFactory: (url) => {
        const es = new MockEventSource(url);
        created.push(es);
        return es;
      },
    });

    client.start();
    created[0].emitOpen();

    created[0].emitFrame({
      event_id: 'inc-42:7',
      event_type: 'evidence.discovered',
      incident_id: 'inc-42',
      sequence_no: 7,
      timestamp: new Date().toISOString(),
      actor: 'log_analysis_agent',
      payload: {},
    });

    created[0].emitError();
    expect(created[0].closed).toBe(true);
    expect(useWarRoomStore.getState().sseStatus).toBe('reconnecting');
    expect(useWarRoomStore.getState().reconnectAttempt).toBe(1);

    vi.advanceTimersByTime(1000);
    expect(created).toHaveLength(2);
    expect(created[1].url).toContain('last_event_id=inc-42%3A7');

    created[1].emitOpen();
    expect(useWarRoomStore.getState().sseStatus).toBe('connected');
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['incident', 'inc-42'] });

    client.stop();
  });
});
