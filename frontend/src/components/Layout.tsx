import { NavLink, Outlet } from 'react-router-dom'
import { useUser } from '../lib/session'
import { CityScene } from './CityScene'
import { Icon, type IconName } from './Icon'
import { TopBar } from './TopBar'

type Page = [path: string, label: string, icon: IconName]
type Group = [name: string, pages: Page[]]

const MONITOR: Page[] = [
  ['/cases', 'Fraud cases', 'cases'],
  ['/transactions', 'Transaction monitoring', 'transfers'],
  ['/risk', 'Risk analysis', 'risk'],
  ['/freezes', 'Freezes', 'freeze'],
]

const ADMIN_PAGES: Group[] = [
  ['Monitor', [['/overview', 'Dashboard', 'overview'], ...MONITOR]],
  ['Review', [['/answers', 'Questions answered', 'answers'], ['/problems', 'What failed', 'failed']]],
  ['Manage', [['/banks', 'Bank access', 'banks'], ['/documents', 'Bank documents', 'documents']]],
]

const OFFICER_PAGES: Group[] = [
  ['Monitor', MONITOR],
  ['Our bank', [['/answers', 'Questions answered', 'answers'], ['/notices', 'Our notices', 'notices'], ['/documents', 'Official documents', 'documents']]],
]

export function Layout() {
  const user = useUser()
  const groups = user.role === 'ADMIN' ? ADMIN_PAGES : OFFICER_PAGES
  return (
    <div className="shell">
      <aside className="sidebar">
        <p className="wordmark"><Icon name="sun" size={28} />Golden Hour</p>
        <nav aria-label="Pages">
          {groups.map(([name, pages]) => (
            <div key={name}>
              <p>{name}</p>
              {pages.map(([path, label, icon]) => <NavLink key={path} to={path}><Icon name={icon} />{label}</NavLink>)}
            </div>
          ))}
        </nav>
        <CityScene />
      </aside>
      <div className="desk">
        <TopBar />
        <main className="page"><Outlet /></main>
      </div>
    </div>
  )
}
