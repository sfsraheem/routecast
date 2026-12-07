import { create } from 'zustand'

/**
 * The heatmap's time slider (hours after departure) and playback. Like the
 * selection store, the hour is tagged with its trip so a new trip starts at T+0
 * without any reset effect.
 */
interface TimelineState {
  tripId: string | null
  hour: number
  playing: boolean
  showHeatmap: boolean
  setHour: (tripId: string, hour: number) => void
  /** One playback step; playback stops on reaching ``maxHour``. */
  advance: (tripId: string, maxHour: number) => void
  setPlaying: (playing: boolean) => void
  setShowHeatmap: (show: boolean) => void
}

export const useTimelineStore = create<TimelineState>((set) => ({
  tripId: null,
  hour: 0,
  playing: false,
  showHeatmap: true,
  setHour: (tripId, hour) => set({ tripId, hour }),
  advance: (tripId, maxHour) =>
    set((s) => {
      const current = s.tripId === tripId ? s.hour : 0
      const hour = Math.min(current + 1, maxHour)
      return { tripId, hour, playing: hour < maxHour }
    }),
  setPlaying: (playing) => set({ playing }),
  setShowHeatmap: (showHeatmap) => set({ showHeatmap }),
}))

export interface Timeline {
  hour: number
  playing: boolean
  showHeatmap: boolean
  setHour: (hour: number) => void
  advance: (maxHour: number) => void
  setPlaying: (playing: boolean) => void
  setShowHeatmap: (show: boolean) => void
}

export function useTimeline(tripId: string | null): Timeline | null {
  const state = useTimelineStore()
  if (!tripId) return null
  const current = state.tripId === tripId
  return {
    hour: current ? state.hour : 0,
    playing: current && state.playing,
    showHeatmap: state.showHeatmap,
    setHour: (hour) => state.setHour(tripId, hour),
    advance: (maxHour) => state.advance(tripId, maxHour),
    setPlaying: (playing) => {
      if (!current) state.setHour(tripId, 0)
      state.setPlaying(playing)
    },
    setShowHeatmap: state.setShowHeatmap,
  }
}
