import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- cross-module APIs ----
export function fetchTrenchGrid(siteCode = '') {
  return fetchJson<{ ok: boolean; grid: any[]; count: number }>(
    `/api/trench-grid?site_code=${encodeURIComponent(siteCode)}`,
  )
}

export function fetchStratumProfile(trenchCode = '') {
  return fetchJson<{ ok: boolean; profile: any[]; count: number }>(
    `/api/stratum-profile?trench_code=${encodeURIComponent(trenchCode)}`,
  )
}

export function fetchRestorationProgress() {
  return fetchJson<{ ok: boolean; total: number; completed: number; in_progress: number; pending: number; redo: number; completion_rate: number; env_issues: number; items: any[] }>(
    '/api/restoration-progress',
  )
}

// ---- 受众共享权限 / 预展照片通行回执 ----

export async function deliverPreview(body: {
  通知编号: string
  讲解员: string
  预展?: string
  回执编号?: string
}): Promise<Record<string, any>> {
  const response = await request('/api/preview-pass/deliver', {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return await response.json()
}

export function fetchPreviewPass(passNo: string) {
  return fetchJson<Record<string, any>>(
    `/api/preview-pass/verify?pass_no=${encodeURIComponent(passNo)}`,
  )
}

export function fetchSharingCapabilities(sharingId: number) {
  return fetchJson<Record<string, any>>(
    `/api/audience-sharing/${sharingId}/capabilities`,
  )
}

export function fetchDeliveryStatus(sharingId: number, notificationNo: string, recipient: string) {
  return fetchJson<Record<string, any>>(
    `/api/audience-sharing/${sharingId}/delivery?notification_no=${encodeURIComponent(notificationNo)}&recipient=${encodeURIComponent(recipient)}`,
  )
}

export function fetchNotificationAudit(outreachId: number) {
  return fetchJson<Record<string, any>>(
    `/api/outreach-notifications/${outreachId}`,
  )
}

export function fetchOutreachReview(outreachId: number) {
  return fetchJson<Record<string, any>>(
    `/api/outreach-review/${outreachId}`,
  )
}
