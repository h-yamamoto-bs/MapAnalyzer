import { useMemo, useRef, useState } from 'react'
import {
  ArrowLeftRegular,
  ArrowUndoRegular,
  ZoomInRegular,
  ZoomOutRegular,
  FullScreenMaximizeRegular,
} from '@fluentui/react-icons'
import {
  api,
  changeMethod,
  get,
  Graph,
  Mark,
  metrics,
  methods,
  Point,
  Result,
  set,
  task,
  useApp,
} from './core'
import { Overlay } from './Plan'

// Test against the edited vector geometry, including positions between two
// vertices. The painted stroke width and current zoom must not affect hits.
function match(g: Graph, marks: Mark[], tolerance: number) {
  if (!marks.length) return { matches: [], representatives: [] }
  const nodes = new Map(g.nodes.map((n) => [n.id, n]))
  const representatives: number[] = []
  const matches = marks.map((p) => {
    let closest = Infinity
    let representative: number | undefined
    for (const e of g.edges) {
      const a = nodes.get(e.a)!,
        b = nodes.get(e.b)!
      const u = b.x - a.x,
        v = b.y - a.y
      const t = Math.max(0, Math.min(1, ((p.x - a.x) * u + (p.y - a.y) * v) / (u * u + v * v || 1)))
      const d = (p.x - a.x - u * t) ** 2 + (p.y - a.y - v * t) ** 2
      if (d < closest - 1e-7) {
        closest = d
        representative = e.closed ? undefined : e.a
      } else if (Math.abs(d - closest) <= 1e-7) {
        // Do not guess the level selected at a grade-separated crossing.
        representative = undefined
      }
    }
    const hit = closest <= tolerance ** 2
    if (hit && p.pipe && representative !== undefined) representatives.push(representative)
    return hit === p.pipe
  })
  return { matches, representatives }
}

const defaults = { marks: [] as Mark[], tolerance: 4, patterns: false }

