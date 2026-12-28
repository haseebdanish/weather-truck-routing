import { useRef, useState } from 'react'
import { fetchHeatmap, fetchPlan, type Heatmap, type Plan, type Trip } from './api'
import MapView from './MapView'
import Results from './Results'
import RiskGuide from './RiskGuide'
import TripForm from './TripForm'

export default function App() {
  const [trip, setTrip] = useState<Trip | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focused, setFocused] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [heatError, setHeatError] = useState('')
  const latest = useRef<Trip | null>(null)

  async function submit(next: Trip) {
    latest.current = next
    setBusy(true)
    setError('')
    setHeatError('')
    setPlan(null)
    setHeatmap(null)
    setFocused(null)
    try {
      const result = await fetchPlan(next)
      setTrip(next)
      setPlan(result)
      setSelectedId(result.recommendation.route_id)
      void loadHeatmap(next, result)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  // Loaded after the routes, so the answer appears without waiting for the heatmap.
  async function loadHeatmap(forTrip: Trip, forPlan: Plan) {
    setHeatError('')
    try {
      const result = await fetchHeatmap(forTrip, forPlan)
      if (latest.current === forTrip) setHeatmap(result)
    } catch (failure) {
      if (latest.current === forTrip) setHeatError((failure as Error).message)
    }
  }

  function select(id: string) {
    setSelectedId(id)
    setFocused(null)
  }

  return (
    <main>
      <header>
        <h1>Weather-aware truck routing</h1>
        <TripForm busy={busy} onSubmit={submit} onError={setError} />
        {error && <p className="error" role="alert">{error}</p>}
      </header>
      <div className="stage">
        <MapView
          trip={trip}
          plan={plan}
          heatmap={heatmap}
          selectedId={selectedId}
          focused={focused}
          onSelect={select}
          onFocus={setFocused}
        />
        {plan && !heatmap && (
          <div className="heat-status" role="status">
            {heatError || 'Loading the weather heatmap…'}
            {heatError && <button onClick={() => loadHeatmap(trip!, plan)}>Retry</button>}
          </div>
        )}
      </div>
      {/* Always there on wide screens, so the map does not change size when the routes arrive. */}
      <aside>
        {plan && selectedId ? (
          <Results plan={plan} selectedId={selectedId} focused={focused} onSelect={select} onFocus={setFocused} />
        ) : (
          <RiskGuide busy={busy} />
        )}
      </aside>
    </main>
  )
}
