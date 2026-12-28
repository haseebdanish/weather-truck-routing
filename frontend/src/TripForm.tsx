import { useState, type FormEvent } from 'react'
import { searchPlaces, type Place, type Trip } from './api'
import PlaceInput from './PlaceInput'
import { timeZone } from './format'

type Props = { busy: boolean; onSubmit: (trip: Trip) => void; onError: (message: string) => void }
type Entry = { text: string; place?: Place }

/** The next full hour, in the local format datetime-local expects. */
function nextHour() {
  const date = new Date()
  date.setHours(date.getHours() + 1, 0, 0, 0)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

/** Typed but not picked: take the best match, or explain that there is none. */
async function resolve({ text, place }: Entry) {
  const match = place ?? (await searchPlaces(text))[0]
  if (!match) throw new Error(`No place found for “${text}”.`)
  return match
}

export default function TripForm({ busy, onSubmit, onError }: Props) {
  const [origin, setOrigin] = useState<Entry>({ text: '' })
  const [destination, setDestination] = useState<Entry>({ text: '' })
  const [depart, setDepart] = useState(nextHour)
  const [load, setLoad] = useState('')
  const [interval, setInterval] = useState(25)
  const [resolving, setResolving] = useState(false)
  const waiting = busy || resolving

  async function submit(event: FormEvent) {
    event.preventDefault()
    setResolving(true)
    try {
      const [from, to] = await Promise.all([resolve(origin), resolve(destination)])
      setOrigin({ text: from.label, place: from })
      setDestination({ text: to.label, place: to })
      onSubmit({ origin: from, destination: to, depart: new Date(depart), loadLb: Number(load), interval })
    } catch (error) {
      onError((error as Error).message)
    } finally {
      setResolving(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <PlaceInput
        id="origin"
        label="Origin"
        placeholder="City or address"
        text={origin.text}
        onText={(text) => setOrigin({ text })}
        onPick={(place) => setOrigin({ text: place.label, place })}
      />
      <PlaceInput
        id="destination"
        label="Destination"
        placeholder="City or address"
        text={destination.text}
        onText={(text) => setDestination({ text })}
        onPick={(place) => setDestination({ text: place.label, place })}
      />
      <div className="field">
        <label htmlFor="depart">Departure ({timeZone()})</label>
        <input id="depart" type="datetime-local" required value={depart} onChange={(e) => setDepart(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="load">Load weight (lb)</label>
        <input
          id="load"
          type="number"
          inputMode="numeric"
          required
          min={0}
          max={80000}
          placeholder="42000"
          value={load}
          onChange={(e) => setLoad(e.target.value)}
        />
      </div>
      <fieldset className="field">
        <legend>Check weather every</legend>
        <div className="segments">
          {[10, 25, 50].map((miles) => (
            <label key={miles}>
              <input type="radio" name="interval" checked={interval === miles} onChange={() => setInterval(miles)} />
              <span>{miles} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button className="primary" disabled={waiting}>
        {waiting ? 'Checking routes and weather…' : 'Compare routes'}
      </button>
    </form>
  )
}
