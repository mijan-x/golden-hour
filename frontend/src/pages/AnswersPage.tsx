import { Icon } from '../components/Icon'
import { Timeline } from '../components/Timeline'
import { Crest, DocumentLinks, Hero, Loaded } from '../components/ui'
import { bankName, cityMinute } from '../lib/format'
import { useRun } from '../lib/run'
import type { AnsweredMessage } from '../lib/types'
import { useLive } from '../lib/useLive'

export function AnswersPage() {
  const { query } = useRun()
  const { data, error } = useLive<AnsweredMessage[]>(`/messages${query}`)
  return (
    <>
      <Hero title="Questions answered" saved={0.55}><p>Not every message is a theft. These only needed a reply, such as a question about opening hours.</p></Hero>
      <Loaded data={data} error={error} empty="No such messages in this run yet.">
        {(messages) => <div className="chats">{messages.map((message) => <Conversation key={message.id} message={message} />)}</div>}
      </Loaded>
    </>
  )
}

function Conversation({ message }: { message: AnsweredMessage }) {
  const sources = [...new Set(message.steps.flatMap((step) => step.detail.documents ?? []))]
  return (
    <article className="chat">
      <header><Crest bank={message.bank} /> {bankName(message.bank)} customer, {cityMinute(message.at)} <span className="quiet">{message.message}</span></header>
      <p className="speech speech-customer">{message.text}</p>
      <p className="speech">{message.reply ?? 'Writing a reply…'}</p>
      <footer>
        {sources.length > 0 && <span>Answered from <DocumentLinks ids={sources} /></span>}
        <details><summary><Icon name="eye" size={18} />How we answered</summary><Timeline steps={message.steps} /></details>
      </footer>
    </article>
  )
}
