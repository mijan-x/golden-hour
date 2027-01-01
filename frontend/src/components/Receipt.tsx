import { taka, VERDICTS } from '../lib/format'
import type { Signal, Step } from '../lib/types'
import { CorrectionForm } from './CorrectionForm'
import { Icon } from './Icon'
import { Chips, DocumentLinks, StatusTag } from './ui'

const USUAL_LIMIT = 45 // used only if an older record doesn't say its limit
const MOST_POINTS = 40

/** Why the system decided what it did about one account, with what speaks for and against it. */
export function Receipt({ step, caseId, mayCorrect, onCorrected }: {
  step: Step
  caseId: number
  mayCorrect: boolean
  onCorrected: () => void
}) {
  const { detail } = step
  const signals = [...(detail.against_account ?? []), ...(detail.for_account ?? [])]
  const tone = detail.verdict ? VERDICTS[detail.verdict]?.tone : 'calm'
  return (
    <article className={`receipt tone-${tone}`}>
      <header>
        {detail.score !== undefined && <Dial score={detail.score} limit={detail.freeze_at ?? USUAL_LIMIT} />}
        <div>
          <h3>{step.title}</h3>
          <p>{detail.verdict && <StatusTag code={detail.verdict} looks={VERDICTS} />} {detail.score !== undefined && `We freeze from ${detail.freeze_at ?? USUAL_LIMIT} points.`}</p>
          {detail.reason && <p className="quiet">{detail.reason}.</p>}
        </div>
      </header>

      {detail.hidden && <p className="hidden-note"><Icon name="lock" />{detail.hidden}.</p>}
      {signals.length > 0 && <Signals signals={signals} against={detail.against_account ?? []} />}
      {detail.unsure && <Doubts doubts={detail.unsure} />}

      <dl className="facts">
        {detail.documents && <div><dt>Document</dt><dd><DocumentLinks ids={detail.documents} /></dd></div>}
        {detail.rule && <div><dt>Rule in it</dt><dd>{detail.rule}</dd></div>}
        {detail.evidence && <div><dt>Evidence</dt><dd><Chips items={detail.evidence} /></dd></div>}
        {detail.stolen_money_received !== undefined && (
          <div><dt>Stolen money</dt><dd>{taka(Number(detail.stolen_money_received))} arrived, {taka(Number(detail.still_there ?? 0))} was still there</dd></div>
        )}
        {detail.rejected_options && (
          <div><dt>What we rejected</dt><dd><ul>{detail.rejected_options.map((option) => <li key={option}>{option}</li>)}</ul></dd></div>
        )}
      </dl>
      {mayCorrect && detail.account && <CorrectionForm caseId={caseId} account={detail.account} verdict={detail.verdict} onSaved={onCorrected} />}
    </article>
  )
}

export function Doubts({ doubts }: { doubts: string[] }) {
  return (
    <div className="doubts">
      <Icon name="unsure" size={24} />
      <div><strong>What we were unsure about</strong><ul>{doubts.map((doubt) => <li key={doubt}>{doubt}</li>)}</ul></div>
    </div>
  )
}

const HALF = Math.PI * 34

/** A half circle from 0 to 100, with a mark where freezing starts. */
function Dial({ score, limit }: { score: number; limit: number }) {
  const share = Math.max(0, Math.min(score, 100)) / 100
  const angle = Math.PI * (1 - limit / 100)
  const mark = (radius: number) => `${44 + Math.cos(angle) * radius},${44 - Math.sin(angle) * radius}`
  return (
    <svg className="dial" viewBox="0 0 88 52" role="img" aria-label={`${score} of 100 points. We freeze from ${limit}`}>
      <path className="dial-back" d="M10,44 A34,34 0 0 1 78,44" />
      <path className="dial-front" d="M10,44 A34,34 0 0 1 78,44" strokeDasharray={`${share * HALF} ${HALF}`} />
      <path className="dial-mark" d={`M${mark(25)} L${mark(42)}`} />
      <text x="44" y="43">{score}</text>
    </svg>
  )
}

/** Bars grow right when a fact points to theft, and left when it speaks for the account. */
function Signals({ signals, against }: { signals: Signal[]; against: Signal[] }) {
  return (
    <div className="signals">
      <p><span>Points to innocence</span><span>Points to theft</span></p>
      <ul>
        {signals.map((signal) => {
          const isAgainst = against.includes(signal)
          const points = Math.abs(signal.points)
          const width = `${Math.min(points / MOST_POINTS, 1) * 50}%`
          return (
            <li key={signal.code + signal.reason} className={signal.code === 'CORRECTION' ? 'signal-correction' : ''}>
              <span>{signal.code === 'CORRECTION' && <strong>Learned from an officer. </strong>}{signal.reason}</span>
              <b>{points === 0 ? '0' : `${isAgainst ? '+' : '−'}${points}`}</b>
              <i><u className={isAgainst ? 'signal-against' : 'signal-for'} style={{ width }} /></i>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
