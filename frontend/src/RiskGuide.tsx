import { LEVELS } from './format'

// Where each level starts, the same limits as in backend/trips/risk.py.
const LIMITS = [
  ['Under 25', 'Under 0.10', 'Under 0.5'],
  ['25', '0.10', '0.5'],
  ['35', '0.25', '1'],
  ['45', '0.50', '2'],
  ['55', 'Over 1.00', 'Over 3'],
]

/** Fills the results panel until there is a trip. */
export default function RiskGuide({ busy }: { busy: boolean }) {
  return (
    <div className="guide">
      <h2>{busy ? 'Checking the weather on three routes' : 'How the weather is rated'}</h2>
      <p className="note">Each checkpoint is rated for the hour the truck gets there. The worst of wind, rain and snow counts.</p>
      <table>
        <thead>
          <tr>
            <th scope="col">Starts at</th>
            <th scope="col">Wind<span>mph</span></th>
            <th scope="col">Rain<span>in/hr</span></th>
            <th scope="col">Snow<span>in/hr</span></th>
          </tr>
        </thead>
        <tbody>
          {LEVELS.map((level, i) => (
            <tr key={level.name}>
              <th scope="row" style={{ borderColor: level.color }}>{level.name}</th>
              {LIMITS[i].map((limit, column) => <td key={column}>{limit}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Heavy loads</h3>
      <p className="note">Over 40,000 lb, wind from 35 mph is Severe. Over 30,000 lb, wind from 45 mph is No Travel.</p>
    </div>
  )
}
