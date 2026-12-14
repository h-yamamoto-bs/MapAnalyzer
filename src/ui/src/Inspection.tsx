import { useState } from 'react'
import { CutRegular, TargetRegular } from '@fluentui/react-icons'
import { api, current, edit, get, Graph, set, task, useApp } from './core'

type Span = {
  start: [number, number]
  end: [number, number]
  edge: number
  pixels: number
  interior: boolean
}
type Report = {
  length: number
  unsupported: number
  count: number
  spans: Span[]
}

export function Inspection() {
  const { doc } = useApp()
  const { graph } = current()
  const [radius, tolerance] = useState('2')
  const [minimum, threshold] = useState('7')
  const [result, store] = useState<{ graph: Graph; report: Report }>()
  const [index, choose] = useState(0)
  const [plain, original] = useState(false)
  const report = result?.graph === graph ? result.report : undefined
  const span = report?.spans[index]
  function run() {
    void task('接続済みの区間を原図と照合中', async () => {
      const form = new FormData()
      form.set('file', get().file!)
      form.set('graph', new Blob([JSON.stringify(graph)], { type: 'application/json' }), 'graph.json')
      form.set('settings', JSON.stringify(doc!.settings))
      form.set('radius', radius)
      form.set('minimum', minimum)
      const report: Report = await (await api('inspect', form)).json()
      choose(0)
      store({ graph, report })
    })
  }
  function detail(s: Span) {
    const [x, y] = s.start,
      [u, v] = s.end
    const center = { x: (x + u) / 2, y: (y + v) / 2 }
    const extent = Math.max(100, Math.abs(u - x) + 56, 2.5 * (Math.abs(v - y) + 44))
    const scale = extent / 92
    const plan = {
      mode: 'plan',
      dialog: '',
      tool: 'pointer',
      review: undefined,
      hidden: [],
      markers: true,
      overlay: true,
      zoomTarget: center,
    } as const
    return (
      <>
        <div className="repair-preview">
          <svg
            viewBox={[center.x - extent / 2, center.y - extent / 5, extent, extent * 0.4].join(' ')}
            aria-label="線上の空白の拡大図"
          >
            <image width={doc!.width} height={doc!.height} href={doc!.image} />
            {!plain && (
              <>
                <line
                  x1={x}
                  x2={u}
                  y1={y}
                  y2={v}
                  stroke="#d24d18"
                  strokeWidth={scale}
                  strokeDasharray={scale * 1.1 + ' ' + scale}
                />
                {[s.start, s.end].map(([a, b], i) => (
                  <circle
                    key={i}
                    cx={a}
                    cy={b}
                    r={scale * 1.4}
                    fill="white"
                    stroke="#cc4714"
                    strokeWidth={scale * 0.7}
                  />
                ))}
              </>
            )}
          </svg>
          <div>
            <b>
              区間 {s.edge + 1} ・ {s.pixels.toFixed(1)} px
            </b>
            <p>約 {(s.pixels * graph.scale).toLocaleString('ja-JP', { maximumFractionDigits: 3 })} m</p>
            <label>
              <input type="checkbox" checked={plain} onChange={(e) => original(e.target.checked)} /> 原図のみ
            </label>
          </div>
        </div>
        <div className="row repairs-bar">
          <select aria-label="検出した空白" value={index} onChange={(e) => choose(+e.target.value)}>
            {report!.spans.map((p, i) => (
              <option key={i} value={i}>
                {i + 1}　区間 {p.edge + 1} ・ {p.pixels.toFixed(1)} px
              </option>
            ))}
          </select>
          <span className="grow" />
          <button onClick={() => set({ ...plan, hidden: [], selection: { kind: 'edge', id: s.edge } })}>
            <TargetRegular />
            平面図で確認
          </button>
          <button
            disabled={!s.interior}
            onClick={() =>
              edit([{ action: 'cut', id: s.edge, x, y, to_x: u, to_y: v }], () => ({
                ...plan,
                hidden: [],
                selection: undefined,
                notice: '選んだ空白を切り離しました。元に戻せます。',
              }))
            }
          >
            <CutRegular />
            空白部分を切り離す
          </button>
        </div>
        {!s.interior && <p>空白が区間の端に達しています。平面図で端点の位置や区間全体を確認してください。</p>}
      </>
    )
  }
  return (
    <details className="inspection">
      <summary>接続済みの区間を原図と照合</summary>
      <p>
        線の近くにインクが見つからない部分を検出します。文字や記号、破線による空白も含みます。切り離す前に原図を確認してください。
      </p>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault()
          run()
        }}
      >
        <label>
          許容幅{' '}
          <input
            type="number"
            min={0}
            max={20}
            step={1}
            required
            value={radius}
            onChange={(e) => {
              tolerance(e.target.value)
              store(undefined)
            }}
          />{' '}
          px
        </label>
        <label>
          最小空白{' '}
          <input
            type="number"
            min={1}
            max={1000}
            step={1}
            required
            value={minimum}
            onChange={(e) => {
              threshold(e.target.value)
              store(undefined)
            }}
          />{' '}
          px
        </label>
        <span className="grow" />
        <button className="primary" disabled={!graph.edges.length}>
          原図の空白を検索
        </button>
      </form>
      {report && (
        <p role="status">
          空白 {report.count} 件{report.count > 200 && '（長い順に200件表示）'}　線を確認できない長さ{' '}
          {report.unsupported.toFixed(1)} / {report.length.toFixed(1)} px（短い空白を含む）
        </p>
      )}
      {span && detail(span)}
      {!report && result && <p>配管網が変更されました。もう一度検索してください。</p>}
    </details>
  )
}
