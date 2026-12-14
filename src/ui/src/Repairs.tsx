import { useState } from 'react'
import { LinkRegular, TargetRegular } from '@fluentui/react-icons'
import { current, edit, Gap, metrics, recomputeGaps, useApp } from './core'

// Individual suggestions describe the unedited graph. Two plausible bridges
// considered together can form a cycle, even if neither does on its own.
function cyclesAfterJoining(pairs: Gap[], network: Map<number, number>) {
  const parent = new Map<number, number>()
  function root(id: number) {
    let value = network.get(id)!
    while (parent.has(value)) value = parent.get(value)!
    return value
  }
  let cycles = 0
  for (const p of pairs) {
    const a = root(p.a),
      b = root(p.b)
    if (a === b) cycles++
    else parent.set(a, b)
  }
  return cycles
}

type Overview = ReturnType<typeof metrics>

function Preview({ gap, m }: { gap: Gap; m: Overview }) {
  const { doc } = useApp()
  const a = m.nodes.get(gap.a)!,
    b = m.nodes.get(gap.b)!
  const points = gap.corner ? [a, gap.corner, b] : [a, b]
  const x = points.map((p) => p.x),
    y = points.map((p) => p.y)
  const cx = (Math.min(...x) + Math.max(...x)) / 2,
    cy = (Math.min(...y) + Math.max(...y)) / 2
  const v = Math.max(72, Math.max(...x) - Math.min(...x) + 52, 2.75 * (Math.max(...y) - Math.min(...y) + 42))
  const r = v / 70
  return (
    <div className="repair-preview">
      <svg viewBox={[cx - v / 2, cy - v / 5, v, v * 0.4].join(' ')} aria-label="接続する位置の拡大図">
        <image width={doc!.width} height={doc!.height} href={doc!.image} />
        <polyline
          points={points.map((p) => p.x + ',' + p.y).join(' ')}
          fill="none"
          stroke="#d25412"
          strokeWidth={r * 0.65}
          strokeDasharray={r + ' ' + r * 0.65}
        />
        {[a, b].map((p) => (
          <circle
            key={p.id}
            cx={p.x}
            cy={p.y}
            r={r * 1.3}
            stroke="#007c72"
            strokeWidth={r * 0.5}
            fill="white"
          />
        ))}
      </svg>
      <div>
        <b>
          点 {gap.a + 1} ↔ {gap.b + 1}
        </b>
        <p>元の図面に補修案を重ねています。破線はまだ接続されていません。</p>
      </div>
    </div>
  )
}

export function Repairs({ focus, m }: { focus: (id: number) => void; m: Overview }) {
  const { graph, gaps, gapLimit = 45 } = current()
  const [radius, update] = useState(String(gapLimit))
  const [pending, choose] = useState<Gap[]>([])
  const active = pending.filter((gap) => gaps.includes(gap))
  const ends = new Set(active.flatMap((p) => [p.a, p.b]))
  const cycles = cyclesAfterJoining(active, m.component)
  const working = active.at(-1)
  const valid = Number.isInteger(+radius) && +radius >= 1 && +radius <= 500
  const op = (pair: Gap) => ({ action: 'bridge', id: pair.a, other: pair.b })
  return (
    <>
      <form
        className="row gap-limit"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid) void recomputeGaps(+radius)
        }}
      >
        <label>
          検索距離{' '}
          <input
            aria-label="候補の検索距離"
            type="number"
            min={1}
            max={500}
            required
            step={1}
            value={radius}
            onChange={(e) => update(e.target.value)}
          />{' '}
          px
        </label>
        <small>
          {valid
            ? '約 ' + (+radius * graph.scale).toLocaleString('ja-JP', { maximumFractionDigits: 3 }) + ' m'
            : '1〜500 px'}
        </small>
        <span className="grow" />
        <button
          type="button"
          className="text"
          disabled={gapLimit === 45 && radius === '45'}
          onClick={() => {
            update('45')
            if (gapLimit !== 45) void recomputeGaps(45)
          }}
        >
          初期値
        </button>
        <button disabled={!valid || +radius === gapLimit}>候補を更新</button>
      </form>
      <h3>断線候補 ・ {gaps.length} 件</h3>
      <p>
        {gapLimit} px
        以内を表示します。接続すると両側を同じラインにまとめます。閉路追加は既に別経路がある候補です。別系統の誤接続に注意してください。
      </p>
      {gaps.length >= 200 && (
        <p className="guide-caution">候補は200件までです。距離を下げると近い候補を絞れます。</p>
      )}
      {gaps.length > 0 && (
        <p>チェックを入れると原図を拡大します。端点の重複がない候補を100件まで選べます。</p>
      )}
      {working && (
        <>
          <Preview gap={working} m={m} />
          <div className="row repairs-bar">
            <b>選択 {active.length} 件</b>
            <span>接続後 {m.parts - active.length + cycles} 網</span>
            {cycles > 0 && <strong>閉路 +{cycles}</strong>}
            <span className="grow" />
            <button onClick={() => choose([])}>解除</button>
            <button
              className="primary"
              onClick={() =>
                edit(active.map(op), () => ({
                  selection: undefined,
                  notice: active.length + 'か所を接続しました。一度に取り消せます。',
                }))
              }
            >
              選択した候補を接続
            </button>
          </div>
        </>
      )}
      <div className="gap-list scroll">
        {gaps.map((p) => {
          const checked = active.includes(p)
          const blocked = !checked && (ends.has(p.a) || ends.has(p.b) || active.length >= 100)
          return (
            <div key={p.a + '-' + p.b} className={'issue row' + (checked ? ' marked' : '')}>
              <label title={blocked ? '同じ端点を含む候補は同時に選択できません' : '一括接続の対象に追加'}>
                <input
                  type="checkbox"
                  aria-label={'補修候補 ' + (p.a + 1) + ' と ' + (p.b + 1)}
                  checked={checked}
                  disabled={blocked}
                  onChange={() => choose(checked ? active.filter((g) => g !== p) : [...active, p])}
                />
                <b>
                  点 {p.a + 1} ↔ {p.b + 1}
                </b>
              </label>
              <span>
                {p.corner ? '曲がり角' : p.bend ? '屈曲付近' : '直線'} {p.pixels} px
              </span>
              <span className="grow" />
              <small>{p.createsCycle ? '閉路追加' : '網を連結'}</small>
              <button onClick={() => focus(p.a)}>
                <TargetRegular />
                確認
              </button>
              <button className="primary" disabled={!!working} onClick={() => edit([op(p)])}>
                <LinkRegular />
                接続
              </button>
            </div>
          )
        })}
      </div>
    </>
  )
}
