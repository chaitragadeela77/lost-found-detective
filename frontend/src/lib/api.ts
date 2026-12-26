import type { ItemCategoryValue } from '@/config/campus'
import { env } from '@/lib/env'

export interface HealthPayload {
  status: 'ok'
  service: string
  version: string
  environment: string
  timestamp: string
}

export interface UserProfile {
  id: string
  email: string
  name: string
  department: string
  role: 'student' | 'admin' | string
  blocked: boolean
  thank_you_points: number
  helpful_finder_badge: boolean
}

export interface VisionSuggestion {
  category: ItemCategoryValue
  title: string
  colour: string
  brand: string
  distinctive_marks: string
  ai_analyzed: boolean
}

export interface MyItem {
  id: string
  kind: 'lost' | 'found'
  status: 'open' | 'matched' | 'claimed' | 'returned' | 'closed' | string
  category: ItemCategoryValue
  title: string
  description: string
  colour: string
  brand: string
  secret_details: string
  place_name: string
  occurred_from: string | null
  occurred_to: string | null
  lat: number | null
  lng: number | null
  created_at: string
  preview_urls: string[]
}

export interface BrowseItem {
  id: string
  kind: 'lost' | 'found'
  status: string
  category: ItemCategoryValue
  place_name: string
  occurred_from: string | null
  occurred_to: string | null
  created_at: string
  preview_urls: string[]
}

export interface AgentEvent {
  id: string
  step: string
  summary: string
  created_at: string
}

export interface MatchItemSummary {
  id: string
  kind: 'lost' | 'found'
  category: ItemCategoryValue
  place_name: string
  occurred_from: string | null
  created_at: string
  preview_urls: string[]
}

export interface MatchRecord {
  id: string
  score: number
  tier: 'match' | 'possible' | 'watch'
  status: string
  reasons: string[]
  conflicts: string[]
  breakdown: Record<string, number | boolean | null>
  my_item_id: string
  my_item_title: string
  counterpart: MatchItemSummary
  timeline: AgentEvent[]
  created_at: string
}

export interface MatchesResponse {
  matches: MatchRecord[]
  recent_events: AgentEvent[]
}

export interface ClaimQuestion {
  id: string
  question: string
}

export interface ClaimState {
  id: string
  match_id: string
  status: 'questioning' | 'passed' | 'review' | 'rejected' | string
  attempts: number
  max_attempts: number
  high_value: boolean
  message: string
  questions: ClaimQuestion[]
}

export interface SessionMessage {
  id: string
  session_id: string
  sender_id: string
  sender_role: 'finder' | 'owner'
  body: string
  created_at: string
}

export interface HandoverSession {
  id: string
  claim_id: string
  status: 'scheduled' | 'completed' | 'cancelled' | 'disputed' | string
  my_role: 'finder' | 'owner'
  counterpart_label: 'Finder' | 'Owner'
  item_title: string
  item_category: string
  unblurred_photo_urls: string[]
  suggested_pickup_place: string
  pickup_place: string
  pickup_time: string | null
  pickup_accepted: boolean
  pickup_proposed_by_me: boolean
  has_active_code: boolean
  messages: SessionMessage[]
  created_at: string
}

export interface NotificationItem {
  id: string
  type: string
  title: string
  link: string
  read: boolean
  created_at: string
}

export interface NotificationsResponse {
  notifications: NotificationItem[]
  unread_count: number
}

export interface AdminDashboard {
  open_items: number
  returned_items: number
  total_items: number
  recovery_rate: number
  median_time_to_return_hours: number | null
  top_categories: Array<{ category: string; count: number }>
  loss_hotspots: Array<{ place_name: string; lat: number; lng: number; count: number }>
}

export interface AdminReviewClaim {
  id: string
  match_id: string
  claimant_id: string
  status: string
  attempts: number
  confidence: number
  item_title: string
  item_category: string
  finder_id: string
  questions: Array<{
    id: string
    question: string
    expected_answer: string
    user_answer: string | null
    score: number | null
  }>
  created_at: string
}

export interface AdminReportRow {
  id: string
  reporter_id: string
  target_type: string
  target_id: string
  reason: string
  status: string
  resolution_note: string
  created_at: string
}

export interface AdminAuditEntry {
  id: string
  admin_id: string
  action: string
  target_type: string
  target_id: string
  note: string
  created_at: string
}

export interface CreateItemInput {
  kind: 'lost' | 'found'
  category: ItemCategoryValue
  title: string
  description: string
  colour: string
  brand: string
  secret_details: string
  occurred_from: string | null
  occurred_to: string | null
  lat: number | null
  lng: number | null
  place_name: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function parseErrorDetail(response: Response, fallback: string): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown }
    if (typeof data.detail === 'string' && data.detail.trim()) {
      return data.detail
    }
  } catch {
    // Ignore JSON parse errors
  }
  return fallback
}

