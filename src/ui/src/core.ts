import { create } from 'zustand'
export type Point = { x: number; y: number }
export type Vertex = Point & {
  id: number
  outlet: boolean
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
type Gap = { a: number; b: number; pixels: number; corner?: Point }
export type Snapshot = { graph: Graph; gaps: Gap[] }
export type Result = Snapshot & { ms: number; edited?: boolean }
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
  invert: boolean
  roi: number[] | null
}
export type Drawing = {
  recommended: string
  reason: string
  pdfStyles: Record<string, number>
  outletLabels: (Point & { label: string })[]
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
  'pointer' | 'hand' | 'connect' | 'draw' | 'split' | 'outlet' | 'inlet' | 'roi' | 'color' | 'ruler' | 'trace'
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
}
export type Hydro = {
  engine: string
  error: number
  excluded: number
  assumed: number
  elevations: Record<number, number>
  outlets: number[]
  links: [number, number, number][]
  warnings: string[]
  frames: { t: number; flows: number[]; depths: number[]; discharge: number[]; flood: number }[]
}
export const methods: Record<string, [string, string]> = {
  hybrid: ['多方向フィルタ', '線幅の分布を調べ、18 方向に続く線を残して文字や細い壁線を除きます。'],
  vector: ['PDF ベクター', 'PDFの線幅や色から描画パスを抽出。破線も連続線として扱います。'],
  width: ['線幅フィルタ', '細い壁線や文字を取り除き、太い線の中心を追跡します。'],
  contrast: ['高濃度の連結線', '暗部の濃度分布から主要な連結線を選別。短い独立線は省かれます。'],
  pixel: ['連続ピクセル', '暗い画素のつながりを細線化。細い配管も残します。'],
  adaptive: ['局所二値化', '周囲との明るさの差を使い、スキャンの濃淡に対応します。'],
  repeats: [
    '反復矩形の除去',
    '寸法や位置の揃う矩形が 3 個以上あるときに輪郭を除去。実際の網目も消える場合があります。',
  ],
  dashes: ['破線補完', '繰り返す短線を直線として復元し、縦横の隙間も補完。誤接続に注意してください。'],
  hough: ['直線検出', 'ハフ変換で長い直線を検出。短い隙間を補います。'],
  color: ['色抽出', '彩度のある線を抽出。特定色の指定もできます。'],
}
export const examples: Record<string, string> = {
  'west.pdf': '西工場 排水系統図',
  'break.pdf': '断線のある幹線',
  'parallel.pdf': '平行管と交差',
  'color.pdf': 'カラー配管',
  'dashed.pdf': '破線の配管',
  'scan.jpg': '傾いたスキャン',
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
  function walk(start: number) {
    const todo = [start]
    while (todo.length) {
      const i = todo.pop()!
      if (reached.has(i)) continue
      reached.add(i)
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
      walk(n.id)
      parts++
    }
  return {
    nodes,
    groups,
    lengths,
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
  review?: 'cycles' | 'missing' | 'manual'
  overlay: boolean
  mono: boolean
  markers: boolean
  scenario: Scenario
  hydro?: Hydro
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
export async function load(source: string | File, opts: Settings = settings, rerun = false) {
  if (!confirmReplace()) return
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
          (n) => Number.isFinite(n.x) && Number.isFinite(n.y) && typeof n.label === 'string',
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
      for (const key of Object.keys(doc.results)) {
        if (!Object.hasOwn(methods, key)) throw Error('手法が正しくありません')
        const r = doc.results[key]
        const valid = await (await api('edit', { graph: r.graph, operations: [] })).json()
        doc.results[key] = { ...valid, ms: Number(r.ms), edited: !!r.edited }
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
      if (demo && doc.results[method].graph.nodes.length) {
        const r = doc.results[method],
          ends = metrics(r.graph).ends
        if (ends.length > 1) {
          ends.sort((a, b) => a.x - b.x)
          ends[ends.length - 1].outlet = true
          ends[0].inlet = true
        }
      }
      if (rerun) title = get().title
    }
    changeMethod(method)
    set({
      doc,
      title,
      file,
      scenario: params,
      draft: doc.settings,
      dialog: '',
      dirty: false,
      opacity: 0.88,
      markers: true,
      mono: true,
    })
  })
}
function replace(r: Snapshot, extras: Partial<State> = {}) {
  const { doc, method } = get()
  set({
    doc: { ...doc!, results: { ...doc!.results, [method]: { ...current(), ...r, edited: true } } },
    dirty: true,
    hydro: undefined,
    ...extras,
  })
}
export async function edit(ops: Op[], after?: (graph: Graph) => Partial<State>) {
  await task('編集', async () => {
    const r = current()
    const next: Snapshot = await (await api('edit', { graph: r.graph, operations: ops })).json()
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
