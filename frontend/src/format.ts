import type { Checkpoint } from './api'

export const LEVELS = [
  { name: 'Low', color: '#3f9b5f' },
  { name: 'Moderate', color: '#e8bf2c' },
  { name: 'High', color: '#e9792b' },
  { name: 'Severe', color: '#cb2431' },
  { name: 'No Travel', color: '#5a1f73' },
]

const clock = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })
const zone = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' })

export const formatTime = (unixSeconds: number) => clock.format(unixSeconds * 1000)

export const timeZone = () => zone.formatToParts().find((part) => part.type === 'timeZoneName')?.value ?? 'local'

export function formatDuration(seconds: number) {
  const minutes = Math.round(seconds / 60)
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

export const formatMiles = (miles: number) => `${Math.round(miles).toLocaleString()} mi`

export function formatWeather({ wind, rain, snow }: Checkpoint['weather']) {
  const parts = [`${Math.round(wind)} mph wind`]
  if (rain >= 0.005) parts.push(`${rain.toFixed(2)} in/hr rain`)
  if (snow >= 0.005) parts.push(`${snow.toFixed(2)} in/hr snow`)
  return parts.join(', ')
}
