// Loads /api/config once and shares it: which optional features (Google, push, email) are switched on.
import { useEffect, useState } from 'react'
import { api, type AppConfig } from './api'

let cached: Promise<AppConfig> | null = null

export function useAppConfig() {
  const [config, setConfig] = useState<AppConfig | null>(null)
  useEffect(() => {
    cached ??= api.config().catch(() => ({ google: false, push_public_key: null, email: false, payments: false }))
    cached.then(setConfig)
  }, [])
  return config
}
