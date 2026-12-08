/**
 * Analytics — Ada2AI
 * Product events go to PostHog (see lib/monitoring.ts). ada2ai.com is self-hosted
 * on nginx, so Vercel Analytics (/_vercel/insights) does not exist there.
 * Safe: all calls are wrapped in try/catch — analytics never breaks the app.
 */
import { captureEvent } from './monitoring'

export function trackEvent(
  eventName: string,
  properties?: Record<string, string | number | boolean>
): void {
  try {
    captureEvent(eventName, properties)
  } catch {
    // Analytics is fire-and-forget — silently ignore failures
  }
}
