import { useEffect } from 'react'
import { Gate } from '../components/Gate'
import { Icon } from '../components/Icon'
import { useSession, useUser } from '../lib/session'

const CHECK_MS = 4000

/** Shown before approval and while suspended. The server sends no case data in either state. */
export function WaitingPage() {
  const user = useUser()
  const { refresh, signOut } = useSession()
  const isSuspended = user.access === 'SUSPENDED'

  useEffect(() => {
    const timer = setInterval(() => void refresh(), CHECK_MS)
    return () => clearInterval(timer)
  }, [refresh])

  return (
    <Gate title={isSuspended ? 'Portal access is suspended' : 'Waiting for approval'}>
      <p className={`waiting-icon ${isSuspended ? 'tone-bad' : 'tone-warn'}`}><Icon name={isSuspended ? 'lock' : 'clock'} size={40} /></p>
      {isSuspended
        ? <p>An admin closed the portal for {user.bank_name}. The AI still handles your customers' cases. Ask the Golden Hour admin to open the portal again.</p>
        : <p>An admin must approve your account for {user.bank_name}. This page opens by itself when that happens.</p>}
      <button className="button button-quiet" onClick={() => void signOut()}>Sign out</button>
    </Gate>
  )
}
