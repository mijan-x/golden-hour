import type { ReactNode } from 'react'
import { DuskScene } from './DuskScene'

/** The frame around sign-in, sign-up and waiting: one glass card in front of the sunset. */
export function Gate({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="gate">
      <DuskScene />
      <main className="gate-form">
        <p className="gate-name">Golden Hour</p>
        <h1>{title}</h1>
        {children}
      </main>
    </div>
  )
}
