import { create } from 'zustand';
import type { SSEEventEnvelope } from '../types/contracts';

export type SSEConnectionStatus = 'connected' | 'reconnecting' | 'disconnected';

const MAX_SEEN_EVENT_IDS = 1000;
const MAX_LIVE_FEED_EVENTS = 120;

export interface WarRoomState {
  sseStatus: SSEConnectionStatus;
  lastEventId: string | null;
  reconnectAttempt: number;
  seenEventIds: Set<string>;
  seenOrder: string[];
  liveFeed: SSEEventEnvelope[];
  setSseStatus: (status: SSEConnectionStatus, reconnectAttempt?: number) => void;
  recordEvent: (envelope: SSEEventEnvelope) => boolean;
  clearFeed: () => void;
}

export const useWarRoomStore = create<WarRoomState>((set, get) => ({
  sseStatus: 'disconnected',
  lastEventId: null,
  reconnectAttempt: 0,
  seenEventIds: new Set<string>(),
  seenOrder: [],
  liveFeed: [],

  setSseStatus: (sseStatus, reconnectAttempt = 0) => {
    set({ sseStatus, reconnectAttempt });
  },

  recordEvent: (envelope) => {
    const state = get();
    if (state.seenEventIds.has(envelope.event_id)) {
      return false;
    }

    const nextSeen = new Set(state.seenEventIds);
    const nextOrder = [...state.seenOrder, envelope.event_id];
    nextSeen.add(envelope.event_id);

    while (nextOrder.length > MAX_SEEN_EVENT_IDS) {
      const evicted = nextOrder.shift();
      if (evicted) {
        nextSeen.delete(evicted);
      }
    }

    const nextFeed = [envelope, ...state.liveFeed].slice(0, MAX_LIVE_FEED_EVENTS);

    set({
      seenEventIds: nextSeen,
      seenOrder: nextOrder,
      liveFeed: nextFeed,
      lastEventId: envelope.event_id,
    });

    return true;
  },

  clearFeed: () => {
    set({
      liveFeed: [],
      seenEventIds: new Set<string>(),
      seenOrder: [],
      lastEventId: null,
    });
  },
}));
