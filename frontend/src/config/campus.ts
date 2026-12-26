export interface CampusLandmark {
  id: string
  name: string
  areaLabel: string
  lat: number
  lng: number
}

/**
 * Single-campus map configuration and landmark shortcuts.
 * Update coordinates to match your college campus.
 */
export const CAMPUS_CONFIG = {
  name: 'Campus Main Quad',
  center: { lat: 37.4275, lng: -122.1697 },
  defaultZoom: 16,
  /** Bounding box used to restrict Google Places Autocomplete results to campus. */
  bounds: {
    south: 37.415,
    west: -122.185,
    north: 37.44,
    east: -122.155,
  },
  landmarks: [
    {
      id: 'library',
      name: 'Main Library',
      areaLabel: 'Main Library',
      lat: 37.4266,
      lng: -122.167,
    },
    {
      id: 'union',
      name: 'Student Union',
      areaLabel: 'Student Union',
      lat: 37.4241,
      lng: -122.1705,
    },
    {
      id: 'engineering',
      name: 'Engineering Quad',
      areaLabel: 'Engineering Quad',
      lat: 37.4282,
      lng: -122.1742,
    },
    {
      id: 'science',
      name: 'Science Hall',
      areaLabel: 'Science Hall',
      lat: 37.4295,
      lng: -122.1684,
    },
    {
      id: 'dining',
      name: 'Dining Commons',
      areaLabel: 'Dining Commons',
      lat: 37.4252,
      lng: -122.1731,
    },
    {
      id: 'athletics',
      name: 'Athletics Center',
      areaLabel: 'Athletics Center',
      lat: 37.4315,
      lng: -122.1628,
    },
  ] satisfies CampusLandmark[],
} as const

export const ITEM_CATEGORIES = [
  { value: 'electronics', label: 'Electronics' },
  { value: 'keys', label: 'Keys & Access Cards' },
  { value: 'id_wallet', label: 'ID Cards & Wallets' },
  { value: 'bags', label: 'Backpacks & Bags' },
  { value: 'bottles', label: 'Water Bottles & Lunchboxes' },
  { value: 'clothing', label: 'Clothing & Accessories' },
  { value: 'books', label: 'Books & Notebooks' },
  { value: 'other', label: 'Other' },
] as const

export type ItemCategoryValue = (typeof ITEM_CATEGORIES)[number]['value']
