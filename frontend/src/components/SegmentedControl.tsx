import { useId } from 'react'

interface SegmentedControlProps<T extends string> {
  label: string
  options: { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
  tone?: 'light' | 'stage'
}

/** Native radio buttons, so that arrow keys and screen readers work as expected. */
export function SegmentedControl<T extends string>({
  label,
  options,
  value,
  onChange,
  tone = 'light',
}: SegmentedControlProps<T>) {
  const name = useId()
  const stage = tone === 'stage'
  return (
    <fieldset
      className={`flex rounded-sm border p-0.5 ${stage ? 'border-stage-line bg-stage-raised' : 'border-line-strong bg-panel'}`}
    >
      <legend className="sr-only">{label}</legend>
      {options.map((option) => (
        <label
          key={option.value}
          className={`flex min-h-9 flex-1 items-center justify-center rounded-xs px-3 text-center text-sm font-semibold whitespace-nowrap transition-colors has-focus-visible:outline-3 has-focus-visible:outline-offset-2 ${
            stage
              ? 'text-stage-soft hover:text-white has-checked:bg-white has-checked:text-ink has-focus-visible:outline-white'
              : 'text-soft hover:text-ink has-checked:bg-ink has-checked:text-white has-focus-visible:outline-blue'
          }`}
        >
          <input
            type="radio"
            className="sr-only"
            name={name}
            value={option.value}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  )
}
