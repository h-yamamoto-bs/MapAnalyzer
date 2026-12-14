# REST API v1

Web版とデスクトップ版は共通のFastAPIサーバーを使います。図面を保存するサーバー側のセッションはありません。各リクエストで現在の配管網を渡します。

## ローカルで試す

```sh
export MAPANALYZER_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
python3 src/start.py web --port 8765 --no-open
```

ブラウザからは起動時に表示されたURLを開きます。トークン未指定時は起動ごとに生成されます。別ターミナルでAPIを使うときは、その起動URLの `#token=` より後ろの値を同じ環境変数に設定します。トークンや起動URLは共有しないでください。

```sh
python3 examples/rest_client.py
```

[標準ライブラリだけの実行例](../examples/rest_client.py)が同梱の断線図面を取得し、解析・接続・修正前後の比較・流入点と放流口の設定・SWMM計算まで実行します。作業フォルダの `map-example-output` に差分・入力・報告書と時系列結果を保存します。既存フォルダを上書きしないため、再試行は別フォルダで行ってください。ポート変更時は例のクライアント側で `MAP_PORT` を指定します。

```sh
curl --fail -H "Authorization: Bearer $MAPANALYZER_TOKEN" \
  -F 'file=@examples/west.pdf' \
  -F 'settings={"page":1,"resolution":1800,"threshold":125,"width":3}' \
  http://127.0.0.1:8765/api/v1/analyze > result.json
```

[OpenAPI仕様](openapi.json)は起動中の `/openapi.json` からも取得できます。下表のパスは `/api/v1` を先頭に付けます。healthとOpenAPI以外ではBearer認証が必要です。別オリジンへのCORS許可や外部ネットワークへの公開は既定で行いません。

| メソッド | パス | 内容 |
| --- | --- | --- |
| GET | `/health` | 起動確認 |
| GET | `/examples/{name}` | 同梱図面13種と見本用JSON 2種 |
| GET | `/settings` | 解析設定のJSON Schema |
| POST | `/analyze` | multipartのfileと任意のsettings（JSON文字列） |
| POST | `/guide` | file、settings、排水管と除外線のmarks、任意のpatternsで見本抽出 |
| POST | `/labels` | file、settings、任意のtermで放流口の文字を端末内で検索 |
| POST | `/follow` | file、settings、指定点anchorsで原図に沿った経路を提案 |
| POST | `/inspect` | file、settings、graphを重ねて、配管に沿った原図上の空白を取得 |
| POST | `/compare` | 2つの配管網の中心線の重複長と差分区間を計算 |
| POST | `/edit` | graph、operations、任意のgapLimitをJSONで送る |
| POST | `/simulate` | graphと計算条件から時系列結果を得る |
| POST | `/swmm` | 同じ入力からSWMMのINPテキストを得る |

リクエストにContent-Lengthが必要です。入力図面64 MiB、通常のリクエスト全体66 MiBまでです。主なエラーは認証401、サイズ413、入力・計算条件422です。計算と解析は直列です。外部から直接受け付けるマルチユーザー用サービスとして設計していません。

## 解析

[設定の詳細](settings.schema.json)。ページは1始まり、`roi` は描画後の画素座標で `[左,上,幅,高さ]`、`color` は `#RRGGBB` です。`gap` は画像を縦横に補完する設定です。0でも破線補完・直線検出では各方式による補完があり得ます。`pdf_styles` は最初の解析で返る `pdfStyles` のキーを配列にして渡します。

結果の `image` はPNGデータURLです。`results[recommended].graph` が初期表示の配管網です。各方式はgraph、gaps、taps、処理時間msを返します。`vector` は対象パスがあるPDFでのみ返します。極端に密な線などで特定手法を省いた場合はwarningsを参照します。`outletLabels` は座標のあるPDF文字の候補です。APIが放流口・流入点を勝手に確定することはありません。

`denoise` は既定でtrueです。一部の画像系手法で微小な穴と短い突起を除去します。`pixel` と `vector` には適用しません。`midtones` は白黒の図面に広域の中間濃度の線がある場合、`grating` は側溝の帯状の網目を検出した場合に追加されます。`pdf_styles` を指定すると、その線種のPDFベクター抽出を優先します。

