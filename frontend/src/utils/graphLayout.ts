import type { GraphNode } from '../types'

export const COLUMN_ORDER: Record<string, number> = { fact: 0, document: 1, invoice: 2, purchase_order: 2, vendor: 3, decision: 4, policy: 5, reviewer: 6, outcome: 6 }
export const NODE_W = 156
export const NODE_H = 30
const COL_GAP = 230
const ROW_GAP = 44
const PAD = 24

export interface Layout { positions: Record<string, { x: number; y: number }>; width: number; height: number; columns: string[][] }

/** Deterministic layered layout: one column per node-type group, present columns only, nodes sorted by label. */
export function layoutGraph(nodes: GraphNode[]): Layout {
  const groups = new Map<number, GraphNode[]>()
  for (const n of nodes) {
    const c = COLUMN_ORDER[n.type] ?? 7
    groups.set(c, [...(groups.get(c) ?? []), n])
  }
  const cols = [...groups.keys()].sort((a, b) => a - b)
  const positions: Layout['positions'] = {}
  let maxRows = 1
  cols.forEach((c, ci) => {
    const list = groups.get(c)!.sort((a, b) => a.label.localeCompare(b.label) || a.id.localeCompare(b.id))
    maxRows = Math.max(maxRows, list.length)
    list.forEach((n, ri) => { positions[n.id] = { x: PAD + ci * COL_GAP, y: PAD + ri * ROW_GAP } })
  })
  return { positions, width: PAD * 2 + Math.max(0, cols.length - 1) * COL_GAP + NODE_W, height: PAD * 2 + (maxRows - 1) * ROW_GAP + NODE_H,
    columns: cols.map((c) => groups.get(c)!.map((n) => n.id)) }
}

export const RELATION_COLORS: Record<string, string> = {
  SUPPORTS: '#16a34a', CONTRADICTS: '#dc2626', DERIVED_FROM: '#94a3b8', BELONGS_TO: '#2563eb',
  VIOLATES: '#ea580c', APPROVES: '#059669', REJECTS: '#be123c', RESULTS_IN: '#7c3aed',
}
export const NODE_COLORS: Record<string, string> = {
  fact: '#e2e8f0', document: '#dbeafe', invoice: '#e0e7ff', purchase_order: '#e0e7ff', vendor: '#fef3c7',
  decision: '#0b1f3f', policy: '#fee2e2', reviewer: '#d1fae5', outcome: '#ede9fe',
}
