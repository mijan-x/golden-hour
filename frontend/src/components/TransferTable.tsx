import { Link } from 'react-router-dom'
import { CASH, type Transfer } from '../lib/activity'
import { bankOf, cityTime, RISKS, taka } from '../lib/format'
import { Crest, StatusTag } from './ui'

const Account = ({ id }: { id: string }) => {
  if (id === CASH) return <>Taken out as cash</>
  const bank = bankOf(id)
  return <>{bank && <Crest bank={bank} />} {id}</>
}

/** The transfers that the AI followed, newest first. */
export function TransferTable({ transfers }: { transfers: Transfer[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Time</th><th>Transfer</th><th>From</th><th>To</th><th className="number">Amount</th><th>Risk</th><th>Case</th></tr></thead>
        <tbody>
          {transfers.map((transfer) => (
            <tr key={transfer.ref}>
              <td className="quiet">{cityTime(transfer.at)}</td>
              <td>{transfer.ref}</td>
              <td><Account id={transfer.from} /></td>
              <td><Account id={transfer.to} /></td>
              <td className="number"><strong>{taka(transfer.amount)}</strong></td>
              <td><StatusTag code={transfer.risk} looks={RISKS} /></td>
              <td><Link to={`/cases/${transfer.caseId}`}>{transfer.caseName}</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