`symbols` は同じ大きさの節点記号とその間を通る直線から作った配管網です。近くの空白を補う場合があり、記号のない交差では管を分離します。記号がない枝や曲がりは欠ける場合があります。単に候補があることは記号の意味が正しいことを保証しません。

長辺を変えるとき、画面は同じPDFページの線幅や距離を換算できます。REST APIは前のリクエストの値を保持しません。必要に応じて `width`、`minimum`、`gap`、`tolerance`、`roi` に倍率を掛け、単位ごとに丸めて指定してください。新しいgraphに設定する `scale` は元のm/pxを倍率で割った値です。

## 見本から抽出

`POST /guide` に元ファイル、解析時の `settings`、`marks` をmultipartで送ります。`marks` は描画後のページ座標で `[{"x":480,"y":366,"pipe":true},{"x":465,"y":42,"pipe":false}]` のようなJSON文字列です。`true` は排水管、`false` は除外したい線です。合計1〜32点で、少なくとも1点は排水管に指定します。すべての点を `roi` の内側に収めてください。

```sh
curl --fail -H "Authorization: Bearer $MAPANALYZER_TOKEN" \
  -F 'file=@examples/repeated.jpg' \
  -F 'marks=<examples/repeated-marks.json' \
  -F 'patterns=true' \
  -F 'settings={"resolution":1800,"color_range":60}' \
  http://127.0.0.1:8765/api/v1/guide > guided-result.json
```

- `patterns` は任意で既定値は `false` です。`true` にする場合は除外線を1点以上指定します。色と線幅が近い場合に、指定した枠や複数区画で共通する設備の輪郭を探します。繰り返しのある配管や近接する設備線を誤認する場合があります。
- `color_range` は見本の色に対する許容幅です。1〜255、既定60。見本抽出では色の種類に応じて内部のLab色空間の距離に換算します。`color`、`threshold` とPDF線種の指定は見本抽出には使いません。`page`、`resolution`、`roi`、`invert`、最小連結範囲や細線化後の形状設定は解析本体と共通です。
- `{graph,gaps,taps,notes,ms}` を返します。`notes` は適用した補正や注意点です。返されたgraphを `/edit`、`/compare`、`/simulate` に渡せます。ほかの候補との順位付けや一致点の表示はブラウザ側で行います。
- `GET /examples/repeated-marks.json` と `GET /examples/grayworks-marks.json` は練習用の4点を取得します。各図面の原寸1,320 × 840 px用です。


## 画像の文字と経路

`/labels` と `/follow` は `/analyze` と同じファイル形式です。元ファイルと、解析時に使ったsettingsをそのまま渡してください。座標は描画後のページの左上を原点とします。どちらの操作も配管網を変更しません。

- `POST /labels` は `{engine,languages,labels,enhanced}` を返します。labelsは `{label,x,y}` の配列で、放流口に関係する語とその位置を含みます。設定のroi内を検索します。候補ゼロの場合はコントラストを補正して再試行し、enhancedがtrueになります。使用可能な文字認識環境がない場合は422です。
- `/labels` で `term` を省略すると画像から「最終放流口」や「OUT1」などの語を検出します。図面固有の表記を探す場合は `term` に40文字以内の検索語を1つ指定します。PDFの文字に部分一致があれば `engine="PDF"`、`languages=[]` で返し、一致しなければOCRを使います。画像では全角・半角などの表記を正規化し、空白を除いた大文字で照合します。正規表現は使えません。
- `POST /follow` は `anchors` にJSON文字列で2〜12個の `[x,y]` を渡します。指定点間の原図の濃さ・線幅・指定色を基に線をたどります。roiの外側も追跡でき、途中の指定点を通ります。返る `points` を確認したら `/edit` に `{"action":"route","points":[[1040,898],[1069,898]],"snap":4}` の形で渡します。
- `length` は折れ線長、`unsupported` は付近に線が見えない長さです。単位はpxです。`blanks` は空白区間のうち長い順に最大500件の `{start,end,pixels}` です。画像縮小を使った場合は `downsampled=true` です。原図との一致度は配管である確率を示しません。

```sh
curl --fail -H "Authorization: Bearer $MAPANALYZER_TOKEN" \
  -F 'file=@examples/break.pdf' -F 'anchors=[[1040,898],[1069,898]]' \
  http://127.0.0.1:8765/api/v1/follow
```

