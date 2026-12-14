import { useState, useRef } from 'react'
import { ArrowRightRegular, CheckmarkCircleFilled, SettingsRegular } from '@fluentui/react-icons'
import { api, importSpan, Coverage, task, changeMethod, get, methods, metrics, set, useApp } from './core'
import { Overlay } from './Plan'
import { Guide } from './Guide'
export function Compare() {
  const { doc, method, mono } = useApp()
  const [pair, toggle] = useState(false)
  const [guidance, showGuide] = useState(false)
  if (guidance) return <Guide close={() => showGuide(false)} />
  if (pair) return <Pair close={() => toggle(false)} />
  return (
    <div className="compare scroll">
      <div className="row">
        <div className="grow">
          <h1>手法比較</h1>
          <p>同じ図面で抽出結果を比較します。区間数や処理時間は精度を表す値ではありません。</p>
        </div>
        <button onClick={() => showGuide(true)}>
          見本で比較{doc!.guidance?.marks.length ? ' ・ ' + doc!.guidance.marks.length : ''}
        </button>
        <button className="primary" onClick={() => toggle(true)}>
          2 枚を同期比較
        </button>
        <button onClick={() => set({ draft: get().doc!.settings, dialog: 'settings' })}>
          <SettingsRegular />
          解析設定
        </button>
      </div>
      <div className="method-note">
        <b>初期表示　{methods[doc!.recommended][0]}</b>　{doc!.reason}
      </div>
      <div className="cards">
        {Object.entries(methods)
          .filter(([k]) => doc!.results[k])
          .map(([k, [name, desc]]) => {
            const r = doc!.results[k],
              m = metrics(r.graph)
            return (
              <article key={k} className={method === k ? 'chosen' : ''}>
                <div className="row">
                  <b>{name}</b>
                  {method === k && (
                    <span className="tag">
                      <CheckmarkCircleFilled />
                      選択中
                    </span>
                  )}
                  {r.edited && <span className="tag">編集済</span>}
                  <span className="grow" />
                  <small>{k === 'previous' ? '再解析前' : r.ms + ' ms'}</small>
                </div>
                <p>{desc}</p>
                <button className="preview" onClick={() => changeMethod(k)} aria-label={name + 'を表示'}>
                  <svg viewBox={`0 0 ${doc!.width} ${doc!.height}`}>
                    <image
                      width={doc!.width}
                      height={doc!.height}
                      href={doc!.image}
                      opacity=".6"
                      style={{ filter: mono ? 'grayscale(1)' : '' }}
                    />
                    <Overlay g={r.graph} mini />
                  </svg>
                </button>
                <div className="stats">
                  {[
                    ['区間', r.graph.edges.length],
                    ['独立した網', m.parts],
                    ['分岐・交点', m.forks.length],
                    ['断線候補', r.gaps.length + r.taps.length],
                  ].map(([label, val]) => (
                    <div key={label}>
                      <small>{label}</small>
                      <strong>{val}</strong>
                    </div>
                  ))}
                </div>
                <button className="wide" onClick={() => changeMethod(k)}>
                  {r.graph.edges.length ? '平面図で編集' : '空の図面から作図'}
                  <ArrowRightRegular />
                </button>
              </article>
            )
          })}
      </div>
      {doc!.warnings.map((w) => (
        <p key={w}>{w}</p>
      ))}
    </div>
  )
}
function Pair({ close }: { close: () => void }) {
  const { doc, method, mono } = useApp()
  const keys = Object.keys(doc!.results)
  const [left, pickL] = useState(method),
    [right, pickR] = useState(keys.find((k) => k !== method && doc!.results[k].graph.edges.length) || 'raw')
  const [tol, setTol] = useState(3)
  const [diff, showDiff] = useState<{ left: Coverage; right: Coverage }>()
  const [chosen, choose] = useState<{ side: 'left' | 'right'; index: number }>()
  const select = (side: 'left' | 'right', index: number) => {
    const span = diff?.[side].runs[index]
    if (!span) return
    choose({ side, index })
    move({ x: (span.x + span.to_x) / 2, y: (span.y + span.to_y) / 2 })
    scale(Math.min(12, Math.max(1, (0.5 * Math.min(w, h)) / span.length)))
  }
  const clear = () => {
    showDiff(undefined)
    choose(undefined)
  }
  const compare = () =>
    task('両図面の中心線を比較中', async () => {
      const result = await api('compare', {
        left: doc!.results[left].graph,
        right: doc!.results[right].graph,
        tolerance: tol,
      })
      showDiff(await result.json())
    })
  const w = doc!.width,
    h = doc!.height
  const [k, scale] = useState(1),
    [pos, move] = useState({ x: w / 2, y: h / 2 })
  const drag = useRef<{ x: number; y: number; cx: number; cy: number }>()
  const [marker, mark] = useState<{ x: number; y: number }>()
  const reset = () => {
    scale(1)
    move({ x: w / 2, y: h / 2 })
  }
  const clamp = (x: number, y: number) => ({ x: Math.max(0, Math.min(w, x)), y: Math.max(0, Math.min(h, y)) })
  const point = (ev: React.MouseEvent<SVGSVGElement>) =>
    new DOMPoint(ev.clientX, ev.clientY).matrixTransform(ev.currentTarget.getScreenCTM()!.inverse())
  function pane(key: string, pick: (s: string) => void) {
    const r = doc!.results[key]
    const side = pick === pickL ? 'left' : 'right'
    const comparison = diff?.[side]
    const target = side === 'left' ? right : left
    const idx = chosen?.side === side ? chosen.index : -1
    const span = comparison?.runs[idx]
    const len = comparison?.runs.length || 0
    return (
      <div className="pair-pane">
        <div className="row">
          <select
            aria-label={pick === pickL ? '左の手法' : '右の手法'}
            value={key}
            onChange={(ev) => {
              clear()
              pick(ev.target.value)
            }}
          >
            <option value="raw">原図のみ</option>
            {keys.map((k) => (
              <option key={k} value={k}>
                {methods[k][0]}
              </option>
            ))}
          </select>
          <span className="grow" />
          {r && (
            <>
              <small>
                {r.graph.edges.length} 区間 ・ 断線候補 {r.gaps.length + r.taps.length}
              </small>
              <button onClick={() => changeMethod(key)}>平面図で編集</button>
            </>
          )}
        </div>
        {comparison && (
          <div className="diff-bar">
            <div className="row">
              <b>
                重複{' '}
                {comparison.total ? ((100 * comparison.matched) / comparison.total).toFixed(1) + '%' : '―'}
              </b>
              <span>差分 {len + comparison.omitted} か所</span>
              <span className="grow" />
              {len > 0 && (
                <>
                  <button
                    aria-label={side === 'left' ? '左の前の差分' : '右の前の差分'}
                    onClick={() => select(side, idx > 0 ? idx - 1 : len - 1)}
                  >
                    ‹
                  </button>
                  <span>
                    {idx >= 0 ? idx + 1 : '―'} / {len}
                  </span>
                  <button
                    aria-label={side === 'left' ? '左の次の差分' : '右の次の差分'}
                    onClick={() => select(side, (idx + 1) % len)}
                  >
                    ›
                  </button>
                </>
              )}
            </div>
            <div className="row">
              {span ? (
                <>
                  <span>
                    区間 {span.edge + 1} の {span.length.toFixed(1)} px
                  </span>
                  <span className="grow" />
                  <button className="primary" onClick={() => importSpan(key, target, span, tol)}>
                    {side === 'left' ? '右' : '左'}の図面に追加
                  </button>
                </>
              ) : (
                <span>
                  {len ? 'オレンジの差分を選択すると反対側に追加できます' : 'この側だけにある線はありません'}
                </span>
              )}
            </div>
          </div>
        )}
        <svg
          viewBox={`${pos.x - w / (2 * k)} ${pos.y - h / (2 * k)} ${w / k} ${h / k}`}
          onPointerDown={(ev) => {
            const run = (ev.target as Element).getAttribute('data-span')
            if (run !== null) {
              select(side, +run)
              return
            }
            ev.currentTarget.setPointerCapture(ev.pointerId)
            drag.current = { x: ev.clientX, y: ev.clientY, cx: pos.x, cy: pos.y }
          }}
          onPointerUp={() => (drag.current = undefined)}
          onPointerCancel={() => (drag.current = undefined)}
          onPointerLeave={() => mark(undefined)}
          onPointerMove={(ev) => {
            const d = drag.current
            if (d) {
              const unit = ev.currentTarget.getScreenCTM()!.a
              move(clamp(d.cx - (ev.clientX - d.x) / unit, d.cy - (ev.clientY - d.y) / unit))
            }
            mark(point(ev))
          }}
          onWheel={(ev) => {
            const p = point(ev),
              next = Math.max(1, Math.min(24, k * Math.exp(-0.002 * ev.deltaY)))
            move(
              next === 1
                ? { x: w / 2, y: h / 2 }
                : clamp(p.x + ((pos.x - p.x) * k) / next, p.y + ((pos.y - p.y) * k) / next),
            )
            scale(next)
          }}
          onDoubleClick={reset}
        >
          <image
            width={w}
            height={h}
            href={doc!.image}
            opacity={r ? 0.7 : 1}
            style={{ filter: mono && r ? 'grayscale(1)' : '' }}
          />
          {r && (
            <g opacity={comparison?.runs.length ? 0.48 : 1}>
              <Overlay g={r.graph} mini zoom={k} />
            </g>
          )}
          {comparison?.runs.map((row, i) => (
            <line
              key={i}
              data-span={i}
              stroke={idx === i ? '#be124b' : '#d95800'}
              strokeWidth={((idx === i ? 18 : 12) * w) / 1800 / k}
              strokeLinecap="round"
              x1={row.x}
              y1={row.y}
              x2={row.to_x}
              y2={row.to_y}
              style={{ cursor: 'pointer' }}
            />
          ))}
          {chosen &&
            diff &&
            (() => {
              const sel = diff[chosen.side].runs[chosen.index]
              return (
                <g fill="white" stroke="#be124b" strokeWidth={(4 * w) / 1800 / k} pointerEvents="none">
                  <line
                    x1={sel.x}
                    y1={sel.y}
                    x2={sel.to_x}
                    y2={sel.to_y}
                    strokeWidth={((chosen.side === side ? 10 : 6) * w) / 1800 / k}
                    strokeDasharray={chosen.side === side ? undefined : (12 * w) / 1800 / k}
                  />
                  <circle cx={sel.x} cy={sel.y} r={(9 * w) / 1800 / k} />
                  <circle cx={sel.to_x} cy={sel.to_y} r={(9 * w) / 1800 / k} />
                </g>
              )
            })()}
          {marker && (
            <g pointerEvents="none" fill="none" stroke="#192b42" strokeWidth={2 / k}>
              <circle cx={marker.x} cy={marker.y} r={23 / k} />
              <path d={`M${marker.x} 0V${h} M0 ${marker.y}H${w}`} strokeDasharray={8 / k} opacity=".7" />
            </g>
          )}
        </svg>
      </div>
    )
  }
  return (
    <section className="pair">
      <div className="row">
        <button onClick={close}>一覧に戻る</button>
        <h2>同期比較</h2>
        <small>
          {diff ? '橙は片側のみ。重複率は中心線の長さで計算' : 'ドラッグとホイールで両図面を同時に移動・拡大'}
        </small>
        <span className="grow" />
        <label>
          許容幅
          <select
            aria-label="比較の許容幅"
            value={tol}
            onChange={(ev) => {
              clear()
              setTol(+ev.target.value)
            }}
          >
            {[1, 2, 3, 5, 8, 12].map((t) => (
              <option key={t} value={t}>
                {t} px
              </option>
            ))}
          </select>
        </label>
        <button
          className={diff ? '' : 'primary'}
          disabled={left === 'raw' || right === 'raw' || left === right}
          onClick={diff ? clear : compare}
        >
          {diff ? '差分を隠す' : '差分を表示'}
        </button>
        <button onClick={reset}>{Math.round(k * 100)}%　全体表示</button>
      </div>
      <div className="pair-grid">
        {pane(left, pickL)}
        {pane(right, pickR)}
      </div>
    </section>
  )
}
