import 'maplibre-gl/dist/maplibre-gl.css'
import '../../lib/maplibre'

import type { FeatureCollection, Point } from 'geojson'
import type { ExpressionSpecification, FilterSpecification } from 'maplibre-gl'
import { useEffect, useMemo, useRef, useState } from 'react'
import Map, {
  Layer,
  type MapLayerMouseEvent,
  type MapRef,
  Marker,
  NavigationControl,
  Popup,
  ScaleControl,
  Source,
} from 'react-map-gl/maplibre'

import type { Trip } from '../../api/types'
import {
  type Bounds,
  boundsOf,
  checkpointPoints,
  type CheckpointProps,
  type RouteGeometry,
  type TruckProps,
  riskSegments,
  routeLabels,
} from '../../lib/geo'
import { heatmapColor, heatmapOpacity, type HeatmapProps, heatmapRadius } from '../../lib/heatmap'
import { usePrefersReducedMotion } from '../../lib/hooks'
import { RISK_COLOR_EXPRESSION } from '../../lib/risk'
import type { TripSelection } from '../../store/selection'
import { CheckpointDetails } from '../routes/CheckpointDetails'

// Free vector basemap, no API key (docs/PLAN.md D4).
const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const CONTINENTAL_US = { longitude: -96, latitude: 39, zoom: 3.4 }
const EMPTY: FeatureCollection<Point, CheckpointProps> = { type: 'FeatureCollection', features: [] }
const INTERACTIVE_LAYERS = ['checkpoints', 'route-labels', 'route-hit']

export interface HeatmapOverlay {
  data: FeatureCollection<Point, HeatmapProps>
  spacingDeg: number
  hour: number
  visible: boolean
}

interface Props {
  trip: Trip | null
  geometries: RouteGeometry[]
  selection: TripSelection | null
  heatmap: HeatmapOverlay | null
  trucks: FeatureCollection<Point, TruckProps> | null
}