export async function fetchApiHealth(signal?: AbortSignal): Promise<HealthPayload> {
  const response = await fetch(`${env.apiBaseUrl}/health`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new ApiError(`Health check failed with status ${response.status}`, response.status)
  }
  return (await response.json()) as HealthPayload
}

export async function fetchMyProfile(accessToken: string): Promise<UserProfile> {
  const response = await fetch(`${env.apiBaseUrl}/me`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Profile request failed (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as UserProfile
}

export async function updateMyProfile(
  accessToken: string,
  payload: { name: string; department: string },
): Promise<UserProfile> {
  const response = await fetch(`${env.apiBaseUrl}/me`, {
    method: 'PATCH',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Profile update failed (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as UserProfile
}

export async function analyzeItemPhotos(
  accessToken: string,
  photos: File[],
  signal?: AbortSignal,
): Promise<VisionSuggestion> {
  const form = new FormData()
  for (const file of photos) {
    form.append('photos', file)
  }
  const response = await fetch(`${env.apiBaseUrl}/items/analyze-photos`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: form,
    signal,
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Photo analysis failed (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as VisionSuggestion
}

export async function createItemReport(
  accessToken: string,
  payload: CreateItemInput,
  photos: File[],
): Promise<MyItem> {
  const form = new FormData()
  form.append('payload', JSON.stringify(payload))
  for (const file of photos) {
    form.append('photos', file)
  }
  const response = await fetch(`${env.apiBaseUrl}/items`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: form,
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not submit report (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as MyItem
}

export async function fetchMyItems(accessToken: string): Promise<MyItem[]> {
  const response = await fetch(`${env.apiBaseUrl}/items/mine`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not load your reports (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as MyItem[]
}

export async function updateMyItem(
  accessToken: string,
  itemId: string,
  payload: Partial<CreateItemInput> & { status?: 'open' | 'closed' },
): Promise<MyItem> {
  const response = await fetch(`${env.apiBaseUrl}/items/${itemId}`, {
    method: 'PATCH',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not update report (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as MyItem
}

export async function fetchBrowseItems(
  accessToken: string,
  filters: {
    kind?: 'lost' | 'found' | ''
    category?: ItemCategoryValue | ''
    area?: string
    date_from?: string
    date_to?: string
  },
): Promise<BrowseItem[]> {
  const params = new URLSearchParams()
  if (filters.kind) params.set('kind', filters.kind)
  if (filters.category) params.set('category', filters.category)
  if (filters.area?.trim()) params.set('area', filters.area.trim())
  if (filters.date_from) params.set('date_from', new Date(filters.date_from).toISOString())
  if (filters.date_to) params.set('date_to', new Date(filters.date_to).toISOString())

  const query = params.toString()
  const response = await fetch(`${env.apiBaseUrl}/items/browse${query ? `?${query}` : ''}`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not load browse items (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as BrowseItem[]
}

export async function fetchMyMatches(accessToken: string): Promise<MatchesResponse> {
  const response = await fetch(`${env.apiBaseUrl}/matches`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not load matches (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as MatchesResponse
}

export async function runMatchingJobs(accessToken: string): Promise<{ processed: number }> {
  const response = await fetch(`${env.apiBaseUrl}/matches/run-jobs`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not run matching (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as { processed: number }
}

export async function startClaim(accessToken: string, matchId: string): Promise<ClaimState> {
  const response = await fetch(`${env.apiBaseUrl}/claims/start`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ match_id: matchId }),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not start claim (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as ClaimState
}

export async function fetchClaimState(accessToken: string, claimId: string): Promise<ClaimState> {
  const response = await fetch(`${env.apiBaseUrl}/claims/${claimId}`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not load claim (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as ClaimState
}

export async function submitClaimAnswers(
  accessToken: string,
  claimId: string,
  answers: Array<{ question_id: string; answer: string }>,
): Promise<ClaimState> {
  const response = await fetch(`${env.apiBaseUrl}/claims/${claimId}/answer`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ answers }),
  })
  if (!response.ok) {
    const detail = await parseErrorDetail(response, `Could not submit answers (${response.status})`)
    throw new ApiError(detail, response.status)
  }
  return (await response.json()) as ClaimState
}

export async function fetchSessions(accessToken: string): Promise<HandoverSession[]> {
  const response = await fetch(`${env.apiBaseUrl}/sessions`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not load sessions'), response.status)
  }
  return (await response.json()) as HandoverSession[]
}

export async function sendSessionMessage(
  accessToken: string,
  sessionId: string,
  body: string,
): Promise<SessionMessage> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/messages`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ body }),
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not send message'), response.status)
  }
  return (await response.json()) as SessionMessage
}

export async function proposeOrAcceptPickup(
  accessToken: string,
  sessionId: string,
  payload: { pickup_place?: string; pickup_time?: string; accept?: boolean },
): Promise<{ pickup_accepted: boolean; pickup_place: string; pickup_time: string | null }> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/pickup`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not update pickup'), response.status)
  }
  return (await response.json()) as {
    pickup_accepted: boolean
    pickup_place: string
    pickup_time: string | null
  }
}

export async function generateHandoverCode(
  accessToken: string,
  sessionId: string,
): Promise<{ code: string; expires_at: string }> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/handover-code`, {
    method: 'POST',
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not generate code'), response.status)
  }
  return (await response.json()) as { code: string; expires_at: string }
}

export async function confirmHandoverCode(
  accessToken: string,
  sessionId: string,
  code: string,
): Promise<{ status: string }> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/confirm-handover`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ code }),
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not confirm handover'), response.status)
  }
  return (await response.json()) as { status: string }
}

export async function cancelHandoverSession(
  accessToken: string,
  sessionId: string,
): Promise<{ status: string }> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/cancel`, {
    method: 'POST',
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not cancel session'), response.status)
  }
  return (await response.json()) as { status: string }
}

export async function reportSessionUser(
  accessToken: string,
  sessionId: string,
  reason: string,
): Promise<{ status: string }> {
  const response = await fetch(`${env.apiBaseUrl}/sessions/${sessionId}/report-user`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ reason }),
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not submit report'), response.status)
  }
  return (await response.json()) as { status: string }
}

export async function fetchNotifications(accessToken: string): Promise<NotificationsResponse> {
  const response = await fetch(`${env.apiBaseUrl}/notifications`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response, 'Could not load notifications'), response.status)
  }
  return (await response.json()) as NotificationsResponse
}

export async function markNotificationRead(accessToken: string, id: string): Promise<void> {
  await fetch(`${env.apiBaseUrl}/notifications/${id}/read`, {
    method: 'PATCH',
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}

export async function markAllNotificationsRead(accessToken: string): Promise<void> {
  await fetch(`${env.apiBaseUrl}/notifications/read-all`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}

export async function fetchAdminDashboard(accessToken: string): Promise<AdminDashboard> {
  const res = await fetch(`${env.apiBaseUrl}/admin/dashboard`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Admin access required'), res.status)
  return (await res.json()) as AdminDashboard
}

export async function fetchAdminClaims(accessToken: string): Promise<AdminReviewClaim[]> {
  const res = await fetch(`${env.apiBaseUrl}/admin/claims`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not load review queue'), res.status)
  return (await res.json()) as AdminReviewClaim[]
}

export async function decideAdminClaim(
  accessToken: string,
  claimId: string,
  decision: 'approve' | 'reject',
  note: string,
): Promise<void> {
  const res = await fetch(`${env.apiBaseUrl}/admin/claims/${claimId}/decide`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ decision, note }),
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Decision failed'), res.status)
}

export async function fetchAdminReports(accessToken: string): Promise<AdminReportRow[]> {
  const res = await fetch(`${env.apiBaseUrl}/admin/reports`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not load reports'), res.status)
  return (await res.json()) as AdminReportRow[]
}

export async function resolveAdminReport(
  accessToken: string,
  reportId: string,
  statusVal: 'resolved' | 'dismissed',
  note: string,
): Promise<void> {
  const res = await fetch(`${env.apiBaseUrl}/admin/reports/${reportId}/resolve`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ status: statusVal, note }),
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not resolve report'), res.status)
}

export async function adminBlockUser(
  accessToken: string,
  userId: string,
  blocked: boolean,
  note: string,
): Promise<void> {
  const res = await fetch(`${env.apiBaseUrl}/admin/users/${userId}/block`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ blocked, note }),
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not update user'), res.status)
}

export async function adminRemoveItem(
  accessToken: string,
  itemId: string,
  note: string,
): Promise<void> {
  const res = await fetch(`${env.apiBaseUrl}/admin/items/${itemId}/remove`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ note }),
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not remove item'), res.status)
}

export async function fetchAdminAuditLogs(accessToken: string): Promise<AdminAuditEntry[]> {
  const res = await fetch(`${env.apiBaseUrl}/admin/audit-logs`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
  })
  if (!res.ok) throw new ApiError(await parseErrorDetail(res, 'Could not load audit log'), res.status)
  return (await res.json()) as AdminAuditEntry[]
}
