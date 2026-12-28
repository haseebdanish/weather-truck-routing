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
  const best = routes.find((route) => route.id === recommendation.route_id)!
  const selected = routes.find((route) => route.id === selectedId)!
  const longest = Math.max(...routes.map((route) => route.distance_mi))
  return (
    <>
      <div className={recommendation.can_travel ? 'verdict' : 'verdict stop'} role="status">
        {recommendation.can_travel && <span className="shield" aria-hidden="true">{best.id}</span>}
        <div>
          <h2>{recommendation.can_travel ? `Drive Route ${best.id}` : 'Do not depart'}</h2>
          <p>{recommendation.reason}</p>
        </div>
      </div>

      <section className="group" aria-label="Route comparison">
        <h3>Risk along each route</h3>
        {routes.map((route) => (
          <RouteRow key={route.id} route={route} longest={longest} selected={route.id === selectedId} onSelect={onSelect} />
        ))}
        {routes.length < 3 && <p className="note">Only {routes.length} distinct route(s) exist for this trip.</p>}
        {plan.engine === 'osrm' && (
          <p className="note">
            This trip uses general road data, not truck restrictions. Check bridge heights and weight limits.
          </p>
        )}
      </section>

      <section className="group" aria-label={`Route ${selected.id} checkpoints`}>
        <h3>Weather on Route {selected.id}</h3>
        <p className="note">Arrival times in {timeZone()}, driving without breaks.</p>
        <ol className="log">
          {selected.checkpoints.map((checkpoint, index) => {
            const level = LEVELS[checkpoint.level]
            return (
              <li key={checkpoint.mile} style={{ color: level.color }}>
                <button aria-pressed={index === focused} onClick={() => onFocus(index)}>
                  <b>{formatTime(checkpoint.eta)}</b>
                  <span className="log-weather">
                    {formatWeather(checkpoint.weather)}
                    <span>{level.name} risk</span>
                  </span>
                  <span className="log-mile">{formatMiles(checkpoint.mile)}</span>
                </button>
              </li>
            )
          })}
        </ol>
      </section>
    </>
  )
}

type RowProps = { route: Route; longest: number; selected: boolean; onSelect: (id: string) => void }

/** The strip is drawn to scale: its length is the distance, and the colours are in driving order. */
function RouteRow({ route, longest, selected, onSelect }: RowProps) {
  const levels = LEVELS.map((level, i) => ({ name: level.name, miles: route.miles_by_level[i] })).filter((l) => l.miles >= 0.5)
  return (
    <button className="route" aria-pressed={selected} onClick={() => onSelect(route.id)}>
      <span className="route-id">{route.id}</span>
      <b>{formatDuration(route.duration_s)}</b>
      <span className="route-arrival">{formatMiles(route.distance_mi)}, arrives {formatTime(route.checkpoints.at(-1)!.eta)}</span>
      <span className="strip" style={{ width: `${(route.distance_mi / longest) * 100}%` }}>
        {route.checkpoints.map((checkpoint) => (
          <span key={checkpoint.mile} style={{ flexGrow: checkpoint.miles_covered, background: LEVELS[checkpoint.level].color }} />
        ))}
      </span>
      <span className="route-risk">
        <span>{levels.map((level) => `${level.name} ${formatMiles(level.miles)}`).join(', ')}</span>
        <span>Average {route.average_risk.toFixed(1)} of 4</span>
      </span>
    </button>
  )
}
