import { useEffect, useMemo, useRef, useState } from 'react'
import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import {
  PlayFilled,
  PauseFilled,
  ArrowClockwiseRegular,
  ArrowDownloadRegular,
  ArrowLeftRegular,
  WarningRegular,
  FullScreenMaximizeRegular,
} from '@fluentui/react-icons'
import { current, metrics, runSim, set, useApp, Hydro, Graph, Scenario, download, task } from './core'
import { Icon } from './Plan'

type Frame = Hydro['frames'][number]
const sum = (f: Frame) => f.discharge.reduce((a, b) => a + b, 0)
function Scene({ g, frame, playing }: { g: Graph; frame?: Frame; playing: boolean }) {
  const { doc, hydro, scenario } = useApp()
  const host = useRef<HTMLDivElement>(null),
    last = useRef(frame)
  const [reset, restart] = useState(0),
    [height, setHeight] = useState(5),
    [base, setBase] = useState(true)
  const [failed, fail] = useState(false)
  const [selected, select] = useState<number>()
  const picked = useRef(selected)
  picked.current = selected
  const edge = g.edges.find((e) => e.id === selected)
  const j = hydro?.links.findIndex(([id]) => id === selected) ?? -1
  const link = hydro?.links[j]
  const running = useRef(playing)
  running.current = playing
  last.current = frame
  useEffect(() => {
    const div = host.current!,
      w = doc!.width,
      h = doc!.height,
      u = 1000 / Math.max(w, h)
    const scene = new T.Scene()
    const camera = new T.PerspectiveCamera(38, 1, 1, 30000)
    let renderer: T.WebGLRenderer
    try {
      renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
    } catch {
      fail(true)
      return
    }
    div.appendChild(renderer.domElement)
    renderer.setPixelRatio(Math.min(2, devicePixelRatio))
    const orbit = new OrbitControls(camera, renderer.domElement)
    orbit.maxPolarAngle = 1.55
    orbit.minDistance = 40
    orbit.maxDistance = 5000
    orbit.enableDamping = true
    orbit.dampingFactor = 0.15
    const ro = new ResizeObserver(() => {
      const { clientWidth: W, clientHeight: H } = div
      renderer.setSize(W, H)
      camera.aspect = W / H
      camera.updateProjectionMatrix()
      camera.position.set(225, 920, 860).multiplyScalar(Math.max(1, 1.55 / camera.aspect))
      orbit.update()
    })
    ro.observe(div)
    const light = new T.DirectionalLight(0xffffff, 2.3)
    light.position.set(-250, 750, 300)
    scene.add(light, new T.HemisphereLight(0xffffff, 0xe0e9ff, 1.85))
    const map = new T.TextureLoader().load(doc!.image)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), 8)
    const floor = new T.Mesh(
      new T.BoxGeometry(w * u, 10, h * u),
      new T.MeshStandardMaterial({ color: 0xb5c3ca }),
    )
    floor.position.y = -6
    scene.add(floor)
    const plan = new T.Mesh(
      new T.PlaneGeometry(w * u, h * u),
      new T.MeshBasicMaterial({ map, transparent: true, opacity: base ? 0.88 : 0.08 }),
    )
    plan.rotation.x = -Math.PI / 2
    scene.add(plan)
    const grid = new T.GridHelper(2600, 52, 0xb4c6ca, 0xd9e3e6)
    grid.position.y = -12
    scene.add(grid)
    const m = metrics(g),
      coords = new Map<number, T.Vector3>()
    const known = g.nodes.flatMap((n) => {
      const z = hydro?.elevations[n.id] ?? n.elevation
      return z == null ? [] : [z]
    })
    const minZ = known.length ? Math.min(...known) : 0
    const material = new Map<string, T.MeshStandardMaterial>()
    function paint(color: string) {
      if (!material.has(color)) material.set(color, new T.MeshStandardMaterial({ color, roughness: 0.48 }))
      return material.get(color)!
    }
    const sphere = new T.SphereGeometry(1, 14, 10),
      tube = new T.CylinderGeometry(1, 1, 1, 16)
    const up = new T.Vector3(0, 1, 0)
    function pipe(a: T.Vector3, b: T.Vector3, r: number, color: string) {
      const mesh = new T.Mesh(tube, paint(color))
      mesh.position.copy(a).lerp(b, 0.5)
      mesh.quaternion.setFromUnitVectors(up, b.clone().sub(a).normalize())
      mesh.scale.set(r, a.distanceTo(b), r)
      scene.add(mesh)
      return mesh
    }
    const labels: HTMLElement[] = []
    const markers: { p: T.Vector3; label: HTMLElement }[] = []
    for (const n of g.nodes) {
      const z = hydro?.elevations[n.id] ?? n.elevation ?? minZ
      const p = new T.Vector3((n.x - w / 2) * u, 12 + ((z - minZ) * height * u) / g.scale, (n.y - h / 2) * u)
      coords.set(n.id, p)
      const flag = n.outlet || n.inlet
      const color = n.outlet ? '#007d6e' : n.inlet ? '#0e63d8' : '#456078'
      const node = new T.Mesh(sphere, paint(color))
      node.scale.setScalar(flag ? 10 : 5)
      node.position.copy(p)
      scene.add(node)
      if (p.y > 15) pipe(p, p.clone().setY(0), 1.1, '#a6b5be')
      if (flag) {
        const label = document.createElement('div')
        label.className = 'scene-label'
        label.textContent = (n.outlet ? '放流口 ' : '流入点 ') + (n.id + 1)
        label.style.background = color
        div.appendChild(label)
        labels.push(label)
        markers.push({ p, label })
      }
    }
    const pipes: T.Mesh[] = []
    const cast = new T.Raycaster()
    const press = new T.Vector2()
    const down = (e: PointerEvent) => press.set(e.clientX, e.clientY)
    const upClick = (e: PointerEvent) => {
      if (e.button !== 0 || press.distanceTo(new T.Vector2(e.clientX, e.clientY)) > 4) return
      const rect = renderer.domElement.getBoundingClientRect()
      cast.setFromCamera(
        new T.Vector2(
          (2 * (e.clientX - rect.left)) / rect.width - 1,
          1 - (2 * (e.clientY - rect.top)) / rect.height,
        ),
        camera,
      )
      const hit = cast.intersectObjects(pipes, false)[0]
      select(hit?.object.userData.id)
    }
    renderer.domElement.addEventListener('pointerdown', down)
    renderer.domElement.addEventListener('pointerup', upClick)
    const dots: {
      a: T.Vector3
      b: T.Vector3
      j: number
      dir: number
      r: number
      mesh: T.Mesh
      phase: number
    }[] = []
    const flowIndex = new Map(hydro?.links.map(([id, a], j) => [id, { a, j }]))
    const white = new T.MeshBasicMaterial({ color: '#f7ffff' })
    for (const e of g.edges) {
      const a = coords.get(e.a)!,
        b = coords.get(e.b)!,
        r = Math.max(2, Math.min(10, e.diameter / 80))
      const info = flowIndex.get(e.id)
      const color = e.closed || (hydro && !info) ? '#9babb2' : m.groups.get(e.group)!.color
      const mesh = pipe(a, b, r, color)
      mesh.userData = { id: e.id, r }
      pipes.push(mesh)
      const p = a.clone().setY(0.4),
        q = b.clone().setY(0.4)
      pipe(p, q, 1.7, '#c0c8cb')
      if (info) {
        const count = Math.max(1, Math.ceil(a.distanceTo(b) / 40))
        for (let i = 0; i < count; i++) {
          const dot = new T.Mesh(sphere, white)
          dot.scale.setScalar(r + 1.1)
          scene.add(dot)
          dots.push({ a, b, j: info.j, dir: info.a === e.a ? 1 : -1, r, mesh: dot, phase: i / count })
        }
      }
    }
    let id = 0,
      t0 = performance.now()
    const render = (t: number) => {
      const dt = Math.min(0.1, (t - t0) / 1000)
      t0 = t
      orbit.update()
      for (const d of dots) {
        const q = (last.current?.flows[d.j] || 0) * d.dir
        d.mesh.visible = Math.abs(q) > 0.0005
        if (!d.mesh.visible) continue
        if (running.current)
          d.phase =
            (d.phase +
              (Math.sign(q) * dt * (12 + 18 * Math.log1p(Math.abs(q)))) / Math.max(10, d.a.distanceTo(d.b)) +
              1) %
            1
        d.mesh.position.copy(d.a).lerp(d.b, d.phase)
      }
      for (const mesh of pipes) {
        const { r, id } = mesh.userData
        mesh.scale.x = mesh.scale.z = r * (picked.current === id ? 1.65 : 1)
      }
      renderer.render(scene, camera)
      for (const { p, label } of markers) {
        const v = p.clone().project(camera)
        label.style.left = (v.x + 1) * 50 + '%'
        label.style.top = (1 - v.y) * 50 + '%'
        label.hidden = v.z > 1
      }
      id = requestAnimationFrame(render)
    }
    id = requestAnimationFrame(render)
    return () => {
      renderer.domElement.removeEventListener('pointerdown', down)
      renderer.domElement.removeEventListener('pointerup', upClick)
      cancelAnimationFrame(id)
      ro.disconnect()
      orbit.dispose()
      scene.traverse((o) => {
        if (o instanceof T.Mesh || o instanceof T.GridHelper) {
          o.geometry.dispose()
          o.material.dispose()
        }
      })
      map.dispose()
      renderer.dispose()
      renderer.domElement.remove()
      labels.forEach((l) => l.remove())
    }
  }, [g, doc, hydro, scenario.slope, reset, height, base])
  return (
    <div className="viewport">
      <div ref={host} className="three" />
      {failed && (
        <div className="fallback">
          3D 表示には WebGL 2 が必要です。ハードウェアアクセラレーションを有効にしてください。
        </div>
      )}
      <div className="scene-controls pop">
        <label>
          高さ強調
          <select value={height} onChange={(e) => setHeight(+e.target.value)}>
            {[1, 2, 5, 10].map((v) => (
              <option key={v} value={v}>
                {v} 倍
              </option>
            ))}
          </select>
        </label>
        <i />
        <label>
          <input type="checkbox" checked={base} onChange={() => setBase(!base)} />
          原図
        </label>
        <i />
        <Icon label="視点を戻す" onClick={() => restart(reset + 1)}>
          <FullScreenMaximizeRegular />
        </Icon>
      </div>
      <div className="probe pop">
        <select
          aria-label="表示区間"
          value={selected ?? ''}
          onChange={(e) => select(e.target.value === '' ? undefined : +e.target.value)}
        >
          <option value="">区間を選択</option>
          {g.edges.map((e) => (
            <option key={e.id} value={e.id}>
              区間 {e.id + 1}　φ{e.diameter} mm
            </option>
          ))}
        </select>
        {edge && (
          <div>
            <b>{g.groups.find((k) => k.id === edge.group)?.name}</b>
            {frame && link ? (
              <>
                <p>
                  点 {(frame.flows[j] >= 0 ? link[1] : link[2]) + 1} {frame.flows[j] === 0 ? '—' : '→'} 点{' '}
                  {(frame.flows[j] >= 0 ? link[2] : link[1]) + 1}
                </p>
                <strong>{Math.abs(frame.flows[j]).toFixed(3)} L/s</strong>
                <p>水深 {(frame.depths[j] * 1000).toFixed(1)} mm</p>
              </>
            ) : (
              <p>{edge.closed ? '閉塞' : hydro ? '計算対象外' : '未計算'}</p>
            )}
          </div>
        )}
      </div>
      <small className="scene-hint">
        管をクリックで詳細 ・ ドラッグで回転 ・ ホイールで拡大 ・ 右ドラッグで移動
      </small>
    </div>
  )
}
const inputs: [keyof Scenario, string, number, number, number][] = [
  ['rate', '共通流入量（L/s）', 0.01, 100000, 0.1],
  ['supply', '流入時間（秒）', 1, 7200, 1],
  ['duration', '計算時間（秒）', 60, 7200, 1],
  ['slope', '仮定勾配（%）', 0, 100, 0.1],
  ['roughness', '粗度係数 n', 0.005, 0.1, 0.001],
  ['depth', '最大深さ（m）', 0.1, 100, 0.1],
  ['surface', '最小水面積（m²）', 0.01, 10000, 0.1],
]
export default function Sim() {
  const { scenario, hydro } = useApp()
  const g = current().graph,
    m = useMemo(() => metrics(g), [g])
  const [idx, seek] = useState(0),
    [playing, play] = useState(false),
    [speed, setSpeed] = useState(30)
  const f = hydro?.frames[idx],
    last = (hydro?.frames.length || 1) - 1
  const peak = hydro ? Math.max(...hydro.frames.map(sum)) : 0
  const incoming = g.nodes.filter((n) => n.inlet)
  useEffect(() => {
    if (hydro) {
      seek(0)
      play(true)
    } else play(false)
  }, [hydro])
  useEffect(() => {
    if (!playing || !hydro) return
    const id = setInterval(() => seek((i) => Math.min(i + 1, last)), (1000 * hydro.frames[1].t) / speed)
    return () => clearInterval(id)
  }, [playing, hydro, speed, last])
  useEffect(() => {
    if (idx === last) play(false)
  }, [idx, last])
  const adjust = (k: keyof Scenario, v: number) => {
    set({ scenario: { ...scenario, [k]: v }, dirty: true, hydro: undefined })
  }
  return (
    <main className="simulation">
      <aside className="sidebar scroll">
        <div className="section">
          <h2>計算条件</h2>
          <span className="tag">EPA SWMM ・ Dynamic Wave</span>
          <p>
            流入点 {incoming.length}　放流口 {m.outlets.length}　区間 {g.edges.length}
          </p>
          <button className="wide" onClick={() => set({ mode: 'plan' })}>
            <ArrowLeftRegular />
            平面図で設定
          </button>
        </div>
        <form
          className="section"
          onSubmit={(ev) => {
            ev.preventDefault()
            void runSim()
          }}
        >
          {inputs.map(([k, n, min, max, step]) => (
            <label key={k}>
              {n}
              <input
                required
                type="number"
                step={step === 1 ? 1 : 'any'}
                min={min}
                max={max}
                value={scenario[k] || '' + (scenario[k] === 0 ? '0' : '')}
                onChange={(e) => adjust(k, +e.target.value)}
              />
            </label>
          ))}
          <p>
            未指定の管底高は最寄りの放流口（既定 0
            m）から経路長と仮定勾配で推定します。個別指定した流入量を優先します。
          </p>
          <button className="primary wide">
            <PlayFilled />
            シミュレーション実行
          </button>
          <button type="button" className="wide" onClick={() => runSim(true)}>
            <ArrowDownloadRegular />
            SWMM 入力ファイル
          </button>
        </form>
        <div className="section">
          {hydro ? (
            <>
              <b>計算結果 ・ SWMM {hydro.engine}</b>
              <p>
                最大放流量（記録時点） {peak.toFixed(2)} L/s
                <br />
                連続性誤差 {hydro.error.toFixed(3)} %<br />
                推定高 {hydro.assumed} 点 ・ 計算対象外 {hydro.excluded} 点
              </p>
              {(Math.abs(hydro.error) > 1 || hydro.excluded > 0 || hydro.warnings.length > 0) && (
                <p className="warning">
                  <WarningRegular />
                  接続・標高・計算条件を確認してください。{hydro.warnings.join(' ')}
                </p>
              )}
              <button
                className="wide"
                onClick={() =>
                  task('結果を書き出し中', async () => {
                    await download(
                      'simulation.json',
                      new Blob([JSON.stringify({ scenario, graph: g, result: hydro })], {
                        type: 'application/json',
                      }),
                    )
                  })
                }
              >
                計算結果を保存
              </button>
            </>
          ) : (
            <p>縮尺、管径、管底高は実測値で確認してください。配管の太さと流れの粒子は視認用です。</p>
          )}
        </div>
      </aside>
      <div className="sim-main">
        <Scene g={g} frame={f} playing={playing} />
        {f && hydro ? (
          <div className="timeline pop">
            <div className="row">
              <b>合計放流量　{sum(f).toFixed(2)} L/s</b>
              <span className="grow" />
              <span>溢水量　{f.flood.toFixed(2)} L/s</span>
            </div>
            <svg viewBox="0 0 900 60" preserveAspectRatio="none">
              <path
                fill="#d4f1eb"
                stroke="#078d80"
                strokeWidth="2"
                d={
                  'M0 60 ' +
                  hydro.frames
                    .map((v, i) => 'L' + (900 * i) / last + ' ' + (58 - (54 * sum(v)) / (peak || 1)))
                    .join(' ') +
                  ' L900 60'
                }
              />
              <line
                x1={(idx / last) * 900}
                x2={(idx / last) * 900}
                y1={0}
                y2={60}
                stroke="#15504d"
                strokeWidth={2}
              />
            </svg>
            <div className="row">
              <Icon label="先頭に戻す" onClick={() => seek(0)}>
                <ArrowClockwiseRegular />
              </Icon>
              <Icon
                label={playing ? '一時停止' : '再生'}
                onClick={() => {
                  if (idx === last) seek(0)
                  play(!playing)
                }}
              >
                {playing ? <PauseFilled /> : <PlayFilled />}
              </Icon>
              <input
                aria-label="時刻"
                className="grow"
                type="range"
                min={0}
                max={last}
                value={idx}
                onChange={(e) => seek(+e.target.value)}
              />
              <b>
                {f.t} / {scenario.duration} s
              </b>
              <select value={speed} onChange={(e) => setSpeed(+e.target.value)}>
                {[1, 10, 30, 60, 120].map((v) => (
                  <option key={v} value={v}>
                    {v}×
                  </option>
                ))}
              </select>
            </div>
          </div>
        ) : (
          <div className="sim-empty pop">
            {!incoming.length || !m.outlets.length
              ? '平面図で流入点と放流口を指定してください。'
              : '計算を実行すると、管ごとの流向と放流量の変化を再生できます。'}
          </div>
        )}
      </div>
    </main>
  )
}
