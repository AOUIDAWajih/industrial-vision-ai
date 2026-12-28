/** French puts a non-breaking space before : ; ? ! % » and after «. Messages are written with
 * ordinary spaces and converted here, so that no line can start with a lonely punctuation mark. */
function fixText(text: string): string {
  return text.replace(/ ([:;?!%»])/g, '\u00a0$1').replace(/« /g, '«\u00a0')
}

export function withFrenchSpaces<T>(value: T): T {
  if (typeof value === 'string') return fixText(value) as T
  if (typeof value === 'function') {
    return ((...args: unknown[]) => withFrenchSpaces(value(...args))) as T
  }
  if (Array.isArray(value)) return value.map(withFrenchSpaces) as T
  if (typeof value === 'object' && value !== null) {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, withFrenchSpaces(item)])) as T
  }
  return value
}