export function Guide({ close }: { close: () => void }) {
  const { doc: source, file, method, sample } = useApp()
  const doc = source!
  const { width: w, height: h, results } = doc
  const { marks, tolerance, patterns = false } = doc.guidance || defaults
  const guideRange = doc.guidance?.guideRange ?? 60
  const [pipe, choose] = useState(true)
  const [preview, select] = useState(method)
  const [overlay, show] = useState(false)
  const [center, move] = useState({ x: w / 2, y: h / 2 })
  const [zoom, scale] = useState(1)
  const [removed, remember] = useState<Mark[][]>([])
  const gesture = useRef<{ x: number; y: number; center: Point; factor: number; dragged: boolean }>()
  const pipeCount = marks.filter((p) => p.pipe).length
  const excluded = marks.length - pipeCount
  const scores = useMemo(
    () =>
      Object.entries(results)
        .map(([key, r]) => {
          const { matches, representatives } = match(r.graph, marks, tolerance)
          const yes = matches.filter((ok, i) => ok && marks[i].pipe).length
          const no = matches.filter((ok, i) => ok && !marks[i].pipe).length
          return {
            key,
            matches,
            representatives,
            yes,
            no,
            score: yes / (pipeCount || 1) + no / (excluded || 1),
          }
        })
        .sort(
          (a, b) =>
            b.score - a.score || Number(b.key === doc.recommended) - Number(a.key === doc.recommended),
        ),
    [marks, tolerance, results, doc.recommended, pipeCount, excluded],
  )
  const active = scores.find((r) => r.key === preview)!
  const networks = useMemo(() => {
    if (active.representatives.length < 2) return 0
    const { component } = metrics(results[preview].graph)
    return new Set(active.representatives.map((n) => component.get(n))).size
  }, [active, preview, results])
  const fitted = results.guided
  const stale =
    fitted?.seeds &&
    (JSON.stringify(marks) !== JSON.stringify(fitted.seeds) ||
      patterns !== !!fitted.patterns ||
      guideRange !== (fitted.guideRange ?? 60))
  const radius = Math.max(w, h) / 105 / zoom
  const change = (next: Mark[], tol = tolerance, undoable = true, filter = patterns, width = guideRange) => {
    if (undoable) remember([...removed.slice(-31), marks])
    set({
      doc: { ...doc, guidance: { marks: next, tolerance: tol, patterns: filter, guideRange: width } },
      dirty: true,
    })
  }
  function add(p: Point) {
    if (p.x < 0 || p.y < 0 || p.x >= w || p.y >= h) return
    const idx = marks.findIndex((q) => Math.hypot(q.x - p.x, q.y - p.y) <= radius)
    if (idx >= 0) return change(marks.filter((_, i) => i !== idx))
    if (marks.length >= 32) return set({ error: '見本は32点までです。既存の点をクリックすると外せます。' })
    const x = Math.min(w - 0.01, Math.round(p.x * 100) / 100)
    const y = Math.min(h - 0.01, Math.round(p.y * 100) / 100)
    change([...marks, { x, y, pipe }])
  }
  const run = async () => {
    if (fitted?.edited && !confirm('「見本抽出」で編集した結果を置き換えますか？ 他の手法の結果は残ります。'))
      return
    await task('見本に近い線を探しています', async () => {
      const body = new FormData()
      body.set('file', file!)
      body.set('marks', JSON.stringify(marks))
      body.set('patterns', String(patterns))
      body.set('settings', JSON.stringify({ ...doc.settings, color_range: guideRange }))
      const r: Result = await (await api('guide', body)).json()
      r.graph.scale = (fitted ?? results[method]).graph.scale
      const reset =
        get().method === 'guided'
          ? { past: [], future: [], hydro: undefined, review: undefined, hidden: [], selection: undefined }
          : {}
      set({
        doc: { ...doc, results: { ...results, guided: { ...r, seeds: marks, patterns, guideRange } } },
        dirty: true,
        ...reset,
      })
      select('guided')
      show(true)
    })
  }
  const demo = sample === 'grayworks.jpg' || sample === 'repeated.jpg'
  const placeExamples = () =>
    task('練習用の見本を配置中', async () => {
      if (!demo) return
      const points: Mark[] = await (await api('examples/' + sample.replace('.jpg', '-marks.json'))).json()
      change(points.map((p) => ({ ...p, x: (p.x * w) / 1320, y: (p.y * h) / 840 })))
    })
  const point = (e: React.MouseEvent<SVGSVGElement>) =>
    new DOMPoint(e.clientX, e.clientY).matrixTransform(e.currentTarget.getScreenCTM()!.inverse())
  const clamp = (value: number, limit: number) => Math.min(limit, Math.max(0, value))
  const zoomTo = (amount: number, p = center) => {
    const next = Math.min(42, Math.max(1, amount))
    scale(next)
    move(
      next === 1
        ? { x: w / 2, y: h / 2 }
        : {
            x: clamp(p.x + ((center.x - p.x) * zoom) / next, w),
            y: clamp(p.y + ((center.y - p.y) * zoom) / next, h),
          },
    )
  }
  const roi = doc.settings.roi
  return (
    <main className="guide">
      <div className="row guide-header">
        <button onClick={close}>
          <ArrowLeftRegular />
          手法一覧
        </button>
        <h1>見本で比較</h1>
        <span className="grow" />
        <button className="primary" onClick={() => changeMethod(preview)}>
          {methods[preview][0]}を編集
        </button>
      </div>
      <div className="guide-layout">
        <div className="pair-pane">
          <div className="row guide-controls">
            <button aria-pressed={pipe} className="pipe-mark" onClick={() => choose(true)}>
              ＋ 排水管
            </button>
            <button aria-pressed={!pipe} className="other-mark" onClick={() => choose(false)}>
              − 除外線
            </button>
            <button
              aria-label="見本の操作を戻す"
              title="見本の操作を戻す"
              disabled={!removed.length}
              onClick={() => {
                change(removed.at(-1)!, tolerance, false)
                remember(removed.slice(0, -1))
              }}
            >
              <ArrowUndoRegular />
            </button>
            <button disabled={!marks.length} onClick={() => change([])}>
              全消去
            </button>
            <span className="grow" />
            <label>
              <input type="checkbox" checked={overlay} onChange={(e) => show(e.target.checked)} /> 抽出線
            </label>
          </div>
          <svg
            aria-label="見本を置く原図"
            viewBox={[center.x - w / zoom / 2, center.y - h / zoom / 2, w / zoom, h / zoom].join(' ')}
            onWheel={(e) => zoomTo(zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2), point(e))}
            onPointerDown={(e) => {
              if (e.button !== 0) return
              e.currentTarget.setPointerCapture(e.pointerId)
              gesture.current = {
                x: e.clientX,
                y: e.clientY,
                center,
                factor: e.currentTarget.getScreenCTM()!.a,
                dragged: false,
              }
            }}
            onPointerMove={(e) => {
              const g = gesture.current
              if (!g) return
              const dx = e.clientX - g.x,
                dy = e.clientY - g.y
              if (!g.dragged && Math.hypot(dx, dy) < 4) return
              g.dragged = true
              move({ x: clamp(g.center.x - dx / g.factor, w), y: clamp(g.center.y - dy / g.factor, h) })
            }}
            onPointerUp={(e) => {
              if (gesture.current && !gesture.current.dragged) add(point(e))
              gesture.current = undefined
            }}
            onPointerCancel={() => {
              gesture.current = undefined
            }}
            onLostPointerCapture={() => {
              gesture.current = undefined
            }}
          >
            <image href={doc.image} width={w} height={h} opacity={overlay ? 0.74 : 1} />
            {roi && (
              <rect
                x={roi[0]}
                y={roi[1]}
                width={roi[2]}
                height={roi[3]}
                fill="none"
                stroke="#007c72"
                strokeWidth={radius / 6}
                strokeDasharray={radius}
              />
            )}
            {overlay && <Overlay g={results[preview].graph} mini zoom={zoom} />}
            {marks.map((p, i) => {
              const color = p.pipe ? '#08796f' : '#813cb1'
              const error = !active.matches[i]
              return (
                <g key={i} data-mark={i} transform={`translate(${p.x} ${p.y})`}>
                  <title>{`見本 ${i + 1} ・ ${p.pipe ? '排水管' : '除外線'} ・ ${error ? '不一致' : '一致'}`}</title>
                  {error && (
                    <circle r={radius * 1.4} fill="none" stroke="#e45318" strokeWidth={radius * 0.27} />
                  )}
                  <circle r={radius} fill="white" stroke={color} strokeWidth={radius * 0.25} />
                  <path
                    d={
                      `M${-radius * 0.56} 0H${radius * 0.56}` +
                      (p.pipe ? ` M0 ${-radius * 0.56}V${radius * 0.56}` : '')
                    }
                    stroke={color}
                    strokeWidth={radius * 0.27}
                  />
                  <text
                    x={radius * 1.15}
                    y={-radius}
                    fontWeight={800}
                    fontSize={radius * 1.36}
                    stroke="white"
                    strokeWidth={radius * 0.25}
                    paintOrder="stroke"
                    fill={color}
                  >
                    {i + 1}
                  </text>
                </g>
              )
            })}
          </svg>
          <div className="row guide-tools">
            <b className="tag">
              {overlay
                ? methods[preview][0] + ' ・ ' + results[preview].graph.edges.length + ' 区間'
                : '原図のみ'}
            </b>
            {networks > 0 && (
              <span
                className={'match-net' + (networks > 1 ? ' apart' : '')}
                title="許容幅内で最も近い区間の所属網。閉塞と同距離の候補を除外します。"
              >
                管の見本 {active.representatives.length} 点 ・ {networks} 網
              </span>
            )}
            <small>ホイールで拡大 ・ ドラッグで移動 ・ 見本を押すと削除</small>
            <span className="grow" />
            <button aria-label="見本を縮小" onClick={() => zoomTo(zoom / 1.4)}>
              <ZoomOutRegular />
            </button>
            <button aria-label="見本の全体表示" onClick={() => zoomTo(1)}>
              <FullScreenMaximizeRegular />
            </button>
            <button aria-label="見本を拡大" onClick={() => zoomTo(zoom * 1.4)}>
              <ZoomInRegular />
            </button>
          </div>
        </div>
        <aside className="scroll guide-scores">
          <h2>線の中心をクリック</h2>
          <p>残したい排水管と、取り除きたい壁や設備の線を選びます。分岐や交点は避けてください。</p>
          {demo && !marks.length && (
            <button className="wide training" onClick={placeExamples}>
              練習用の見本を4点配置
            </button>
          )}
          <div className="ink-range">
            <label>
              色の許容幅
              <input
                type="range"
                aria-label="見本の色の許容幅"
                min={1}
                max={255}
                value={guideRange}
                onChange={(e) => change(marks, tolerance, false, patterns, +e.target.value)}
              />
              <b>{guideRange}</b>
            </label>
            <button
              className="text"
              disabled={guideRange === 60}
              onClick={() => change(marks, tolerance, false, patterns, 60)}
            >
              初期値
            </button>
          </div>
          <label className="guide-pattern">
            <input
              type="checkbox"
              checked={patterns}
              onChange={(e) => change(marks, tolerance, false, e.target.checked)}
            />
            同色・同じ太さの反復設備を除去
          </label>
          {patterns && !excluded && <p>除外したい設備の線に「−」を置いてください。</p>}
          <button className="wide primary" disabled={!pipeCount || (patterns && !excluded)} onClick={run}>
            見本から抽出 ・ {marks.length} / 32 点
          </button>
          {stale && (
            <p className="guide-caution">
              条件を変更しました。見本抽出は前の結果です。
              <button
                onClick={() =>
                  change(fitted.seeds!, tolerance, true, !!fitted.patterns, fitted.guideRange ?? 60)
                }
              >
                前の見本に戻す
              </button>
            </p>
          )}
          {fitted?.notes?.map((v, i) => (
            <p className="guide-caution" key={i}>
              {v}
            </p>
          ))}
          <div className="row">
            <h2>一致した見本</h2>
            <span className="grow" />
            <label>
              許容幅{' '}
              <input
                type="number"
                aria-label="見本の許容幅"
                min={1}
                max={20}
                value={tolerance}
                onChange={(e) =>
                  change(marks, Math.max(1, Math.min(20, Math.round(+e.currentTarget.value))), false)
                }
              />{' '}
              px
            </label>
          </div>
          <p>
            行を押すと線を表示します。<strong>橙色の輪は不一致</strong>
            です。指定点の一致数は図面全体の精度を示しません。
          </p>
          <div className="rank heading">
            <span>手法</span>
            <span>排水管</span>
            <span>除外線</span>
          </div>
          {scores.map((r) => (
            <button
              key={r.key}
              className="rank"
              aria-pressed={r.key === preview}
              data-score={r.key}
              onClick={() => {
                select(r.key)
                show(true)
              }}
            >
              <span>{methods[r.key][0]}</span>
              <span>{pipeCount ? r.yes + ' / ' + pipeCount : '—'}</span>
              <span>{excluded ? r.no + ' / ' + excluded : '—'}</span>
            </button>
          ))}
        </aside>
      </div>
    </main>
  )
}
