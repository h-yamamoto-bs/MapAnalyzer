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

[標準ライブラリだけの実行例](../examples/rest_client.py)が同梱の断線図面を取得し、解析・接続・流入点と放流口の設定・SWMM計算まで実行します。作業フォルダの `map-example-output` に入力と時系列結果を保存します。既存フォルダを上書きしないため、再試行は別フォルダで行ってください。ポート変更時は例のクライアント側で `MAP_PORT` を指定します。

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
| GET | `/examples/{name}` | 同梱のサンプル8種のみ |
| GET | `/settings` | 解析設定のJSON Schema |
| POST | `/analyze` | multipartのfileと任意のsettings（JSON文字列） |
| POST | `/edit` | graph、operations、任意のgapLimitをJSONで送る |
| POST | `/simulate` | graphと計算条件から時系列結果を得る |
| POST | `/swmm` | 同じ入力からSWMMのINPテキストを得る |

リクエストにContent-Lengthが必要です。入力図面64 MiB、通常のリクエスト全体66 MiBまでです。主なエラーは認証401、サイズ413、入力・計算条件422です。計算と解析は直列です。外部から直接受け付けるマルチユーザー用サービスとして設計していません。

## 解析

[設定の詳細](settings.schema.json)。ページは1始まり、`roi` は描画後の画素座標で `[左,上,幅,高さ]`、`color` は `#RRGGBB` です。`gap` は画像を縦横に補完する設定です。0でも破線補完・直線検出では各方式による補完があり得ます。`pdf_styles` は最初の解析で返る `pdfStyles` のキーを配列にして渡します。

結果の `image` はPNGデータURLです。`results[recommended].graph` が初期表示の配管網です。各方式はgraph、gaps、処理時間msを返します。`vector` は対象パスがあるPDFでのみ返します。極端に密な線などで特定手法を省いた場合はwarningsを参照します。`outletLabels` は座標のあるPDF文字の候補です。APIが放流口・流入点を勝手に確定することはありません。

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

1回最大100操作です。処理結果は `{graph,gaps}` で返ります。空のoperationsで妥当性確認と断線候補の再計算ができます。gapLimitは候補の直線距離の上限で1〜500 pxです。候補は最大200件。表示するだけで自動接続はしません。

| action | 主な追加項目と動作 |
| --- | --- |
| new / move | x,y。moveはidで対象点を指定 |
| connect | 起点id、終点otherまたは新しい点のx,y、任意のgroup。otherが−1なら直前に作った最大IDの点 |
| split | 区間idとx,y。区間へ垂直に投影して分割 |
| bridge | 端点id,other。角の延長交点が得られれば補い、両側を同じラインにまとめる |
| merge / cross | id,otherの点を統合、またはidの四方向交点を分離 |
| trace / isolate | 2点id,otherの最短開通経路を別ラインに変更、または点idと同じ構造上の網だけを残す |
| inlet / outlet | 点idの指定を切り替える。一方を指定すればもう一方は解除 |
| elevation / inflow | 点idに同名の値を指定。nullで既定値へ戻す |
| edge / diameters | 区間idのdiameter,closed,groupを変更、またはラインidにdiameterを一括適用 |
| line / joinGroup | ラインidのname,colorを変更、またはidの全区間をotherに統合 |
| scale | scaleにm/pxを指定 |
| delete / deleteNode / eraseGroup | 区間、点と接続区間、ライン全体をidで削除 |

## シミュレーション

編集結果のgraphを `{"graph": …, "rate":12, "supply":180, "duration":600, "slope":0.5, "roughness":0.013, "depth":2, "surface":2}` に入れて送ります。単位は順にL/s、秒、秒、%、Manningのn、m、m²です。前提は[操作ガイド](GUIDE.md)に記載しています。

- framesのtは経過秒。flowsはL/s、depthsはm。いずれもlinksと同じ並びです。linksの各要素は `[区間ID,基準始点ID,基準終点ID]` で、負の流量は逆向きです。conduitIdsは対応するSWMM管IDです。描画上の分割点を統合した区間では値を共有します。
- dischargeはoutlets順の各放流口への流入量L/s、floodは溢水量合計L/sです。errorはSWMMの連続性誤差（%）。excludedは対象外の点数、assumedは仮定した管底高の点数です。
- 計算は60〜7,200秒、最大1,500区間かつ区間数×計算秒数が150万以下、実行上限は50秒です。自動生成したINPだけを子プロセスに渡します。任意の外部INPは受け付けません。
