import { useEffect, useId, useRef, useState } from 'react'
import { searchPlaces } from '../api/client'
import type { Place } from '../api/types'

const SEARCH_DELAY_MS = 250
const MIN_SEARCH_LENGTH = 2

type Props = {
  label: string
  placeholder?: string
  /** The chosen place, or null while the driver is still typing. */
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
}

type Search =
  | { state: 'idle' }
  | { state: 'searching' }
  /** `text` is what was searched for, which may no longer be what is in the box. */
  | { state: 'done'; text: string; places: Place[] }
  | { state: 'failed'; message: string }

/** A text box that suggests places as the driver types; one must be picked. */
export function PlaceInput({ label, placeholder, value, onChange, error }: Props) {
  const id = useId()
  const listId = `${id}-list`
  const [text, setText] = useState(value?.label ?? '')
  const [search, setSearch] = useState<Search>({ state: 'idle' })
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const boxRef = useRef<HTMLDivElement>(null)

  // Follow a value set from outside, such as an example trip or a swap.
  const [shown, setShown] = useState(value)
  if (value !== shown) {
    setShown(value)
    if (value) setText(value.label)
  }

  const query = text.trim()
  const needsSearch = value === null && query.length >= MIN_SEARCH_LENGTH

  useEffect(() => {
    if (!needsSearch) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setSearch({ state: 'searching' })
      searchPlaces(query, controller.signal)
        .then((places) => {
          setSearch({ state: 'done', text: query, places })
          setActive(0)
        })
        .catch((reason: unknown) => {
          if (controller.signal.aborted) return
          const message = reason instanceof Error ? reason.message : 'Place search failed.'
          setSearch({ state: 'failed', message })
        })
    }, SEARCH_DELAY_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [needsSearch, query])

  // Close the list when a click or tap goes elsewhere. Focus leaving by the
  // keyboard is handled by onBlur below.
  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  // While the driver types on, the last results stay on screen so the list
  // does not flicker, but they are for an earlier text until the next answer.
  const places = needsSearch && search.state === 'done' ? search.places : []
  const upToDate = search.state === 'done' && search.text === query
  const showList = open && needsSearch && search.state !== 'idle'

  function pick(place: Place) {
    setShown(place)
    setText(place.label)
    setOpen(false)
    onChange(place)
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') {
      setOpen(false)
      return
    }
    if (!showList || places.length === 0) return
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((index) => (index + 1) % places.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((index) => (index - 1 + places.length) % places.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      // Enter must not pick a suggestion for something typed earlier.
      if (upToDate) pick(places[active])
    }
  }

  return (
    <div
      className="field place"
      ref={boxRef}
      onBlur={(event) => {
        if (!boxRef.current?.contains(event.relatedTarget)) setOpen(false)
      }}
    >
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        value={text}
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showList && places.length > 0 ? `${listId}-${active}` : undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => {
          setText(event.target.value)
          setOpen(true)
          // Too short to search: forget the old results, so they do not come
          // back under whatever is typed next.
          if (event.target.value.trim().length < MIN_SEARCH_LENGTH) setSearch({ state: 'idle' })
          if (value !== null) {
            setShown(null)
            onChange(null)
          }
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label={`${label} suggestions`}
          aria-busy={search.state === 'searching' || (search.state === 'done' && !upToDate)}
          className="place-list"
        >
          {search.state === 'searching' && <li className="place-note">Searching…</li>}
          {search.state === 'failed' && <li className="place-note">{search.message}</li>}
          {search.state === 'done' && places.length === 0 && (
            <li className="place-note">No places found. Try a city and state.</li>
          )}
          {places.map((place, index) => (
            <li
              key={`${place.label}:${place.lat}:${place.lon}`}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              className={index === active ? 'place-option is-active' : 'place-option'}
              // Keep focus in the text box, so picking does not close the list first.
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => pick(place)}
              onPointerEnter={() => setActive(index)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p id={`${id}-error`} className="field-error">
          {error}
        </p>
      )}
    </div>
  )
}
