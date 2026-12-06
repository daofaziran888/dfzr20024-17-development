import { request } from './client'
import type { ActionResult, EntryRow, PageResult } from '@/data/types'

const BASE = '/api/review-delegation'

export type DelegationRow = EntryRow & {
  回执编号: string
  编目条目: number
  古籍编号: string
  鉴定领域: string
  审核专家: string
  办理人: string
  审核轮次: number
  委托状态: string
  接续自回执: string
  原意见状态: string
  最终意见编号: string
  委托日期: string
  撤回日期: string
  冲突标记: boolean
  意见链: Array<Record<string, string>>
  审计轨迹: Array<Record<string, string>>
}

async function unwrap(response: Response): Promise<ActionResult & { entry: DelegationRow | null }> {
  const result = await response.json()
  return result as ActionResult & { entry: DelegationRow | null }
}

export async function listDelegations(filters: Record<string, string>): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const response = await request(`${BASE}?${query}`)
  if (!response.ok) throw new Error('委托台账读取失败')
  return (await response.json()) as PageResult
}

export async function createDelegation(values: Record<string, string | number | null>): Promise<ActionResult> {
  const response = await request(BASE, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}

export async function getReceipt(receiptNo: string): Promise<DelegationRow | null> {
  const response = await request(`${BASE}/receipts/${encodeURIComponent(receiptNo)}`)
  if (!response.ok) throw new Error('回执读取失败')
  return (await response.json()) as DelegationRow
}

export async function submitOpinion(receiptNo: string, values: Record<string, string>): Promise<ActionResult> {
  return unwrap(
    await request(`${BASE}/receipts/${encodeURIComponent(receiptNo)}/opinions`, {
      method: 'POST',
      body: JSON.stringify(values),
    }),
  )
}

export async function confirmOpinion(receiptNo: string, values: Record<string, string>): Promise<ActionResult> {
  return unwrap(
    await request(`${BASE}/receipts/${encodeURIComponent(receiptNo)}/confirm`, {
      method: 'POST',
      body: JSON.stringify(values),
    }),
  )
}

export async function withdrawDelegation(receiptNo: string, values: Record<string, string>): Promise<ActionResult> {
  return unwrap(
    await request(`${BASE}/receipts/${encodeURIComponent(receiptNo)}/withdraw`, {
      method: 'POST',
      body: JSON.stringify(values),
    }),
  )
}

export async function getRounds(catalogId: number): Promise<{
  编目条目: number
  轮次: Array<{
    审核轮次: number
    委托链: Array<Record<string, string | boolean>>
    最终确认意见: Record<string, string> | null
    待接续: boolean
  }>
}> {
  const response = await request(`${BASE}/catalogs/${catalogId}/rounds`)
  if (!response.ok) throw new Error('审核轮次读取失败')
  return await response.json()
}
