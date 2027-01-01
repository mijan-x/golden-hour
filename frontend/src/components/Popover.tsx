import { useState, type FocusEvent, type ReactNode } from 'react'

/** A button that opens a small panel. It closes on Escape, on a click elsewhere, or when `close` is called. */
export function Popover({ button, label, className = '', children }: {
  button: ReactNode
  label: string
  className?: string
  children: (close: () => void) => ReactNode
}) {
  const [isOpen, setIsOpen] = useState(false)
  const close = () => setIsOpen(false)
  const leave = (event: FocusEvent<HTMLDivElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget)) close()
  }
  return (
    <div className={`popover ${className}`} onBlur={leave} onKeyDown={(event) => { if (event.key === 'Escape') close() }}>
      <button type="button" className="popover-button" aria-label={label} aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>{button}</button>
      {isOpen && <div className="popover-panel" tabIndex={-1}>{children(close)}</div>}
    </div>
  )
}
