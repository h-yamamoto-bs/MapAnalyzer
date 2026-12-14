import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  CursorRegular,
  DrawImageRegular,
  SelectAllOffRegular,
  HandLeftRegular,
  LinkRegular,
  DrawShapeRegular,
  CutRegular,
  ArrowExitRegular,
  ArrowEnterRegular,
  RulerRegular,
  ArrowUndoRegular,
  ArrowRedoRegular,
  AddRegular,
  SubtractRegular,
  FullScreenMaximizeRegular,
  EyeRegular,
  EyeOffRegular,
  DeleteRegular,
  DismissRegular,
  ArrowSplitRegular,
  BranchRegular,
} from '@fluentui/react-icons'
import {
  get,
  set,
  api,
  task,
  useApp,
  metrics,
  Point,
  Graph,
  Tool,
  Vertex,
  Op,
  edit,
  undo,
  selectTool,
  removeSelected,
  Pick,
} from './core'

export function Icon({
  label,
  onClick,
  children,
  active = false,
  disabled = false,
}: {
  label: string
  onClick: () => void
  children: React.ReactNode
  active?: boolean
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={active}
      className={'icon ' + (active ? 'active' : '')}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  )
}
export function Overlay({
  g,
  mini = false,
  batch,
  moved,
  zoom = 1,
}: {
  g: Graph
  mini?: boolean
  batch?: Set<number>
  moved?: Vertex
  zoom?: number
}) {
  const { hidden, selection, markers, overlay, doc, method } = useApp()
  const m = useMemo(() => metrics(g), [g])
  const nodes = new Map(m.nodes)
  if (moved) nodes.set(moved.id, moved)
  const review = mini ? undefined : get().review
  const missing = new Set(m.missing.map((n) => n.id))
  const hide = new Set(mini ? [] : hidden)
  const seen = new Set<number>()
  const sel = mini ? undefined : selection
  const width = doc!.width / 1800 / Math.max(1, zoom)
  const sw = (mini ? 10 : 7) * width
  const paths = new Map<number, React.ReactNode[]>()
  const active: React.ReactNode[] = []
  if (!mini && !overlay) return null
  const edgeSel = sel?.kind === 'edge' ? g.edges.find((e) => e.id === sel.id) : undefined
  for (const e of g.edges) {
    if (hide.has(e.group)) continue
    const a = nodes.get(e.a)!,
      b = nodes.get(e.b)!
    const check =
      review === 'cycles'
        ? m.cycleEdges.has(e.id)
        : review === 'missing'
          ? missing.has(e.a) || missing.has(e.b)
          : e.manual
    const color = batch?.size
      ? batch.has(e.id)
        ? '#007b71'
        : '#a9b9c2'
      : review && review !== 'outlets'
        ? check
          ? '#d04a23'
          : '#a9b9c2'
        : e.closed
          ? '#777'
          : m.groups.get(e.group)!.color
    const on = batch
      ? batch.has(e.id)
      : sel?.kind === 'group'
        ? e.group === sel.id
        : sel?.kind === 'edge'
          ? e.id === sel.id
          : false
    seen.add(a.id)
    seen.add(b.id)
    if (!paths.has(e.group)) paths.set(e.group, [])
    const line = { x1: a.x, y1: a.y, x2: b.x, y2: b.y }
    const px = (
      <g key={e.id}>
        {on && <line {...line} stroke={color} strokeOpacity=".25" strokeWidth={sw * 4} />}
        <line
          {...line}
          stroke={color}
          strokeWidth={on ? sw * 1.5 : sw}
          strokeDasharray={e.closed ? sw * 2 + ' ' + sw : undefined}
        />
        {!mini && (
          <line {...line} stroke="transparent" strokeWidth={sw * 3.6} data-edge={e.id} className="target" />
        )}
      </g>
    )
    if (on) active.push(px)
    else paths.get(e.group)!.push(px)
  }
  return (
    <g strokeLinecap="round" strokeLinejoin="round">
      {[...paths].map(([id, els]) => (
        <g key={id} opacity={sel?.kind === 'group' && id !== sel.id ? 0.36 : 1}>
          {els}
        </g>
      ))}
      {active}
      {review === 'outlets' &&
        doc!.outletLabels.map((l, i) => (
          <g
            key={i}
            className="outlet-tag"
            transform={'translate(' + l.x + ' ' + l.y + ')'}
            pointerEvents="none"
          >
            <circle r={12 * width} fill="none" stroke="#d04a23" strokeWidth={3 * width} />
            <line x1="0" y1={-12 * width} x2="0" y2={-46 * width} stroke="#d04a23" strokeWidth={2 * width} />
            <rect
              x={-80 * width}
              y={-86 * width}
              rx={6 * width}
              width={160 * width}
              height={40 * width}
              fill="#a34417"
            />
            <text fill="white" fontSize={21 * width} textAnchor="middle" y={-59 * width}>
              {l.label}
            </text>
          </g>
        ))}
      {!mini &&
        !batch &&
        markers &&
        doc!.results[method].taps.map((p) => {
          const a = nodes.get(p.node)!
          const e = g.edges.find((e) => e.id === p.edge)!
          if (!seen.has(a.id) || hide.has(e.group)) return null
          return (
            <g key={p.node} stroke="#dd7017" fill="white" pointerEvents="none">
              <line
                x1={a.x}
                y1={a.y}
                x2={p.x}
                y2={p.y}
                strokeWidth={5 * width}
                strokeDasharray={6 * width + ' ' + 5 * width}
              />
              <circle cx={p.x} cy={p.y} r={6 * width} strokeWidth={3 * width} />
            </g>
          )
        })}
      {!mini &&
        !batch &&
        [...nodes.values()].map((n) => {
          if (!seen.has(n.id) && m.degree.has(n.id)) return null
          const on = sel?.kind === 'node' && sel.id === n.id
          const end = (m.degree.get(n.id) ?? 0) <= 1
          const accent = n.outlet ? '#0b6964' : n.inlet ? '#1268d8' : '#23394c'
          const flag = n.outlet || n.inlet
          const show = markers || on || edgeSel?.a === n.id || edgeSel?.b === n.id
          if (!show && !flag) return null
          const tag = n.outlet ? '放流口' : '流入点'
          const dx = n.x > doc!.width * 0.83 ? -112 : 20
          return (
            <g
              key={n.id}
              transform={`translate(${n.x} ${n.y}) scale(${width})`}
              data-node={n.id}
              className="target"
            >
              {on && <circle r={24} fill="#0faaa5" opacity=".3" />}
              {flag && (
                <>
                  <circle r={23} fill={accent} opacity=".2" />
                  <g transform={`translate(${dx} ${n.y < 90 ? 20 : -62})`}>
                    <rect width="96" height="42" rx="9" fill={accent} />
                    <text x="48" y="28" fontSize="21" fontWeight="700" textAnchor="middle" fill="white">
                      {tag}
                    </text>
                  </g>
                </>
              )}
              <circle
                r={flag ? 13 : end ? 8 : (m.degree.get(n.id) || 0) >= 3 ? 9 : 5}
                fill={flag ? accent : 'white'}
                stroke={flag ? 'white' : on ? '#009c94' : '#354b61'}
                strokeWidth={flag ? 4 : 3}
              />
              {n.ignoreRepair && end && !flag && (
                <rect x={-13} y={-13} width={26} height={26} fill="none" stroke="#5a7181" strokeWidth={2.5} />
              )}
              <circle r={13} fill="transparent" />
            </g>
          )
        })}
      {!mini &&
        !batch &&
        markers &&
        doc!.results[method].gaps.map((p, i) => {
          const a = nodes.get(p.a)!,
            b = nodes.get(p.b)!
          if (!seen.has(a.id) || !seen.has(b.id)) return null
          return (
            <g
              key={i}
              transform={`translate(${(a.x + b.x) / 2} ${(a.y + b.y) / 2}) scale(${width})`}
              className="target"
              data-gap={i}
            >
              <circle r="16" cy="-28" fill="#dd7017" stroke="white" strokeWidth="3" />
              <text y="-20" fontWeight="bold" fontSize="24" textAnchor="middle" fill="white">
                !
              </text>
            </g>
          )
        })}
    </g>
  )
}

