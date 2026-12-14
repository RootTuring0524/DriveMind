import type { components } from '../contracts'

export type ItemSource = components['schemas']['ListItem']['source']
export type BusinessItem = NonNullable<components['schemas']['ToolResult']['data']>['items'][number]
export type Speaker = NonNullable<components['schemas']['TurnRequest']['speaker']>

export interface Exchange {
  query: string
  via: 'text' | 'voice'
  speaker: Speaker
  answer: components['schemas']['TurnResult']
}

export interface MapEntry {
  refId: string
  kind: 'poi' | 'dining' | 'route'
  label: string
  /** Kept on markers so Mock entries are never presented as real positioning. */
  source: ItemSource
  longitude: number
  latitude: number
  path?: [number, number][]
  /** Route-only display metadata (actual values from the server route item). */
  routeIndex?: number
  distanceM?: number
  durationS?: number
  badges?: string[]
  tollsCny?: number
}