## 接続済みの線を原図と照合

`POST /inspect` に元ファイル、解析に使った `settings`、編集後の `graph` をmultipartで渡します。`graph` はJSONファイル（8 MiBまで）、または小さなJSON文字列です。ファイルを2つ送れるよう、この操作ではリクエスト全体の上限を74 MiBとしています。図面64 MiBの上限は共通です。

```sh
curl --fail -H "Authorization: Bearer $MAPANALYZER_TOKEN" \
  -F 'file=@examples/symbols.jpg' http://127.0.0.1:8765/api/v1/analyze > symbols.json
python3 -c 'import json; a=json.load(open("symbols.json")); print(json.dumps(a["results"]["symbols"]["graph"]))' > network.json
curl --fail -H "Authorization: Bearer $MAPANALYZER_TOKEN" \
  -F 'file=@examples/symbols.jpg' -F 'graph=@network.json;type=application/json' \
  -F 'radius=2' -F 'minimum=7' http://127.0.0.1:8765/api/v1/inspect
```

- `radius` は近くに線があると扱う許容幅（0〜20 px、既定2）、`minimum` は一覧に出す最小空白長（1〜1000 px、既定7）です。1 px以下の間隔で各区間を標本化します。手動で加えた線も含め全区間が対象です。総延長は800万pxまでです。
- `length` は総延長、`unsupported` はインクが見つからない部分の合計です。どちらもpxで、短い空白も集計します。`count` は最小空白長以上の件数、`spans` は長い順に最大200件です。範囲は区間ごとに区切ります。
- `spans` の各要素は `{edge,start,end,pixels,interior}` です。`start` と `end` は図面上の `[x,y]` です。両端から1 px以上離れていれば `interior=true` となり、確認後に `cut` で切り離せます。
- 色指定時は指定色との距離、それ以外は明度と周囲との濃度差を使います。文字・壁・記号もインクとして数えます。破線、かすれ、文字の重なりを確認してから編集してください。


## 図面間の比較

`POST /compare` に `{"left": 配管網A, "right": 配管網B, "tolerance": 3}` をJSONで送ります。配管網は下のgraphと同じ構造です。2つの配管網を同じページの同じ画素座標に合わせておきます。`tolerance` は0.1〜30 px、既定3 pxです。

両方向を別々に測ります。各側の `total` は区間の総延長、`matched` は他方のいずれかの線分から許容距離内にある長さです。丸い端を含む線分周りの領域でクリップし、複数の領域の重なりは1回数えます。`runs` は範囲外の区間を長い順に最大2,000件の `{edge,x,y,to_x,to_y,length}` で示し、残り件数は `omitted` です。すべてpx単位です。交差点の接続関係・閉塞・管径・色は比較しません。

## 編集

IDは表示上の番号から1を引いた整数です。削除後は連番とは限りません。配管網はnodes、edges、groups、scale（m/px）から成ります。ノードのx,yは左上原点の画素座標、elevationは管底高m、inflowは個別流入量L/sです。区間のa,bは端点ID、groupはラインID、diameterは内径mmです。

```json
{
  "graph": {
    "nodes": [{"id":0,"x":10,"y":50},{"id":1,"x":330,"y":50}],
    "edges": [{"id":0,"a":0,"b":1,"group":0}],
    "groups": [{"id":0,"name":"幹線","color":"#1469e8"}],
    "scale":0.1
  },
  "operations": [{"action":"inlet","id":0},{"action":"outlet","id":1}],
  "gapLimit":45
}
```

1回最大100操作です。処理結果は `{graph,gaps,taps}` で返ります。空のoperationsで妥当性確認と断線候補の再計算ができます。gapLimitは候補の直線距離の上限で1〜500 pxです。gapsは向き合う端点、tapsは管の途中へ延長できる端点です。各最大200件です。createsCycleがtrueなら開通中の別経路があります。表示するだけで自動接続はしません。密集した図面では探索を途中で打ち切る場合があります。複数のbridgeを一度に送るときは端点が重複しないようにします。単独では閉路を作らない組も同時に適用すると閉路になる場合があります。

