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

async function request<T>(service: string, url: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, options)
  } catch (error) {
    if (options?.signal?.aborted) throw error
    throw new Error(`The ${service} could not be reached. Check your connection.`)
  }
  if (response.status === 429) throw new Error(`The ${service} is getting too many requests. Wait a minute and try again.`)
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) throw new Error(data?.error ?? `Something went wrong on the ${service}.`)
  return data
}

const post = <T>(url: string, body: object) =>
  request<T>('server', url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

// shortcut: forecasts are kept until the page is reloaded, add an expiry if people leave it open for days.
const savedWeather = new Map<string, unknown>()

async function fetchWeather(url: string) {
  if (!savedWeather.has(url)) savedWeather.set(url, await request('weather service', url))
  return savedWeather.get(url)
}

/** The server answers with the weather URLs it needs. We download them and send the same request again. */
async function postWithWeather<T>(url: string, body: object) {
  const { weather_urls } = await post<{ weather_urls: string[] }>(url, body)
  const weather = await Promise.all(weather_urls.map(fetchWeather))
  return post<T>(url, { ...body, weather })
}

const NORTH_AMERICA = '-168,14,-52,72'
// Counties and states are left out: Rawlins County would show up as "Rawlins, Kansas", like a city.
const PLACE_TYPES = ['house', 'street', 'locality', 'district', 'city', 'other']

type PhotonPlace = {
  geometry: { coordinates: [number, number] }
  properties: Partial<Record<'name' | 'housenumber' | 'street' | 'city' | 'state' | 'countrycode', string>>
}

/** Build a name like "Dallas, Texas, US" and leave out empty or repeated parts. */
function makeLabel({ name, housenumber, street, city, state, countrycode }: PhotonPlace['properties']) {
  const address = street && housenumber ? `${housenumber} ${street}` : street
  return [...new Set([name, address, city, state, countrycode].filter(Boolean))].join(', ')
}

export async function searchPlaces(query: string, signal?: AbortSignal) {
  const params = new URLSearchParams({ q: query.trim(), limit: '6', lang: 'en', bbox: NORTH_AMERICA })
  for (const type of PLACE_TYPES) params.append('layer', type)
  const url = `https://photon.komoot.io/api/?${params}`
  const { features } = await request<{ features: PhotonPlace[] }>('place search', url, { signal })
  const places = new Map<string, Place>()
  for (const { properties, geometry } of features) {
    const label = makeLabel(properties)
    const [lon, lat] = geometry.coordinates
    if (!places.has(label)) places.set(label, { label, lat, lon })
  }
  return [...places.values()]
}

export const fetchPlan = (trip: Trip) =>
  postWithWeather<Plan>('/api/plan', {
    origin: [trip.origin.lat, trip.origin.lon],
    destination: [trip.destination.lat, trip.destination.lon],
    depart: trip.depart.toISOString(),
    load_lb: trip.loadLb,
    interval: trip.interval,
  })

export const fetchHeatmap = (trip: Trip, plan: Plan) =>
  postWithWeather<Heatmap>('/api/heatmap', {
    paths: plan.routes.map((route) => route.checkpoints.map((c) => [c.lat, c.lon])),
    depart: trip.depart.toISOString(),
    load_lb: trip.loadLb,
  })