export function Inspector({ g, pick }: { g: Graph; pick: Pick }) {
  const { id, kind } = pick
  const n = kind === 'node' ? g.nodes.find((n) => n.id === id) : undefined
  const e = kind === 'edge' ? g.edges.find((e) => e.id === id) : undefined
  const group = g.groups.find((l) => l.id === (e?.group ?? (kind === 'group' ? id : -1)))
  const m = metrics(g)
  const coincident = n && g.nodes.find((a) => a.id !== n.id && Math.hypot(n.x - a.x, n.y - a.y) < 0.01)
  const degree = m.degree.get(id) || 0
  const close = () => set({ selection: undefined })
  if (!n && !group) return null
  const update = (op: Op) => edit([{ id, ...op }])
  return (
    <aside className="inspector pop" key={kind + id}>
      <div className="row">
        <b>
          {n ? '接続点' : e ? '区間' : 'ライン'} {String(id + 1).padStart(2, '0')}
        </b>
        <span className="grow" />
        <Icon label="閉じる" onClick={close}>
          <DismissRegular />
        </Icon>
      </div>
      {n && (
        <>
          <p>
            {degree} 区間に接続　座標 {n.x.toFixed(1)}, {n.y.toFixed(1)}
          </p>
          {get()
            .doc!.results[get().method].gaps.filter((p) => p.a === id || p.b === id)
            .map((p) => (
              <button
                className="primary"
                key={p.a + '-' + p.b}
                onClick={() => update({ action: 'bridge', other: p.a === id ? p.b : p.a })}
              >
                <LinkRegular />点 {(p.a === id ? p.b : p.a) + 1} と{p.corner ? '角を補い' : ''}接続
                {p.createsCycle ? '（閉路）' : ''}
              </button>
            ))}
          {get()
            .doc!.results[get().method].taps.filter((p) => p.node === id)
            .map((p) => (
              <button
                key={p.edge}
                className="primary"
                onClick={() => update({ action: 'extend', other: p.edge })}
              >
                <LinkRegular />
                区間 {p.edge + 1} へＴ字に延長
              </button>
            ))}
          {(n.ignoreRepair || (degree === 1 && !n.inlet && !n.outlet)) && (
            <button onClick={() => update({ action: 'ignoreRepair' })}>
              {n.ignoreRepair ? '補修候補に戻す' : '補修候補から除外'}
            </button>
          )}
          <label>
            管底高（m）
            <input
              type="number"
              step=".1"
              placeholder="勾配から推定"
              defaultValue={n.elevation ?? ''}
              onBlur={(ev) => {
                const v = ev.target.value === '' ? null : +ev.target.value
                if (v !== n.elevation) void update({ action: 'elevation', elevation: v })
              }}
            />
          </label>
          <div className="row">
            <button className={n.inlet ? 'primary' : ''} onClick={() => update({ action: 'inlet' })}>
              <ArrowEnterRegular />
              流入点
            </button>
            <button className={n.outlet ? 'primary' : ''} onClick={() => update({ action: 'outlet' })}>
              <ArrowExitRegular />
              放流口
            </button>
          </div>
          {n.inlet && (
            <label>
              流入量（L/s）
              <input
                type="number"
                step="any"
                placeholder="共通値を使用"
                defaultValue={n.inflow ?? ''}
                onBlur={(ev) => {
                  const v = ev.target.value === '' ? null : +ev.target.value
                  if (v !== n.inflow) void update({ action: 'inflow', inflow: v })
                }}
              />
            </label>
          )}
          {degree === 4 && (
            <button onClick={() => update({ action: 'cross' })}>
              <ArrowSplitRegular />
              交差する管を分離
            </button>
          )}
          {coincident && (
            <button onClick={() => update({ action: 'merge', other: coincident.id })}>
              <LinkRegular />
              重なる点を再接続
            </button>
          )}
          <button onClick={() => set({ tool: 'trace', markers: true })}>
            <BranchRegular />
            最短経路をライン化
          </button>
          {m.parts > 1 && (
            <button
              onClick={() => {
                if (confirm('この点につながっていない他の網を削除しますか？'))
                  void update({ action: 'isolate' })
              }}
            >
              この網だけ残す
            </button>
          )}
          <button onClick={() => set({ tool: 'connect', markers: true })}>
            <LinkRegular />
            この点から接続
          </button>
        </>
      )}
      {group && (
        <>
          <label>
            ライン名
            <input
              defaultValue={group.name}
              key={group.id + group.name}
              maxLength={80}
              onBlur={(ev) => {
                if (ev.target.value.trim() && ev.target.value !== group.name)
                  void update({ action: 'line', id: group.id, name: ev.target.value.trim() })
              }}
            />
          </label>
          <label>
            表示色
            <input
              type="color"
              value={group.color}
              onChange={(ev) => void update({ action: 'line', id: group.id, color: ev.target.value })}
            />
          </label>
          <label>
            {e ? '所属ライン' : '統合先'}
            <select
              value={group.id}
              onChange={(ev) => {
                const v = +ev.target.value
                if (e) void update({ action: 'edge', group: v })
                else
                  void edit([{ action: 'joinGroup', id, other: v }], () => ({
                    selection: { kind: 'group', id: v },
                  }))
              }}
            >
              {g.groups.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
          {!e && (
            <label>
              一括内径（mm）
              <input
                type="number"
                placeholder="変更なし"
                min="1"
                max="20000"
                onBlur={(ev) => {
                  if (ev.target.value) void update({ action: 'diameters', diameter: +ev.target.value })
                }}
              />
            </label>
          )}
          {!e && (
            <p>
              全長 {m.lengths.get(group.id)?.toFixed(2)} m ・{' '}
              {g.edges.filter((e) => e.group === group.id).length} 区間
            </p>
          )}
          {e && (
            <>
              <label>
                内径（mm）
                <input
                  type="number"
                  min="1"
                  max="20000"
                  defaultValue={e.diameter}
                  key={e.diameter}
                  onBlur={(ev) => {
                    if (+ev.target.value !== e.diameter)
                      void update({ action: 'edge', diameter: +ev.target.value })
                  }}
                />
              </label>
              <label>
                閉塞として計算
                <input
                  type="checkbox"
                  checked={e.closed}
                  onChange={() => update({ action: 'edge', closed: !e.closed })}
                />
              </label>
              <button onClick={() => selectTool('split')}>
                <CutRegular />
                区間に点を追加
              </button>
            </>
          )}
        </>
      )}
      <button className="danger" onClick={removeSelected}>
        <DeleteRegular />
        {n ? '点と接続区間' : e ? '区間' : 'ライン'}を削除
      </button>
    </aside>
  )
}
function BulkInspector({ g, ids, clear }: { g: Graph; ids: Set<number>; clear: () => void }) {
  const m = useMemo(() => metrics(g), [g])
  const selected = g.edges.filter((e) => ids.has(e.id))
  const length = selected.reduce((sum, e) => {
    const a = m.nodes.get(e.a)!,
      b = m.nodes.get(e.b)!
    return sum + Math.hypot(a.x - b.x, a.y - b.y) * g.scale
  }, 0)
  const apply = (mode: string, values: Record<string, unknown> = {}) => {
    const count = mode === 'delete' ? ids.size : g.edges.length - ids.size
    if (
      (mode === 'delete' || mode === 'keep') &&
      !confirm((mode === 'keep' ? '非表示を含めて選択外の' : '選択した') + count + ' 区間を削除しますか？')
    )
      return
    void edit([{ action: 'batch', mode, ids: [...ids], ...values }], () => ({
      selection: undefined,
      tool: 'pointer',
      hidden: [],
      notice: '選択した ' + ids.size + ' 区間の操作を反映しました。',
    }))
  }
  return (
    <aside className="inspector pop">
      <div className="row">
        <b>一括編集　{ids.size} 区間</b>
        <span className="grow" />
        <Icon label="一括編集を閉じる" onClick={() => selectTool('pointer')}>
          <DismissRegular />
        </Icon>
      </div>
      <p>選択全長 {length.toFixed(2)} m</p>
      <button onClick={clear}>選択を解除</button>
      <form
        className="bulk"
        onSubmit={(ev) => {
          ev.preventDefault()
          const data = new FormData(ev.currentTarget)
          const group = data.get('group') as string
          const diameter = data.get('diameter') as string
          const closed = data.get('closed')
          if (!group && !diameter && !closed) {
            set({ notice: '一括で変更する項目を指定してください。' })
            return
          }
          apply(group === 'new' ? 'newGroup' : 'assign', {
            group: group && group !== 'new' ? +group : undefined,
            diameter: diameter ? +diameter : undefined,
            closed: closed ? closed === 'closed' : undefined,
          })
        }}
      >
        <label>
          ライン
          <select name="group">
            <option value="">変更なし</option>
            <option value="new">新規にまとめる</option>
            {g.groups.map((l) => (
              <option value={l.id} key={l.id}>
                {l.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          内径（mm）
          <input name="diameter" type="number" min="1" max="20000" placeholder="変更なし" step="any" />
        </label>
        <label>
          通水状態
          <select name="closed">
            <option value="">変更なし</option>
            <option value="open">開通</option>
            <option value="closed">閉塞</option>
          </select>
        </label>
        <button className="primary wide">一括で適用</button>
      </form>
      <button onClick={() => apply('keep')} disabled={ids.size === g.edges.length}>
        選択区間だけ残す
      </button>
      <button className="danger" onClick={() => apply('delete')}>
        <DeleteRegular />
        選択区間を削除
      </button>
    </aside>
  )
}

const tools: [Tool, string, React.ReactNode][] = [
  ['pointer', '選択・移動 (V)', <CursorRegular />],
  ['hand', '図面を移動 (H)', <HandLeftRegular />],
  ['box', '範囲で一括編集 (B)', <SelectAllOffRegular />],
  ['connect', '端点を接続 (C)', <LinkRegular />],
  ['draw', 'ラインを描く (D)', <DrawShapeRegular />],
  ['follow', '原図をたどる (A)', <DrawImageRegular />],
  ['split', '区間に点を追加', <CutRegular />],
  ['trace', '最短経路をライン化', <BranchRegular />],
  ['inlet', '流入点を指定', <ArrowEnterRegular />],
  ['outlet', '放流口を指定', <ArrowExitRegular />],
  ['ruler', '縮尺を設定', <RulerRegular />],
]
const hints: Record<Tool, string> = {
  pointer: '',
  box: 'ドラッグで区間を囲む・Shift で追加・クリックで個別切替',
  hand: 'ドラッグで図面を移動',
  connect: 'つなぐ 2 点を順に選択',
  follow: '原図上の始点と終点をクリック・Shift で経由点を追加',
  trace: '2 点を選択し、最短経路を 1 ラインにまとめる',
  draw: 'クリックで線を描画・既存の点で接続・Esc で終了',
  split: '点を追加する区間をクリック',
  inlet: '流入点にする点をクリック・再クリックで解除',
  outlet: '放流口にする端点をクリック・再クリックで解除',
  roi: '解析する範囲をドラッグ',
  color: '図面上で抽出したい色をクリック',
  ruler: '実距離が分かる 2 点をクリック',
}
type Pair = [number, number]
type Followed = {
  points: Pair[]
  blanks: { start: Pair; end: Pair; pixels: number }[]
  length: number
  unsupported: number
  downsampled: boolean
}
function RoutePanel({ result, scale, clear }: { result: Followed; scale: number; clear: () => void }) {
  const [snap, tolerance] = useState(4)
  const [diameter, size] = useState(300)
  return (
    <form
      className="route-panel pop"
      onSubmit={(ev) => {
        ev.preventDefault()
        void edit([{ action: 'route', points: result.points, diameter, snap }], (g) => ({
          tool: 'pointer',
          selection: { kind: 'group', id: g.edges.at(-1)!.group },
          notice: '原図の線を追加しました。交差点と接続先を確認してください。',
        }))
      }}
    >
      <div className="row">
        <b>
          追跡候補　{(result.length * scale).toFixed(2)} m ・ {result.points.length - 1} 区間
        </b>
        <span className="grow" />
        <strong className={result.unsupported > 0 ? 'spill' : ''}>
          空白 {result.unsupported.toFixed(1)} px
        </strong>
      </div>
      <p>
        {result.downsampled ? '縮小画像を使用。' : ''}
        {result.unsupported > 0 ? '赤い箇所は原図の線を確認できません。' : ''}
        両端だけを近くの点や区間に接続します。
      </p>
      <div className="row">
        <label>
          接続範囲{' '}
          <input
            type="number"
            value={snap}
            onChange={(ev) => tolerance(+ev.target.value)}
            required
            min={0}
            max={30}
          />{' '}
          px
        </label>
        <label>
          管径{' '}
          <input
            type="number"
            value={diameter || ''}
            onChange={(ev) => size(+ev.target.value)}
            required
            min={1}
            max={20000}
            step="any"
          />{' '}
          mm
        </label>
        <span className="grow" />
        <button type="button" onClick={clear}>
          選び直す
        </button>
        <button className="primary" type="submit">
          経路を追加
        </button>
      </div>
    </form>
  )
}

export function Plan() {
  const { doc, method, selection, tool, opacity, mono, overlay, past, future, zoomTarget } = useApp()
  const g = doc!.results[method].graph
  const svg = useRef<SVGSVGElement>(null),
    image = useRef<HTMLImageElement>(null)
  const [view, viewTo] = useState({ x: 0, y: 0, k: 1 }),
    [size, resize] = useState([1000, 700])
  const [moved, move] = useState<Vertex>(),
    [cursor, point] = useState<Point>(),
    [first, start] = useState<Point>()
  const [anchors, mark] = useState<Pair[]>([])
  const [proposal, preview] = useState<Followed>()
  const clearRoute = () => {
    mark([])
    preview(undefined)
    point(undefined)
  }
  const [distance, measure] = useState(0)
  const [chosen, choose] = useState<Set<number>>(() => new Set())
  const hidden = useApp((s) => s.hidden)
  const active = useMemo(() => {
    const hide = new Set(hidden)
    return new Set(g.edges.filter((e) => !hide.has(e.group) && chosen.has(e.id)).map((e) => e.id))
  }, [chosen, g, hidden])
  const drag = useRef<{
    p: Point
    v: typeof view
    n?: Vertex
    region?: boolean
    pan: boolean
    edge?: number
    append?: boolean
  }>()
  const [W, H] = size,
    w = doc!.width,
    h = doc!.height
  const fit = Math.min((W - 80) / w, (H - 142) / h),
    s = fit * view.k
  const tx = W / 2 + view.x - (w * s) / 2,
    ty = H / 2 + view.y - (h * s) / 2 + 8
  const reset = () => viewTo({ x: 0, y: 0, k: 1 })
  const position = (e: { clientX: number; clientY: number }) => {
    const r = svg.current!.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const local = (p: Point) => ({
    x: Math.max(0, Math.min(w, (p.x - tx) / s)),
    y: Math.max(0, Math.min(h, (p.y - ty) / s)),
  })
  function zoom(f: number, x = W / 2, y = H / 2 + 8) {
    const k = Math.max(0.3, Math.min(30, view.k * f)),
      t = k / view.k
    viewTo({ k, x: view.x * t + (x - W / 2) * (1 - t), y: view.y * t + (y - H / 2 - 8) * (1 - t) })
  }
  useEffect(() => {
    const el = svg.current!
    const ro = new ResizeObserver(() => resize([el.clientWidth, el.clientHeight]))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  useEffect(() => {
    reset()
  }, [doc!.image])
  useEffect(() => {
    if (zoomTarget) {
      const k = 3
      const el = svg.current!
      const scale = Math.min((el.clientWidth - 80) / w, (el.clientHeight - 142) / h)
      viewTo({ k, x: (w / 2 - zoomTarget.x) * scale * k, y: (h / 2 - zoomTarget.y) * scale * k })
      set({ zoomTarget: undefined })
    }
  }, [zoomTarget, fit, w, h])
  useEffect(() => {
    start(undefined)
    clearRoute()
    choose(new Set())
    point(undefined)
    move(undefined)
    drag.current = undefined
  }, [tool, g])
  const selected = selection?.kind === 'node' ? g.nodes.find((n) => n.id === selection.id) : undefined
  const origin =
    first || ((tool === 'connect' || tool === 'trace' || tool === 'draw') && selected ? selected : undefined)
  const onDown = (ev: React.PointerEvent<SVGSVGElement>) => {
    const p = position(ev),
      q = local(p),
      t = (ev.target as Element).closest('[data-node],[data-edge],[data-gap]')
    const n = t?.hasAttribute('data-node')
      ? g.nodes.find((n) => n.id === Number(t.getAttribute('data-node')))
      : undefined
    const e = t?.hasAttribute('data-edge')
      ? g.edges.find((e) => e.id === Number(t.getAttribute('data-edge')))
      : undefined
    if (ev.button === 2 || get().busy) return
    svg.current!.setPointerCapture(ev.pointerId)
    if (tool === 'hand' || ev.button === 1) {
      drag.current = { p, v: view, pan: true }
      return
    }
    if (tool === 'pointer') {
      if (t?.hasAttribute('data-gap')) {
        set({ dialog: 'issues' })
        return
      }
      set({ selection: n ? { kind: 'node', id: n.id } : e ? { kind: 'edge', id: e.id } : undefined })
      drag.current = { p, v: view, n, pan: !n && !e }
      return
    }
    if (p.x < tx || p.x > tx + w * s || p.y < ty || p.y > ty + h * s) return
    if (tool === 'roi' || tool === 'box') {
      start(q)
      point(q)
      drag.current = { p, v: view, pan: false, region: true, edge: e?.id, append: ev.shiftKey }
      return
    }
    if (tool === 'follow') {
      if (proposal) return
      const at = n || q
      const clicked: Pair = [at.x, at.y]
      if (!anchors.length || (ev.shiftKey && anchors.length < 11)) {
        if (anchors.length && Math.hypot(anchors.at(-1)![0] - at.x, anchors.at(-1)![1] - at.y) < 2) {
          set({ notice: '直前の指定点から 2 px 以上離してください。' })
          return
        }
        mark([...anchors, clicked])
        point(undefined)
        return
      }
      void task('原図の線を追跡中', async () => {
        const form = new FormData()
        form.set('file', get().file!)
        form.set('settings', JSON.stringify(doc!.settings))
        form.set('anchors', JSON.stringify([...anchors, clicked]))
        const result = await (await api('follow', form)).json()
        mark([...anchors, clicked])
        preview(result)
        point(undefined)
      })
      return
    }
    if (tool === 'ruler') {
      if (!first) start(n || q)
      else {
        const b = n || q,
          d = Math.hypot(first.x - b.x, first.y - b.y)
        if (d > 1) measure(d)
        start(undefined)
      }
      return
    }
    if (tool === 'color') {
      const c = document.createElement('canvas')
      c.width = w
      c.height = h
      const ctx = c.getContext('2d')!
      ctx.drawImage(image.current!, 0, 0, w, h)
      const color =
        '#' +
        Array.from(ctx.getImageData(Math.min(w - 1, q.x), Math.min(h - 1, q.y), 1, 1).data.slice(0, 3))
          .map((v) => v.toString(16).padStart(2, '0'))
          .join('')
      set({ draft: { ...get().draft, color }, dialog: 'settings', tool: 'pointer', overlay: true })
      return
    }
    if (tool === 'split' && e) {
      void edit([{ action: 'split', id: e.id, ...q }], (ng) => ({
        tool: 'pointer',
        selection: { kind: 'node', id: ng.nodes.at(-1)!.id },
      }))
      return
    }
    if (tool === 'outlet' || tool === 'inlet') {
      if (n) void edit([{ action: tool, id: n.id }])
      else set({ notice: '既存の点を指定してください。区間の途中には点を追加できます。' })
      return
    }
    if (tool === 'connect' || tool === 'trace' || tool === 'draw') {
      if (!selected) {
        if (n) set({ selection: { kind: 'node', id: n.id } })
        else if (e && tool !== 'trace')
          void edit([{ action: 'split', id: e.id, ...q }], (ng) => ({
            selection: { kind: 'node', id: ng.nodes.at(-1)!.id },
          }))
        else if (tool === 'draw')
          void edit([{ action: 'new', ...q }], (ng) => ({
            selection: { kind: 'node', id: ng.nodes.at(-1)!.id },
          }))
        return
      }
      if (selected.id === n?.id) return
      if (tool === 'trace') {
        if (n)
          void edit([{ action: 'trace', id: selected.id, other: n.id }], (ng) => ({
            selection: { kind: 'group', id: ng.groups.at(-1)!.id },
            tool: 'pointer',
          }))
        return
      }
      if (!n && e) {
        void edit(
          [
            { action: 'split', id: e.id, ...q },
            { action: 'connect', id: selected.id, other: -1 },
          ],
          () => ({ selection: undefined, tool: 'pointer' }),
        )
        return
      }
      if (!n && tool === 'connect') return
      const group = [...g.edges].reverse().find((e) => e.a === selected.id || e.b === selected.id)?.group
      void edit([{ action: 'connect', id: selected.id, other: n?.id, group, ...q }], (ng) =>
        tool === 'draw' && !n
          ? { selection: { kind: 'node', id: ng.nodes.at(-1)!.id } }
          : { selection: undefined, tool: 'pointer' },
      )
    }
  }
  const onMove = (ev: React.PointerEvent) => {
    const p = position(ev),
      q = local(p),
      d = drag.current
    if (origin || (tool === 'follow' && anchors.length && !proposal)) point(q)
    if (!d) return
    const dx = p.x - d.p.x,
      dy = p.y - d.p.y
    if (d.pan) viewTo({ ...d.v, x: d.v.x + dx, y: d.v.y + dy })
    if (d.n && Math.hypot(dx, dy) > 3) move({ ...d.n, ...q })
  }
  const onUp = (ev: React.PointerEvent<SVGSVGElement>) => {
    if (tool === 'box' && drag.current?.region && first) {
      const end = local(position(ev)),
        dragged = drag.current
      const hide = new Set(hidden)
      const list = new Set(active)
      if (Math.hypot(first.x - end.x, first.y - end.y) * s <= 4) {
        if (dragged.edge !== undefined) {
          if (list.has(dragged.edge)) list.delete(dragged.edge)
          else list.add(dragged.edge)
        } else list.clear()
      } else {
        if (!dragged.append) list.clear()
        const inside = new Set(
          g.nodes
            .filter(
              (n) =>
                n.x >= Math.min(first.x, end.x) &&
                n.x <= Math.max(first.x, end.x) &&
                n.y >= Math.min(first.y, end.y) &&
                n.y <= Math.max(first.y, end.y),
            )
            .map((n) => n.id),
        )
        for (const e of g.edges) if (!hide.has(e.group) && inside.has(e.a) && inside.has(e.b)) list.add(e.id)
        if (!list.size) set({ notice: '両端が枠内にある区間を選択します。' })
      }
      choose(list)
      start(undefined)
      point(undefined)
      drag.current = undefined
      return
    }
    if (moved) void edit([{ action: 'move', id: moved.id, x: moved.x, y: moved.y }])
    if (drag.current?.region && first && cursor) {
      const roi = [
        Math.min(first.x, cursor.x),
        Math.min(first.y, cursor.y),
        Math.abs(first.x - cursor.x),
        Math.abs(first.y - cursor.y),
      ].map(Math.floor)
      set({
        draft: { ...get().draft, roi: roi[2] > 3 && roi[3] > 3 ? roi : null },
        tool: 'pointer',
        dialog: 'settings',
      })
    }
    move(undefined)
    drag.current = undefined
  }
  const mPerPixel = g.scale / s
  const bar = Math.pow(10, Math.floor(Math.log10(mPerPixel * 110)))
  const meters = bar * ([5, 2, 1].find((a) => bar * a <= mPerPixel * 110) ?? 1)
  return (
    <div className={'plan ' + tool}>
      <img
        ref={image}
        className="drawing"
        draggable={false}
        src={doc!.image}
        style={{
          left: tx,
          top: ty,
          width: w * s,
          height: h * s,
          opacity: tool === 'color' ? 1 : opacity,
          filter: mono && tool !== 'color' ? 'grayscale(1)' : 'none',
        }}
      />
      <svg
        ref={svg}
        className="work"
        onDoubleClick={() => {
          if (tool === 'hand') reset()
        }}
        onContextMenu={(e) => e.preventDefault()}
        onWheel={(ev) => {
          const p = position(ev)
          zoom(Math.exp(-ev.deltaY * 0.002), p.x, p.y)
        }}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={() => {
          drag.current = undefined
          if (tool === 'box' || tool === 'roi') {
            start(undefined)
            point(undefined)
          }
          move(undefined)
        }}
      >
        <g transform={`translate(${tx} ${ty}) scale(${s})`}>
          <Overlay g={g} moved={moved} zoom={view.k} batch={tool === 'box' ? active : undefined} />
          {tool === 'follow' && anchors.length > 0 && (
            <g pointerEvents="none" strokeLinejoin="round" strokeLinecap="round">
              {proposal ? (
                <>
                  <polyline
                    points={proposal.points.join(' ')}
                    fill="none"
                    stroke="#fff"
                    strokeWidth={7 / s}
                  />
                  <polyline
                    points={proposal.points.join(' ')}
                    fill="none"
                    stroke="#008b7d"
                    strokeWidth={4 / s}
                  />
                  {proposal.blanks.map((gap, i) => (
                    <line
                      key={i}
                      x1={gap.start[0]}
                      y1={gap.start[1]}
                      x2={gap.end[0]}
                      y2={gap.end[1]}
                      stroke="#dc283e"
                      strokeWidth={5 / s}
                    />
                  ))}
                </>
              ) : (
                <polyline
                  points={anchors.join(' ') + (cursor ? ' ' + cursor.x + ',' + cursor.y : '')}
                  fill="none"
                  stroke="#007b72"
                  strokeWidth={2 / s}
                  strokeDasharray={5 / s}
                />
              )}
              {anchors.map(([x, y], i) => (
                <circle key={i} cx={x} cy={y} r={5 / s} fill="#007b72" stroke="white" strokeWidth={2 / s} />
              ))}
            </g>
          )}
          {origin &&
            cursor &&
            (tool === 'roi' || tool === 'box' ? (
              <rect
                x={Math.min(origin.x, cursor.x)}
                y={Math.min(origin.y, cursor.y)}
                width={Math.abs(origin.x - cursor.x)}
                height={Math.abs(origin.y - cursor.y)}
                fill="#008d8522"
                stroke="#008d85"
                strokeWidth={2 / s}
              />
            ) : (
              <line
                x1={origin.x}
                y1={origin.y}
                x2={cursor.x}
                y2={cursor.y}
                stroke="#007d75"
                strokeWidth={2 / s}
                strokeDasharray={6 / s}
                pointerEvents="none"
              />
            ))}
        </g>
      </svg>
      {get().review && tool === 'pointer' && (
        <button className="hint" onClick={() => set({ review: undefined })}>
          {get().review === 'outlets'
            ? '放流口に関する文字の位置'
            : get().review === 'cycles'
              ? '閉路に含まれる区間'
              : get().review === 'missing'
                ? '未到達の区間'
                : '手修正区間'}
          を赤で表示中 <DismissRegular />
        </button>
      )}
      <div className="toolbar pop">
        {tools.map(([id, label, icon], i) => (
          <React.Fragment key={id}>
            {[3, 8].includes(i) && <i />}
            <Icon label={label} onClick={() => selectTool(id)} active={id === tool}>
              {icon}
            </Icon>
          </React.Fragment>
        ))}
        <i />
        <Icon label="元に戻す" onClick={() => undo()} disabled={!past.length}>
          <ArrowUndoRegular />
        </Icon>
        <Icon label="やり直す" onClick={() => undo(true)} disabled={!future.length}>
          <ArrowRedoRegular />
        </Icon>
      </div>
      {tool === 'follow' && proposal && <RoutePanel result={proposal} scale={g.scale} clear={clearRoute} />}
      {tool !== 'pointer' && !proposal && (
        <button className="hint" onClick={() => selectTool('pointer')}>
          {selected && tool === 'connect'
            ? '接続先の点を選択'
            : tool === 'follow' && anchors.length
              ? '終点をクリック・Shift で経由点を追加 ・ 指定済み ' + anchors.length + ' 点'
              : hints[tool]}{' '}
          <DismissRegular />
        </button>
      )}
      {tool === 'box' && active.size > 0 && (
        <BulkInspector g={g} ids={active} clear={() => choose(new Set())} />
      )}
      {selection && tool === 'pointer' && <Inspector g={g} pick={selection} />}
      <div className="scale">
        <span style={{ width: meters / mPerPixel }} />
        {Number(meters.toPrecision(4))} m
      </div>
      <div className="zoom pop">
        <Icon label="抽出線の表示切替" active={!overlay} onClick={() => set({ overlay: !overlay })}>
          {overlay ? <EyeRegular /> : <EyeOffRegular />}
        </Icon>
        <i />
        <Icon label="縮小" onClick={() => zoom(0.8)}>
          <SubtractRegular />
        </Icon>
        <button onClick={reset}>{Math.round(view.k * 100)}%</button>
        <Icon label="拡大" onClick={() => zoom(1.25)}>
          <AddRegular />
        </Icon>
        <i />
        <Icon label="全体表示" onClick={reset}>
          <FullScreenMaximizeRegular />
        </Icon>
      </div>
      {distance > 0 && (
        <div className="shade">
          <form
            className="modal compact"
            onSubmit={(ev) => {
              ev.preventDefault()
              const l = Number(new FormData(ev.currentTarget).get('length'))
              void edit([{ action: 'scale', scale: l / distance }])
              measure(0)
              selectTool('pointer')
            }}
          >
            <h2>縮尺を設定</h2>
            <p>指定区間 {distance.toFixed(1)} px の実距離を入力してください。</p>
            <label>
              実距離（m）
              <input name="length" type="number" step="any" min=".001" required autoFocus />
            </label>
            <div className="actions">
              <button type="button" onClick={() => measure(0)}>
                キャンセル
              </button>
              <button className="primary">適用</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
