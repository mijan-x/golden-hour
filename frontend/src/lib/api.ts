/** The only file that talks to the backend. The sign-in cookie travels by itself. */

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let reportAccessProblem: (status: number) => void = () => {}

/** The session listens here, so that a lost sign-in or a suspension shows at once. */
export function onAccessProblem(listener: (status: number) => void) {
  reportAccessProblem = listener
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "Can't reach the server. Check that the backend is running.")
  }
  if (!response.ok) {
    const isSigningIn = path === '/auth/sign-in' || path === '/auth/sign-up'
    if (!isSigningIn && (response.status === 401 || response.status === 403)) reportAccessProblem(response.status)
    throw new ApiError(response.status, await readError(response))
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

/** FastAPI sends a sentence, or a list when a form field is wrong. */
async function readError(response: Response): Promise<string> {
  const body = await response.json().catch(() => null)
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]) {
    const field = detail[0].loc?.at(-1)
    const message = String(detail[0].msg).replace('Value error, ', '')
    return detail[0].type === 'value_error' ? message : `${field}: ${message}`
  }
  return `The server answered with an error (${response.status}). Try again in a moment.`
}

export const get = <T>(path: string) => request<T>('GET', path)
export const post = <T>(path: string, body?: unknown) => request<T>('POST', path, body)
export const put = <T>(path: string, body: unknown) => request<T>('PUT', path, body)
export const remove = (path: string) => request<void>('DELETE', path)
