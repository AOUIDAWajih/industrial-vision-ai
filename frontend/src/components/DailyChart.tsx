import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from 'recharts'
import { useI18n } from '../i18n/context'
import { STATUS_STYLES } from '../lib/status'
import { type DayCounts, STATUSES } from '../types/api'

/** Loaded on demand: the chart library is the heaviest part of the site. */
export default function DailyChart({ days }: { days: DayCounts[] }) {
  const { format } = useI18n()
  const busiest = Math.max(...days.map((day) => STATUSES.reduce((sum, status) => sum + day[status], 0)))

  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart
        data={days}
        margin={{ top: 8, right: 4, bottom: 0, left: 0 }}
        barCategoryGap="22%"
        accessibilityLayer={false}
      >
        <CartesianGrid vertical={false} stroke="var(--color-line)" />
        <XAxis
          dataKey="day"
          tickFormatter={format.calendarDay}
          tick={{ fill: 'var(--color-soft)', fontSize: 14 }}
          tickLine={false}
          axisLine={{ stroke: 'var(--color-line-strong)' }}
          minTickGap={36}
        />
        <YAxis
          allowDecimals={false}
          domain={[0, Math.max(4, busiest)]}
          tick={{ fill: 'var(--color-soft)', fontSize: 14 }}
          tickLine={false}
          axisLine={false}
          width={32}
        />
        <Tooltip cursor={{ fill: 'var(--color-ground)' }} content={DayTooltip} isAnimationActive={false} />
        {STATUSES.map((status) => (
          <Bar
            key={status}
            dataKey={status}
            stackId="day"
            fill={STATUS_STYLES[status].hex}
            stroke="var(--color-panel)"
            strokeWidth={1}
            maxBarSize={28}
            isAnimationActive={false}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

function DayTooltip({ active, payload }: TooltipContentProps) {
  const { t, format } = useI18n()
  const day = payload?.[0]?.payload as DayCounts | undefined
  if (!active || !day) return null
  const present = STATUSES.filter((status) => day[status] > 0)
  if (present.length === 0) return null
  return (
    <div className="rounded-sm bg-ink px-3 py-2 text-sm text-white">
      <p className="font-semibold">{format.calendarDay(day.day)}</p>
      {present.map((status) => (
        <p key={status} className="flex items-center gap-2">
          <span className={`size-2.5 rounded-xs ${STATUS_STYLES[status].fill}`} />
          {t.status[status]}
          <span className="ml-auto pl-3 tabular-nums">{day[status]}</span>
        </p>
      ))}
    </div>
  )
}
