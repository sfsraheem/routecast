/**
 * Friendly aliases over the types generated from the backend's OpenAPI schema
 * (`npm run gen:api`). Never edit schema.d.ts by hand.
 */
import type { components } from './schema'

type Schemas = components['schemas']

export type Place = Schemas['Place']
export type Trip = Schemas['Trip']
export type Route = Schemas['Route']
export type Checkpoint = Schemas['Checkpoint']
export type Metrics = Schemas['Metrics']
export type Weather = Schemas['Weather']
export type Heatmap = Schemas['Heatmap']
export type Problem = Schemas['Problem']
export type RiskLevelName = Schemas['RiskLevelEnum']
export type HazardLevelName = Schemas['HazardLevelEnum']
export type Hazard = Schemas['HazardEnum']
export type SampleInterval = Schemas['SampleIntervalMiEnum']

export interface TripCreate {
  origin: Place
  destination: Place
  departure_at: string
  load_weight_lb: number
  sample_interval_mi: SampleInterval | null
}
