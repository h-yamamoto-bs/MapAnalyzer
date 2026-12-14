import { useState, useRef } from 'react'
import { ArrowRightRegular, CheckmarkCircleFilled, SettingsRegular } from '@fluentui/react-icons'
import { changeMethod, get, methods, metrics, set, useApp } from './core'
import { Overlay } from './Plan'
export function Compare() {
  const { doc, method, mono } = useApp()
  const [pair, toggle] = useState(false)
  if (pair) return <Pair close={() => toggle(false)} />
  return (
    <div className="compare scroll">
      <div className="row">
        <div className="grow">
          <h1>手法比較</h1>
          <p>同じ図面で抽出結果を比較します。区間数や処理時間は精度を表す値ではありません。</p>
        </div>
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
                  <small>{r.ms} ms</small>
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
                    ['断線候補', r.gaps.length],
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
    return (
      <div className="pair-pane">
        <div className="row">
          <select
            aria-label={pick === pickL ? '左の手法' : '右の手法'}
            value={key}
            onChange={(ev) => pick(ev.target.value)}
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
                {r.graph.edges.length} 区間 ・ 断線候補 {r.gaps.length}
              </small>
              <button onClick={() => changeMethod(key)}>平面図で編集</button>
            </>
          )}
        </div>
        <svg
          viewBox={`${pos.x - w / (2 * k)} ${pos.y - h / (2 * k)} ${w / k} ${h / k}`}
          onPointerDown={(ev) => {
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
          {r && <Overlay g={r.graph} mini zoom={k} />}
          {marker && (
            <g fill="none" stroke="#192b42" strokeWidth={2 / k}>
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
        <small>ドラッグとホイールで両図面を同時に移動・拡大</small>
        <span className="grow" />
        <button onClick={reset}>{Math.round(k * 100)}%　全体表示</button>
      </div>
      <div className="pair-grid">
        {pane(left, pickL)}
        {pane(right, pickR)}
      </div>
    </section>
  )
}
