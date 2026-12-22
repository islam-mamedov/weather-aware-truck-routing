import { LEVEL_COLOR, LEVEL_LABEL, type LevelKey } from '../lib/risk'

/** A risk level as a coloured mark plus its name, so colour is never the only signal. */
export function RiskChip({ level, note }: { level: LevelKey; note?: string }) {
  return (
    <span className={`chip chip--${level}`}>
      <span className="chip-mark" style={{ background: LEVEL_COLOR[level] }} aria-hidden="true" />
      {LEVEL_LABEL[level]}
      {note && <span className="chip-note"> {note}</span>}
    </span>
  )
}
