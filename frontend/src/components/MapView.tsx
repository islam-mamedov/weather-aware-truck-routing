import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  ScaleControl,
  setWorkerUrl,
  type CanvasSource,
  type ExpressionSpecification,
  type GeoJSONSource,
  type MapMouseEvent,
  type PointLike,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { FeatureCollection } from 'geojson'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useRef, useState } from 'react'
import type { Checkpoint, Plan } from '../api/types'
import { formatFullTime, formatRate, formatWind } from '../lib/format'
import {
  approach,
  fieldCorners,
  paint,
  snapshotAt,
  type HeatField,
  type HeatSnapshot,
} from '../lib/heatField'
import {
  checkpointFeatures,
  labelAnchor,
  planBounds,
  stretchFeatures,
  type CheckpointProperties,
} from '../lib/mapData'
import { LEVEL_COLOR, LEVEL_LABEL, levelKey, routeLetter, routeName } from '../lib/risk'

// The bundler moves the library's worker file, so tell the library where it went.
setWorkerUrl(workerUrl)

const BASE_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const UNITED_STATES = { center: [-98.5, 39.5] as [number, number], zoom: 3.3 }
const ATTRIBUTION = [
  'Routes © <a href="https://www.tomtom.com/" target="_blank" rel="noreferrer">TomTom</a>',
  '<a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Weather data by Open-Meteo.com</a>',
]

const STRETCHES = 'stretches'
const CHECKPOINTS = 'checkpoints'
const FOCUS = 'focus'
const HEAT = 'heat'
/** The heatmap goes under every route layer, so the routes stay crisp on top. */
const LOWEST_ROUTE_LAYER = 'routes-other-casing'
const HEAT_OPACITY = 0.7
/** How quickly one hour's picture blends into the next; most of the way in this long. */
const HEAT_BLEND_MS = 90

/** The heatmap being shown: its canvas, and the scores on it right now. */
type HeatPicture = {
  field: HeatField
  canvas: HTMLCanvasElement
  context: CanvasRenderingContext2D
  image: ImageData
  shown: HeatSnapshot
}
const ROUTE_HIT_LAYER = 'routes-hit'
const CHECKPOINT_LAYERS = ['checkpoints-selected', 'checkpoints-other']
/** Layers whose filter follows the selected route: [layer id, show the selected route?]. */
const SELECTION_LAYERS: [string, boolean][] = [
  ['routes-other-casing', false],
  ['routes-other-line', false],
  ['routes-selected-casing', true],
  ['routes-selected-line', true],
  ['checkpoints-other', false],
  ['checkpoints-selected', true],
]
const CLICK_REACH_PX = 7
/** Room around the routes when framing them: the left clears the legend, the bottom the hour slider. */
const FIT_PADDING = { top: 80, bottom: 190, left: 150, right: 70 }
/**
 * On a narrow screen the legend and the slider sit below the map, so the room
 * can be tighter. This is the stylesheet's own narrow-screen rule (index.css);
 * the two must stay the same.
 */
const NARROW_SCREEN = '(max-width: 860px)'
const NARROW_FIT_PADDING = { top: 60, bottom: 40, left: 40, right: 40 }
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }

const LEVEL_PAINT: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  'low',
  LEVEL_COLOR.low,
  'moderate',
  LEVEL_COLOR.moderate,
  'high',
  LEVEL_COLOR.high,
  'severe',
  LEVEL_COLOR.severe,
  'no_travel',
  LEVEL_COLOR.no_travel,
  LEVEL_COLOR.no_forecast,
]

type Props = {
  plan: Plan | null
  selectedRouteId: string | null
  /** Index of the checkpoint to point at, on the selected route. */
  focused: number | null
  /** The area weather to shade, and for which hour after departure; null for none. */
  heat?: { field: HeatField; hour: number } | null
  /** Where the truck is at the chosen hour, as [longitude, latitude], with a short label. */
  truck?: { position: [number, number]; label: string } | null
  onSelectRoute: (routeId: string) => void
  onFocusCheckpoint: (routeId: string, index: number | null) => void
}

