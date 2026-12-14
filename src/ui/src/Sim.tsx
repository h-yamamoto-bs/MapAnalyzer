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
  DismissRegular,
  FullScreenMaximizeRegular,
} from '@fluentui/react-icons'
import {
  current,
  metrics,
  runSim,
  set,
  useApp,
  Hydro,
  Graph,
  Scenario,
  download,
  task,
  methods,
} from './core'
import { Icon } from './Plan'

type Frame = Hydro['frames'][number]
const sum = (f: Frame) => f.discharge.reduce((a, b) => a + b, 0)
function Scene({ g, frame, playing }: { g: Graph; frame?: Frame; playing: boolean }) {
  const { doc, hydro, mono } = useApp()
  const [showDepth, setShowDepth] = useState(false)
  const depthOn = useRef(showDepth)
  depthOn.current = showDepth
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
  const viewpoint = useRef<{ reset: number; g: Graph; position: T.Vector3; target: T.Vector3 }>()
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
    let dirty = true
    let interaction = false
    const saved = viewpoint.current
    if (saved?.reset === reset && saved.g === g) {
      camera.position.copy(saved.position)
      orbit.target.copy(saved.target)
      interaction = true
      orbit.update()
    }
    const invalidate = () => {
      dirty = true
    }
    orbit.addEventListener('change', invalidate)
    orbit.addEventListener('start', () => {
      interaction = true
    })
    orbit.maxPolarAngle = 1.55
    orbit.minDistance = 40
    orbit.maxDistance = 5000
    orbit.enableDamping = true
    orbit.dampingFactor = 0.15
    const ro = new ResizeObserver(() => {
      const { clientWidth: W, clientHeight: H } = div
      if (W <= 0 || H <= 0) return
      renderer.setSize(W, H)
      invalidate()
      camera.aspect = W / H
      camera.updateProjectionMatrix()
      if (!interaction) camera.position.set(225, 920, 860).multiplyScalar(Math.max(1, 1.55 / camera.aspect))
      orbit.update()
    })
    ro.observe(div)
    const light = new T.DirectionalLight(0xffffff, 2.3)
    light.position.set(-250, 750, 300)
    scene.add(light, new T.HemisphereLight(0xffffff, 0xe0e9ff, 1.85))
    const map = new T.TextureLoader().load(doc!.image, invalidate)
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
    if (mono)
      plan.material.onBeforeCompile = (shader) => {
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <map_fragment>',
          '#include <map_fragment>\n diffuseColor.rgb = vec3(dot(diffuseColor.rgb,vec3(0.2126,0.7152,0.0722)));',
        )
      }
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
    // One draw call each for pipes, their shadows/supports, junctions,
    // and moving droplets. The same batches work for thousands of links.
    const detailed = g.edges.length < 1500
    const tube = new T.CylinderGeometry(1, 1, 1, detailed ? 16 : 8)
    const nodeGeometry = new T.SphereGeometry(1, detailed ? 14 : 8, detailed ? 10 : 5)
    const material = new T.MeshStandardMaterial({ roughness: 0.48 })
    const pipes = new T.InstancedMesh(tube, material, g.edges.length)
    const supports = new T.InstancedMesh(tube, material, g.edges.length + g.nodes.length)
    const joints = new T.InstancedMesh(nodeGeometry, material, g.nodes.length)
    supports.count = 0
    scene.add(pipes, supports, joints)
    const temp = new T.Object3D()
    const up = new T.Vector3(0, 1, 0)
    function cylinder(a: T.Vector3, b: T.Vector3, r: number) {
      temp.position.copy(a).lerp(b, 0.5)
      temp.quaternion.setFromUnitVectors(up, b.clone().sub(a).normalize())
      temp.scale.set(r, a.distanceTo(b), r)
      temp.updateMatrix()
      return temp.matrix
    }
    const column = new T.Color('#a6b5be'),
      shadow = new T.Color('#c0c8cb')
    const spillsColor = new T.Color('#d81931')
    const labels: HTMLElement[] = []
    const floodNodes: { position: T.Vector3; color: T.Color; id: number; size: number }[] = []
    const ramp = ['#94b6ca', '#1488eb', '#13ac83', '#e8a220', '#d44b24'].map((c) => new T.Color(c))
    const markers: { p: T.Vector3; label: HTMLElement }[] = []
    for (const n of g.nodes) {
      const z = hydro?.elevations[n.id] ?? n.elevation ?? minZ
      const p = new T.Vector3((n.x - w / 2) * u, 12 + ((z - minZ) * height * u) / g.scale, (n.y - h / 2) * u)
      coords.set(n.id, p)
      const flag = n.outlet || n.inlet
      const color = n.outlet ? '#007d6e' : n.inlet ? '#0e63d8' : '#456078'
      floodNodes.push({ position: p, color: new T.Color(color), id: n.id, size: flag ? 10 : 5 })
      if (p.y > 15) {
        supports.setMatrixAt(supports.count, cylinder(p, p.clone().setY(0), 1.1))
        supports.setColorAt(supports.count++, column)
      }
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
    const pipeData: { color: T.Color; matrix: T.Matrix4; id: number; diameter: number; j?: number }[] = []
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
      const hit = cast.intersectObject(pipes, false)[0]?.instanceId
      select(hit === undefined ? undefined : pipeData[hit].id)
    }
    renderer.domElement.addEventListener('pointerdown', down)
    renderer.domElement.addEventListener('pointerup', upClick)
    const dots: {
      a: T.Vector3
      b: T.Vector3
      j: number
      dir: number
      r: number
      phase: number
      distance: number
    }[] = []
    const flowIndex = new Map(hydro?.links.map(([id, a], j) => [id, { a, j }]))

    for (const e of g.edges) {
      const a = coords.get(e.a)!,
        b = coords.get(e.b)!,
        r = Math.max(2, Math.min(10, e.diameter / 80))
      const info = flowIndex.get(e.id)
      const color = e.closed || (hydro && !info) ? '#9babb2' : m.groups.get(e.group)!.color
      pipeData.push({
        id: e.id,
        j: info?.j,
        diameter: e.diameter,
        color: new T.Color(color),
        matrix: cylinder(a, b, r).clone(),
      })
      supports.setMatrixAt(supports.count, cylinder(a.clone().setY(0.4), b.clone().setY(0.4), 1.7))
      supports.setColorAt(supports.count++, shadow)
      if (info) {
        const distance = a.distanceTo(b)
        const count = Math.min(24, Math.max(1, Math.ceil(distance / 40)))
        for (let i = 0; i < count; i++)
          dots.push({
            a,
            b,
            j: info.j,
            dir: info.a === e.a ? 1 : -1,
            r,
            phase: i / count,
            distance: Math.max(10, distance),
          })
      }
    }
    const particles = new T.InstancedMesh(
      new T.SphereGeometry(1, 8, 5),
      new T.MeshBasicMaterial({ color: '#f7ffff' }),
      dots.length,
    )
    particles.count = 0
    particles.frustumCulled = false
    particles.instanceMatrix.setUsage(T.DynamicDrawUsage)
    scene.add(particles)
    let frameShown: Frame | undefined, depthShown: boolean | undefined, pickedShown: number | undefined
    const accent = new T.Vector3(1.65, 1, 1.65)
    const matrix = new T.Matrix4(),
      position = new T.Vector3()
    const updateNetwork = () => {
      for (let i = 0; i < pipeData.length; i++) {
        const { id, diameter, j, color, matrix: base } = pipeData[i]
        let paint = color
        if (depthOn.current && j !== undefined && last.current) {
          const fill = (1000 * last.current.depths[j]) / diameter
          paint = ramp[fill < 0.001 ? 0 : fill < 0.5 ? 1 : fill < 0.8 ? 2 : fill < 0.99 ? 3 : 4]
        }
        pipes.setColorAt(i, paint)
        pipes.setMatrixAt(i, picked.current === id ? matrix.copy(base).scale(accent) : base)
      }
      for (let i = 0; i < floodNodes.length; i++) {
        const n = floodNodes[i]
        const spill = (last.current?.floodByNode[n.id] ?? 0) > 0
        const size = spill ? 13 : n.size
        joints.setColorAt(i, spill ? spillsColor : n.color)
        joints.setMatrixAt(i, matrix.makeScale(size, size, size).setPosition(n.position))
      }
      for (const batch of [joints, pipes]) {
        batch.instanceMatrix.needsUpdate = true
        if (batch.instanceColor) batch.instanceColor.needsUpdate = true
      }
      frameShown = last.current
      depthShown = depthOn.current
      pickedShown = picked.current
    }
    let id = 0,
      t0 = performance.now()
    const render = (t: number) => {
      const dt = Math.min(0.1, (t - t0) / 1000)
      t0 = t
      orbit.update()
      const changed =
        frameShown !== last.current || depthShown !== depthOn.current || pickedShown !== picked.current
      if (!dirty && !changed && (!running.current || !dots.length)) {
        id = requestAnimationFrame(render)
        return
      }
      if (changed) updateNetwork()
      dirty = false
      particles.count = 0
      for (const d of dots) {
        const q = (last.current?.flows[d.j] || 0) * d.dir
        if (Math.abs(q) <= 0.0005) continue
        if (running.current)
          d.phase = (d.phase + (Math.sign(q) * dt * (12 + 18 * Math.log1p(Math.abs(q)))) / d.distance + 1) % 1
        const r = d.r + 1.1
        particles.setMatrixAt(
          particles.count++,
          matrix.makeScale(r, r, r).setPosition(position.copy(d.a).lerp(d.b, d.phase)),
        )
      }
      particles.instanceMatrix.needsUpdate = true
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
      viewpoint.current = interaction
        ? { reset, g, position: camera.position.clone(), target: orbit.target.clone() }
        : undefined
      orbit.dispose()
      scene.traverse((o) => {
        if (o instanceof T.InstancedMesh) o.dispose()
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
  }, [g, doc, hydro, mono, reset, height, base])
  return (
    <div className="viewport">
      <div ref={host} className="three" />
      {failed && (
        <div className="fallback">
          3D 表示には WebGL 2 が必要です。ハードウェアアクセラレーションを有効にしてください。
        </div>
      )}
      <div className="scene-controls pop">
        {hydro && (
          <>
            <select
              aria-label="管の色分け"
              value={showDepth ? 'depth' : 'group'}
              onChange={(e) => setShowDepth(e.target.value === 'depth')}
            >
              <option value="group">ライン色</option>
              <option value="depth">水深 / 管径</option>
            </select>
            <i />
          </>
        )}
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
      {hydro && showDepth && (
        <div className="depth-key pop">
          {['空', '〜50%', '〜80%', '〜99%', '99%〜'].map((v, i) => (
            <span key={v}>
              <i style={{ background: ['#94b6ca', '#1488eb', '#13ac83', '#e8a220', '#d44b24'][i] }} />
              {v}
            </span>
          ))}
        </div>
      )}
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
                <p>水深 / 管径 {((frame.depths[j] * 100000) / edge.diameter).toFixed(1)}%</p>
                {link.slice(1).map((id) => {
                  const at = hydro!.junctions.indexOf(id)
                  if (at < 0) return null
                  return (
                    <p key={id}>
                      点 {id + 1} 水深 {frame.nodeDepths[at].toFixed(3)} m
                      {frame.floodByNode[id] ? (
                        <strong className="spill"> 溢水 {frame.floodByNode[id].toFixed(2)} L/s</strong>
                      ) : (
                        ''
                      )}
                    </p>
                  )
                })}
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
  ['routingStep', '最大計算刻み（秒）', 0.05, 1, 0.05],
]
function timeSeries(h: Hydro) {
  const headings = [
    'time_s',
    'total_Lps',
    'flood_Lps',
    ...h.outlets.map((id) => 'N' + id + '_outflow_Lps'),
    ...h.links.map(([id, a, b]) => 'edge' + id + '_N' + a + '_to_N' + b + '_Lps'),
    ...h.links.map(([id]) => 'edge' + id + '_depth_m'),
    ...h.junctions.map((id) => 'N' + id + '_depth_m'),
    ...h.junctions.map((id) => 'N' + id + '_flood_Lps'),
  ]
  const rows = h.frames.map((f) =>
    [
      f.t,
      sum(f).toFixed(5),
      f.flood,
      ...f.discharge,
      ...f.flows,
      ...f.depths,
      ...f.nodeDepths,
      ...h.junctions.map((id) => f.floodByNode[id] || 0),
    ].join(','),
  )
  return new Blob(['\ufeff', headings.join(','), '\r\n', rows.join('\r\n'), '\r\n'], {
    type: 'text/csv;charset=utf-8',
  })
}
function Diagnostics({ g, h, close }: { g: Graph; h: Hydro; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  const b = h.balance
  const volumes = [
    ['総流入', b.inflowM3],
    ['総放流', b.outflowM3],
    ['溢水', b.floodM3],
    ['その他の損失', b.otherLossM3],
    ['初期貯留', b.initialM3],
    ['最終貯留', b.finalM3],
  ] as const
  const details = [...h.nodeStats].sort(
    (a, b) =>
      b.maxFlood - a.maxFlood ||
      b.nonConverged - a.nonConverged ||
      Math.abs(h.localErrors[b.id] || 0) - Math.abs(h.localErrors[a.id] || 0) ||
      a.id - b.id,
  )
  const locate = (id: number) => {
    close()
    set({
      mode: 'plan',
      tool: 'pointer',
      selection: { kind: 'node', id },
      review: undefined,
      markers: true,
      overlay: true,
      hidden: [],
      zoomTarget: g.nodes.find((n) => n.id === id),
    })
  }
  return (
    <dialog aria-label="計算診断" className="modal pop diagnosis scroll" ref={dialog} onClose={close}>
      <div className="row">
        <h2>計算診断</h2>
        <span className="grow" />
        <Icon label="診断を閉じる" onClick={close}>
          <DismissRegular />
        </Icon>
      </div>
      <h3>体積収支 ・ 計算全体</h3>
      <div className="balance-grid">
        {volumes.map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <b>{(v * 1000).toFixed(2)} L</b>
          </div>
        ))}
      </div>
      <p>
        収支差{' '}
        <b>
          {(b.residualM3 * 1000).toFixed(2)} L（{b.relativePercent?.toFixed(3) ?? '—'}%）
        </b>
        　SWMM 連続性誤差 {h.error.toFixed(3)}%
      </p>
      <p>
        初期貯留と総流入の和から、最終貯留・総放流・溢水・その他の損失を引いた値です。小さな収支差を SWMM
        がほぼゼロと表示する場合も再計算します。
      </p>
      <h3>放流口のピーク ・ 内部計算時点</h3>
      <div className="chips">
        {h.outlets.map((id, i) => (
          <button key={id} onClick={() => locate(id)}>
            点 {id + 1}　{h.outfallPeaks[i].toFixed(3)} L/s
          </button>
        ))}
      </div>
      <p>
        グラフは記録間隔内のピークを含まない場合があります。個別ピークが現れる時刻は放流口ごとに異なります。
      </p>
      <h3>節点ごとの最大値と計算状況</h3>
      <p>
        点番号で平面図を開きます。節点誤差は SWMM
        報告書の抜粋です。空欄の点の誤差は不明です。未収束は各節点で収束しなかった計算ステップ数です。
      </p>
      <table>
        <thead>
          <tr>
            <th>点</th>
            <th>
              最大水深
              <br />m
            </th>
            <th>
              最大溢水
              <br />
              L/s
            </th>
            <th>
              総溢水
              <br />L
            </th>
            <th>
              節点誤差
              <br />%
            </th>
            <th>
              未収束
              <br />回
            </th>
          </tr>
        </thead>
        <tbody>
          {details.map((n) => (
            <tr key={n.id}>
              <td>
                <button onClick={() => locate(n.id)}>点 {n.id + 1}</button>
              </td>
              <td>{n.maxDepth.toFixed(3)}</td>
              <td className={n.maxFlood > 0 ? 'spill' : ''}>{n.maxFlood.toFixed(3)}</td>
              <td>{(n.floodM3 * 1000).toFixed(2)}</td>
              <td className={Math.abs(h.localErrors[n.id] || 0) > 10 ? 'spill' : ''}>
                {h.localErrors[n.id]?.toFixed(2) ?? ''}
              </td>
              <td className={n.nonConverged ? 'spill' : ''}>{n.nonConverged}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </dialog>
  )
}

export default function Sim() {
  const { scenario, hydro, baseline, method } = useApp()
  const [outlet, setOutlet] = useState(-1)
  const [diagnosis, diagnose] = useState(false)
  const nonConverged = hydro?.nodeStats.filter((n) => n.nonConverged > 0).length ?? 0
  const worst = Math.max(0, ...Object.values(hydro?.localErrors ?? {}).map(Math.abs))
  const difference = Math.abs(hydro?.balance.relativePercent ?? 0)
  const warn =
    hydro &&
    (Math.abs(hydro.error) > 1 ||
      difference > 1 ||
      worst > 10 ||
      nonConverged > 0 ||
      hydro.excluded > 0 ||
      hydro.warnings.length > 0)
  const inspect = () => {
    play(false)
    diagnose(true)
  }
  const g = current().graph,
    m = useMemo(() => metrics(g), [g])
  const [idx, seek] = useState(0),
    [playing, play] = useState(false),
    [speed, setSpeed] = useState(30)
  const f = hydro?.frames[idx],
    last = (hydro?.frames.length || 1) - 1
  const total = useMemo(() => hydro?.frames.map(sum) ?? [], [hydro])
  const peak = hydro ? Math.max(...total) : 0
  const outletIndex = hydro?.outlets.indexOf(outlet) ?? -1
  const trace = useMemo(
    () => (outletIndex < 0 ? total : hydro!.frames.map((f) => f.discharge[outletIndex])),
    [hydro, outletIndex, total],
  )
  const highest = Math.max(0, ...trace)
  const spill = useMemo(() => hydro?.frames.map((f) => f.flood) ?? [], [hydro])
  const spills = Object.entries(f?.floodByNode ?? {}).sort((a, b) => b[1] - a[1])
  const maxSpill = Math.max(0, ...spill)
  const refPeak = baseline ? Math.max(...baseline.trace.map((p) => p.q)) : 0
  const baseShown = outletIndex < 0 && baseline
  const ymax = Math.max(highest, baseShown ? refPeak : 0) || 1
  const xpos = (time: number) => (900 * time) / scenario.duration
  const ypos = (q: number) => 58 - (54 * q) / ymax
  const jump = (i: number) => {
    play(false)
    seek(i)
  }

  const incoming = g.nodes.filter((n) => n.inlet)
  useEffect(() => {
    if (hydro) {
      diagnose(false)
      seek(0)
      setOutlet(-1)
      play(true)
    } else play(false)
  }, [hydro])
  useEffect(() => {
    if (!playing || !hydro) return
    const now = performance.now()
    const start = hydro.frames[idx]?.t ?? 0
    let id = 0
    const advance = (clock: number) => {
      const elapsed = start + ((clock - now) * speed) / 1000
      const target =
        elapsed >= hydro.frames[last].t ? last : Math.max(0, Math.floor(elapsed / hydro.frames[1].t))
      seek(Math.min(target, last))
      if (target < last) id = requestAnimationFrame(advance)
    }
    id = requestAnimationFrame(advance)
    return () => cancelAnimationFrame(id)
    // Restart the clock only on a playback command. Manual seeks pause playback.
  }, [playing, hydro, speed, last])
  useEffect(() => {
    if (idx === last) play(false)
  }, [idx, last])
  const adjust = (k: keyof Scenario, v: number) => {
    set({ scenario: { ...scenario, [k]: v }, dirty: true, hydro: undefined })
  }
  return (
    <main className="simulation">
      {hydro && diagnosis && <Diagnostics g={g} h={hydro} close={() => diagnose(false)} />}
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
          {baseline && (
            <div className="reference">
              <b>基準 ・ {methods[baseline.method][0]}</b>
              <p>
                最大 {refPeak.toFixed(2)} L/s ・ {baseline.graph.edges.length} 区間
                <br />
                共通 {baseline.scenario.rate} L/s × {baseline.scenario.supply} 秒<br />
                計算 {baseline.scenario.duration} 秒 ・ 収支差{' '}
                {baseline.balance.relativePercent?.toFixed(3) ?? '—'}%
              </p>
              <button className="wide" onClick={() => set({ baseline: undefined })}>
                基準を解除
              </button>
            </div>
          )}
          {hydro ? (
            <>
              <b>計算結果 ・ SWMM {hydro.engine}</b>
              <p>
                最大放流量（記録時点） {peak.toFixed(2)} L/s
                <br />
                SWMM 連続性誤差 {hydro.error.toFixed(3)} %<br />
                体積収支差 {hydro.balance.relativePercent?.toFixed(3) ?? '—'} %<br />
                推定高 {hydro.assumed} 点 ・ 計算対象外 {hydro.excluded} 点
              </p>
              {warn && (
                <p className="warning">
                  <WarningRegular />
                  接続・標高・計算条件を確認してください。{hydro.warnings.join(' ')}
                </p>
              )}
              <button
                className="wide"
                onClick={() => {
                  set({
                    baseline: {
                      method,
                      graph: g,
                      scenario,
                      error: hydro.error,
                      balance: hydro.balance,
                      trace: hydro.frames.map((f) => ({ t: f.t, q: sum(f) })),
                    },
                  })
                  setOutlet(-1)
                }}
              >
                {baseline ? '基準を更新' : '基準に記録'}
              </button>
              <button
                className="wide"
                onClick={() =>
                  task('CSV を書き出し中', async () => {
                    await download('simulation.csv', timeSeries(hydro))
                  })
                }
              >
                <ArrowDownloadRegular />
                時系列データ（CSV）
              </button>
              <button
                className="wide"
                onClick={() =>
                  task('報告書を書き出し中', async () => {
                    await download('network.rpt', new Blob([hydro.report], { type: 'text/plain' }))
                  })
                }
              >
                <ArrowDownloadRegular />
                SWMM 計算報告書
              </button>
              <button
                className="wide"
                onClick={() =>
                  task('結果を書き出し中', async () => {
                    await download(
                      'simulation.json',
                      new Blob([JSON.stringify({ scenario, graph: g, result: hydro, baseline })], {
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
            {warn && (
              <div className="sim-warning" role="alert">
                <WarningRegular />
                {Math.abs(hydro.error) > 1 && <b>連続性誤差 {hydro.error.toFixed(2)}%</b>}
                {Math.abs(hydro.error) <= 1 && difference > 1 && (
                  <b>体積収支差 {hydro.balance.relativePercent!.toFixed(2)}%</b>
                )}
                {nonConverged > 0 && <span>未収束あり {nonConverged} 点</span>}
                {worst > 10 && <span>節点誤差 最大 {worst.toFixed(2)}%</span>}
                {hydro.excluded > 0 && <span>計算対象外 {hydro.excluded} 点</span>}
                {hydro.warnings.length > 0 && <span>SWMM 警告あり</span>}
                計算診断と報告書をご確認ください。
              </div>
            )}
            <div className="row chart-stats">
              {hydro.outlets.length > 1 ? (
                <select
                  aria-label="放流口別グラフ"
                  value={outlet}
                  onChange={(e) => setOutlet(+e.target.value)}
                >
                  <option value="-1">合計放流量</option>
                  {hydro.outlets.map((id) => (
                    <option key={id} value={id}>
                      放流口 {id + 1}
                    </option>
                  ))}
                </select>
              ) : (
                <b>合計放流量</b>
              )}
              <b>{trace[idx].toFixed(2)} L/s</b>
              <button onClick={() => jump(trace.indexOf(highest))} title="記録時点の最大放流量へ移動">
                ピークへ　{highest.toFixed(2)} L/s
              </button>
              <span className="grow" />
              <button onClick={inspect}>計算診断</button>
              {maxSpill > 0 ? (
                <button
                  className="spill"
                  onClick={() => jump(spill.indexOf(maxSpill))}
                  title="記録時点の最大溢水量へ移動"
                >
                  溢水 {f.flood.toFixed(2)} / 最大 {maxSpill.toFixed(2)} L/s
                </button>
              ) : (
                <span>溢水量　{f.flood.toFixed(2)} L/s</span>
              )}
            </div>
            {(baseShown || spills.length > 0) && (
              <div className="row chart-stats sub-stats">
                {baseShown && (
                  <span className="baseline-legend">
                    基準ピーク {refPeak.toFixed(2)} L/s　差 {peak - refPeak >= 0 ? '+' : ''}
                    {(peak - refPeak).toFixed(2)} L/s
                  </span>
                )}
                <span className="grow" />
                {spills.length > 0 && (
                  <b className="spill">
                    溢水 {spills.length} 点 ・ 最大は点 {Number(spills[0][0]) + 1}　{spills[0][1].toFixed(2)}{' '}
                    L/s
                  </b>
                )}
              </div>
            )}
            <svg
              viewBox="0 0 900 60"
              preserveAspectRatio="none"
              aria-label="放流量の時間変化"
              onClick={(ev) => {
                const r = ev.currentTarget.getBoundingClientRect()
                const t = (scenario.duration * (ev.clientX - r.left)) / r.width
                jump(
                  hydro.frames.reduce(
                    (best, v, i) => (Math.abs(v.t - t) < Math.abs(hydro.frames[best].t - t) ? i : best),
                    0,
                  ),
                )
              }}
            >
              <path
                fill="#d4f1eb"
                stroke="#078d80"
                strokeWidth="2"
                d={
                  'M0 60 ' +
                  hydro.frames.map((v, i) => 'L' + xpos(v.t) + ' ' + ypos(trace[i])).join(' ') +
                  ' L900 60'
                }
              />
              {baseShown && (
                <path
                  fill="none"
                  stroke="#b06113"
                  strokeWidth="2"
                  strokeDasharray="7 4"
                  d={baseShown.trace
                    .map(({ t, q }, i) => (i ? 'L' : 'M') + xpos(t) + ' ' + ypos(q))
                    .join(' ')}
                />
              )}
              <line x1={xpos(f.t)} x2={xpos(f.t)} y1={0} y2={60} stroke="#15504d" strokeWidth={2} />
            </svg>
            <div className="row">
              <Icon label="先頭に戻す" onClick={() => jump(0)}>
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
                onChange={(e) => jump(+e.target.value)}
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
