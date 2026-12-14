import { create } from 'zustand'
export type Point = { x: number; y: number }
export type Vertex = Point & {
  id: number
  outlet: boolean
  ignoreRepair: boolean
  inlet: boolean
  inflow: number | null
  elevation: number | null
}
export type Edge = {
  id: number
  a: number
  b: number
  group: number
  diameter: number
  closed: boolean
  manual: boolean
}
export type Group = { id: number; color: string; name: string }
export type Graph = { nodes: Vertex[]; edges: Edge[]; groups: Group[]; scale: number }
export type Gap = {
  createsCycle: boolean
  bend: boolean
  a: number
  b: number
  pixels: number
  corner?: Point
}
export type Tap = Point & { createsCycle: boolean; node: number; edge: number; pixels: number }
export type Snapshot = { graph: Graph; gaps: Gap[]; taps: Tap[]; gapLimit?: number }
export type Mark = Point & { pipe: boolean }
export type Result = Snapshot & {
  ms: number
  edited?: boolean
  notes?: string[]
  seeds?: Mark[]
  guideRange?: number
  patterns?: boolean
}
export type Settings = {
  pdf_styles: string[]
  threshold: number
  width: number
  minimum: number
  gap: number
  tolerance: number
  resolution: number
  page: number
  color: string | null
  color_range: number
  denoise: boolean
  invert: boolean
  roi: number[] | null
}
export type Drawing = {
  guidance?: { marks: Mark[]; tolerance: number; patterns?: boolean; guideRange?: number }
  recommended: string
  reason: string
  pdfStyles: Record<string, number>
  outletLabels: (Point & { label: string; source?: string })[]
  width: number
  height: number
  image: string
  settings: Settings
  results: Record<string, Result>
  pages: number
  warnings: string[]
}
export type Mode = 'plan' | 'compare' | 'sim'
export type Tool =
  | 'pointer'
  | 'hand'
  | 'connect'
  | 'draw'
  | 'split'
  | 'outlet'
  | 'inlet'
  | 'roi'
  | 'color'
  | 'ruler'
  | 'trace'
  | 'follow'
  | 'box'