function addLayers(map: MapLibreMap) {
  map.addSource(STRETCHES, { type: 'geojson', data: EMPTY })
  map.addSource(CHECKPOINTS, { type: 'geojson', data: EMPTY })
  map.addSource(FOCUS, { type: 'geojson', data: EMPTY })

  const round = { 'line-cap': 'round', 'line-join': 'round' } as const
  // Routes that are not selected: thinner, with a grey outline.
  map.addLayer({
    id: 'routes-other-casing',
    type: 'line',
    source: STRETCHES,
    layout: round,
    paint: { 'line-color': '#6f7986', 'line-width': 5.5 },
  })
  map.addLayer({
    id: 'routes-other-line',
    type: 'line',
    source: STRETCHES,
    layout: round,
    paint: { 'line-color': LEVEL_PAINT, 'line-width': 3.5 },
  })
  // The selected route: wider, with a dark outline that also keeps the pale
  // colours readable on a pale map.
  map.addLayer({
    id: 'routes-selected-casing',
    type: 'line',
    source: STRETCHES,
    layout: round,
    paint: { 'line-color': '#1c2430', 'line-width': 10 },
  })
  map.addLayer({
    id: 'routes-selected-line',
    type: 'line',
    source: STRETCHES,
    layout: round,
    paint: { 'line-color': LEVEL_PAINT, 'line-width': 6 },
  })
  // Invisible and wide, so a route is easy to click or tap.
  map.addLayer({
    id: ROUTE_HIT_LAYER,
    type: 'line',
    source: STRETCHES,
    paint: { 'line-color': '#000000', 'line-opacity': 0, 'line-width': 22 },
  })
  map.addLayer({
    id: 'checkpoints-other',
    type: 'circle',
    source: CHECKPOINTS,
    paint: {
      'circle-radius': 4,
      'circle-color': LEVEL_PAINT,
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 1.5,
    },
  })
  map.addLayer({
    id: 'checkpoints-selected',
    type: 'circle',
    source: CHECKPOINTS,
    paint: {
      'circle-radius': 6,
      'circle-color': LEVEL_PAINT,
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2,
    },
  })
  map.addLayer({
    id: 'checkpoint-focus',
    type: 'circle',
    source: FOCUS,
    paint: {
      'circle-radius': 11,
      'circle-color': 'rgba(0, 0, 0, 0)',
      'circle-stroke-color': '#1c2430',
      'circle-stroke-width': 2.5,
    },
  })
}

function applySelection(map: MapLibreMap, selectedRouteId: string | null) {
  const id = selectedRouteId ?? ''
  for (const [layer, isSelectedLayer] of SELECTION_LAYERS) {
    map.setFilter(layer, [isSelectedLayer ? '==' : '!=', ['get', 'routeId'], id])
  }
}

function element(tag: string, className: string, text?: string): HTMLElement {
  const node = document.createElement(tag)
  node.className = className
  if (text !== undefined) node.textContent = text
  return node
}

/** The popup for one checkpoint. Built from text nodes, so nothing is read as HTML. */
function checkpointPopup(title: string, checkpoint: Checkpoint): HTMLElement {
  const box = element('div', 'cp-popup')
  box.append(element('p', 'cp-popup-title', title))
  box.append(element('p', 'cp-popup-time', `Arrive ${formatFullTime(checkpoint.eta)}`))

  const level = levelKey(checkpoint.risk?.level ?? null)
  const risk = element('p', 'cp-popup-risk')
  const mark = element('span', 'chip-mark')
  mark.style.background = LEVEL_COLOR[level]
  risk.append(mark, `${LEVEL_LABEL[level]} risk`)
  box.append(risk)

  const { weather, risk: assessed } = checkpoint
  if (!weather || !assessed) {
    box.append(element('p', 'cp-popup-note', 'No forecast for this hour yet.'))
    return box
  }
  const rows: [string, string, string][] = [
    ['Gusts', formatWind(weather.wind_gust_mph), LEVEL_LABEL[assessed.wind]],
    ['Rain', formatRate(weather.rain_in_per_hr), LEVEL_LABEL[assessed.rain]],
    ['Snow', formatRate(weather.snow_in_per_hr), LEVEL_LABEL[assessed.snow]],
  ]
  const list = element('dl', 'cp-popup-rows')
  for (const [name, value, rating] of rows) {
    list.append(element('dt', '', name), element('dd', '', `${value} · ${rating}`))
  }
  if (weather.wind_speed_mph !== null) {
    // Risk is rated on gusts; the steady wind is shown for information only.
    const steady = `${formatWind(weather.wind_speed_mph)} · not rated`
    list.append(element('dt', '', 'Steady wind'), element('dd', '', steady))
  }
  box.append(list)
  if (assessed.raised_by_load) {
    box.append(element('p', 'cp-popup-note', 'Wind risk is raised for this load weight.'))
  }
  return box
}

function hasWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function pill(className: string, text: string): HTMLElement {
  return element('div', className, text)
}

export default function MapView({
  plan,
  selectedRouteId,
  focused,
  heat = null,
  truck = null,
  onSelectRoute,
  onFocusCheckpoint,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibreMap | null>(null)
  // Without WebGL there is no map, but the rest of the page still works.
  const [failed] = useState(() => !hasWebGL())

  // Event handlers are attached once; they read the newest props from here.
  const latest = useRef({ plan, selectedRouteId, focused, onSelectRoute, onFocusCheckpoint })
  useEffect(() => {
    latest.current = { plan, selectedRouteId, focused, onSelectRoute, onFocusCheckpoint }
  })

  // Create the map once.
  useEffect(() => {
    const container = containerRef.current
    if (!container || failed) return
    const instance = new MapLibreMap({
      container,
      style: BASE_STYLE,
      ...UNITED_STATES,
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
    })
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new AttributionControl({ compact: true, customAttribution: ATTRIBUTION }))
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    instance.addControl(new ScaleControl({ unit: 'imperial' }), 'bottom-left')

    const hover = new Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 12,
      className: 'cp-popup-frame cp-popup-frame--hover',
    })
    let hovered = ''

    const box = (event: MapMouseEvent, reach: number): [PointLike, PointLike] => [
      [event.point.x - reach, event.point.y - reach],
      [event.point.x + reach, event.point.y + reach],
    ]
    const checkpointAt = (event: MapMouseEvent): CheckpointProperties | undefined => {
      const hits = instance.queryRenderedFeatures(box(event, CLICK_REACH_PX), {
        layers: CHECKPOINT_LAYERS,
      })
      return hits[0]?.properties as CheckpointProperties | undefined
    }
    const routesAt = (event: MapMouseEvent): string[] =>
      instance
        .queryRenderedFeatures(box(event, CLICK_REACH_PX), { layers: [ROUTE_HIT_LAYER] })
        .map((feature) => String(feature.properties.routeId))

    instance.on('load', () => {
      addLayers(instance)

      instance.on('click', (event) => {
        const { selectedRouteId: selected, focused: current } = latest.current
        const hit = checkpointAt(event)
        if (hit) {
          const same = hit.routeId === selected && hit.index === current
          latest.current.onFocusCheckpoint(hit.routeId, same ? null : hit.index)
          return
        }
        const routes = routesAt(event)
        // On road that several routes share, a click keeps the current choice.
        if (routes.length > 0 && !routes.includes(selected ?? '')) {
          latest.current.onSelectRoute(routes[0])
        }
      })

      instance.on('mousemove', (event) => {
        const { plan: shown, selectedRouteId: selected, focused: current } = latest.current
        const hit = shown ? checkpointAt(event) : undefined
        const overRoute = hit !== undefined || (shown !== null && routesAt(event).length > 0)
        instance.getCanvas().style.cursor = overRoute ? 'pointer' : ''

        const route = hit && shown?.routes.find((candidate) => candidate.id === hit.routeId)
        const checkpoint = route?.checkpoints[hit!.index]
        const isFocused = hit?.routeId === selected && hit?.index === current
        if (!shown || !hit || !checkpoint || isFocused) {
          hovered = ''
          hover.remove()
          return
        }
        const key = `${hit.routeId}:${hit.index}`
        if (key === hovered) return
        hovered = key
        const title = `${routeName(shown.routes, hit.routeId)} · mile ${checkpoint.mile.toFixed(0)}`
        hover
          .setLngLat([checkpoint.lon, checkpoint.lat])
          .setDOMContent(checkpointPopup(title, checkpoint))
          .addTo(instance)
      })
      instance.on('mouseout', () => {
        hovered = ''
        hover.remove()
      })

      setMap(instance)
    })

    return () => {
      instance.remove()
      setMap(null)
    }
  }, [failed])

  // Draw the plan, and frame it.
  useEffect(() => {
    if (!map) return
    const stretches = map.getSource<GeoJSONSource>(STRETCHES)
    const checkpoints = map.getSource<GeoJSONSource>(CHECKPOINTS)
    if (!plan) {
      stretches?.setData(EMPTY)
      checkpoints?.setData(EMPTY)
      return
    }
    stretches?.setData(stretchFeatures(plan))
    checkpoints?.setData(checkpointFeatures(plan))

    const [west, south, east, north] = planBounds(plan)
    if (Number.isFinite(west)) {
      map.fitBounds(
        [
          [west, south],
          [east, north],
        ],
        {
          padding: window.matchMedia(NARROW_SCREEN).matches ? NARROW_FIT_PADDING : FIT_PADDING,
          maxZoom: 13,
          duration: 700,
        },
      )
    }
  }, [map, plan])

  useEffect(() => {
    if (map) applySelection(map, selectedRouteId)
  }, [map, selectedRouteId])

  // Start, end and route-name labels.
  useEffect(() => {
    if (!map || !plan || plan.routes.length === 0) return
    const first = plan.routes[0].checkpoints[0]
    const last = plan.routes[0].checkpoints.at(-1)
    const markers: Marker[] = []
    if (first) {
      markers.push(
        new Marker({
          element: pill('map-pin', 'Start'),
          anchor: 'bottom',
          offset: [0, -10],
        }).setLngLat([first.lon, first.lat]),
      )
    }
    if (last) {
      markers.push(
        new Marker({
          element: pill('map-pin map-pin--end', 'End'),
          anchor: 'bottom',
          offset: [0, -10],
        }).setLngLat([last.lon, last.lat]),
      )
    }
    plan.routes.forEach((route, index) => {
      const others = plan.routes.filter((other) => other !== route)
      const anchor = labelAnchor(route, others)
      if (!anchor) return
      const badge = document.createElement('button')
      badge.type = 'button'
      badge.className = route.id === selectedRouteId ? 'map-route is-selected' : 'map-route'
      badge.textContent = routeLetter(index)
      badge.setAttribute('aria-label', `Show ${routeName(plan.routes, route.id)}`)
      badge.setAttribute('aria-pressed', String(route.id === selectedRouteId))
      badge.addEventListener('click', (event) => {
        event.stopPropagation()
        latest.current.onSelectRoute(route.id)
      })
      markers.push(
        new Marker({ element: badge, anchor: 'bottom', offset: [0, -12] }).setLngLat(anchor),
      )
    })
    for (const marker of markers) marker.addTo(map)
    return () => {
      for (const marker of markers) marker.remove()
    }
  }, [map, plan, selectedRouteId])

  // Shade the area around the routes with the weather risk for the chosen hour.
  const heatPicture = useRef<HeatPicture | null>(null)
  const field = heat?.field ?? null
  const hour = heat?.hour ?? 0
  useEffect(() => {
    if (!map) return
    if (!field) {
      if (map.getLayer(HEAT)) map.setLayoutProperty(HEAT, 'visibility', 'none')
      return
    }
    const target = snapshotAt(field, hour)
    let picture = heatPicture.current
    // A new heatmap is shown as it is; a new hour of the same one blends in.
    const fresh = picture?.field !== field
    if (!picture || fresh) {
      const canvas = picture?.canvas ?? document.createElement('canvas')
      canvas.width = field.width
      canvas.height = field.height
      const context = canvas.getContext('2d')
      if (!context) return
      const image = context.createImageData(field.width, field.height)
      picture = { field, canvas, context, image, shown: target }
      heatPicture.current = picture
    }
    const { canvas, context, image, shown } = picture

    let source = map.getSource<CanvasSource>(HEAT)
    if (!source) {
      map.addSource(HEAT, {
        type: 'canvas',
        canvas,
        coordinates: fieldCorners(field),
        // The picture changes only when the hour does, not on every screen refresh.
        animate: false,
      })
      map.addLayer(
        {
          id: HEAT,
          type: 'raster',
          source: HEAT,
          paint: {
            'raster-opacity': HEAT_OPACITY,
            'raster-resampling': 'linear',
            'raster-fade-duration': 0,
          },
        },
        LOWEST_ROUTE_LAYER,
      )
      source = map.getSource<CanvasSource>(HEAT)
    } else {
      if (fresh) source.setCoordinates(fieldCorners(field))
      map.setLayoutProperty(HEAT, 'visibility', 'visible')
    }
    if (!source) return

    const draw = () => {
      paint(field, shown, image.data)
      context.putImageData(image, 0, 0)
      // The map copies the canvas only while the source is "playing", so a
      // play and pause copies it exactly once.
      source.play()
      source.pause()
      map.triggerRepaint()
    }
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    let before = performance.now()
    const blend = (now: number) => {
      const share = still ? 1 : 1 - Math.exp(-(now - before) / HEAT_BLEND_MS)
      before = now
      const arrived = approach(shown, target, share)
      draw()
      frame = arrived ? 0 : requestAnimationFrame(blend)
    }
    if (fresh) draw()
    else frame = requestAnimationFrame(blend)

    // Nothing is copied while the picture is out of view, so copy it again
    // whenever the view has moved.
    map.on('moveend', draw)
    return () => {
      cancelAnimationFrame(frame)
      map.off('moveend', draw)
    }
  }, [map, field, hour])

  // Mark where the truck is at the chosen hour.
  const truckMarker = useRef<{ marker: Marker; label: HTMLElement; shown: boolean } | null>(null)
  useEffect(() => {
    if (!map) return
    const box = element('div', 'map-truck')
    const label = element('span', 'map-truck-label')
    box.append(label, element('span', 'map-truck-dot'))
    // The dot, not the label above it, sits on the truck's position.
    const marker = new Marker({ element: box, anchor: 'bottom', offset: [0, 8] })
    truckMarker.current = { marker, label, shown: false }
    return () => {
      marker.remove()
      truckMarker.current = null
    }
  }, [map])
  useEffect(() => {
    const current = truckMarker.current
    if (!map || !current) return
    if (!truck) {
      current.marker.remove()
      current.shown = false
      return
    }
    current.label.textContent = truck.label
    current.marker.setLngLat(truck.position)
    if (!current.shown) {
      current.marker.addTo(map)
      current.shown = true
    }
  }, [map, truck])

  // Point at the focused checkpoint with a ring and a popup that stays open.
  useEffect(() => {
    if (!map) return
    const source = map.getSource<GeoJSONSource>(FOCUS)
    const route = plan?.routes.find((candidate) => candidate.id === selectedRouteId)
    const checkpoint = focused === null ? undefined : route?.checkpoints[focused]
    if (!plan || !route || !checkpoint) {
      source?.setData(EMPTY)
      return
    }
    const position: [number, number] = [checkpoint.lon, checkpoint.lat]
    source?.setData({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: position },
      properties: {},
    })

    const title = `${routeName(plan.routes, route.id)} · mile ${checkpoint.mile.toFixed(0)}`
    const popup = new Popup({ closeOnClick: false, offset: 14, className: 'cp-popup-frame' })
      .setLngLat(position)
      .setDOMContent(checkpointPopup(title, checkpoint))
      .addTo(map)
    let closedByUs = false
    popup.on('close', () => {
      if (!closedByUs) latest.current.onFocusCheckpoint(route.id, null)
    })
    if (!map.getBounds().contains(position)) map.easeTo({ center: position, duration: 500 })

    return () => {
      closedByUs = true
      popup.remove()
    }
  }, [map, plan, selectedRouteId, focused])

  return (
    <div className="map">
      <div ref={containerRef} className="map-canvas" />
      {failed && (
        <p className="map-failed" role="alert">
          The map could not start in this browser. The route details beside it still work.
        </p>
      )}
    </div>
  )
}
