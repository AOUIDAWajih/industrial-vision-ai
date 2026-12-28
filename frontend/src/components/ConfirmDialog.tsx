import { useEffect, useRef } from 'react'
import { ErrorNote } from './ErrorNote'

interface ConfirmDialogProps {
  open: boolean
  title: string
  note: string
  confirm: string
  cancel: string
  busy: boolean
  error: unknown
  onConfirm: () => void
  onClose: () => void
}

/** Native modal: the browser traps the focus and closes it with Escape. */
export function ConfirmDialog({
  open,
  title,
  note,
  confirm,
  cancel,
  busy,
  error,
  onConfirm,
  onClose,
}: ConfirmDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (open) dialog.current?.showModal()
    else dialog.current?.close()
  }, [open])

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="confirm-title"
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-md bg-panel p-6 text-ink backdrop:bg-stage/60"
    >
      <h2 id="confirm-title" className="text-2xl">
        {title}
      </h2>
      <p className="mt-2">{note}</p>
      {error !== null && (
        <div className="mt-4">
          <ErrorNote error={error} />
        </div>
      )}
      <div className="mt-6 flex flex-wrap justify-end gap-3">
        <button type="button" className="button button-quiet" onClick={onClose}>
          {cancel}
        </button>
        <button type="button" className="button button-danger" disabled={busy} onClick={onConfirm}>
          {confirm}
        </button>
      </div>
    </dialog>
  )
}
