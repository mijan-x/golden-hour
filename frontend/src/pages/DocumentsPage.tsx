import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import { NavLink, useParams } from 'react-router-dom'
import remarkGfm from 'remark-gfm'
import { Icon } from '../components/Icon'
import { Hero, Loaded } from '../components/ui'
import { ApiError, get } from '../lib/api'
import { bankName } from '../lib/format'
import type { BankDocument, DocumentInfo } from '../lib/types'

/** The library doesn't change, so this loads once and doesn't ask again. */
function useOnce<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: ApiError }>({ path })
  useEffect(() => {
    if (!path) return
    let stopped = false
    get<T>(path).then(
      (data) => { if (!stopped) setState({ path, data }) },
      (error: ApiError) => { if (!stopped) setState({ path, error }) },
    )
    return () => { stopped = true }
  }, [path])
  return state.path === path ? state : { path }
}

const issuerName = (issuer: string) => (issuer === 'CITY' ? 'Byte City' : bankName(issuer))

export function DocumentsPage() {
  const { id } = useParams()
  const list = useOnce<DocumentInfo[]>('/documents')
  const open = useOnce<BankDocument>(id ? `/documents/${id}` : null)
  return (
    <>
      <Hero title="The rule library" saved={0.8}><p>Only these official documents can allow a freeze. You can read them here, but nobody can change them in the portal.</p></Hero>
      <div className="documents">
        <Loaded data={list.data} error={list.error}>{(documents) => <Shelf documents={documents} />}</Loaded>
        <article className="paper">
          {!id ? <p className="paper-empty"><Icon name="documents" size={44} />Choose a document to read it</p> : (
            <Loaded data={open.data} error={open.error}>{(document) => <Paper document={document} />}</Loaded>
          )}
        </article>
      </div>
    </>
  )
}

function Shelf({ documents }: { documents: DocumentInfo[] }) {
  const [search, setSearch] = useState('')
  const [issuer, setIssuer] = useState('')
  const issuers = [...new Set(documents.map((document) => document.issuer))]
  const shown = documents.filter((document) =>
    (!issuer || document.issuer === issuer) && `${document.id} ${document.title}`.toLowerCase().includes(search.toLowerCase()))
  return (
    <div className="shelf">
      <label className="field">Find by title or id<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      {issuers.length > 1 && (
        <label className="field">
          Who made it
          <select value={issuer} onChange={(event) => setIssuer(event.target.value)}>
            <option value="">Everyone</option>
            {issuers.map((one) => <option key={one} value={one}>{issuerName(one)}</option>)}
          </select>
        </label>
      )}
      <nav aria-label="Documents">
        {shown.map((document) => (
          <NavLink key={document.id} to={`/documents/${document.id}`}>
            <Icon name="documents" />
            <span>{document.title}<small>{document.id}, {issuerName(document.issuer)}</small></span>
            {document.replaced && <span className="tag tone-warn">Replaced</span>}
          </NavLink>
        ))}
        {shown.length === 0 && <p className="quiet">No document matches.</p>}
      </nav>
    </div>
  )
}

function Paper({ document }: { document: BankDocument }) {
  return (
    <>
      <header>
        <strong>{document.id}</strong>
        <span>{issuerName(document.issuer)}</span>
        {document.effective && <span>In force from {document.effective}</span>}
        {document.replaces && <span>Replaces {document.replaces}</span>}
      </header>
      <Markdown remarkPlugins={[remarkGfm]}>{document.text}</Markdown>
    </>
  )
}
