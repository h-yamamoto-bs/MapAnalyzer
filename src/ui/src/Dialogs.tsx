import { useRef, useState } from 'react'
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
  api,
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
  methods,
  Settings,
} from './core'
import { Icon } from './Plan'
import { Repairs } from './Repairs'
import { Inspection } from './Inspection'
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
      <p>
        すべて架空の図面です。初期表示の流入点と放流口はデモ用です。「配管と同じ線で描かれた設備」は手法比較から見本抽出を試せます。
      </p>
    </>
  )
}
function SettingsForm() {
  const { doc, draft, file, method } = useApp()
  const [retain, setRetain] = useState(
    doc!.results.previous?.edited && !current().edited ? 'previous' : method,
  )
  const samePDF =
    draft.page === doc!.settings.page &&
    (file?.type === 'application/pdf' ||
      file?.name.toLowerCase().endsWith('.pdf') ||
      Object.keys(doc!.pdfStyles).length > 0)
  const [linked, link] = useState(true)
  // Derive every size from its unrounded starting value, even after toggling
  // through several resolutions before applying the form.
  const basis = useRef(draft)
  const patch = (v: Partial<Settings>) => {
    const updated = { ...draft, ...v }
    if (['width', 'minimum', 'gap', 'tolerance', 'page', 'resolution'].some((k) => Object.hasOwn(v, k)))
      basis.current = updated
    if (v.roi === null) basis.current = { ...basis.current, roi: null }
    set({ draft: updated })
  }
  function resize(resolution: number, adjust: boolean) {
    if (!samePDF) return patch({ resolution, roi: null })
    const source = basis.current
    const ratio = resolution / source.resolution
    const px = (value: number, lo: number, hi: number, step = 1) =>
      Math.max(lo, Math.min(hi, Math.round((value * (adjust ? ratio : 1)) / step) * step))
    let roi = source.roi
    if (roi && ratio !== 1) {
      const [x, y, w, h] = roi
      // PDFium rounds the bitmap dimensions up. Stay inside the new bitmap.
      const limit = (n: number) =>
        Math.max(2, Math.floor(((n - 1) * resolution) / doc!.settings.resolution) + 1)
      const width = limit(doc!.width),
        height = limit(doc!.height)
      const left = Math.min(width - 2, Math.round(x * ratio)),
        top = Math.min(height - 2, Math.round(y * ratio))
      roi = [
        left,
        top,
        Math.max(2, Math.min(width - left, Math.round(w * ratio))),
        Math.max(2, Math.min(height - top, Math.round(h * ratio))),
      ]
    }
    set({
      draft: {
        ...draft,
        resolution,
        roi,
        width: px(source.width, 1, 30),
        minimum: px(source.minimum, 5, 2000),
        gap: px(source.gap, 0, 100),
        tolerance: px(source.tolerance, 0.5, 20, 0.5),
      },
    })
  }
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
        void load(file!, draft, true, retain)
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
        <select value={draft.resolution} onChange={(e) => resize(+e.target.value, linked)}>
          {[1200, 1800, 2400, 3200, 4000, 4800].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      {samePDF && (
        <label>
          解像度に合わせて線幅・距離を換算
          <input
            type="checkbox"
            checked={linked}
            onChange={(e) => {
              link(e.target.checked)
              resize(draft.resolution, e.target.checked)
            }}
          />
        </label>
      )}
      {samePDF && draft.resolution !== doc!.settings.resolution && (
        <p>対象は最小線幅、最小連結範囲、隙間補完、単純化です。解析範囲と縮尺は常に換算します。</p>
      )}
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
        微小な白抜け・突起を補正
        <input type="checkbox" checked={draft.denoise} onChange={() => patch({ denoise: !draft.denoise })} />
      </label>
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
          <button type="button" aria-label="解析範囲を解除" onClick={() => patch({ roi: null })}>
            解除
          </button>
        </label>
      )}
      {draft.page === doc!.settings.page && (
        <label>
          再解析後も残す図面
          <select value={retain} onChange={(ev) => setRetain(ev.target.value)}>
            <option value="">残さない</option>
            {Object.keys(doc!.results).map((k) => (
              <option value={k} key={k}>
                {methods[k][0]}
                {doc!.results[k].edited ? '（編集済）' : ''}
              </option>
            ))}
          </select>
        </label>
      )}
      <p>
        暗さのしきい値を上げると薄い線も含みます。隙間補完は別の管をつなぐ場合があります。
        {draft.page === doc!.settings.page && retain
          ? '選んだ結果は「前回の図面」として比較・編集できます。ほかの手法は再解析で置き換わります。'
          : '再解析で各手法の編集内容がリセットされます。'}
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
    { graph: g, gapLimit = 45, taps } = current(),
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
  const [message, report] = useState('')
  const [term, keyword] = useState('')
  const recognize = () =>
    task('放流口の文字を端末内で検索中', async () => {
      const fd = new FormData()
      fd.set('file', get().file!)
      fd.set('settings', JSON.stringify(doc!.settings))
      if (term.trim()) fd.set('term', term.trim())
      const result: {
        labels: { x: number; y: number; label: string }[]
        engine: string
        languages: string[]
        enhanced: boolean
      } = await (await api('labels', fd)).json()
      const labels = doc!.outletLabels.slice()
      for (const label of result.labels) {
        if (!labels.some((n) => n.label === label.label && Math.hypot(n.x - label.x, n.y - label.y) < 18))
          labels.push({ ...label, source: result.engine })
      }
      if (labels.length > doc!.outletLabels.length)
        set({ doc: { ...doc!, outletLabels: labels }, dirty: true })
      report(
        result.engine +
          (result.languages.length ? '（' + result.languages.join('、') + '）' : '') +
          (result.enhanced ? ' 画像補正済み' : '') +
          '　検出 ' +
          result.labels.length +
          ' 件' +
          (result.labels.length ? '' : '。端点を手動で確認してください。'),
      )
    })
  const open = new Set(g.edges.filter((e) => !e.closed).flatMap((e) => [e.a, e.b]))
  const candidates = doc!.outletLabels.map((l, index) => {
    const distance = (n: { x: number; y: number }) => Math.hypot(l.x - n.x, l.y - n.y)
    const n = ends
      .filter((e) => open.has(e.id) && !e.inlet)
      .reduce<(typeof ends)[number] | undefined>(
        (a, b) => (!a || distance(b) < distance(a) ? b : a),
        undefined,
      )
    const near = n && distance(n) <= Math.max(doc!.width, doc!.height) * 0.1 ? n : undefined
    return (
      <div className="row issue outlet-candidate" key={index}>
        <div>
          <b>{l.label}</b> <small>{l.source || 'PDF'}</small>
        </div>
        <span>
          {near ? '点 ' + (near.id + 1) + ' ・ ' + Math.round(distance(near)) + ' px' : '近い端点なし'}
        </span>
        <span className="grow" />
        <button
          onClick={() =>
            set({
              selection: near ? { kind: 'node', id: near.id } : undefined,
              zoomTarget: { x: l.x, y: l.y },
              mode: 'plan',
              tool: 'pointer',
              dialog: '',
              review: 'outlets',
              markers: true,
              overlay: true,
              hidden: [],
            })
          }
        >
          文字の位置へ
        </button>
        {near &&
          (near.outlet ? (
            <b>指定済み</b>
          ) : (
            <button onClick={() => edit([{ action: 'outlet', id: near.id }])}>放流口に指定</button>
          ))}
      </div>
    )
  })
  const ignored = g.nodes.filter((n) => n.ignoreRepair)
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
      <Inspection />
      <Repairs m={m} focus={focus} />
      <h3>Ｔ字に延長できる端点 ・ {taps.length} 件</h3>
      {taps.length > 0 && (
        <p>
          端点から {gapLimit} px
          以内で、延長線が管の途中に交わる候補です。太さとラインの区別を保って接続します。
        </p>
      )}
      {taps.map((p) => (
        <div className="issue row" key={p.node}>
          <b>
            点 {p.node + 1} → 区間 {p.edge + 1}
          </b>
          <span>{p.pixels} px</span>
          <span className="grow" />
          <small>{p.createsCycle ? '閉路追加' : '網を連結'}</small>
          <button onClick={() => focus(p.node)}>
            <TargetRegular />
            位置を確認
          </button>
          <button className="primary" onClick={() => edit([{ action: 'extend', id: p.node, other: p.edge }])}>
            <LinkRegular />
            延長
          </button>
        </div>
      ))}
      {ignored.length > 0 && (
        <>
          <h3>補修候補から除外した点 ・ {ignored.length} 件</h3>
          <div className="chips">
            {ignored.map((n) => (
              <button key={n.id} onClick={() => focus(n.id)}>
                点 {n.id + 1}
              </button>
            ))}
          </div>
        </>
      )}
      <h3>放流口 ・ {m.outlets.length} 点</h3>
      <form
        className="row outlet-term"
        onSubmit={(e) => {
          e.preventDefault()
          recognize()
        }}
      >
        <input
          aria-label="放流口の検索語"
          value={term}
          maxLength={40}
          placeholder="独自の表記を指定（任意）"
          onChange={(e) => {
            keyword(e.target.value)
            report('')
          }}
        />
        <button>{term.trim() ? '指定した文字を探す' : '画像の文字から放流口を探す'}</button>
      </form>
      <p>
        空欄では「最終放流口」「OUTFALL」「OUT1」などを検索します。独自の表記は部分一致でPDFの文字を検索し、見つからないときは画像を読み取ります。
      </p>
      <p>端末内で文字を読み取ります。文字の近くにある端点は候補です。原図と照合してから指定してください。</p>
      {message && <p role="status">{message}</p>}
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
      <p>ここに表示する交点は接続されています。立体交差なら点を選んで「交差する管を分離」を使います。</p>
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
        や画像を選択します。複数ページの切り替え、解析範囲や色の指定は「解析設定」から行います。手法比較で誤検出と見落としを確認してください。「見本で比較」では排水管と設備の線を指し示して絞り込めます。
      </p>
      <h3>2　配管網を修正する</h3>
      <p>
        V で選択、H で移動、C で 2 点を接続、D で作図、A で原図の線を追跡、B で一括編集します。Esc
        で終了します。点はドラッグで移動、線は選択後に Delete で削除できます。元に戻すには Ctrl / ⌘ +
        Z。手法を切り替えると編集履歴はリセットされ、各結果は保持されます。
      </p>
      <p>
        「節点記号の接続」は記号のない交差を接続しません。画素をたどる手法は交点を接続として抽出します。交差のみなら四方向の点を選択して分離してください。手描きの線が他の線を横切るだけでは接続しません。線の途中をクリックして描き始めるか描き終えると、接続点が自動で追加されます。
      </p>
      <h3>3　実寸と流入・放流を設定する</h3>
      <p>
        定規で既知の 2
        点間の実距離を設定し、流入点と末端の放流口を指定します。区間の内径と点の管底高を確認してください。初期値は
        0.1 m/px、内径 300 mm です。仮定を含む試算です。実施設の設計判断には実測と校正が必要です。
      </p>
      <p>
        「接続チェック」で断線候補やＴ字延長を確認します。「接続済みの区間を原図と照合」では、原図に線がない部分を拡大し、誤ってつながった区間の途中を切り離せます。検索距離を調整し、複数の断線をチェックしてまとめて接続できます。必要に応じて画像の文字から放流口の候補を探します。別系統の端点は選択後に「補修候補から除外」で外せます。3D画面の「計算診断」で体積収支や節点ごとの結果を確認できます。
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
      <section
        className={'modal scroll' + (dialog === 'issues' ? ' issue-modal' : '')}
        role="dialog"
        aria-modal
        aria-label={titles[dialog]}
      >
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
