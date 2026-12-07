import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type { Trip, TripCreate } from './types'

export const queryKeys = {
  places: (query: string) => ['places', query] as const,
  trip: (id: string) => ['trip', id] as const,
  heatmap: (id: string) => ['heatmap', id] as const,
}

export function usePlaceSearch(query: string) {
  const q = query.trim()
  return useQuery({
    queryKey: queryKeys.places(q.toLowerCase()),
    queryFn: ({ signal }) => api.searchPlaces(q, signal),
    enabled: q.length >= 2,
    staleTime: 10 * 60_000,
    placeholderData: keepPreviousData,
  })
}

export function usePlanTrip() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: TripCreate) => api.planTrip(body),
    onSuccess: (trip: Trip) => queryClient.setQueryData(queryKeys.trip(trip.id), trip),
  })
}

/** Trips are immutable snapshots, so they never need refetching. */
export function useTrip(id: string | null) {
  return useQuery({
    queryKey: queryKeys.trip(id ?? ''),
    queryFn: ({ signal }) => api.getTrip(id!, signal),
    enabled: id !== null,
    staleTime: Infinity,
    retry: (count, error) => count < 2 && !('status' in error && error.status === 404),
  })
}

/** The corridor heatmap; fetched after the routes so they appear first. Immutable per trip. */
export function useHeatmap(tripId: string | null) {
  return useQuery({
    queryKey: queryKeys.heatmap(tripId ?? ''),
    queryFn: ({ signal }) => api.getHeatmap(tripId!, signal),
    enabled: tripId !== null,
    staleTime: Infinity,
  })
}
