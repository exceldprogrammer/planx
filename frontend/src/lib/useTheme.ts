import { useState } from 'react'
import { applyTheme, currentTheme, type Theme } from './theme'

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme)
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    applyTheme(next, true)
    setTheme(next)
  }
  return [theme, toggle]
}
