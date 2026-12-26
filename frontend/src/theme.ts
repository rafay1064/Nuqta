import { useSyncExternalStore } from 'react'

export const useDark = () => useSyncExternalStore((tell) => { addEventListener('themechange', tell); return () => removeEventListener('themechange', tell) }, () => document.documentElement.dataset.theme === 'dark')

/** Switch the theme behind a diamond that opens from `from` (or the middle of the window). */
export function flipTheme(from?: HTMLElement) {
  const root = document.documentElement
  const change = () => {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('nuqta-theme', root.dataset.theme)
    dispatchEvent(new Event('themechange'))
  }
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return change()
  const r = from?.getBoundingClientRect()
  const x = r ? r.left + r.width / 2 : innerWidth / 2
  const y = r ? r.top + r.height / 2 : innerHeight / 2
  const far = innerWidth + innerHeight
  const gem = (d: number) => `polygon(${x}px ${y - d}px, ${x + d}px ${y}px, ${x}px ${y + d}px, ${x - d}px ${y}px)`
  void document.startViewTransition(change).ready.then(() => root.animate({ clipPath: [gem(0), gem(far)] }, { duration: 520, easing: 'cubic-bezier(.4,0,.2,1)', pseudoElement: '::view-transition-new(root)' }))
}
