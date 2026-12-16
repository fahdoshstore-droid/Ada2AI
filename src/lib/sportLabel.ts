import { t } from '@/i18n'
const SPORT_LABELS: Record<string, string> = {
  football: t('كرة القدم'), soccer: t('كرة القدم'), basketball: t('كرة السلة'), volleyball: t('كرة الطائرة'),
  swimming: t('سباحة'), athletics: t('ألعاب القوى'), other: t('أخرى'),
}

/** Stored sport values are sometimes English keys; show them in Arabic. */
export function sportLabel(sport: string): string {
  return SPORT_LABELS[sport.trim().toLowerCase()] ?? t(sport)
}
