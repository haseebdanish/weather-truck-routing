import type { Plan, Route } from './api'
import { LEVELS, formatDuration, formatMiles, formatTime, formatWeather, timeZone } from './format'

type Props = {
  plan: Plan
  selectedId: string
  focused: number | null
  onSelect: (id: string) => void
  onFocus: (checkpoint: number) => void
}

export default function Results({ plan, selectedId, focused, onSelect, onFocus }: Props) {
  const { recommendation, routes } = plan
  const selected = routes.find((route) => route.id === selectedId)!
  return (
    <section aria-label="Route comparison">
      <div className={recommendation.can_travel ? 'verdict' : 'verdict stop'} role="status">
        <h2>{recommendation.can_travel ? `Take Route ${recommendation.route_id}` : 'Do not travel'}</h2>
        <p>{recommendation.reason}</p>
      </div>

      {routes.map((route) => (
        <RouteCard key={route.id} route={route} selected={route.id === selectedId} onSelect={onSelect} />
      ))}
      {routes.length < 3 && <p className="note">Only {routes.length} distinct route(s) exist for this trip.</p>}
      {plan.engine === 'osrm' && (
        <p className="note">
          This trip uses general road data, not truck restrictions. Check bridge heights and weight limits.
        </p>
      )}

      <h3>Route {selected.id} checkpoints</h3>
      <p className="note">Arrival times in {timeZone()}, driving without stops.</p>
      <ol className="checkpoints">
        {selected.checkpoints.map((checkpoint, index) => (
          <li key={checkpoint.mile}>
            <button aria-pressed={index === focused} onClick={() => onFocus(index)}>
              <span className="dot" style={{ background: LEVELS[checkpoint.level].color }} />
              <span className="where">
                <b>{formatTime(checkpoint.eta)}</b>
                <span>mile {Math.round(checkpoint.mile).toLocaleString()}</span>
              </span>
              <span className="what">
                <b>{LEVELS[checkpoint.level].name}</b>
                <span>{formatWeather(checkpoint.weather)}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}

function RouteCard({ route, selected, onSelect }: { route: Route; selected: boolean; onSelect: (id: string) => void }) {
  const present = LEVELS.map((level, i) => ({ ...level, miles: route.miles_by_level[i] })).filter((l) => l.miles >= 0.5)
  return (
    <button className="route" aria-pressed={selected} onClick={() => onSelect(route.id)}>
      <span className="route-top">
        <b>Route {route.id}</b>
        <b>{formatDuration(route.duration_s)}</b>
      </span>
      <span className="route-top">
        <span>{formatMiles(route.distance_mi)}</span>
        <span>arrives {formatTime(route.checkpoints.at(-1)!.eta)}</span>
      </span>
      <span className="bar">
        {present.map((level) => (
          <span key={level.name} style={{ flexGrow: level.miles, background: level.color }} />
        ))}
      </span>
      <span className="levels">
        {present.map((level) => (
          <span key={level.name}>
            {level.name} {formatMiles(level.miles)}
          </span>
        ))}
        <span>Average risk {route.average_risk.toFixed(1)} of 4</span>
      </span>
    </button>
  )
}
