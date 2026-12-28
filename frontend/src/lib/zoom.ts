/** Zoom of the viewer: `x` and `y` are the point of the photo shown at the centre of the frame,
 * from 0 to 1, so that nothing depends on the size of the screen. */
export interface Zoom {
  scale: number
  x: number
  y: number
}

export const WHOLE: Zoom = { scale: 1, x: 0.5, y: 0.5 }
export const MAX_SCALE = 8

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value))

/** Never leave empty space beside the photo. */
export function bounded({ scale, x, y }: Zoom): Zoom {
  const safe = clamp(scale, 1, MAX_SCALE)
  const margin = 0.5 / safe
  return { scale: safe, x: clamp(x, margin, 1 - margin), y: clamp(y, margin, 1 - margin) }
}

/** Zoom while keeping the point under the pointer in place. `at` is a position in the frame. */
export function zoomAt(zoom: Zoom, factor: number, at = { x: 0.5, y: 0.5 }): Zoom {
  const scale = clamp(zoom.scale * factor, 1, MAX_SCALE)
  const shift = 1 / zoom.scale - 1 / scale
  return bounded({ scale, x: zoom.x + (at.x - 0.5) * shift, y: zoom.y + (at.y - 0.5) * shift })
}

export function zoomOn(box: { x: number; y: number; width: number; height: number }): Zoom {
  const scale = clamp(0.5 / Math.max(box.width, box.height), 1, 5)
  return bounded({ scale, x: box.x + box.width / 2, y: box.y + box.height / 2 })
}
