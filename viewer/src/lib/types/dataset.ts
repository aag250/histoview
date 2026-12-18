/* Generated from schema/dataset.schema.json by json-schema-to-typescript. Do not edit; run npm run gen:types. */

export type Precision = "day" | "month" | "year" | "decade" | "century" | "circa";
export type Origin = "manual" | "derived";
export type RecordLink = "part_of" | "caused_by" | "related_to";
export type Relation =
  "direct" | "vassal" | "protectorate" | "personal_union" | "occupied" | "contested" | "claimed" | "nominal";
export type Origin1 = "manual" | "derived";
export type TransitionType =
  "union" | "annexation" | "split" | "secession" | "partition" | "cession" | "succession" | "conquest" | "restoration";
export type Side = "in" | "out";
export type Role = "ends" | "continues" | "new" | "gains" | "cedes";
export type ContinuityType = "successor" | "restoration" | "claimed_successor";

/**
 * Root of the viewer data contract: index file, tile file, search index.
 */
export interface Contract {
  index: Dataset;
  tile: Tile;
  search: SearchEntry[];
}
/**
 * The index file (T4): everything except records, which come in tiles
 * listed in `tiles`. A single-file build may still carry `records`.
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
  tiles?: TileRef[];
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
  origin?: Origin;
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
  origin: Origin1;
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
/**
 * One record tile: the records of one importance band whose dates overlap
 * one time bucket (T1-T3).
 */
export interface TileRef {
  key: string;
  /**
   * Relative to the index file
   */
  path: string;
  /**
   * Inclusive lower bound of the band
   */
  min_importance: number;
  /**
   * Exclusive upper bound of the band
   */
  max_importance: number;
  /**
   * Bucket start, JDN
   */
  start: number;
  /**
   * Bucket end, JDN (exclusive)
   */
  end: number;
  count: number;
}
/**
 * Contents of a record tile.
 */
export interface Tile {
  contract?: string;
  records: HistoryRecord[];
  sources: Source[];
}
/**
 * Compact entry of the search index (T4): every record, loaded or not.
 */
export interface SearchEntry {
  id: string;
  title: string;
  start: number;
  importance: number;
  imported: boolean;
  tile: string;
}
