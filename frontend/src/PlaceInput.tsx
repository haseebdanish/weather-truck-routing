import { useEffect, useState, type KeyboardEvent } from 'react'
import { searchPlaces, type Place } from './api'

type Props = {
  id: string
  label: string
  placeholder: string
  text: string
  onText: (text: string) => void
  onPick: (place: Place) => void
}

/** A text field with place suggestions, following the ARIA combobox pattern. */
export default function PlaceInput({ id, label, placeholder, text, onText, onPick }: Props) {
  const [query, setQuery] = useState('')
  const [places, setPlaces] = useState<Place[]>([])
  const [active, setActive] = useState(-1)
  const open = query !== '' && places.length > 0

  useEffect(() => {
    if (query.trim().length < 2) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((found) => {
          setPlaces(found)
          setActive(-1)
        })
        .catch(() => {}) // Suggestions are optional; submitting reports any failure.
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  function close() {
    setQuery('')
    setPlaces([])
    setActive(-1)
  }

  function pick(place: Place) {
    onPick(place)
    close()
  }

  function onKeyDown(event: KeyboardEvent) {
    if (!open) return
    if (event.key === 'ArrowDown') setActive((active + 1) % places.length)
    else if (event.key === 'ArrowUp') setActive((active <= 0 ? places.length : active) - 1)
    else if (event.key === 'Enter' && active >= 0) pick(places[active])
    else if (event.key === 'Escape') close()
    else return
    event.preventDefault()
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        required
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined}
        placeholder={placeholder}
        value={text}
        onChange={(event) => {
          onText(event.target.value)
          setQuery(event.target.value)
        }}
        onKeyDown={onKeyDown}
        onBlur={close}
      />
      <ul id={`${id}-list`} role="listbox" aria-label={`${label} suggestions`} hidden={!open}>
        {places.map((place, index) => (
          <li
            key={place.label}
            id={`${id}-${index}`}
            role="option"
            aria-selected={index === active}
            onMouseDown={(event) => {
              event.preventDefault() // Keep focus in the field so blur does not close first.
              pick(place)
            }}
          >
            {place.label}
          </li>
        ))}
      </ul>
    </div>
  )
}
