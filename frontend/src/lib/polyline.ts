/** [longitude, latitude] — GeoJSON / MapLibre coordinate order. */
export type LngLat = [number, number]

/** Decode a Google encoded polyline (precision 5), as produced by the backend. */
export function decodePolyline(encoded: string): LngLat[] {
  const coords: LngLat[] = []
  let index = 0
  let lat = 0
  let lng = 0
  const next = (): number => {
    let result = 0
    let shift = 0
    let byte: number
    do {
      byte = encoded.charCodeAt(index++) - 63
      result |= (byte & 0x1f) << shift
      shift += 5
    } while (byte >= 0x20)
    return result & 1 ? ~(result >> 1) : result >> 1
  }
  while (index < encoded.length) {
    lat += next()
    lng += next()
    coords.push([lng / 1e5, lat / 1e5])
  }
  return coords
}
