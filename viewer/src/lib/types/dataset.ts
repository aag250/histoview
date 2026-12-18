/* Generated from schema/dataset.schema.json by json-schema-to-typescript. Do not edit; run npm run gen:types. */

export type Precision = "day" | "month" | "year" | "decade" | "century" | "circa";
export type RecordLink = "part_of" | "caused_by" | "related_to";
export type Relation =
  "direct" | "vassal" | "protectorate" | "personal_union" | "occupied" | "contested" | "claimed" | "nominal";
export type Origin = "manual" | "derived";
export type TransitionType =
  "union" | "annexation" | "split" | "secession" | "partition" | "cession" | "succession" | "conquest" | "restoration";
export type Side = "in" | "out";
export type Role = "ends" | "continues" | "new" | "gains" | "cedes";
export type ContinuityType = "successor" | "restoration" | "claimed_successor";

/**
 * Everything the Phase 0 viewer needs, in one file. Phase 1 splits this
 * into an index file (T4) plus tiles (T1-T3).
 */
export interface Dataset {
  contract?: string;
  generated: string;
  /**
   * Default view, JDN
   *
   * @minItems 2
   * @maxItems 2
   */
  time_range: [number, number];
  categories: Category[];
  regions: Region[];
  polities: Polity[];
  sources: Source[];
  records: HistoryRecord[];
  control: Control[];
  transitions: Transition[];
  continuity: Continuity[];
}
export interface Category {
  id: string;
  label: string;
  color: string;
}
export interface Region {
  id: string;
  name: string;
  parent: string | null;
  children: string[];
  depth: number;
}
export interface Polity {
  id: string;
  name: string;
  names: TimedValue[];
  start: FuzzyDate;
  end: FuzzyDate | null;
  government?: string | null;
  capitals: TimedValue[];
  member_of: PolityMembership[];
  color: string;
  importance: Importance;
  sources: string[];
}
export interface TimedValue {
  value: string;
  start?: FuzzyDate | null;
  end?: FuzzyDate | null;
}
export interface FuzzyDate {
  /**
   * Julian Day Number, inclusive
   */
  earliest: number;
  /**
   * Julian Day Number, inclusive
   */
  latest: number;
  precision: Precision;
  text: string;
}
export interface PolityMembership {
  parent: string;
  start?: FuzzyDate | null;
  end?: FuzzyDate | null;
}
export interface Importance {
  computed?: number | null;
  override?: number | null;
  effective: number;
}
export interface Source {
  id: string;
  title: string;
  url?: string | null;
  license?: string | null;
  wikidata?: string | null;
}
export interface HistoryRecord {
  id: string;
  kind: "event" | "span";
  title: string;
  description?: string | null;
  /**
   * Lead text fetched from Wikipedia
   */
  summary?: string | null;
  start: FuzzyDate;
  end: FuzzyDate;
  regions: string[];
  categories: string[];
  primary_category: string;
  importance: Importance;
  sources: string[];
  location?: [number, number] | null;
  relations: RecordRelation[];
  /**
   * imported = from Wikidata, not yet reviewed
   */
  status?: "curated" | "imported";
  qid?: string | null;
}
export interface RecordRelation {
  type: RecordLink;
  target: string;
}
export interface Control {
  id: string;
  polity: string;
  region: string;
  relation: Relation;
  start: FuzzyDate;
  end: FuzzyDate;
  overlord?: string | null;
  share?: number | null;
  origin: Origin;
  sources: string[];
  note?: string | null;
}
export interface Transition {
  id: string;
  type: TransitionType;
  date: FuzzyDate;
  title: string;
  participants: Participant[];
  flows: Flow[];
  /**
   * Regions where the transition is drawn
   */
  regions: string[];
  record?: string | null;
  importance: Importance;
  sources: string[];
}
export interface Participant {
  polity: string;
  side: Side;
  role: Role;
  regions: string[];
}
/**
 * Territory or identity passing from one polity to another at a
 * transition; the edges of the lineage view (FR-V19).
 */
export interface Flow {
  source: string;
  target: string;
  regions: string[];
  share?: number | null;
  /**
   * True if the source continues after the transition
   */
  partial: boolean;
  /**
   * Inferred from roles and regions, not curated
   */
  inferred: boolean;
}
export interface Continuity {
  source: string;
  target: string;
  type: ContinuityType;
  sources: string[];
}
