import { useRef, type ReactNode } from 'react'
import { useParallax } from '../lib/useParallax'
import { DuskScene } from './DuskScene'

/** The frame around sign-in, sign-up and waiting: one glass card in front of the sunset. */
export function Gate({ title, children }: { title: string; children: ReactNode }) {
  const gate = useRef<HTMLDivElement>(null)
  const card = useRef<HTMLElement>(null)
  useParallax(gate, card)
  return (
    <div className="gate" ref={gate}>
      <DuskScene />
      <main className="gate-form" ref={card}>
        <p className="gate-name">Golden Hour</p>
        <h1>{title}</h1>
        {children}
      </main>
    </div>
  )
}
