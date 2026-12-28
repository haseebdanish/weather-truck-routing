import { useEffect, useState } from 'react'
import { LEVELS, formatTime } from './format'

const LAST_HOUR = 48
const HOURS_PER_SECOND = 5

type Props = { depart: number; hour: number; onHour: (hour: number) => void }

export default function Timeline({ depart, hour, onHour }: Props) {
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!playing) return
    const start = performance.now() - (hour / HOURS_PER_SECOND) * 1000
    let frame = requestAnimationFrame(function step(now) {
      const next = Math.min(LAST_HOUR, Math.max(0, ((now - start) / 1000) * HOURS_PER_SECOND))
      onHour(next)
      if (next < LAST_HOUR) frame = requestAnimationFrame(step)
      else setPlaying(false)
    })
    return () => cancelAnimationFrame(frame)
    // The animation owns `hour` once started, so it must not restart on every frame.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [playing])

  function toggle() {
    if (!playing && hour >= LAST_HOUR) onHour(0)
    setPlaying(!playing)
  }

  const label = `${formatTime(depart + hour * 3600)} (+${Math.round(hour)} h)`
  return (
    <div className="timeline">
      <div className="timeline-row">
        <button className="play" onClick={toggle}>{playing ? 'Pause' : 'Play'}</button>
        <div className="slider">
          <label htmlFor="hour">Forecast for {label}</label>
          <input
            id="hour"
            type="range"
            min={0}
            max={LAST_HOUR}
            step={0.25}
            value={hour}
            aria-valuetext={label}
            onChange={(event) => {
              setPlaying(false)
              onHour(Number(event.target.value))
            }}
          />
          <div className="ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((tick) => <span key={tick}>{tick} h</span>)}
          </div>
        </div>
      </div>
      <ul className="legend" aria-label="Risk levels">
        {LEVELS.map((level) => (
          <li key={level.name}><span className="dot" style={{ background: level.color }} />{level.name}</li>
        ))}
      </ul>
    </div>
  )
}
