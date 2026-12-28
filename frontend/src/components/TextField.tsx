import { useId } from 'react'

interface TextFieldProps {
  label: string
  hint: string
  value: string
  onChange: (value: string) => void
  unit?: string
  error?: string
}

/** A number typed as text: number inputs refuse the French decimal comma in some browsers. */
export function TextField({ label, hint, value, onChange, unit, error }: TextFieldProps) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <p id={`${id}-hint`} className="text-sm text-soft">
        {hint}
      </p>
      <div className="mt-1.5 flex items-center gap-2">
        <input
          id={id}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={error !== undefined}
          aria-describedby={error ? `${id}-hint ${id}-error` : `${id}-hint`}
          className="field w-32 tabular-nums"
        />
        {unit && <span className="text-soft">{unit}</span>}
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1.5 text-sm font-medium text-bad-ink">
          {error}
        </p>
      )}
    </div>
  )
}
