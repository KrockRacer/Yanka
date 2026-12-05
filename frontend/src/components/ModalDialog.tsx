import { useLayoutEffect, useRef, type ReactNode } from 'react'

type Props = {
  labelledBy: string
  describedBy: string
  onDismiss: () => void
  busy?: boolean
  cardClassName?: string
  dismissOnBackdrop?: boolean
  children: ReactNode
}

export default function ModalDialog({
  labelledBy, describedBy, onDismiss, busy, cardClassName, dismissOnBackdrop, children,
}: Props) {
  const ref = useRef<HTMLDialogElement>(null)

  useLayoutEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    dialog.showModal()
    return () => dialog.close()
  }, [])

  return (
    <dialog
      ref={ref}
      className="modal-backdrop native-modal"
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onDismiss()
      }}
      onClick={(event) => {
        if (dismissOnBackdrop && !busy && event.target === event.currentTarget) onDismiss()
      }}
    >
      <div className={cardClassName ? `modal-card ${cardClassName}` : 'modal-card'}>{children}</div>
    </dialog>
  )
}
