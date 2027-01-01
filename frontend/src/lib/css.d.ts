import 'react'

declare module 'react' {
  /** Lets a component hand a number to the style sheet. */
  interface CSSProperties {
    [name: `--${string}`]: string | number | undefined
  }
}
