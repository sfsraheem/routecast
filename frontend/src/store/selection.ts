import { create } from 'zustand'

import type { Trip } from '../api/types'

/**
 * What the user is looking at, shared by the sidebar and the map. Server data
 * lives in TanStack Query; this store only holds the selection.
 *
 * The selection is tagged with its trip id: when a different trip is shown it
 * simply doesn't apply and we fall back to the recommended route, so nothing has
 * to be "reset" in an effect.
 */
interface SelectionState {
  tripId: string | null
  routeId: string | null
  checkpointIndex: number | null
  /** Bumped when the map should fly to the selected checkpoint (e.g. a table click). */
  focusToken: number
  selectRoute: (tripId: string, routeId: string) => void
  selectCheckpoint: (tripId: string, routeId: string, index: number, focus?: boolean) => void
  clearCheckpoint: () => void
}

export const useSelectionStore = create<SelectionState>((set) => ({
  tripId: null,
  routeId: null,
  checkpointIndex: null,
  focusToken: 0,
  selectRoute: (tripId, routeId) =>
    set((s) =>
      s.tripId === tripId && s.routeId === routeId ? s : { tripId, routeId, checkpointIndex: null },
    ),
  selectCheckpoint: (tripId, routeId, index, focus = false) =>
    set((s) => ({
      tripId,
      routeId,
      checkpointIndex: index,
      focusToken: focus ? s.focusToken + 1 : s.focusToken,
    })),
  clearCheckpoint: () => set({ checkpointIndex: null }),
}))

export interface TripSelection {
  routeId: string
  checkpointIndex: number | null
  focusToken: number
  selectRoute: (routeId: string) => void
  selectCheckpoint: (routeId: string, index: number, focus?: boolean) => void
  clearCheckpoint: () => void
}

export function useTripSelection(trip: Trip | null): TripSelection | null {
  const state = useSelectionStore()
  if (!trip) return null
  const current = state.tripId === trip.id
  return {
    routeId: (current && state.routeId) || trip.recommended_route_id,
    checkpointIndex: current ? state.checkpointIndex : null,
    focusToken: state.focusToken,
    selectRoute: (routeId) => state.selectRoute(trip.id, routeId),
    selectCheckpoint: (routeId, index, focus) =>
      state.selectCheckpoint(trip.id, routeId, index, focus),
    clearCheckpoint: state.clearCheckpoint,
  }
}
