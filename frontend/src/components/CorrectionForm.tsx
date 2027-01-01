import { useState, type FormEvent } from 'react'
import { post } from '../lib/api'
import type { Verdict } from '../lib/types'
import { Icon } from './Icon'

/** An officer tells the system that it judged their bank's account wrongly. Later cases use it. */
export function CorrectionForm({ caseId, account, verdict, onSaved }: {
  caseId: number
  account: string
  verdict?: Verdict
  onSaved: () => void
}) {
  const [isOpen, setIsOpen] = useState(false)
  const [shouldBe, setShouldBe] = useState(verdict === 'INVOLVED' ? 'INNOCENT' : 'INVOLVED')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [isSaving, setIsSaving] = useState(false)

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setIsSaving(true)
    try {
      await post(`/cases/${caseId}/corrections`, { account, should_be: shouldBe, reason })
      setIsOpen(false)
      setReason('')
      setError('')
      onSaved()
    } catch (problem) {
      setError((problem as Error).message)
    }
    setIsSaving(false)
  }

  if (!isOpen) return <button className="button button-quiet" onClick={() => setIsOpen(true)}><Icon name="person" size={18} />This was wrong</button>
  return (
    <form className="correction-form" onSubmit={save}>
      <fieldset>
        <legend>{account} should have been</legend>
        {[['INNOCENT', 'Innocent'], ['INVOLVED', 'Involved']].map(([value, label]) => (
          <label key={value}>
            <input type="radio" name={`should-be-${account}`} checked={shouldBe === value} onChange={() => setShouldBe(value)} /> {label}
          </label>
        ))}
      </fieldset>
      <label className="field">
        Why?
        <textarea required minLength={5} maxLength={500} rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <p className="quiet">This doesn't change the freeze now. The system uses it in later, similar cases.</p>
      {error && <p className="note tone-bad" role="alert">{error}</p>}
      <div className="button-row">
        <button className="button" disabled={isSaving}>Save correction</button>
        <button type="button" className="button button-quiet" onClick={() => setIsOpen(false)}>Cancel</button>
      </div>
    </form>
  )
}
