import { useRef } from 'react'
import {
  ArrowUploadRegular,
  DocumentPdfRegular,
  ImageRegular,
  LinkRegular,
  TargetRegular,
  DismissRegular,
  ColorRegular,
  CropRegular,
  SaveRegular,
  ArrowDownloadRegular,
  ArrowRightRegular,
} from '@fluentui/react-icons'
import {
  get,
  useApp,
  set,
  examples,
  load,
  selectTool,
  current,
  metrics,
  edit,
  saveProject,
  download,
  task,
  settings,
  Settings,
} from './core'
import { Icon } from './Plan'
export function Open() {
  const file = useRef<HTMLInputElement>(null)
  return (
    <>
      <input
        hidden
        type="file"
        ref={file}
        accept=".pdf,.jpg,.jpeg,.bmp,.webp,.tif,.tiff,.png,.json"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) void load(f)
          e.target.value = ''
        }}
      />
      <button className="drop" onClick={() => file.current?.click()}>
        <ArrowUploadRegular />
        <b>ファイルを選択、またはここにドロップ</b>
        <small>PDF・画像（64 MiB まで）・保存したプロジェクト</small>
      </button>
      <h3>サンプル図面</h3>
      <div className="examples">
        {Object.entries(examples).map(([key, name]) => (
          <button key={key} onClick={() => load(key)}>
            {key.endsWith('pdf') ? <DocumentPdfRegular /> : <ImageRegular />}
            {name}
            <span className="grow" />
            <ArrowRightRegular />
          </button>
        ))}
      </div>
      <p>すべて架空の図面です。初期表示の流入点と放流口はデモ用に設定しています。</p>
    </>
  )
}
function SettingsForm() {
  const { doc, draft, file } = useApp()
  const patch = (v: Partial<Settings>) => set({ draft: { ...draft, ...v } })
  const fields: [keyof Settings, string, number, number, number][] = [
    ['threshold', '暗さのしきい値', 1, 254, 1],
    ['width', '最小線幅（px）', 1, 30, 1],
    ['minimum', '最小の連結範囲（px）', 5, 2000, 1],
    ['gap', '水平・垂直の隙間補完（px）', 0, 100, 1],
    ['tolerance', '線の単純化（px）', 0.5, 20, 0.5],
  ]
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        void load(file!, draft, true)
      }}
    >
      <label>
        ページ（全 {doc!.pages} ページ）
        <input
          type="number"
          min={1}
          max={doc!.pages}
          value={draft.page}
          onChange={(e) => patch({ page: +e.target.value, roi: null, pdf_styles: [] })}
        />
      </label>
      <label>
        長辺の上限（px）
        <select value={draft.resolution} onChange={(e) => patch({ resolution: +e.target.value, roi: null })}>
          {[1200, 1800, 2400, 3200, 4000, 4800].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      {Object.keys(doc!.pdfStyles).length > 0 && draft.page === doc!.settings.page && (
        <details className="styles">
          <summary>PDF の線種を指定（{draft.pdf_styles.length || '自動'}）</summary>
          <p>
            選択した色・線幅・線種だけをベクター抽出します。下の暗さや線幅による絞り込みより優先されます。
          </p>
          <div className="scroll">
            {Object.entries(doc!.pdfStyles).map(([style, num]) => (
              <label key={style}>
                <input
                  type="checkbox"
                  checked={draft.pdf_styles.includes(style)}
                  onChange={(e) =>
                    patch({
                      pdf_styles: e.target.checked
                        ? [...draft.pdf_styles, style]
                        : draft.pdf_styles.filter((k) => k !== style),
                    })
                  }
                />
                <span className="swatch" style={{ backgroundColor: style.slice(0, 7) }} />
                {style}
                <span className="grow" />
                {num} 本
              </label>
            ))}
          </div>
        </details>
      )}
      {fields.map(([k, name, min, max, step]) => (
        <label key={k}>
          {name}
          <input
            type="number"
            required
            min={min}
            max={max}
            step={step}
            value={Number(draft[k])}
            onChange={(e) => patch({ [k]: +e.target.value })}
          />
        </label>
      ))}
      <label>
        黒地の白線を抽出
        <input type="checkbox" checked={draft.invert} onChange={() => patch({ invert: !draft.invert })} />
      </label>
      <div className="row">
        <button
          type="button"
          disabled={draft.resolution !== doc!.settings.resolution || draft.page !== doc!.settings.page}
          onClick={() => {
            set({ mode: 'plan' })
            selectTool('roi')
          }}
        >
          <CropRegular />
          範囲を指定
        </button>
        <button
          type="button"
          onClick={() => {
            set({ mode: 'plan' })
            selectTool('color')
            set({ overlay: false })
          }}
        >
          <ColorRegular />
          色を拾う
        </button>
        {draft.color && (
          <input
            type="color"
            aria-label="抽出色"
            value={draft.color}
            onChange={(e) => patch({ color: e.target.value })}
          />
        )}
      </div>
      {draft.color && (
        <label>
          色の許容差（RGB 距離）
          <input
            type="number"
            min="1"
            max="255"
            value={draft.color_range}
            onChange={(e) => patch({ color_range: +e.target.value })}
          />
          <button type="button" onClick={() => patch({ color: null })}>
            色を解除
          </button>
        </label>
      )}
      {draft.roi && (
        <label>
          範囲 {draft.roi.join(', ')}
          <button type="button" onClick={() => patch({ roi: null })}>
            解除
          </button>
        </label>
      )}
      <p>
        暗さのしきい値を上げると薄い線も含みます。隙間補完は別々の管をつなぐ場合があります。再解析すると各手法の編集内容はリセットされます。
      </p>
      <div className="actions">
        <button type="button" onClick={() => patch(settings)}>
          初期値に戻す
        </button>
        <button className="primary">全手法で再解析</button>
      </div>
    </form>
  )
}
function Issues() {
  const { doc } = useApp(),
    { graph: g, gaps } = current(),
    m = metrics(g)
  const focus = (id: number) =>
    set({
      selection: { kind: 'node', id },
      review: undefined,
      zoomTarget: m.nodes.get(id),
      hidden: [],
      overlay: true,
      markers: true,
      dialog: '',
      tool: 'pointer',
      mode: 'plan',
    })
  const ends = [...m.ends].sort(
    (a, b) =>
      Math.min(a.x, a.y, doc!.width - a.x, doc!.height - a.y) -
      Math.min(b.x, b.y, doc!.width - b.x, doc!.height - b.y),
  )
  const candidates = doc!.outletLabels.map((l) => {
    const distance = (n: { x: number; y: number }) => Math.hypot(l.x - n.x, l.y - n.y)
    const n = ends.reduce<(typeof ends)[number] | undefined>(
      (a, b) => (!a || distance(b) < distance(a) ? b : a),
      undefined,
    )
    if (!n || distance(n) > Math.max(doc!.width, doc!.height) * 0.1 || n.outlet) return null
    return (
      <div className="row issue" key={l.x + ',' + l.y}>
        <b>{l.label} 付近</b>
        <span>点 {n.id + 1}</span>
        <span className="grow" />
        <button onClick={() => focus(n.id)}>確認</button>
        <button onClick={() => edit([{ action: 'outlet', id: n.id }])}>放流口に指定</button>
      </div>
    )
  })
  const cross = g.nodes.filter((n) => m.degree.get(n.id) === 4)
  return (
    <>
      <p>
        独立した網 {m.parts} 個　独立閉路 {m.cycles} 個　手修正区間 {g.edges.filter((e) => e.manual).length}{' '}
        本
      </p>
      <div className="row">
        {(['cycles', 'missing', 'manual'] as const).map((review, i) => (
          <button
            key={review}
            disabled={
              i === 0
                ? !m.cycles
                : i === 1
                  ? !m.outlets.length || !m.missing.length
                  : !g.edges.some((e) => e.manual)
            }
            onClick={() =>
              set({
                review,
                mode: 'plan',
                dialog: '',
                tool: 'pointer',
                overlay: true,
                hidden: [],
                selection: undefined,
              })
            }
          >
            {['閉路を強調', '未到達を強調', '手修正を強調'][i]}
          </button>
        ))}
      </div>
      <h3>断線候補 ・ {gaps.length} 件</h3>
      <p>
        45 px
        以内の直線・曲がり角を提案します。接続すると両側を同じラインにまとめます。別系統でないことを確認してください。
      </p>
      {gaps.map((p) => (
        <div key={p.a + '-' + p.b} className="issue row">
          <b>
            点 {p.a + 1} ↔ {p.b + 1}
          </b>
          <span>
            {p.corner ? '曲がり角' : '直線'} {p.pixels} px
          </span>
          <span className="grow" />
          <button onClick={() => focus(p.a)}>
            <TargetRegular />
            確認
          </button>
          <button className="primary" onClick={() => edit([{ action: 'bridge', id: p.a, other: p.b }])}>
            <LinkRegular />
            接続
          </button>
        </div>
      ))}
      <h3>放流口 ・ {m.outlets.length} 点</h3>
      {candidates}
      <p>
        {m.outlets.length
          ? '放流口に到達しない点は ' + m.missing.length + ' 点です。'
          : '図面の外周に近い端点順に表示します。放流口を指定してください。'}
      </p>
      <div className="chips">
        {(m.outlets.length ? m.missing : ends).slice(0, 100).map((n) => (
          <button key={n.id} onClick={() => focus(n.id)}>
            点 {n.id + 1}
          </button>
        ))}
      </div>
      <h3>四方向の交点 ・ {cross.length} 点</h3>
      <p>初期状態は接続です。立体交差なら点を選んで「交差する管を分離」を使います。</p>
      <div className="chips">
        {cross.slice(0, 100).map((n) => (
          <button key={n.id} onClick={() => focus(n.id)}>
            点 {n.id + 1}
          </button>
        ))}
      </div>
      {doc!.warnings.map((w) => (
        <p key={w}>{w}</p>
      ))}
    </>
  )
}
export function Exports() {
  async function output(kind: string) {
    await task('書き出し中', async () => {
      const { doc, method, mono, opacity } = get(),
        graph = current().graph,
        m = metrics(graph)
      if (kind === 'png') {
        const c = document.createElement('canvas')
        c.width = doc!.width
        c.height = doc!.height
        const ctx = c.getContext('2d')!,
          img = new Image()
        img.src = doc!.image
        await img.decode()
        ctx.fillStyle = 'white'
        ctx.fillRect(0, 0, c.width, c.height)
        ctx.globalAlpha = opacity
        ctx.drawImage(img, 0, 0)
        ctx.globalAlpha = 1
        if (mono) {
          const pixels = ctx.getImageData(0, 0, c.width, c.height),
            a = pixels.data
          for (let i = 0; i < a.length; i += 4)
            a[i] = a[i + 1] = a[i + 2] = Math.round(0.299 * a[i] + 0.587 * a[i + 1] + 0.114 * a[i + 2])
          ctx.putImageData(pixels, 0, 0)
        }
        ctx.lineCap = 'round'
        ctx.lineWidth = Math.max(3, c.width / 240)
        for (const e of graph.edges) {
          const a = m.nodes.get(e.a)!,
            b = m.nodes.get(e.b)!
          ctx.strokeStyle = m.groups.get(e.group)!.color
          ctx.setLineDash(e.closed ? [12, 8] : [])
          ctx.beginPath()
          ctx.moveTo(a.x, a.y)
          ctx.lineTo(b.x, b.y)
          ctx.stroke()
        }
        ctx.setLineDash([])
        ctx.font = 'bold 21px sans-serif'
        for (const n of graph.nodes)
          if (n.outlet || n.inlet) {
            ctx.fillStyle = n.outlet ? '#00695c' : '#1167cc'
            ctx.beginPath()
            ctx.arc(n.x, n.y, 12, 0, 2 * Math.PI)
            ctx.fill()
            ctx.fillText(
              n.outlet ? '放流口' : '流入点',
              Math.max(0, Math.min(c.width - 70, n.x - 30)),
              n.y < 40 ? n.y + 35 : n.y - 22,
            )
          }
        const blob = await new Promise<Blob>((resolve, reject) =>
          c.toBlob((b) => (b ? resolve(b) : reject(Error('PNG 出力に失敗しました')))),
        )
        await download('drainage.png', blob)
      } else if (kind === 'csv') {
        const rows = graph.edges.map((e) => {
          const a = m.nodes.get(e.a)!,
            b = m.nodes.get(e.b)!
          return [
            e.id,
            e.group,
            e.a,
            e.b,
            a.x,
            a.y,
            b.x,
            b.y,
            (Math.hypot(a.x - b.x, a.y - b.y) * graph.scale).toFixed(4),
            e.diameter,
            e.closed,
            e.manual,
          ]
        })
        await download(
          'lines.csv',
          new Blob(
            [
              '\ufeffedge_id,group_id,from_id,to_id,x1_px,y1_px,x2_px,y2_px,length_m,diameter_mm,closed,manual\r\n' +
                rows.map((r) => r.join(',')).join('\r\n'),
            ],
            { type: 'text/csv' },
          ),
        )
      } else
        await download(
          'network.json',
          new Blob([JSON.stringify({ method, graph }, null, 2)], { type: 'application/json' }),
        )
      set({ dialog: '' })
    })
  }
  return (
    <div className="exports">
      <button onClick={saveProject}>
        <SaveRegular />
        プロジェクトを保存（.map.json）
      </button>
      <p>
        元ファイルの全ページ、解析結果と全手法の最新編集、計算条件を含みます。「図面を開く」から再開できます。
      </p>
      <button onClick={() => output('png')}>
        <ImageRegular />
        原図と全ラインの重ね合わせ（PNG）
      </button>
      <button onClick={() => output('json')}>
        <ArrowDownloadRegular />
        現在の配管網（JSON）
      </button>
      <button onClick={() => output('csv')}>
        <ArrowDownloadRegular />
        区間一覧（CSV）
      </button>
      <p>一時的に非表示にしたラインも含みます。SWMM 形式は 3D 画面から出力できます。</p>
    </div>
  )
}
function Help() {
  return (
    <>
      <h3>1　図面を解析する</h3>
      <p>
        「図面を開く」から PDF
        や画像を選択します。複数ページの切り替え、解析範囲や色の指定は「解析設定」から行います。手法比較で誤検出と見落としを確認してください。
      </p>
      <h3>2　配管網を修正する</h3>
      <p>
        V で選択、H で移動、C で 2 点を接続、D で作図します。Esc
        で終了します。点はドラッグで移動、線は選択後に Delete で削除できます。元に戻すには Ctrl / ⌘ +
        Z。手法を切り替えると編集履歴はリセットされ、各結果は保持されます。
      </p>
      <p>
        交点は接続として抽出します。交差のみなら四方向の点を選択して分離してください。手描きの線が他の線を横切るだけでは接続しません。線の途中をクリックして描き始めるか描き終えると、接続点が自動で追加されます。
      </p>
      <h3>3　実寸と流入・放流を設定する</h3>
      <p>
        定規で既知の 2
        点間の実距離を設定し、流入点と末端の放流口を指定します。区間の内径と点の管底高を確認してください。初期値は
        0.1 m/px、内径 300 mm です。仮定を含む試算です。実施設の設計判断には実測と校正が必要です。
      </p>
      <h3>4　保存する</h3>
      <p>
        画面右上からプロジェクトを書き出します。閉じる前に必ず保存してください。図面は外部サービスへ自動送信されません。
      </p>
    </>
  )
}
export function Dialog() {
  const { dialog } = useApp()
  if (!dialog) return null
  const titles = {
    open: '図面を開く',
    help: '使い方',
    settings: '解析設定',
    issues: '接続チェック',
    export: '保存・書き出し',
    scale: '縮尺',
  }
  return (
    <div
      className="shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) set({ dialog: '' })
      }}
    >
      <section className="modal scroll" role="dialog" aria-modal aria-label={titles[dialog]}>
        <div className="row">
          <h2>{titles[dialog]}</h2>
          <span className="grow" />
          <Icon label="閉じる" onClick={() => set({ dialog: '' })}>
            <DismissRegular />
          </Icon>
        </div>
        {dialog === 'open' ? (
          <Open />
        ) : dialog === 'settings' ? (
          <SettingsForm />
        ) : dialog === 'issues' ? (
          <Issues />
        ) : dialog === 'help' ? (
          <Help />
        ) : (
          <Exports />
        )}
      </section>
    </div>
  )
}
