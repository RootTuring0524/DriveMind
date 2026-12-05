import type { components } from '../contracts'

export type ItemSource = components['schemas']['ListItem']['source']
export type BusinessItem = NonNullable<components['schemas']['ToolResult']['data']>['items'][number]

export interface Exchange {
  query: string
  via: 'text' | 'voice'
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
}
