import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Gate } from '../components/Gate'
import { GateInput, GatePassword, GateSelect } from '../components/GateField'
import { post } from '../lib/api'
import { BANKS } from '../lib/format'
import { useSession } from '../lib/session'

export function SignUpPage() {
  const { signIn } = useSession()
  const [form, setForm] = useState({ name: '', bank: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [isSending, setIsSending] = useState(false)
  const change = (field: keyof typeof form) => (event: { target: { value: string } }) => setForm({ ...form, [field]: event.target.value })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setIsSending(true)
    setError('')
    try {
      await post('/auth/sign-up', form)
      await signIn(form.email, form.password) // shows the waiting page until an admin approves
    } catch (problem) {
      setError((problem as Error).message)
      setIsSending(false)
    }
  }

  return (
    <Gate title="Create an officer account">
      <form onSubmit={submit}>
        <GateInput label="Your name" icon="person" required minLength={2} maxLength={100} autoComplete="name" value={form.name} onChange={change('name')} />
        <GateSelect label="Your bank" icon="banks" required value={form.bank} onChange={change('bank')}>
          <option value="" disabled>Choose a bank</option>
          {Object.entries(BANKS).map(([id, bank]) => <option key={id} value={id}>{bank.name}</option>)}
        </GateSelect>
        <GateInput label="Email" icon="message" type="email" required autoComplete="username" value={form.email} onChange={change('email')} />
        <GatePassword label="Password, at least 8 characters" required minLength={8} maxLength={72} autoComplete="new-password" value={form.password} onChange={change('password')} />
        {error && <p className="note tone-bad" role="alert">{error}</p>}
        <button className={isSending ? 'button button-wide button-busy' : 'button button-wide'} disabled={isSending}>{isSending ? 'Creating…' : 'Create account'}</button>
      </form>
      <p>Already have an account? <Link to="/">Sign in</Link></p>
    </Gate>
  )
}
