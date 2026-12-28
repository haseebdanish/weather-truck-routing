export type Place = { label: string; lat: number; lon: number }

export type Checkpoint = {
  mile: number
  lat: number
  lon: number
  eta: number
  miles_covered: number
  line: [number, number][]
  weather: { wind: number; rain: number; snow: number }
  level: number
  cause: 'wind' | 'rain' | 'snow' | null
}

export type Route = {
  id: string
  distance_mi: number
  duration_s: number
  checkpoints: Checkpoint[]
  miles_by_level: number[]
  average_risk: number
}

export type Plan = {
  engine: 'valhalla' | 'osrm'
  routes: Route[]
  recommendation: { route_id: string; can_travel: boolean; reason: string }
}

export type Heatmap = {
  bounds: { north: number; south: number; east: number; west: number }
  cols: number
  rows: number
  cells: number[]
  scores: number[][]
}

export type Trip = {
  origin: Place
  destination: Place
  depart: Date
  loadLb: number
  interval: number
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, options)
  } catch (error) {
    if (options?.signal?.aborted) throw error
    throw new Error('The server could not be reached. Check your connection.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) throw new Error(data?.error ?? 'Something went wrong on the server.')
  return data
}

const post = <T>(url: string, body: object) =>
  request<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const searchPlaces = async (query: string, signal?: AbortSignal) =>
  (await request<{ places: Place[] }>(`/api/geocode?q=${encodeURIComponent(query)}`, { signal })).places

export const fetchPlan = (trip: Trip) =>
  post<Plan>('/api/plan', {
    origin: [trip.origin.lat, trip.origin.lon],
    destination: [trip.destination.lat, trip.destination.lon],
    depart: trip.depart.toISOString(),
    load_lb: trip.loadLb,
    interval: trip.interval,
  })

export const fetchHeatmap = (trip: Trip, plan: Plan) =>
  post<Heatmap>('/api/heatmap', {
    paths: plan.routes.map((route) => route.checkpoints.map((c) => [c.lat, c.lon])),
    depart: trip.depart.toISOString(),
    load_lb: trip.loadLb,
  })
