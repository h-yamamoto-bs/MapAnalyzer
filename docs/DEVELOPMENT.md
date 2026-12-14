# 開発と配布

## 構成

- `src/mapanalyzer/vision.py` がPDFからの線抽出、描画、画像処理、細線化、グラフ化、初期手法選択を担当します。PDFiumへのアクセスは直列化しています。
- `tones.py` は用紙の明るさのむらを推定し、白黒画像で中間濃度の連結線を探します。`guide.py` は見本点から色・線幅を照合します。追加指定時は同じ大きさの矩形区画を中央で位置合わせし、3区画以上で65%以上に共通する線を除去候補にします。除外線が載る矩形枠も対象です。処理はリクエスト内で完結します。
- `symbols.py` は黒丸や白抜きなどの節点記号を距離変換と輪郭から見つけ、記号間にある直線を検査します。96か所の断面で位置を推定し、太い矢印や外れ値を省いて直線を当てはめます。記号のない交差は別系統として保持します。
- `inspection.py` は `follow.py` と同じ基準で原図上のインクを検出します。全配管を原図と照合して最長200件の空白位置を返します。編集操作 `cut` で指定した区間の途中を切り離せます。
- `network.py` が表示グループ、データ検査、編集、断線候補を扱います。連続ピクセルの追跡では上下左右と斜めの近傍を調べ、直交経路がある場合の余分な斜辺を除きます。分岐画素の塊をまとめ、単純な閉路も辿ります。
- `compare.py` は中心線に沿って他方と一致する区間を幾何的に計算します。`follow.py` はOpenCVのIntelligent Scissorsに線の中心を優先するコストを与え、指定した点の間をたどります。
- `ocr.py` は任意の文字検索を担当します。`apple_text.py` はMacのVisionを専用プロセスから呼びます。ほかのOSではインストール済みのTesseractを使います。検索結果は放流口に関係する語と位置に絞ります。
- `hydraulic.py` は計算用モデルとINPを作ります。`worker.py` で計算ごとにSWMMを別プロセスで起動します。通常終了時に作業用の一時ディレクトリは削除します。
- `api.py` と `schemas.py` がREST APIです。`web/` は同梱のビルド済みフロントエンドです。`desktop.py` のみがネイティブウィンドウと保存ダイアログを提供します。
- `src/ui/src` にReactの画面があります。2DはSVG、3DはThree.js、状態管理はZustandです。ブラウザ版はFile APIとダウンロードを使用します。

## Python

macOSでPython 3.11.2とNode.js 25.9を使って確認しました。初回起動用の環境と開発用の環境は別です。以下はリポジトリ直下からの例です。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip 'setuptools>=84.1.0'
.venv/bin/python -m pip install -r src/requirements-dev.txt
.venv/bin/python -m pytest -q
python3 src/start.py web --check
```

デスクトップ用に `src/requirements-desktop.txt` を追加でインストールできます。Web専用版には含まれません。`src/start.py` は `.venv/map-web-<Python識別子>` と `.venv/map-app-<Python識別子>` を作り、依存ファイルが変わった場合に環境を更新します。手動でインストール済みの環境からは、src内で `python -m mapanalyzer web` を実行できます。

## UI

```sh
cd src/ui
npm ci
npm run build
npx playwright install chromium
npm test
node licenses.mjs
```

ビルドにはVite 7対応のNode.jsが必要です。Playwrightは専用のサーバーを127.0.0.1の18768番で起動し、既定でリポジトリ直下の開発用仮想環境を参照します。`MAP_PYTHON` にPython実行ファイルの絶対パスも指定できます。

開発サーバーはPython側を `python3 src/start.py web --port 8765 --no-open` で起動し、別ターミナルで `src/ui` から `npm run dev` します。ViteのローカルURLの末尾にPythonの起動URLと同じ `#token=...` を付けます。画像や動画は外部URLから読み込みません。

## 確認内容

- Pythonテストは解析、閉路、平行線、1 pxの断線、ページ・色・範囲選択、グラフ編集、SWMM計算、APIの一連の処理と入力エラーを確認します。
- Chromiumの操作テストは手法比較、同期拡大、作図、交差分離、断線修正、保存・再読込、PNG・INP出力、3D表示・数値照会などを確認します。
- macOSのネイティブウィンドウで平面図、3Dキャンバス、SWMMの再生、保存処理を確認しました。保存先を選ぶOSダイアログは自動試験時に一時パスに置き換えています。
- WindowsではGitHub ActionsのPython 3.11 x64環境でバックエンドのテストとデスクトップ版・Web版の起動前チェックを確認しました。Windows実機でのWebView2、ダイアログ、GPU、企業のネットワーク設定下での導入は未検証です。
- `npm audit` と開発・実行環境の `pip-audit` を用いました。監査時点のパッケージに対する照合であり、将来の依存解決や同梱されたネイティブコードの安全性を保証しません。

### 検証の再実行

APIを変更したら `PYTHONPATH=src .venv/bin/python src/evalkit/specs.py` でOpenAPIと設定スキーマを出力します。テストで配布仕様と実行中の応答を比較します。

[GitHub Actions](https://github.com/h-yamamoto-bs/MapAnalyzer/actions/workflows/verify.yml)でPythonテストをLinux・Windows・macOSで、Chromium操作テストをLinuxで実行します。Web専用版のZIPではワークフローとデスクトップ用ファイルを外します。Macの画像OCRのブラウザ試験はMac上で実行します。画像処理の比較は[精度検証](EVALUATION.md)の手順で再実行できます。

## 配布

UIを変更したら再ビルドして `src/mapanalyzer/web/` も更新します。Gitで追跡するファイルを確認してから `python3 src/package.py` を実行します。ZIPは `dist/` に生成し、各ファイルのSHA-256を表示します。Web専用版にはネイティブ用の2ファイルを含めず、既定でWebモードを起動します。

図面やプロジェクトには機密情報が含まれ得ます。実図面はリポジトリの外に置いてください。Web版のサーバーはローカル単一利用者向けです。共有サーバーへの展開には、利用者ごとの認証、通信の保護、実行資源とファイルの分離などを別途設計してください。
