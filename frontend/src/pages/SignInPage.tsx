import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Gate } from '../components/Gate'
import { GateInput, GatePassword } from '../components/GateField'
import { useSession } from '../lib/session'

export function SignInPage() {
  const { signIn } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSending, setIsSending] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setIsSending(true)
    setError('')
    try {
      await signIn(email, password)
    } catch (problem) {
      setError((problem as Error).message)
      setIsSending(false)
    }
  }

  return (
    <Gate title="Sign in">
      <form onSubmit={submit}>
        <GateInput label="Email" icon="message" type="email" required autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} />
        <GatePassword label="Password" required autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
        {error && <p className="note tone-bad" role="alert">{error}</p>}
        <button className={isSending ? 'button button-wide button-busy' : 'button button-wide'} disabled={isSending}>{isSending ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p>Fraud officer at a bank? <Link to="/sign-up">Create an account</Link></p>
    </Gate>
  )
}
