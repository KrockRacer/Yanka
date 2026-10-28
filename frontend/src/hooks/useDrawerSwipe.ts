import { useEffect, useRef, type RefObject } from 'react'

type Options = {
  enabled: boolean
  open: boolean
  shellRef: RefObject<HTMLElement | null>
  sidebarRef: RefObject<HTMLElement | null>
  onOpen: () => void
  onClose: () => void
}

const PROGRESS_VAR = '--drawer-progress'
const DRAGGING_CLASS = 'drawer-dragging'
const AXIS_LOCK_PX = 8
const FLICK_SPEED = 0.45 // px/ms

// Не перехватываем жест, если палец стартовал в месте, где свайп нужен самому элементу.
function shouldIgnore(target: EventTarget | null) {
  if (!(target instanceof Element)) return false
  if (target.closest('textarea, input, select, [contenteditable="true"], [role="dialog"], [role="slider"]')) {
    return true
  }
  for (let el: Element | null = target; el && el !== document.body; el = el.parentElement) {
    if (el.scrollWidth <= el.clientWidth) continue
    const overflowX = getComputedStyle(el).overflowX
    if (overflowX === 'auto' || overflowX === 'scroll') return true
  }
  return false
}

const clamp = (value: number) => Math.min(1, Math.max(0, value))

/**
 * Свайп для бокового меню: вправо открывает, влево закрывает.
 * Меню едет за пальцем (через CSS-переменную --drawer-progress), а при отпускании
 * либо доезжает, либо возвращается, в зависимости от дистанции и скорости.
 */
export function useDrawerSwipe({ enabled, open, shellRef, sidebarRef, onOpen, onClose }: Options) {
  const openRef = useRef(open)
  const onOpenRef = useRef(onOpen)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    openRef.current = open
    onOpenRef.current = onOpen
    onCloseRef.current = onClose
  })

  // После смены состояния класс .drawer-open сам задаёт позицию, ручное значение больше не нужно.
  useEffect(() => {
    shellRef.current?.style.removeProperty(PROGRESS_VAR)
  }, [open, enabled, shellRef])

  useEffect(() => {
    if (!enabled) return
    const shell = shellRef.current
    if (!shell) return
    const shellElement: HTMLElement = shell

    let tracking = false
    let axis: 'x' | 'y' | null = null
    let startX = 0
    let startY = 0
    let startTime = 0
    let width = 320
    let progress = 0

    function reset() {
      tracking = false
      axis = null
      shellElement.classList.remove(DRAGGING_CLASS)
    }

    function handleStart(event: TouchEvent) {
      if (event.touches.length !== 1 || shouldIgnore(event.target)) {
        tracking = false
        return
      }
      const touch = event.touches[0]
      tracking = true
      axis = null
      startX = touch.clientX
      startY = touch.clientY
      startTime = event.timeStamp
      width = sidebarRef.current?.offsetWidth || 320
      progress = openRef.current ? 1 : 0
    }

    function handleMove(event: TouchEvent) {
      if (!tracking) return
      const touch = event.touches[0]
      const dx = touch.clientX - startX
      const dy = touch.clientY - startY

      if (!axis) {
        if (Math.abs(dx) < AXIS_LOCK_PX && Math.abs(dy) < AXIS_LOCK_PX) return
        axis = Math.abs(dx) > Math.abs(dy) * 1.3 ? 'x' : 'y'
      }
      if (axis === 'y') {
        tracking = false
        return
      }

      const base = openRef.current ? 1 : 0
      progress = clamp(base + dx / width)
      shellElement.classList.add(DRAGGING_CLASS)
      shellElement.style.setProperty(PROGRESS_VAR, String(progress))
    }

    function handleEnd(event: TouchEvent) {
      if (!tracking || axis !== 'x') {
        reset()
        return
      }

      const touch = event.changedTouches[0]
      const dx = touch.clientX - startX
      const elapsed = Math.max(1, event.timeStamp - startTime)
      const speed = dx / elapsed
      const wasOpen = openRef.current

      const nextOpen = wasOpen
        ? !(progress < 0.6 || speed < -FLICK_SPEED)
        : progress > 0.4 || speed > FLICK_SPEED

      reset()

      if (nextOpen === wasOpen) {
        // отмена: убираем ручное значение, меню плавно вернётся на место
        shellElement.style.removeProperty(PROGRESS_VAR)
        return
      }

      // фиксируем конечную позицию, чтобы не было рывка до перерисовки React
      shellElement.style.setProperty(PROGRESS_VAR, nextOpen ? '1' : '0')
      if (nextOpen) onOpenRef.current()
      else onCloseRef.current()
    }

    function handleCancel() {
      if (axis === 'x') shellElement.style.removeProperty(PROGRESS_VAR)
      reset()
    }

    document.addEventListener('touchstart', handleStart, { passive: true })
    document.addEventListener('touchmove', handleMove, { passive: true })
    document.addEventListener('touchend', handleEnd, { passive: true })
    document.addEventListener('touchcancel', handleCancel, { passive: true })
    return () => {
      document.removeEventListener('touchstart', handleStart)
      document.removeEventListener('touchmove', handleMove)
      document.removeEventListener('touchend', handleEnd)
      document.removeEventListener('touchcancel', handleCancel)
      reset()
    }
  }, [enabled, shellRef, sidebarRef])
}