export type Pick = { kind: 'node' | 'edge' | 'group'; id: number }
export type Op = {
  action: string
  id?: number
  other?: number
  group?: number
  x?: number
  y?: number
  [key: string]: unknown
}
export type Scenario = {
  rate: number
  duration: number
  supply: number
  slope: number
  roughness: number
  depth: number
  surface: number
  routingStep: number
}
export type Hydro = {
  engine: string
  report: string
  balance: {
    initialM3: number
    finalM3: number
    inflowM3: number
    outflowM3: number
    floodM3: number
    otherLossM3: number
    residualM3: number
    relativePercent: number | null
  }
  nodeStats: { id: number; maxDepth: number; maxFlood: number; floodM3: number; nonConverged: number }[]
  localErrors: Record<number, number>
  outfallPeaks: number[]
  error: number
  excluded: number
  assumed: number
  elevations: Record<number, number>
  junctions: number[]
  outlets: number[]
  links: [number, number, number][]
  warnings: string[]
  frames: {
    t: number
    flows: number[]
    depths: number[]
    discharge: number[]
    flood: number
    floodByNode: Record<number, number>
    nodeDepths: number[]
  }[]
}
export const methods: Record<string, [string, string]> = {
  guided: [
    '見本抽出',
    '排水管と除外線の見本から、色や線幅の近い線を抽出します。見本の位置は「見本で比較」で確認できます。',
  ],
  previous: [
    '前回の図面',
    '再解析前に選んだ結果を保持。編集した区間、流入点、放流口、管径と縮尺を引き継ぎます。',
  ],
  hybrid: ['多方向フィルタ', '線幅の分布を調べ、18 方向に続く線を残して文字や細い壁線を除きます。'],
  vector: ['PDF ベクター', 'PDFの線幅や色から描画パスを抽出。破線も連続線として扱います。'],
  width: ['線幅フィルタ', '細い壁線や文字を取り除き、太い線の中心を追跡します。'],
  contrast: ['高濃度の連結線', '暗部の濃度分布から主要な連結線を選別。短い独立線は省かれます。'],
  pixel: ['連続ピクセル', '暗い画素のつながりを細線化。細い配管も残します。'],
  symbols: [
    '節点記号の接続',
    '黒丸や白抜きの丸などの記号間を直線が通る区間だけを抽出。記号付近の空白を補います。記号のない交差と曲がりは接続しません。',
  ],
  midtones: [
    '中間濃度の線',
    '濃い設備線と紙の中間の明るさにある線を選別します。白黒図で広くつながる線がある場合に表示します。',
  ],
  adaptive: ['局所二値化', '周囲との明るさの差を使い、スキャンの濃淡に対応します。'],
  repeats: ['反復矩形の除去', '整列した矩形や複数の設備枠を除去します。実際の網目も消える場合があります。'],
  grating: [
    '格子蓋の中心線',
    '小さな網目が連続する帯を側溝としてまとめます。実際の管網である場合は連続ピクセルと比較してください。',
  ],
  dashes: [
    '破線補完',
    '短線の繰り返しを検出して空白を補います。斜めの破線にも対応。誤接続に注意してください。',
  ],
  hough: ['直線検出', 'ハフ変換で長い直線を検出。短い隙間を補います。'],
  color: ['色抽出', '彩度のある線を抽出。特定色の指定もできます。'],
}
export const examples: Record<string, string> = {
  'west.pdf': '西工場 排水系統図',
  'break.pdf': '断線のある幹線',
  'parallel.pdf': '平行管と交差',
  'color.pdf': 'カラー配管',
  'dashed.pdf': '破線の配管',
  'grated.pdf': '格子蓋の側溝（PDF）',
  'grated.png': '格子蓋の側溝（画像）',
  'scan.jpg': '傾いたスキャン',
  'grayworks.jpg': '濃い設備と薄い配管',
  'repeated.jpg': '配管と同じ線で描かれた設備',
  'symbols.jpg': '節点と矢印のある系統図',
  'west.png': '白黒の画像',
  'book.pdf': '複数ページの図面',
}
export const settings: Settings = {
  pdf_styles: [],
  page: 1,
  threshold: 125,
  width: 3,
  minimum: 55,
  gap: 0,
  tolerance: 2.5,
  resolution: 1800,
  denoise: true,
  invert: false,
  color: null,
  color_range: 60,
  roi: null,
}
const scenario: Scenario = {
  rate: 12,
  duration: 600,
  supply: 180,
  slope: 0.5,
  roughness: 0.013,
  depth: 2,
  surface: 2,
  routingStep: 0.25,
}
const token = new URLSearchParams(location.hash.slice(1)).get('token')
if (token) {
  sessionStorage.setItem('map-session', token)
  history.replaceState(null, '', location.pathname)
}
let nativeSave = false
export async function api(path: string, data?: object) {
  const form = data instanceof FormData
  const res = await fetch('/api/v1/' + path, {
    method: data ? 'POST' : 'GET',
    headers: {
      Authorization: 'Bearer ' + (sessionStorage.getItem('map-session') || ''),
      ...(form ? {} : { 'Content-Type': 'application/json' }),
    },
    body: form ? data : data ? JSON.stringify(data) : undefined,
  })
  nativeSave = res.headers.get('X-Map-Save') === 'dialog'
  if (!res.ok) {
    const e = await res.json().catch(() => ({}))
    throw Error(
      typeof e.detail === 'string'
        ? e.detail
        : e.detail?.[0]?.msg || '処理に失敗しました。入力を確認してください',
    )
  }
  return res
}
function dataurl(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result))
    r.onerror = reject
    r.readAsDataURL(file)
  })
}
export async function download(name: string, blob: Blob) {
  if (nativeSave) {
    const form = new FormData()
    form.set('file', blob, name)
    return (await (await api('save', form)).json()).saved
  }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
  return true
}
/** Iterative low-link search: all open edges except bridges belong to at least one cycle. */
function cycleMembers(g: Graph, adj: Map<number, number[]>) {
  const discovered = new Map<number, number>(),
    low = new Map<number, number>()
  const bridges = new Set<string>()
  const key = (a: number, b: number) => (a < b ? a + '-' + b : b + '-' + a)
  let clock = 0
  for (const root of adj.keys()) {
    if (discovered.has(root)) continue
    const stack = [{ u: root, parent: -1, next: 0 }]
    discovered.set(root, ++clock)
    low.set(root, clock)
    while (stack.length) {
      const frame = stack[stack.length - 1],
        { u, parent } = frame
      const neighbors = adj.get(u)!
      if (frame.next === neighbors.length) {
        stack.pop()
        if (parent !== -1) {
          if (low.get(u)! > discovered.get(parent)!) bridges.add(key(u, parent))
          low.set(parent, Math.min(low.get(u)!, low.get(parent)!))
        }
        continue
      }
      const v = neighbors[frame.next++]
      if (v === parent) continue
      if (discovered.has(v)) low.set(u, Math.min(low.get(u)!, discovered.get(v)!))
      else {
        discovered.set(v, ++clock)
        low.set(v, clock)
        stack.push({ u: v, parent: u, next: 0 })
      }
    }
  }
  return new Set(g.edges.filter((e) => !e.closed && !bridges.has(key(e.a, e.b))).map((e) => e.id))
}
export function metrics(g: Graph) {
  const nodes = new Map(g.nodes.map((n) => [n.id, n])),
    groups = new Map(g.groups.map((l) => [l.id, l]))
  const adj = new Map<number, number[]>(),
    lengths = new Map<number, number>(),
    degree = new Map<number, number>()
  let total = 0
  for (const e of g.edges) {
    const a = nodes.get(e.a)!,
      b = nodes.get(e.b)!
    const len = Math.hypot(a.x - b.x, a.y - b.y) * g.scale
    lengths.set(e.group, (lengths.get(e.group) || 0) + len)
    total += len
    for (const [u, v] of [
      [e.a, e.b],
      [e.b, e.a],
    ]) {
      degree.set(u, (degree.get(u) || 0) + 1)
      if (!e.closed) {
        if (!adj.has(u)) adj.set(u, [])
        adj.get(u)!.push(v)
      }
    }
  }
  const reached = new Set<number>()
  const component = new Map<number, number>()
  function walk(start: number, part?: number) {
    const todo = [start]
    while (todo.length) {
      const i = todo.pop()!
      if (reached.has(i)) continue
      reached.add(i)
      if (part !== undefined) component.set(i, part)
      for (const v of adj.get(i) || []) todo.push(v)
    }
  }
  const outlets = g.nodes.filter((n) => n.outlet)
  outlets.forEach((n) => walk(n.id))
  const missing = g.nodes.filter((n) => !reached.has(n.id))
  reached.clear()
  let parts = 0
  for (const n of g.nodes)
    if (!reached.has(n.id)) {
      walk(n.id, parts)
      parts++
    }
  return {
    nodes,
    groups,
    lengths,
    component,
    degree,
    total,
    outlets,
    missing,
    parts,
    cycles: g.edges.filter((e) => !e.closed).length - g.nodes.length + parts,
    cycleEdges: cycleMembers(g, adj),
    forks: g.nodes.filter((n) => (degree.get(n.id) || 0) >= 3),
    ends: g.nodes.filter((n) => degree.get(n.id) === 1),
  }
}
type State = {
  doc?: Drawing
  file?: File
  sample?: string
  title: string
  method: string
  mode: Mode
  tool: Tool
  selection?: Pick
  busy: string
  error: string
  notice: string
  hidden: number[]
  past: Snapshot[]
  future: Snapshot[]
  opacity: number
  review?: 'cycles' | 'missing' | 'manual' | 'outlets'
  overlay: boolean
  mono: boolean
  markers: boolean
  scenario: Scenario
  hydro?: Hydro
  baseline?: {
    method: string
    scenario: Scenario
    trace: { t: number; q: number }[]
    graph: Graph
    error: number
    balance: Hydro['balance']
  }
  dialog: '' | 'open' | 'help' | 'export' | 'settings' | 'issues' | 'scale'
  draft: Settings
  zoomTarget?: Point
  dirty: boolean
}
export const useApp = create<State>(() => ({
  title: '',
  method: '',
  mode: 'plan',
  tool: 'pointer',
  busy: '',
  error: '',
  notice: '',
  hidden: [],
  past: [],
  future: [],
  opacity: 0.88,
  mono: true,
  overlay: true,
  markers: true,
  scenario,
  dialog: '',
  draft: settings,
  dirty: false,
}))
export const set = useApp.setState,
  get = useApp.getState
