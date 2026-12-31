// Mirrors backend/src/recipes/schemas.py

export interface Me {
  id: number
  name: string | null
  email: string | null
  /** Photo at the identity provider. */
  picture: string | null
  /** False when the app runs for a single local user. */
  login_enabled: boolean
}

export interface Category {
  name: string
  slug: string
}

export interface CategoryCount extends Category {
  count: number
}

/** Author or site: a display name and a slug for filtering. */
export interface Named {
  name: string
  slug: string
}

export interface NamedCount extends Named {
  count: number
}

export interface RecipeSummary {
  id: number
  title: string
  categories: Category[]
  image: string | null
  site_name: string | null
  site: Named | null
  author: Named | null
  host: string | null
  total_time: number | null
  yields: string | null
  rating: number | null
  ratings_count: number | null
  created_at: string
}

export interface RecipeList {
  count: number
  items: RecipeSummary[]
}

export interface IngredientGroup {
  name: string | null
  ingredients: string[]
}

export interface InstructionGroup {
  name: string | null
  steps: string[]
}

export interface Recipe extends RecipeSummary {
  description: string | null
  prep_time: number | null
  cook_time: number | null
  canonical_url: string | null
  ingredients_count: number
  ingredient_groups: IngredientGroup[]
  instruction_groups: InstructionGroup[]
}
