import { useEffect, useRef, useState } from 'react'
import type { Feature, FeatureCollection, Geometry } from 'geojson'
import * as maplibregl from 'maplibre-gl'
import type { Checkpoint, Heatmap, Plan, Route, Trip } from './api'
import { LEVELS, formatTime, formatWeather } from './format'
import { createHeatPainter } from './heat'
import Timeline from './Timeline'

type Props = {
  trip: Trip | null
  plan: Plan | null
  heatmap: Heatmap | null
  selectedId: string | null
  focused: number | null
  onSelect: (id: string) => void
  onFocus: (checkpoint: number | null) => void
}

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const LEVEL_COLOR = [
  'match', ['get', 'level'], ...LEVELS.flatMap((level, i) => [i, level.color]), '#888',
] as unknown as maplibregl.ExpressionSpecification
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }

export default function MapView({ trip, plan, heatmap, selectedId, focused, onSelect, onFocus }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<maplibregl.Map | null>(null)
  const painter = useRef<ReturnType<typeof createHeatPainter> | null>(null)
  const [hour, setHour] = useState(0)
  const [shownHeatmap, setShownHeatmap] = useState(heatmap)
  if (heatmap !== shownHeatmap) {
    setShownHeatmap(heatmap)
    setHour(0)
  }
  const callbacks = useRef({ onSelect, onFocus })
  useEffect(() => {
    callbacks.current = { onSelect, onFocus }
  })

  useEffect(() => {
    const instance = new maplibregl.Map({
      container: container.current!,
      style: STYLE,
      bounds: [-125, 24, -66, 50],
      attributionControl: false,
    })
    // Top left, because the forecast slider covers the bottom.
    instance.addControl(
      new maplibregl.AttributionControl({ compact: true, customAttribution: 'Weather by Open-Meteo.com' }),
      'top-left',
    )
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    instance.dragRotate.disable()
    instance.touchZoomRotate.disableRotation()
    instance.on('load', () => {
      addTripLayers(instance)
      for (const layer of ['route-hit', 'checkpoints']) {
        instance.on('mouseenter', layer, () => (instance.getCanvas().style.cursor = 'pointer'))
        instance.on('mouseleave', layer, () => (instance.getCanvas().style.cursor = ''))
      }
      instance.on('click', (event) => {
        const [hit] = instance.queryRenderedFeatures(event.point, { layers: ['checkpoints', 'route-hit'] })
        if (!hit) return
        callbacks.current.onSelect(hit.properties.route)
        if (hit.layer.id === 'checkpoints') callbacks.current.onFocus(hit.properties.index)
      })
      setMap(instance)
    })
    return () => {
      instance.remove()
      setMap(null)
    }
  }, [])

  // Routes, checkpoints and labels.
  useEffect(() => {
    if (!map) return
    const routes = plan?.routes ?? []
    setData(map, 'segments', routes.flatMap((route) => route.checkpoints.map((c) =>
      feature({ type: 'LineString', coordinates: c.line }, { route: route.id, level: c.level }),
    )))
    setData(map, 'checkpoints', routes.flatMap((route) => route.checkpoints.map((c, index) =>
      feature({ type: 'Point', coordinates: [c.lon, c.lat] }, { route: route.id, level: c.level, index }),
    )))
    if (!routes.length) return

    const bounds = new maplibregl.LngLatBounds()
    for (const route of routes) for (const c of route.checkpoints) for (const point of c.line) bounds.extend(point)
    map.fitBounds(bounds, { padding: { top: 50, left: 50, right: 50, bottom: 190 }, duration: 800 })

    const markers = routes.map((route) => {
      const element = document.createElement('button')
      element.className = 'route-label'
      element.textContent = route.id
      element.dataset.route = route.id
      element.setAttribute('aria-label', `Select Route ${route.id}`)
      element.addEventListener('click', (event) => {
        event.stopPropagation()
        callbacks.current.onSelect(route.id)
      })
      const spot = mostSeparate(route, routes)
      return new maplibregl.Marker({ element }).setLngLat([spot.lon, spot.lat]).addTo(map)
    })
    return () => markers.forEach((marker) => marker.remove())
  }, [map, plan])

  // The selected route is drawn at full strength, above the others.
  useEffect(() => {
    if (!map) return
    const isSelected = ['==', ['get', 'route'], selectedId ?? ''] as maplibregl.ExpressionSpecification
    const pick = (yes: number, no: number) => ['case', isSelected, yes, no] as maplibregl.ExpressionSpecification
    map.setFilter('route-selected-casing', isSelected)
    map.setFilter('route-selected', isSelected)
    // Small when zoomed out, so 10-mile checkpoints do not hide the route.
    map.setPaintProperty('checkpoints', 'circle-radius', ['interpolate', ['linear'], ['zoom'], 4, pick(2, 1), 7, pick(6, 3.5)])
    map.setPaintProperty('checkpoints', 'circle-opacity', pick(1, 0.75))
    map.setLayoutProperty('checkpoints', 'circle-sort-key', pick(1, 0))
    for (const label of map.getContainer().querySelectorAll<HTMLElement>('.route-label')) {
      label.setAttribute('aria-pressed', String(label.dataset.route === selectedId))
    }
  }, [map, plan, selectedId])

  useEffect(() => {
    const checkpoint = plan?.routes.find((route) => route.id === selectedId)?.checkpoints[focused ?? -1]
    if (!map || !checkpoint) return
    const popup = new maplibregl.Popup({ offset: 10, closeOnClick: false })
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(popupContent(checkpoint))
      .addTo(map)
    const clear = () => callbacks.current.onFocus(null)
    popup.on('close', clear)
    map.easeTo({ center: [checkpoint.lon, checkpoint.lat], zoom: Math.max(map.getZoom(), 6.5), duration: 600 })
    return () => {
      popup.off('close', clear)
      popup.remove()
    }
  }, [map, plan, selectedId, focused])

  useEffect(() => {
    if (!map || !heatmap) return
    const { north, south, east, west } = heatmap.bounds
    painter.current = createHeatPainter(heatmap)
    painter.current.paint(0)
    map.addSource('heat', {
      type: 'canvas',
      canvas: painter.current.canvas,
      coordinates: [[west, north], [east, north], [east, south], [west, south]],
      animate: false,
    })
    const firstLabel = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
    map.addLayer(
      { id: 'heat', type: 'raster', source: 'heat', paint: { 'raster-opacity': 0.6, 'raster-fade-duration': 0 } },
      firstLabel,
    )
    return () => {
      painter.current = null
      if (!map.getLayer('heat')) return
      map.removeLayer('heat')
      map.removeSource('heat')
    }
  }, [map, heatmap])

  useEffect(() => {
    if (!map || !painter.current) return
    painter.current.paint(hour)
    // Playing for an instant uploads the new pixels without redrawing the map forever.
    const source = map.getSource('heat') as maplibregl.CanvasSource
    source.play()
    source.pause()
    map.triggerRepaint()
  }, [map, hour])

  return (
    <div className="map-area">
      <div ref={container} className="map" />
      {trip && heatmap && <Timeline depart={trip.depart.getTime() / 1000} hour={hour} onHour={setHour} />}
    </div>
  )
}