export default function TripMap({ trip, geometries, selection, heatmap, trucks }: Props) {
  const mapRef = useRef<MapRef>(null)
  const [loaded, setLoaded] = useState(false)
  const [hovering, setHovering] = useState(false)
  const reducedMotion = usePrefersReducedMotion()

  const segments = useMemo(() => riskSegments(geometries), [geometries])
  const labels = useMemo(() => routeLabels(geometries), [geometries])
  const bounds = useMemo(() => boundsOf(geometries.map((g) => g.coords)), [geometries])

  const selectedRoute = trip?.routes.find((r) => r.id === selection?.routeId) ?? null
  const checkpoints = useMemo(
    () => (selectedRoute ? checkpointPoints(selectedRoute) : EMPTY),
    [selectedRoute],
  )
  const selectedCheckpoint =
    selectedRoute?.checkpoints.find((cp) => cp.index === selection?.checkpointIndex) ?? null

  // Frame each newly opened trip.
  useEffect(() => {
    if (loaded && bounds) fitTo(mapRef.current, bounds, reducedMotion ? 0 : 900)
    // Re-frame for a new trip only, not when the motion preference changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, bounds])

  // Fly to a checkpoint picked from the table.
  const focusToken = selection?.focusToken ?? 0
  useEffect(() => {
    if (!focusToken || !selectedCheckpoint) return
    const map = mapRef.current
    map?.easeTo({
      center: [selectedCheckpoint.lng, selectedCheckpoint.lat],
      zoom: Math.max(map.getZoom(), 7),
      duration: reducedMotion ? 0 : 700,
    })
    // Only the token should trigger a flight, not every selection change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusToken])

  const isSelected: ExpressionSpecification = ['==', ['get', 'routeId'], selection?.routeId ?? '']
  const onlySelected = isSelected as FilterSpecification
  const notSelected = ['!', isSelected] as FilterSpecification

  const onClick = (event: MapLayerMouseEvent) => {
    const feature = event.features?.[0]
    if (!selection) return
    if (!feature) {
      selection.clearCheckpoint()
      return
    }
    const props = feature.properties as { routeId: string; index?: number }
    if (feature.layer.id === 'checkpoints' && props.index !== undefined) {
      selection.selectCheckpoint(props.routeId, props.index)
    } else {
      selection.selectRoute(props.routeId)
    }
  }

  return (
    <Map
      ref={mapRef}
      initialViewState={CONTINENTAL_US}
      mapStyle={BASEMAP_STYLE}
      onLoad={() => setLoaded(true)}
      onClick={onClick}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
      interactiveLayerIds={trip ? INTERACTIVE_LAYERS : []}
      cursor={hovering ? 'pointer' : 'grab'}
      attributionControl={{ compact: true }}
      style={{ position: 'absolute', inset: 0 }}
    >
      <NavigationControl position="top-right" showCompass={false} />
      <ScaleControl position="top-right" unit="imperial" />

      <Source id="segments" type="geojson" data={segments}>
        {/* Unselected routes underneath, thinner and faded. */}
        <Layer
          id="route-casing-dim"
          type="line"
          filter={notSelected}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{ 'line-color': '#ffffff', 'line-width': 6, 'line-opacity': 0.9 }}
        />
        <Layer
          id="route-risk-dim"
          type="line"
          filter={notSelected}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{ 'line-color': RISK_COLOR_EXPRESSION, 'line-width': 3, 'line-opacity': 0.55 }}
        />
        {/* Selected route on top. */}
        <Layer
          id="route-casing"
          type="line"
          filter={onlySelected}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{ 'line-color': '#0f172a', 'line-width': 10, 'line-opacity': 0.85 }}
        />
        <Layer
          id="route-risk"
          type="line"
          filter={onlySelected}
          layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          paint={{ 'line-color': RISK_COLOR_EXPRESSION, 'line-width': 6 }}
        />
        {/* Invisible, wide hit area so routes are easy to click. */}
        <Layer id="route-hit" type="line" paint={{ 'line-width': 18, 'line-opacity': 0 }} />
      </Source>

      {heatmap && (
        <Source id="heatmap" type="geojson" data={heatmap.data}>
          {/* Declared after the routes (so its anchor exists) but drawn beneath them.
              Only the paint expressions change as the slider moves. */}
          <Layer
            id="heatmap"
            type="circle"
            beforeId="route-casing-dim"
            layout={{ visibility: heatmap.visible ? 'visible' : 'none' }}
            paint={{
              'circle-radius': heatmapRadius(heatmap.spacingDeg),
              'circle-color': heatmapColor(heatmap.hour),
              'circle-opacity': heatmapOpacity(heatmap.hour),
              'circle-blur': 1,
              'circle-opacity-transition': { duration: reducedMotion ? 0 : 250 },
              'circle-color-transition': { duration: reducedMotion ? 0 : 250 },
            }}
          />
        </Source>
      )}

      <Source id="checkpoints" type="geojson" data={checkpoints}>
        <Layer
          id="checkpoints"
          type="circle"
          paint={{
            'circle-radius': [
              'case',
              ['==', ['get', 'index'], selection?.checkpointIndex ?? -1],
              8,
              4.5,
            ],
            'circle-color': RISK_COLOR_EXPRESSION,
            'circle-stroke-color': '#ffffff',
            'circle-stroke-width': 2,
          }}
        />
      </Source>

      {trucks && (
        <Source id="trucks" type="geojson" data={trucks}>
          <Layer
            id="trucks"
            type="circle"
            paint={{
              'circle-radius': 11,
              'circle-color': '#f59e0b',
              'circle-stroke-color': '#0f172a',
              'circle-stroke-width': ['case', isSelected, 3, 1.5],
              'circle-opacity': ['match', ['get', 'status'], 'arrived', 0.55, 1],
            }}
          />
          <Layer
            id="truck-labels"
            type="symbol"
            layout={{
              'text-field': ['get', 'routeId'],
              'text-font': ['Noto Sans Bold'],
              'text-size': 12,
              'text-allow-overlap': true,
              'icon-allow-overlap': true,
            }}
            paint={{ 'text-color': '#0f172a' }}
          />
        </Source>
      )}

      <Source id="route-labels" type="geojson" data={labels}>
        <Layer
          id="route-labels"
          type="symbol"
          layout={{
            'text-field': ['get', 'routeId'],
            'text-font': ['Noto Sans Bold'],
            'text-size': 13,
            'text-allow-overlap': true,
          }}
          paint={{
            'text-color': '#ffffff',
            'text-halo-color': ['case', isSelected, '#2563eb', '#334155'],
            'text-halo-width': 6,
          }}
        />
      </Source>

      {trip && (
        <>
          <Endpoint lng={trip.request.origin.lng} lat={trip.request.origin.lat} kind="origin" />
          <Endpoint
            lng={trip.request.destination.lng}
            lat={trip.request.destination.lat}
            kind="destination"
          />
        </>
      )}

      {selectedRoute && selectedCheckpoint && selection && (
        <Popup
          longitude={selectedCheckpoint.lng}
          latitude={selectedCheckpoint.lat}
          anchor="bottom"
          offset={12}
          maxWidth="300px"
          closeOnClick={false}
          onClose={selection.clearCheckpoint}
        >
          <CheckpointDetails checkpoint={selectedCheckpoint} routeLabel={selectedRoute.label} />
        </Popup>
      )}
    </Map>
  )
}

function Endpoint({
  lng,
  lat,
  kind,
}: {
  lng: number
  lat: number
  kind: 'origin' | 'destination'
}) {
  return (
    <Marker longitude={lng} latitude={lat} anchor="center">
      <span
        className={`block size-4 rounded-full border-[3px] border-white shadow-md ${
          kind === 'origin' ? 'bg-emerald-700' : 'bg-slate-900'
        }`}
        role="img"
        title={kind === 'origin' ? 'Start' : 'Destination'}
        aria-label={kind === 'origin' ? 'Start' : 'Destination'}
      />
    </Marker>
  )
}

function fitTo(map: MapRef | null, bounds: Bounds, duration: number) {
  if (!map) return
  const narrow = map.getContainer().clientWidth < 640
  map.fitBounds(bounds, { padding: narrow ? 32 : 72, duration, maxZoom: 10 })
}
