/** Closed curve through the middle of each side of the polygon. Contours come from a coarse map
 * (about 3 photo pixels per step): this rounds the steps without moving the outline. */
export function smoothPath(points: [number, number][]): string {
  if (points.length < 3) return ''
  const middle = ([ax, ay]: [number, number], [bx, by]: [number, number]) =>
    `${((ax + bx) / 2).toFixed(1)} ${((ay + by) / 2).toFixed(1)}`
  const start = middle(points[points.length - 1], points[0])
  const curves = points.map((point, index) => {
    const next = points[(index + 1) % points.length]
    return `Q${point[0].toFixed(1)} ${point[1].toFixed(1)} ${middle(point, next)}`
  })
  return `M${start}${curves.join('')}Z`
}
