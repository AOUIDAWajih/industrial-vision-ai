import { Maximize, ZoomIn, ZoomOut } from 'lucide-react'
import { type PointerEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { useImage } from '../hooks/queries'
import { useI18n } from '../i18n/context'
import { smoothPath } from '../lib/path'
import { bounded, WHOLE, type Zoom, zoomAt } from '../lib/zoom'
import type { InspectionDetail } from '../types/api'
import { BlobImage } from './BlobImage'
import { SegmentedControl } from './SegmentedControl'

type View = 'original' | 'regions' | 'heatmap' | 'mask'

interface ViewerProps {
  inspection: InspectionDetail
  zoom: Zoom
  onZoom: (zoom: Zoom) => void
  /** Region to emphasise, by position. */
  selected: number | null
  onSelect: (position: number) => void
}

export function Viewer({ inspection, zoom, onZoom, selected, onSelect }: ViewerProps) {
  const { t, format } = useI18n()
  const [view, setView] = useState<View>(inspection.status === 'CONFORMING' ? 'original' : 'regions')
  const [strength, setStrength] = useState(0.8)

  const photo = useImage(inspection.images.original)
  const heat = useImage(inspection.images.heatmap, view === 'heatmap')
  const mask = useImage(inspection.images.mask, view === 'mask')
  const failed = photo.isError || (view === 'heatmap' && heat.isError) || (view === 'mask' && mask.isError)

  const views = (['original', 'regions', 'heatmap', 'mask'] as const).map((value) => ({
    value,
    label: t.result.views[value],
  }))

  return (
    <section aria-label={t.result.view} className="on-stage overflow-hidden rounded-md bg-stage text-white">
      <div className="p-3">
        <SegmentedControl label={t.result.view} options={views} value={view} onChange={setView} tone="stage" />
      </div>

      <Frame ratio={inspection.image_width / inspection.image_height} zoom={zoom} onZoom={onZoom}>
        {photo.data && view !== 'mask' && (
          <BlobImage
            blob={photo.data}
            alt={t.result.imageAlt(inspection.reference)}
            draggable={false}
            className="size-full"
          />
        )}
        {heat.data && view === 'heatmap' && (
          <BlobImage
            blob={heat.data}
            alt=""
            draggable={false}
            className="absolute inset-0 size-full"
            style={{ opacity: strength }}
          />
        )}
        {mask.data && view === 'mask' && (
          <BlobImage blob={mask.data} alt={t.result.maskAlt} draggable={false} className="size-full" />
        )}
        {photo.data && view === 'regions' && (
          <Outlines inspection={inspection} scale={zoom.scale} selected={selected} onSelect={onSelect} />
        )}
      </Frame>

      <div className="flex flex-wrap items-center justify-between gap-3 p-3">
        <p className="max-w-[52ch] flex-1 basis-56 text-sm text-stage-soft">
          {failed ? t.result.imageMissing : t.result.viewNotes[view]}
        </p>
        <div className="flex gap-1.5">
          <ZoomButton
            label={t.result.zoomOut}
            disabled={zoom.scale === 1}
            onClick={() => onZoom(zoomAt(zoom, 1 / 1.6))}
          >
            <ZoomOut aria-hidden className="size-5" />
          </ZoomButton>
          <ZoomButton label={t.result.zoomIn} disabled={zoom.scale >= 8} onClick={() => onZoom(zoomAt(zoom, 1.6))}>
            <ZoomIn aria-hidden className="size-5" />
          </ZoomButton>
          <ZoomButton label={t.result.zoomReset} disabled={zoom.scale === 1} onClick={() => onZoom(WHOLE)}>
            <Maximize aria-hidden className="size-5" />
          </ZoomButton>
        </div>
        {view === 'heatmap' && (
          <label className="flex w-full items-center gap-3 text-sm text-stage-soft">
            <span className="whitespace-nowrap">{t.result.opacity}</span>
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={strength * 100}
              onChange={(event) => setStrength(Number(event.target.value) / 100)}
              className="h-11 flex-1 accent-white"
            />
            <span className="w-12 text-right tabular-nums">{format.percent(strength)}</span>
          </label>
        )}
      </div>
    </section>
  )
}

interface ZoomButtonProps {
  label: string
  disabled: boolean
  onClick: () => void
  children: ReactNode
}

function ZoomButton({ label, disabled, onClick, children }: ZoomButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="grid size-11 place-items-center rounded-sm border border-stage-line bg-stage-raised text-white transition-colors enabled:hover:border-white disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
    </button>
  )
}

interface FrameProps {
  ratio: number
  zoom: Zoom
  onZoom: (zoom: Zoom) => void
  children: ReactNode
}

