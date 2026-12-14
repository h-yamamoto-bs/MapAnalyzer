# MapAnalyzer

工場の排水図面から配管網を抽出し、原図を見ながら接続を直して、流れを3Dで確認するローカルアプリです。PDF・PNG・JPEG・TIFF・BMP・WebPに対応します。

[操作ガイド](docs/GUIDE.md) ・ [精度検証](docs/EVALUATION.md) ・ [REST API](docs/API.md) ・ [開発と配布](docs/DEVELOPMENT.md)

![白黒の架空工場平面図に、色分けした排水管、流入点、放流口を重ねた画面](docs/preview/plan.png)

## 起動

[配布ファイル](https://github.com/h-yamamoto-bs/MapAnalyzer/releases/latest)から用途に合わせてZIPを選び、全体を展開します。Python 3.11の64ビット版を推奨します。画面はビルド済みです。

| 環境 | デスクトップとWebの両対応版 | Web専用版 |
| --- | --- | --- |
| macOS | `MapAnalyzer.command` を開く | 同じファイルを開くとブラウザで起動 |
| Windows | `MapAnalyzer.bat` を開く | 同じファイルを開くとブラウザで起動 |
| ターミナル | `python3 src/start.py app` | `python3 src/start.py web` |

両対応版でも `python3 src/start.py web` でpywebviewを入れずに起動できます。Windowsでは `python3` の代わりに `py -3` を使えます。macOSで実行権限がない場合は展開先で `sh MapAnalyzer.command` を実行してください。

初回はPythonパッケージを取得するためにネット接続が必要です。実行時は図面をPC内で処理し、外部AIやクラウドへの送信はありません。ブラウザ版も同じPC上のPythonサーバーに接続します。3DにはWebGL 2が必要です。Windowsのデスクトップ版ではEdge WebView2ランタイムを使用します。

## 最初に試す操作

1. 起動すると架空の「西工場 排水系統図」が開きます。「手法比較」から「2 枚を同期比較」を選び、PDFベクターと連続ピクセルの違いを確認します。
2. 「平面図」に戻り、「図面を開く」から「断線のある幹線」を選びます。「接続チェック」で候補を確認し、点検した2点を接続します。
3. 「3D シミュレーション」で計算を実行します。管を選んで流向・流量・水深を読み、時間スライダーで放流の開始とピークを確認します。
4. 「保存・書き出し」で元図面と編集結果をプロジェクトに保存します。原図と配管を重ねたPNG、区間CSV、配管網JSON、SWMM入力ファイル、時系列結果も出力できます。

![同じ箇所を拡大した2方式の比較。右側の連続ピクセル方式には建物の輪郭も含まれる](docs/preview/pair.png)

![3Dの配管網とSWMMの放流量グラフ。選択区間の流量と水深を表示](docs/preview/simulation.png)

## 精度と適用範囲

最大10手法を比較できます。評価用の合成JPEG 60枚で、初期選択結果の中心線F1は平均 **96.14%**（許容幅3 px）、分岐・交点F1は **80.74%**、端点間の到達率は **87.62%** でした。網の数と閉路数が両方一致したのは18枚です。[条件別の結果と失敗例](docs/EVALUATION.md)を参照してください。

実工場の図面と流量実測値は使っていません。壁と同じ色・太さの管、立体交差、実際の流向は図面だけでは確定できません。初期値や自動推定を使った計算は仮説の比較用です。縮尺、管底高、管径、接続、流入条件を確認し、実施設に用いる前に専門家による照合・校正を行ってください。

## 構成

Python、OpenCV、PDFium、FastAPI、EPA SWMM、React、TypeScript、Fluent UI、Zustand、Three.js。デスクトップ用ウィンドウは任意の追加機能です。Web専用版では `src/mapanalyzer/desktop.py` と `src/requirements-desktop.txt` を除外しています。

このリポジトリの独自コードに対する利用許諾ライセンスは未設定です。依存部品の表示は[サードパーティーについて](docs/THIRD_PARTY.md)にまとめています。
