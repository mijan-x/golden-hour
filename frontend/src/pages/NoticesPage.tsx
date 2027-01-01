import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from '../components/Icon'
import { Hero, Loaded, Panel } from '../components/ui'
import { post, put, remove } from '../lib/api'
import { realTime } from '../lib/format'
import { useUser } from '../lib/session'
import type { Notice } from '../lib/types'
import { useLive } from '../lib/useLive'

export function NoticesPage() {
  const user = useUser()
  const { data, error, reload } = useLive<Notice[]>('/notices')
  return (
    <>
      <Hero title={`Notices from ${user.bank_name}`} saved={0.5}><p>Short messages that the AI uses from its very next answer. No new deployment is needed.</p></Hero>
      <div className="boundary">
        <p className="tone-good"><Icon name="check" size={28} /><span><strong>A notice helps to answer questions</strong>“When do you close on Thursday?”</span></p>
        <p className="tone-bad"><Icon name="lock" size={28} /><span><strong>A notice can never allow a freeze</strong>Only an <Link to="/documents">official document</Link> can.</span></p>
      </div>
      <div className="notice-columns">
        <Panel title="Add a notice" icon="notices">
          <NoticeForm action="Add notice" onSave={async (text) => { await post('/notices', { text }); await reload() }} />
        </Panel>
        <Panel title="Notices in use" icon="check" className="panel-plain">
          <Loaded data={data} error={error} empty="No notices yet. Add one, for example when a branch closes early.">
            {(notices) => <ul className="notices">{notices.map((notice) => <NoticeItem key={notice.id} notice={notice} reload={reload} />)}</ul>}
          </Loaded>
        </Panel>
      </div>
    </>
  )
}

function NoticeItem({ notice, reload }: { notice: Notice; reload: () => Promise<void> }) {
  const [isEditing, setIsEditing] = useState(false)
  const [error, setError] = useState('')

  const removeNotice = async () => {
    try {
      await remove(`/notices/${notice.id}`)
      await reload()
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  if (isEditing) {
    return (
      <li>
        <NoticeForm
          action="Replace notice" startText={notice.text} onCancel={() => setIsEditing(false)}
          onSave={async (text) => { await put(`/notices/${notice.id}`, { text }); await reload(); setIsEditing(false) }}
        />
      </li>
    )
  }
  return (
    <li>
      <p className="notice-text long-text">{notice.text}</p>
      <p className="quiet">{notice.written_by}, {realTime(notice.updated_at)}</p>
      <div className="button-row">
        <button className="button button-quiet" onClick={() => setIsEditing(true)}>Replace</button>
        <button className="button button-quiet button-danger" onClick={() => void removeNotice()}>Remove</button>
      </div>
      {error && <p className="note tone-bad" role="alert">{error}</p>}
    </li>
  )
}

function NoticeForm({ action, startText = '', onSave, onCancel }: {
  action: string
  startText?: string
  onSave: (text: string) => Promise<void>
  onCancel?: () => void
}) {
  const [text, setText] = useState(startText)
  const [error, setError] = useState('')

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    try {
      await onSave(text)
      setText('')
      setError('')
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  return (
    <form className="notice-form" onSubmit={submit}>
      <label className="field">
        Text, in Bangla or English
        <textarea required minLength={3} maxLength={1000} rows={2} value={text} onChange={(event) => setText(event.target.value)} />
      </label>
      {error && <p className="note tone-bad" role="alert">{error}</p>}
      <div className="button-row">
        <button className="button">{action}</button>
        {onCancel && <button type="button" className="button button-quiet" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  )
}
