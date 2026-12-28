/** The private workspace of this browser. There are no accounts: a random key, created here and
 * kept in localStorage, is the only link to the inspections. */

const KEY = 'iva.workspace'
const USED = 'iva.used'
const memory = new Map<string, string>() // when the browser refuses storage: lasts until reload

export function readStored(name: string): string | null {
  try {
    return localStorage.getItem(name)
  } catch {
    return memory.get(name) ?? null
  }
}

export function store(name: string, value: string): void {
  memory.set(name, value)
  try {
    localStorage.setItem(name, value)
  } catch {
    // kept in memory
  }
}

function randomKey(): string {
  // randomUUID only exists on https and localhost.
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(32))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export function workspaceKey(): string {
  const stored = readStored(KEY)
  if (stored) return stored
  const created = randomKey()
  store(KEY, created)
  return created
}

/** False for a first visit: the pages can then skip waiting for an empty history. */
export function workspaceHasBeenUsed(): boolean {
  return readStored(USED) === 'yes'
}

export function markWorkspaceUsed(): void {
  store(USED, 'yes')
}
