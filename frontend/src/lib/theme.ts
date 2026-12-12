// Light/dark preference: follows the phone's setting until the user picks one.
export type Theme = 'dark' | 'light'
const KEY = 'planx-theme'

export function currentTheme(): Theme {
  const saved = localStorage.getItem(KEY)
  if (saved === 'dark' || saved === 'light') return saved
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

export function applyTheme(theme: Theme, save = false) {
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#0D0C14' : '#F6F5FA')
  if (save) localStorage.setItem(KEY, theme)
}