| action | 主な追加項目と動作 |
| --- | --- |
| new / move | x,y。moveはidで対象点を指定 |
| connect | 起点id、終点otherまたは新しい点のx,y、任意のgroup。otherが−1なら直前に作った最大IDの点 |
| split | 区間idとx,y。区間へ垂直に投影して分割 |
| cut | 区間idとx,y、to_x,to_y。区間内の2点の間だけ取り除き、両側のライン、内径と閉塞状態を維持。各点は両端から1 px以上内側、互いに1 px以上離す |
| ignoreRepair | 点idについて断線とＴ字延長の候補からの除外を切り替える。明示的な手動接続は可能 |
| extend | 端点idから区間otherをＴ字に分割して延長し、元の両側の管径と所属を維持 |
| insert | x,yからto_x,to_yまでを追加。両端をsnap以内の点や区間に接続。任意のgroup、diameter、closed |
| route | pointsに2〜512点の折れ線。両端をsnap以内で接続。中間点は新規。任意のgroup、diameter |
| batch | idsに区間IDの配列。modeのassignでgroup・diameter・closedを変更。newGroupで別ラインにまとめる。deleteで削除、keepで指定区間だけ残す |
| bridge | 端点id,other。角の延長交点が得られれば補い、両側を同じラインにまとめる |
| merge / cross | id,otherの点を統合、またはidの四方向交点を分離 |
| trace / isolate | 2点id,otherの最短開通経路を別ラインに変更、または点idと同じ構造上の網だけを残す |
| inlet / outlet | 点idの指定を切り替える。一方を指定すればもう一方は解除 |
| elevation / inflow | 点idに同名の値を指定。nullで既定値へ戻す |
| edge / diameters | 区間idのdiameter,closed,groupを変更、またはラインidにdiameterを一括適用 |
| line / joinGroup | ラインidのname,colorを変更、またはidの全区間をotherに統合 |
| scale | scaleにm/pxを指定 |
| delete / deleteNode / eraseGroup | 区間、点と接続区間、ライン全体をidで削除 |

insertとrouteのsnapは0〜30 px、APIの既定3 pxです。点との接続を優先し、同じ距離に候補が複数あればエラーにします。経路の中間の交差は自動では結びません。

## シミュレーション

編集結果のgraphを `{"graph": …, "rate":12, "supply":180, "duration":600, "slope":0.5, "roughness":0.013, "depth":2, "surface":2, "routingStep":0.25}` に入れて送ります。単位は順にL/s、秒、秒、%、Manningのn、m、m²、秒です。最大計算刻みroutingStepは0.05〜1秒です。前提は[操作ガイド](GUIDE.md)に記載しています。

- framesのtは経過秒。flowsはL/s、depthsはm。いずれもlinksと同じ並びです。linksの各要素は `[区間ID,基準始点ID,基準終点ID]` で、負の流量は逆向きです。conduitIdsは対応するSWMM管IDです。描画上の分割点を統合した区間では値を共有します。
- dischargeはoutlets順の各放流口への流入量L/s、floodは溢水量合計L/sです。errorはSWMMの連続性誤差（%）。excludedは対象外の点数、assumedは仮定した管底高の点数です。
- フレームごとのnodeDepthsはjunctions順の節点水深m、floodByNodeは溢水中の節点IDからL/sへの対応です。JSONオブジェクトのIDは文字列です。
- balanceは初期貯留initialM3、流入inflowM3、放流outflowM3、溢水floodM3、その他の損失otherLossM3、最終貯留finalM3、収支差residualM3（いずれもm³）と、初期貯留＋流入に対する差の割合relativePercent（%、分母が0ならnull）を返します。
- outfallPeaksはoutlets順の個別ピークL/s、nodeStatsは節点ごとのid、maxDepth（m）、maxFlood（L/s）、floodM3（m³）、nonConverged（未収束の回数）です。内部計算での最大値は記録フレームから求めた最大値と異なる場合があります。reportはSWMM計算報告書、localErrorsは報告書に記載された主な節点の誤差（%）です。
- 計算は60〜7,200秒、最大1,500区間かつ区間数×計算秒数が150万以下、実行上限は50秒です。自動生成したINPだけを子プロセスに渡します。任意の外部INPは受け付けません。
