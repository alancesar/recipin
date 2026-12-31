import type { CategoryCount, Me, NamedCount, Recipe, RecipeList } from './types'

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? '/api'

/** Page address, not a request: it redirects the browser to the identity provider. */
export const LOGIN_URL = `${BASE}/auth/login`

export type ErrorCode =
  | 'unauthenticated'
  | 'recipe_not_found'
  | 'fetch_failed'
  | 'invalid_url'
  | 'not_found'
  | 'network'
  | 'unknown'

export class ApiError extends Error {
  code: ErrorCode
  status?: number

  constructor(code: ErrorCode, message: string, status?: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

export interface RecipeFilters {
  category?: string
  q?: string
  author?: string
  site?: string
  limit?: number
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'content-type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError('network', 'Não foi possível falar com o servidor.')
  }

  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T

  const body = await res.json().catch(() => null)
  const detail = body?.detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail) && detail.code) {
    throw new ApiError(detail.code, detail.message, res.status)
  }
  // FastAPI validation 422: detail is a list of errors
  if (res.status === 422 && Array.isArray(detail)) {
    throw new ApiError('invalid_url', 'Esse link não parece válido.', res.status)
  }
  throw new ApiError('unknown', 'Algo deu errado. Tente de novo.', res.status)
}

export const api = {
  getMe: () => request<Me>('/auth/me'),
  updateMe: (name: string) => request<Me>('/auth/me', { method: 'PUT', body: JSON.stringify({ name }) }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  listRecipes: (filters: RecipeFilters = {}) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, String(value))
    const qs = params.toString()
    return request<RecipeList>(`/recipes${qs ? `?${qs}` : ''}`)
  },
  listCategories: () => request<CategoryCount[]>('/categories'),
  listAuthors: () => request<NamedCount[]>('/authors'),
  listSites: () => request<NamedCount[]>('/sites'),
  getRecipe: (id: number | string) => request<Recipe>(`/recipes/${id}`),
  removeRecipe: (id: number) => request<void>(`/recipes/${id}`, { method: 'DELETE' }),
  createRecipe: (url: string) =>
    request<Recipe>('/recipes', { method: 'POST', body: JSON.stringify({ url }) }),
}
