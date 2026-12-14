import React, { useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { FluentProvider, webLightTheme, Spinner } from '@fluentui/react-components'
import {
  FolderOpenRegular,
  MapRegular,
  PanelSeparateWindowRegular,
  CubeRegular,
  QuestionCircleRegular,
  ArrowDownloadRegular,
  ChevronDownRegular,
  SettingsRegular,
  EyeRegular,
  EyeOffRegular,
  LayerRegular,
  CheckmarkCircleFilled,
  WarningFilled,
  BranchRegular,
  ArrowExitRegular,
  DismissRegular,
  DocumentPdfRegular,
  ImageRegular,
  ShieldCheckmarkRegular,
  PanelLeftRegular,
  SearchRegular,
} from '@fluentui/react-icons'
import {
  get,
  set,
  useApp,
  metrics,
  methods,
  Mode,
  selectTool,
  load,
  changeMethod,
  undo,
  removeSelected,
} from './core'
import { Plan, Icon } from './Plan'
import { Dialog, Open } from './Dialogs'
import { Compare } from './Compare'
import './style.css'
const Sim = React.lazy(() => import('./Sim'))
function Brand() {
  return (
    <div className="brand">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" aria-hidden>
        <rect width="36" height="36" rx="10" fill="#00847c" />
        <path
          d="M7 9v10l6.5 6H29M16 8v6l5 5h8"
          stroke="white"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="7" cy="9" r="3" fill="#a2f5d9" />
        <circle cx="16" cy="8.5" r="3" fill="white" />
        <circle cx="28" cy="25" r="3.2" fill="white" />
      </svg>
      MapAnalyzer
    </div>
  )
}
const tabs: [Mode, string, React.ReactNode][] = [
  ['plan', '平面図', <MapRegular />],
  ['compare', '手法比較', <PanelSeparateWindowRegular />],
  ['sim', '3D シミュレーション', <CubeRegular />],
]
function Header() {
  const { mode, doc, title, dirty } = useApp()
  return (
    <header>
      <Brand />
      <i />
      <button className="file" onClick={() => set({ dialog: 'open' })}>
        <span>
          {title || '図面を開く'}
          {dirty ? ' *' : ''}
        </span>
        <ChevronDownRegular />
      </button>
      <nav>
        {tabs.map(([k, n, icon]) => (
          <button
            key={k}
            disabled={!doc}
            className={mode === k ? 'selected' : ''}
            onClick={() => set({ mode: k, selection: undefined, tool: 'pointer', overlay: true, dialog: '' })}
          >
            {icon}
            {n}
          </button>
        ))}
      </nav>
      <div className="head-actions">
        <Icon label="使い方" onClick={() => set({ dialog: 'help' })}>
          <QuestionCircleRegular />
        </Icon>
        <button className="primary" disabled={!doc} onClick={() => set({ dialog: 'export' })}>
          <ArrowDownloadRegular />
          保存・書き出し
        </button>
      </div>
    </header>
  )
}
function Sidebar({ collapse }: { collapse: () => void }) {
  const { doc, method, hidden, selection, opacity, markers, file, mono } = useApp()
  const [q, filter] = useState(''),
    [search, searching] = useState(false)
  const r = doc!.results[method],
    g = r.graph,
    m = useMemo(() => metrics(g), [g])
  const suspects = r.taps.length + r.gaps.length
  const list = g.groups.filter((l) => l.name.toLowerCase().includes(q.toLowerCase()))
  return (
    <aside className="sidebar">
      <div className="section">
        <div className="row">
          <h2>図面</h2>
          <span className="grow" />
          <Icon label="サイドバーを閉じる" onClick={collapse}>
            <PanelLeftRegular />
          </Icon>
        </div>
        <button className="wide" onClick={() => set({ dialog: 'open' })}>
          <FolderOpenRegular />
          図面を開く
        </button>
        <div className="row muted filename">
          {file?.name.endsWith('.pdf') ? <DocumentPdfRegular /> : <ImageRegular />}
          <span>{file?.name}</span>
          <small>
            {doc!.settings.page} / {doc!.pages} ページ
          </small>
        </div>
      </div>
      <div className="section">
        <div className="row">
          <h2>解析手法</h2>
          <span className="grow" />
          <button className="text" onClick={() => set({ draft: doc!.settings, dialog: 'settings' })}>
            <SettingsRegular />
            解析設定
          </button>
        </div>
        <select aria-label="解析手法" value={method} onChange={(e) => changeMethod(e.target.value)}>
          {Object.entries(methods)
            .filter(([k]) => doc!.results[k])
            .map(([k, [v]]) => (
              <option key={k} value={k}>
                {v}　({doc!.results[k].graph.edges.length} 区間)
              </option>
            ))}
        </select>
        <button
          className={'check ' + (suspects || m.missing.length ? 'warn' : '')}
          onClick={() => set({ dialog: 'issues' })}
        >
          {suspects || m.missing.length ? <WarningFilled /> : <CheckmarkCircleFilled />}接続チェック
          <span className="grow" />
          {suspects
            ? '断線候補 ' + suspects
            : m.outlets.length
              ? '未到達 ' + m.missing.length
              : '放流口を設定'}
          <ChevronDownRegular />
        </button>
      </div>
      <div className="lines">
        <div className="row section-title">
          <h2>排水ライン</h2>
          <span className="badge">{g.groups.length}</span>
          <span className="grow" />
          <Icon
            label="ラインを検索"
            active={search}
            onClick={() => {
              searching(!search)
              filter('')
            }}
          >
            <SearchRegular />
          </Icon>
          <Icon
            label={hidden.length ? 'すべて表示' : 'すべて非表示'}
            onClick={() => set({ hidden: hidden.length ? [] : g.groups.map((l) => l.id) })}
          >
            {hidden.length ? <EyeOffRegular /> : <EyeRegular />}
          </Icon>
        </div>
        {search && (
          <input
            className="search"
            autoFocus
            placeholder="ライン名で検索"
            value={q}
            onChange={(e) => filter(e.target.value)}
          />
        )}
        <div className="line-list scroll">
          {list.map((l) => {
            const off = hidden.includes(l.id)
            return (
              <div
                key={l.id}
                className={
                  'row line ' +
                  (off ? 'muted ' : '') +
                  (selection?.kind === 'group' && selection.id === l.id ? 'selected' : '')
                }
              >
                <button
                  className="grow"
                  onClick={() =>
                    set({
                      selection: { kind: 'group', id: l.id },
                      tool: 'pointer',
                      hidden: hidden.filter((i) => i !== l.id),
                      overlay: true,
                    })
                  }
                >
                  <span className="swatch" style={{ background: l.color }} />
                  <span className="line-name">{l.name}</span>
                  <span className="length">{(m.lengths.get(l.id) || 0).toFixed(1)} m</span>
                </button>
                <Icon
                  label={l.name + (off ? 'を表示' : 'を非表示')}
                  onClick={() => set({ hidden: off ? hidden.filter((i) => i !== l.id) : [...hidden, l.id] })}
                >
                  {off ? <EyeOffRegular /> : <EyeRegular />}
                </Icon>
              </div>
            )
          })}
          {!list.length && (
            <p>
              {q
                ? '一致する名前がありません'
                : '抽出した線はありません。解析設定を調整するか、作図ツールで線を追加してください。'}
            </p>
          )}
        </div>
      </div>
      <div className="section display">
        <div className="row">
          <LayerRegular />
          <b>原図の濃さ</b>
          <span className="grow" />
          <span>{Math.round(opacity * 100)}%</span>
        </div>
        <input
          aria-label="原図の濃さ"
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={opacity}
          onChange={(e) => set({ opacity: +e.target.value })}
        />
        <div className="row">
          <label>
            <input type="checkbox" checked={mono} onChange={() => set({ mono: !mono })} />
            白黒表示
          </label>
          <label>
            <input type="checkbox" checked={markers} onChange={() => set({ markers: !markers })} />
            接続点
          </label>
        </div>
      </div>
    </aside>
  )
}
function Footer() {
  const { doc, method, mode } = useApp(),
    g = doc!.results[method].graph
  const m = useMemo(() => metrics(g), [g])
  return (
    <footer>
      <span>
        <ShieldCheckmarkRegular />
        ローカル処理
      </span>
      <i />
      <span>
        {doc!.width} × {doc!.height} px
      </span>
      <span>{Number(g.scale.toPrecision(5))} m/px</span>
      <span className="grow" />
      <span>
        <BranchRegular />
        {mode === 'compare' && <>平面図 ・ {methods[method][0]}　</>}
        {g.edges.length} 区間
      </span>
      {mode !== 'compare' && (
        <>
          <span>総延長 {m.total.toLocaleString('ja-JP', { maximumFractionDigits: 1 })} m</span>
          <i />
          <span>分岐・交点 {m.forks.length}</span>
          <span>
            <ArrowExitRegular />
            放流口 {m.outlets.length}
          </span>
        </>
      )}
    </footer>
  )
}
function App() {
  const { doc, mode, busy, error, notice, dialog } = useApp()
  const [collapsed, collapse] = useState(false)
  useEffect(() => {
    void load('west.pdf')
    const keys = (e: KeyboardEvent) => {
      if (get().busy) return
      if (e.key === 'Escape') {
        if (get().dialog) set({ dialog: '' })
        else selectTool('pointer')
        return
      }
      if (
        get().dialog ||
        get().mode !== 'plan' ||
        ['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target as Element).tagName)
      )
        return
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault()
        undo(e.shiftKey)
        return
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const key = e.key.toLowerCase()
      if (key === 'delete' || key === 'backspace') removeSelected()
      if (key === 'v' || key === 'h' || key === 'c' || key === 'd' || key === 'b' || key === 'a')
        selectTool(
          ({ v: 'pointer', h: 'hand', c: 'connect', d: 'draw', b: 'box', a: 'follow' } as const)[key],
        )
    }
    const close = (e: BeforeUnloadEvent) => {
      if (get().dirty) {
        e.preventDefault()
        e.returnValue = true
      }
    }
    window.addEventListener('keydown', keys)
    window.addEventListener('beforeunload', close)
    return () => {
      window.removeEventListener('keydown', keys)
      window.removeEventListener('beforeunload', close)
    }
  }, [])
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => set({ notice: '' }), 3500)
      return () => clearTimeout(t)
    }
  }, [notice])
  return (
    <div
      className="app"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault()
        const f = e.dataTransfer.files[0]
        if (f) void load(f)
      }}
    >
      <Header />
      {doc ? (
        <>
          {mode === 'plan' ? (
            <main>
              {collapsed ? (
                <button className="restore pop" title="サイドバーを表示" onClick={() => collapse(false)}>
                  <PanelLeftRegular />
                </button>
              ) : (
                <Sidebar collapse={() => collapse(true)} />
              )}
              <Plan />
            </main>
          ) : mode === 'compare' ? (
            <Compare />
          ) : (
            <React.Suspense fallback={<Spinner />}>
              <Sim />
            </React.Suspense>
          )}
          <Footer />
        </>
      ) : !busy && !dialog ? (
        <div className="modal initial">
          <Open />
        </div>
      ) : null}
      <Dialog />
      {busy && busy !== '編集' && (
        <div className="shade busy">
          <div className="pop">
            <Spinner size="small" />
            {busy}
          </div>
        </div>
      )}
      {(error || notice) && (
        <div role="alert" className={'toast ' + (error ? 'error' : '')}>
          {error || notice}
          <Icon label="通知を閉じる" onClick={() => set({ error: '', notice: '' })}>
            <DismissRegular />
          </Icon>
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(
  <FluentProvider theme={webLightTheme}>
    <App />
  </FluentProvider>,
)
