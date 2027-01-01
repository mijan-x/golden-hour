import { useId, useState, type ComponentProps, type ReactNode } from 'react'
import { Icon, type IconName } from './Icon'

/** A field on the glass card: its label, an icon, and the control inside one frame. */
function Frame({ id, label, icon, children }: { id: string; label: string; icon: IconName; children: ReactNode }) {
  return (
    <div className="gate-field">
      <label htmlFor={id}>{label}</label>
      <div className="gate-input"><Icon name={icon} />{children}</div>
    </div>
  )
}

export function GateInput({ label, icon, ...input }: { label: string; icon: IconName } & ComponentProps<'input'>) {
  const id = useId()
  return <Frame id={id} label={label} icon={icon}><input id={id} {...input} /></Frame>
}

export function GatePassword({ label, ...input }: { label: string } & ComponentProps<'input'>) {
  const id = useId()
  const [isShown, setIsShown] = useState(false)
  return (
    <Frame id={id} label={label} icon="lock">
      <input id={id} {...input} type={isShown ? 'text' : 'password'} />
      <button type="button" className={isShown ? 'gate-eye gate-eye-on' : 'gate-eye'} aria-pressed={isShown} aria-label="Show what I typed" onClick={() => setIsShown(!isShown)}><Icon name="eye" /></button>
    </Frame>
  )
}

export function GateSelect({ label, icon, children, ...select }: { label: string; icon: IconName } & ComponentProps<'select'>) {
  const id = useId()
  return <Frame id={id} label={label} icon={icon}><select id={id} {...select}>{children}</select></Frame>
}