function addTripLayers(map: maplibregl.Map) {
  map.addSource('segments', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })
  const layout = { 'line-cap': 'round', 'line-join': 'round' } as const
  const line = (id: string, paint: maplibregl.LineLayerSpecification['paint']) =>
    map.addLayer({ id, type: 'line', source: 'segments', layout, paint })
  line('route-casing', { 'line-color': '#fff', 'line-width': 6 })
  line('route', { 'line-color': LEVEL_COLOR, 'line-width': 3, 'line-opacity': 0.75 })
  line('route-selected-casing', { 'line-color': '#1d2126', 'line-width': 9 })
  line('route-selected', { 'line-color': LEVEL_COLOR, 'line-width': 5 })
  line('route-hit', { 'line-color': '#000', 'line-opacity': 0, 'line-width': 20 })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    paint: { 'circle-color': LEVEL_COLOR, 'circle-stroke-color': '#fff', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 5, 0, 7, 1.5] },
  })
}

function setData(map: maplibregl.Map, source: string, features: Feature[]) {
  ;(map.getSource(source) as maplibregl.GeoJSONSource).setData({ type: 'FeatureCollection', features })
}

const feature = (geometry: Geometry, properties: object): Feature => ({
  type: 'Feature',
  geometry,
  properties: { ...properties },
})

/** The checkpoint farthest from every other route, where a label is least ambiguous. */
function mostSeparate(route: Route, routes: Route[]): Checkpoint {
  const others = routes.filter((other) => other !== route).flatMap((other) => other.checkpoints)
  const gap = (c: Checkpoint) => Math.min(...others.map((o) => Math.hypot(o.lat - c.lat, o.lon - c.lon)))
  return route.checkpoints.reduce((best, c) => (gap(c) > gap(best) ? c : best))
}

function popupContent(checkpoint: Checkpoint) {
  const box = document.createElement('div')
  const title = document.createElement('b')
  title.textContent = `${LEVELS[checkpoint.level].name} risk${checkpoint.cause ? ` from ${checkpoint.cause}` : ''}`
  const lines = [
    `Arrive ${formatTime(checkpoint.eta)}, mile ${Math.round(checkpoint.mile).toLocaleString()}`,
    formatWeather(checkpoint.weather),
  ].map((text) => {
    const line = document.createElement('p')
    line.textContent = text
    return line
  })
  box.append(title, ...lines)
  return box
}