export const current = () => get().doc!.results[get().method]
export function selectTool(tool: Tool) {
  set({ tool, selection: undefined, dialog: '', markers: true, overlay: true, review: undefined })
}
export function changeMethod(method: string) {
  set({
    method,
    review: undefined,
    mode: 'plan',
    hidden: [],
    past: [],
    future: [],
    selection: undefined,
    tool: 'pointer',
    hydro: undefined,
    overlay: true,
  })
}
export async function task(label: string, fn: () => Promise<void>) {
  if (get().busy) return
  set({ busy: label, error: '' })
  try {
    await fn()
  } catch (e) {
    set({ error: e instanceof Error ? e.message : '処理に失敗しました' })
  } finally {
    set({ busy: '' })
  }
}
export function confirmReplace() {
  return !get().dirty || confirm('未保存の変更を破棄して図面を読み込みますか？')
}
export async function load(source: string | File, opts: Settings = settings, rerun = false, retain = '') {
  const old = get().doc
  const before = rerun && old && old.settings.page === opts.page && retain ? old.results[retain] : undefined
  if (before && old) {
    if (
      get().dirty &&
      Object.entries(old.results).some(([key, r]) => key !== retain && r.edited) &&
      !confirm(
        methods[retain][0] +
          'だけを前回の図面として残します。他の手法の未保存の変更を破棄して再解析しますか？',
      )
    )
      return
  } else if (!confirmReplace()) return
  await task('図面を解析中', async () => {
    const demo = typeof source === 'string'
    let file = demo ? new File([await (await api('examples/' + source)).blob()], source) : source
    let title = demo ? examples[source] : file.name
    let doc: Drawing,
      method: string,
      params = scenario
    if (file.name.toLowerCase().endsWith('.json')) {
      const p = JSON.parse(await file.text())
      if (
        p.format !== 'MapAnalyzer-1' ||
        !p.doc?.image?.startsWith('data:image/png;base64,') ||
        !p.file?.startsWith('data:') ||
        !p.file.includes(';base64,')
      )
        throw Error('プロジェクト形式が違います')
      doc = p.doc
      if (doc.settings) doc.settings.denoise ??= false
      if (p.scenario && typeof p.scenario === 'object') p.scenario.routingStep ??= scenario.routingStep
      method = p.method
      title = String(p.title)
      const bad = () => Error('プロジェクトの内容を確認してください')
      if (
        !p.scenario ||
        Object.keys(scenario).some((k) => !Number.isFinite(p.scenario[k])) ||
        !doc.settings ||
        !Array.isArray(doc.warnings) ||
        doc.warnings.some((v) => typeof v !== 'string') ||
        !Array.isArray(doc.outletLabels) ||
        !doc.outletLabels.every(
          (n) =>
            Number.isFinite(n.x) &&
            Number.isFinite(n.y) &&
            typeof n.label === 'string' &&
            (n.source === undefined || typeof n.source === 'string'),
        )
      )
        throw bad()
      params = p.scenario
      if (
        !Number.isInteger(doc.pages) ||
        !Number.isInteger(doc.settings.page) ||
        !Number.isInteger(doc.width) ||
        !Number.isInteger(doc.height) ||
        typeof method !== 'string' ||
        !Object.hasOwn(doc.results, method)
      )
        throw bad()
      if (
        typeof doc.reason !== 'string' ||
        !Object.hasOwn(doc.results, doc.recommended) ||
        !doc.pdfStyles ||
        Object.values(doc.pdfStyles).some((v) => !Number.isInteger(v)) ||
        !Array.isArray(doc.settings.pdf_styles)
      )
        throw bad()
      if (
        Object.entries(settings).some(
          ([k, v]) => typeof v === 'number' && !Number.isFinite(p.doc.settings[k]),
        )
      )
        throw bad()
      if (doc.settings.color !== null && typeof doc.settings.color !== 'string') throw bad()
      if (
        doc.settings.roi !== null &&
        (!Array.isArray(doc.settings.roi) || doc.settings.roi.some((v) => !Number.isFinite(v)))
      )
        throw bad()
      if (
        !doc.results[method] ||
        !(doc.width > 0 && doc.height > 0 && doc.width <= 5000 && doc.height <= 5000)
      )
        throw Error('図面の情報が正しくありません')
      const validRange = (n: number | undefined) =>
        n === undefined || (Number.isInteger(n) && n >= 1 && n <= 255)
      const validMarks = (marks: Mark[]) =>
        Array.isArray(marks) &&
        marks.length <= 32 &&
        marks.every(
          (p) =>
            p &&
            Number.isFinite(p.x) &&
            p.x >= 0 &&
            p.x < doc.width &&
            Number.isFinite(p.y) &&
            p.y >= 0 &&
            p.y < doc.height &&
            typeof p.pipe === 'boolean',
        )
      if (
        doc.guidance !== undefined &&
        (!doc.guidance ||
          !validMarks(doc.guidance.marks) ||
          !validRange(doc.guidance.guideRange) ||
          (doc.guidance.patterns !== undefined && typeof doc.guidance.patterns !== 'boolean') ||
          !Number.isInteger(doc.guidance.tolerance) ||
          doc.guidance.tolerance < 1 ||
          doc.guidance.tolerance > 20)
      )
        throw bad()
      for (const key of Object.keys(doc.results)) {
        if (!Object.hasOwn(methods, key)) throw Error('手法が正しくありません')
        const r = doc.results[key]
        const gapLimit = r.gapLimit ?? 45
        if (!Number.isInteger(gapLimit) || gapLimit < 1 || gapLimit > 500) throw bad()
        const valid = await (await api('edit', { graph: r.graph, operations: [], gapLimit })).json()
        if (r.patterns !== undefined && typeof r.patterns !== 'boolean') throw bad()
        if (!validRange(r.guideRange)) throw bad()
        if (r.seeds !== undefined && !validMarks(r.seeds)) throw bad()
        if (r.notes !== undefined && (!Array.isArray(r.notes) || r.notes.some((n) => typeof n !== 'string')))
          throw bad()
        doc.results[key] = {
          ...valid,
          gapLimit,
          ms: Number(r.ms),
          edited: !!r.edited,
          notes: r.notes,
          seeds: r.seeds,
          patterns: r.patterns,
          guideRange: r.guideRange,
        }
      }
      const img = new Image()
      img.src = doc.image
      await img.decode()
      if (img.naturalWidth !== doc.width || img.naturalHeight !== doc.height) throw bad()
      const bytes = Uint8Array.from(atob(p.file.split(',')[1]), (x) => x.charCodeAt(0))
      file = new File([bytes], String(p.name))
    } else {
      const fd = new FormData()
      fd.set('file', file)
      fd.set('settings', JSON.stringify(opts))
      doc = await (await api('analyze', fd)).json()
      method = doc.recommended
      if (demo && source !== 'repeated.jpg' && doc.results[method].graph.nodes.length) {
        const r = doc.results[method],
          ends = metrics(r.graph).ends
        if (ends.length > 1) {
          ends.sort((a, b) => a.x - b.x)
          const graph = r.graph
          const operations = [
            { action: 'outlet', id: ends.at(-1)!.id },
            { action: 'inlet', id: ends[0].id },
          ]
          doc.results[method] = { ...r, ...(await (await api('edit', { graph, operations })).json()) }
        }
      }
      if (rerun) title = get().title
      if (rerun && old?.guidance && old.settings.page === opts.page) {
        const sx = doc.width / old.width,
          sy = doc.height / old.height
        doc.guidance = {
          patterns: old.guidance.patterns,
          guideRange: old.guidance.guideRange,
          marks: old.guidance.marks.map((p) => ({ pipe: p.pipe, x: p.x * sx, y: p.y * sy })),
          tolerance: Math.min(20, Math.max(1, Math.round(old.guidance.tolerance * sx))),
        }
      }
      if (rerun && old && old.settings.page === opts.page) {
        const basis = before ?? old.results[get().method]
        const isPDF =
          file.type === 'application/pdf' ||
          file.name.toLowerCase().endsWith('.pdf') ||
          Object.keys(old.pdfStyles).length > 0
        const ratio = isPDF
          ? old.settings.resolution / opts.resolution
          : Math.max(old.width, old.height) / Math.max(doc.width, doc.height)
        const scale = basis.graph.scale * ratio
        if (!Number.isFinite(scale) || scale < 0.00001 || scale > 10000)
          throw Error('換算後の縮尺が範囲外です。長辺の上限または縮尺を確認してください。')
        for (const r of Object.values(doc.results)) r.graph.scale = scale
      }
      if (before && old) {
        params = get().scenario
        const sx = doc.width / old.width,
          sy = doc.height / old.height
        const graph: Graph = {
          ...before.graph,
          nodes: before.graph.nodes.map((n) => ({ ...n, x: n.x * sx, y: n.y * sy })),
          scale: doc.results[method].graph.scale,
        }
        const gapLimit = Math.min(500, Math.max(1, Math.round((before.gapLimit ?? 45) * sx)))
        const saved = await (await api('edit', { graph, operations: [], gapLimit })).json()
        doc.results.previous = { ...saved, gapLimit, ms: 0, edited: !!before.edited }
      }
    }
    changeMethod(method)
    set({
      doc,
      title,
      file,
      sample: demo ? source : rerun ? get().sample : undefined,
      scenario: params,
      baseline: undefined,
      draft: doc.settings,
      dialog: '',
      dirty: rerun,
      notice: before ? '前回の図面を手法比較に残しました。' : '',
      opacity: 0.88,
      markers: true,
      mono: true,
    })
  })
}
function replace(r: Snapshot, extras: Partial<State> = {}) {
  const { doc, method } = get()
  set({
    doc: {
      ...doc!,
      results: {
        ...doc!.results,
        [method]: { ...current(), ...r, gapLimit: r.gapLimit ?? 45, edited: true },
      },
    },
    dirty: true,
    hydro: undefined,
    ...extras,
  })
}
export function recomputeGaps(gapLimit: number) {
  return task('接続候補を検索中', async () => {
    const { doc, method } = get()
    const r = current()
    const { gaps, taps }: Snapshot = await (
      await api('edit', { graph: r.graph, operations: [], gapLimit })
    ).json()
    set({
      doc: { ...doc!, results: { ...doc!.results, [method]: { ...r, gaps, taps, gapLimit } } },
      dirty: true,
    })
  })
}
async function applyOperations(r: Result, operations: Op[]): Promise<Snapshot> {
  const gapLimit = r.gapLimit ?? 45
  return { ...(await (await api('edit', { graph: r.graph, operations, gapLimit })).json()), gapLimit }
}
export async function edit(ops: Op[], after?: (graph: Graph) => Partial<State>) {
  await task('編集', async () => {
    const r = current()
    const next = await applyOperations(r, ops)
    replace(next, { past: [...get().past.slice(-59), r], future: [], ...after?.(next.graph) })
  })
}
export function undo(redo = false) {
  const { past, future, busy } = get()
  const list = redo ? future : past
  if (!list.length || busy) return
  const r = current()
  replace(list[list.length - 1], {
    past: redo ? [...past, r] : past.slice(0, -1),
    future: redo ? future.slice(0, -1) : [...future, r],
    selection: undefined,
  })
}
export function saveProject() {
  return task('保存の準備中', async () => {
    const { doc, title, file, method, scenario } = get()
    const blob = new Blob(
      [
        JSON.stringify({
          format: 'MapAnalyzer-1',
          doc,
          title,
          file: await dataurl(file!),
          name: file!.name,
          method,
          scenario,
        }),
      ],
      { type: 'application/json' },
    )
    if (await download('MapAnalyzer.map.json', blob))
      set({ dirty: false, dialog: '', notice: 'プロジェクトを書き出しました' })
  })
}
export function runSim(inp = false) {
  return task('SWMM 計算中', async () => {
    const res = await api(inp ? 'swmm' : 'simulate', { graph: current().graph, ...get().scenario })
    if (inp) await download('network.inp', await res.blob())
    else set({ hydro: await res.json() })
  })
}
export function removeSelected() {
  const s = get().selection
  if (s && get().mode === 'plan') {
    if (
      s.kind !== 'edge' &&
      !confirm(s.kind === 'group' ? 'このラインの全区間を削除しますか？' : '点と接続する区間を削除しますか？')
    )
      return
    void edit(
      [{ action: s.kind === 'node' ? 'deleteNode' : s.kind === 'group' ? 'eraseGroup' : 'delete', id: s.id }],
      () => ({ selection: undefined }),
    )
  }
}

export type Run = Point & { edge: number; to_x: number; to_y: number; length: number }
export type Coverage = { total: number; matched: number; runs: Run[]; omitted: number }

export function importSpan(source: string, target: string, span: Run, snap: number) {
  return task('差分を取り込み中', async () => {
    const { doc, method, past } = get()
    const edge = doc!.results[source].graph.edges.find((e) => e.id === span.edge)!
    const { x, y, to_x, to_y } = span
    const r = doc!.results[target]
    const op = { action: 'insert', x, y, to_x, to_y, snap, diameter: edge.diameter, closed: edge.closed }
    const next = await applyOperations(r, [op])
    const id = next.graph.edges.at(-1)!.id
    changeMethod(target)
    replace(next, {
      past: [...(target === method ? past.slice(-59) : []), r],
      future: [],
      selection: { kind: 'edge', id },
      markers: true,
      zoomTarget: { x: (x + to_x) / 2, y: (y + to_y) / 2 },
      notice: methods[target][0] + 'に区間を追加しました。接続先と管径を確認してください。',
    })
  })
}