/** Pan and zoom with a mouse, a trackpad or fingers. The buttons give the same to the keyboard. */
function Frame({ ratio, zoom, onZoom, children }: FrameProps) {
  const { t } = useI18n()
  const frame = useRef<HTMLDivElement>(null)
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const latest = useRef({ zoom, onZoom })
  const travelled = useRef(0)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    latest.current = { zoom, onZoom }
  }, [zoom, onZoom])

  const place = (event: { clientX: number; clientY: number }) => {
    const box = frame.current?.getBoundingClientRect()
    if (!box?.width) return { x: 0.5, y: 0.5 }
    return { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height }
  }

  // React listens to the wheel passively: the page zoom could not be prevented from there.
  useEffect(() => {
    const element = frame.current
    if (!element) return
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return // an ordinary wheel scrolls the page
      event.preventDefault()
      latest.current.onZoom(zoomAt(latest.current.zoom, Math.exp(-event.deltaY / 200), place(event)))
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [])

  const move = (event: PointerEvent) => {
    const before = pointers.current.get(event.pointerId)
    if (!before) return
    const now = place(event)
    const others = [...pointers.current.entries()].filter(([id]) => id !== event.pointerId).map(([, at]) => at)
    pointers.current.set(event.pointerId, now)
    travelled.current += Math.hypot(now.x - before.x, now.y - before.y)
    if (others.length === 1) {
      const other = others[0]
      const distance = (at: { x: number; y: number }) => Math.hypot(at.x - other.x, at.y - other.y)
      const middle = { x: (now.x + other.x) / 2, y: (now.y + other.y) / 2 }
      onZoom(zoomAt(zoom, distance(now) / Math.max(0.01, distance(before)), middle))
    } else if (others.length === 0 && zoom.scale > 1) {
      onZoom(
        bounded({
          scale: zoom.scale,
          x: zoom.x - (now.x - before.x) / zoom.scale,
          y: zoom.y - (now.y - before.y) / zoom.scale,
        }),
      )
    }
  }

  const release = (event: PointerEvent) => {
    pointers.current.delete(event.pointerId)
    setDragging(pointers.current.size > 0)
  }

  return (
    <div
      ref={frame}
      title={zoom.scale === 1 ? t.result.zoomHint : undefined}
      className={`relative w-full overflow-hidden select-none ${zoom.scale > 1 ? 'touch-none' : 'touch-pan-y'} ${
        zoom.scale === 1 ? '' : dragging ? 'cursor-grabbing' : 'cursor-grab'
      }`}
      style={{ aspectRatio: ratio }}
      onPointerDown={(event) => {
        pointers.current.set(event.pointerId, place(event))
        travelled.current = 0
        setDragging(true)
      }}
      onPointerMove={move}
      onPointerUp={release}
      onPointerCancel={release}
      onPointerLeave={release}
      onClickCapture={(event) => {
        if (travelled.current > 0.01) event.stopPropagation() // end of a drag, not a click
      }}
      onDoubleClick={(event) => onZoom(zoom.scale >= 5 ? WHOLE : zoomAt(zoom, 2.2, place(event)))}
    >
      <div
        className={`absolute inset-0 origin-top-left ${dragging ? '' : 'transition-transform duration-300 ease-out'}`}
        style={{
          transform: `translate(${50 - 100 * zoom.x * zoom.scale}%, ${50 - 100 * zoom.y * zoom.scale}%) scale(${zoom.scale})`,
        }}
      >
        {children}
      </div>
    </div>
  )
}

interface OutlinesProps {
  inspection: InspectionDetail
  scale: number
  selected: number | null
  onSelect: (position: number) => void
}

/** Drawn here rather than in the picture, to stay thin and sharp at any zoom. */
function Outlines({ inspection, scale, selected, onSelect }: OutlinesProps) {
  const { image_width: width, image_height: height, regions, unlocalised_peak: peak } = inspection
  const unit = Math.max(width, height) / 100 / scale
  return (
    <svg aria-hidden viewBox={`0 0 ${width} ${height}`} className="absolute inset-0 size-full">
      {regions.map(({ position, bbox, contours }) => {
        const outline = contours.map(smoothPath).join('')
        const active = position === selected
        const above = bbox.y > 6 * unit
        return (
          <g
            key={position}
            onClick={() => onSelect(position)}
            className="cursor-pointer transition-opacity"
            opacity={selected === null || active ? 1 : 0.45}
          >
            <path
              d={outline}
              fillRule="evenodd"
              className="stroke-stage"
              strokeOpacity={0.6}
              strokeWidth={0.9 * unit}
              fill="none"
            />
            <path
              d={outline}
              fillRule="evenodd"
              className="fill-mark stroke-mark"
              fillOpacity={active ? 0.16 : 0.04}
              strokeWidth={0.45 * unit}
            />
            <rect {...bbox} fill="none" className="stroke-frame" strokeWidth={(active ? 0.5 : 0.25) * unit} />
            <rect
              x={bbox.x}
              y={above ? bbox.y - 5 * unit : bbox.y + bbox.height}
              width={4.6 * unit}
              height={5 * unit}
              className="fill-frame"
            />
            <text
              x={bbox.x + 2.3 * unit}
              y={(above ? bbox.y - 5 * unit : bbox.y + bbox.height) + 3.8 * unit}
              textAnchor="middle"
              fontSize={4 * unit}
              className="fill-ink font-display font-semibold"
            >
              {position}
            </text>
          </g>
        )
      })}
      {peak && (
        <g className="stroke-frame" fill="none" strokeWidth={0.5 * unit}>
          <circle cx={peak.x} cy={peak.y} r={5 * unit} />
          <path d={`M${peak.x - 8 * unit} ${peak.y}h${16 * unit}M${peak.x} ${peak.y - 8 * unit}v${16 * unit}`} />
        </g>
      )}
    </svg>
  )
}
