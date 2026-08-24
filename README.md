# Zushi Digital Twin

JR逗子駅から逗子海岸までの回廊を対象に、無料・オープンデータだけでBlenderへ現実の地理を取り込むためのアルファ・パイプラインです。OSMの建物、道路、鉄道、水域と、国土地理院DEMによる実標高の地形を編集可能なBlenderオブジェクトとして生成します。

## Setup and commands

Python 3.10以降とBlender 4.5 LTSを用意してください。追加のPythonパッケージは不要です。

```bash
cd zushi-digital-twin
python3 scripts/fetch_osm.py
python3 scripts/validate_geojson.py
python3 scripts/fetch_gsi_dem.py
blender --background --python blender/build_scene.py
python3 scripts/audit_open_imagery.py
python3 scripts/generate_field_capture_mission.py
```

`build_scene.py` は地形、建物、道路、鉄道、水域を一度に生成し、`output/zushi_digital_twin.blend` へ保存します。Blender GUIでは **Scripting** ワークスペースで同ファイルを開き、**Run Script** を実行しても同じです。GeoJSONやDEMがない場合は、対応するfetchコマンドを先に成功させてください。個別確認用に `import_city.py` と `import_terrain.py` も単独実行できます。

### Lightweight preview

完成済みMASTERを変更せず、逗子駅から逗子海岸までの主動線の左右200 mだけを軽量なWorkbenchシーンへ変換できます。

```bash
blender --background --python blender/build_preview.py
blender --background output/zushi_preview.blend --render-anim
```

最初のコマンドは、建物をマテリアル単位で結合し、道路・鉄道・水域を回廊内へ切り詰めて統合し、DEMを縦横2点おき（元頂点数の1/4以下）に間引きます。出力は `output/zushi_preview.blend`、計測値は `output/zushi_preview_report.json` です。2つ目のコマンドは640x360、12 fps、10秒のWorkbenchカメラアニメーションを `output/zushi_preview.mp4` へ書き出します。生成と動画出力を一度に行う場合は `blender --background --python blender/build_preview.py -- --render` も使えます。

### Visual enrichment v1

軽量previewへ、写真テクスチャを使わない用途別建物色、屋根色、歩道・路肩、砂浜・水面、看板プレースホルダ、電柱・電線、信号、標識、ガードレール、植栽、海岸入口設備を追加できます。

```bash
blender --background --python blender/build_enriched_preview.py
blender --background output/zushi_preview_enriched.blend --render-anim
```

出力は `output/zushi_preview_enriched.blend` と `output/zushi_preview_enriched.mp4`（Workbench、960x540、12 fps、12秒）です。要素数とCP01〜CP10の重点改善一覧は `output/zushi_preview_enriched_report.json` に保存します。自動付与の根拠、表現上の限界、現地撮影後の更新方針は [VISUAL_ENRICHMENT_PLAN.md](docs/VISUAL_ENRICHMENT_PLAN.md) を参照してください。Google Street Viewは照会・取得・保存・転載・テクスチャ利用を行いません。

`fetch_gsi_dem.py` は指定範囲（south 35.2865, west 139.5650, north 35.3025, east 139.5855）の地理院標高タイル（DEM10B、ズーム14）を取得し、`data/terrain/gsi_dem.json` に切り出します。標高はメートルの実値で、`z_scale=1.0`（Z誇張なし）です。取得時とBlender読み込み時の両方で標高min/maxを表示します。再取得にはネットワーク接続が必要です。

### Visual enrichment v1

軽量プレビューを入力に、CP01〜CP10の主動線へ低ポリゴンの景観要素を追加できます。

```bash
blender --background --python blender/build_enriched_preview.py
blender --background output/zushi_preview_enriched.blend --render-anim
```

生成と動画出力を一度に行う場合は `blender --background --python blender/build_enriched_preview.py -- --render` を実行します。成果物は `output/zushi_preview_enriched.blend` と `output/zushi_preview_enriched.mp4`、シーン統計は `output/zushi_preview_enriched_report.json` です。

建物は駅・公共、商業、住宅、海岸の4用途と屋根を色分けし、主動線にはアスファルト、歩道、路肩、砂浜、水面を別マテリアルで配置します。電柱・電線、信号、標識、ガードレール、街路樹・海岸植栽、簡易ファサードも低ポリゴン形状で補います。写真テクスチャやStreet View画像は取得・埋め込みせず、Workbenchの960x540・12 fpsレンダーにより軽量なレビュー用途を維持します。

`blender/geo_utils.py` はOSMとDEMで共通の局所メートル座標変換と、DEMグリッドの双線形標高補間を提供します。建物はフットプリント頂点と重心の標高中央値を水平な地盤面として上向きにextrudeします。道路と鉄道は最大10 m間隔へ細分化して各点のDEM標高へ追従し、地形とのちらつき・埋没を避けるため道路は0.08 m、鉄道は0.12 mだけ上げます。海岸水域は0 m基準、内陸水域と河川は局所DEM標高に0.03 mを加えます。

## Open imagery audit

`scripts/audit_open_imagery.py` は `capture_points.geojson` のCP01〜CP14から100 m圏を調べ、KartaViewとWikimedia Commonsの公開メタデータを `data/imagery/open_imagery_index.json` に保存します。Mapillaryは`MAPILLARY_ACCESS_TOKEN`が明示的に与えられた場合だけ照会し、トークン取得や登録は自動で行いません。画像ファイルは保存しません。地点ごとのA/B/C判定、判別可能属性、現地撮影の残課題、ライセンス運用は [OPEN_IMAGERY_AUDIT.md](docs/OPEN_IMAGERY_AUDIT.md) を参照してください。

## Field capture mission

`scripts/generate_field_capture_mission.py` はオープン画像監査を読み、C判定10地点を主対象、B判定4地点を不足要素だけの差分補完として、GeoJSONとCSVチェックリストを生成します。スマホで使う最短順、撮影量・方向、雨天判断、保存構成、地点修正方法は [FIELD_CAPTURE_MISSION.md](docs/FIELD_CAPTURE_MISSION.md) を参照してください。

## Current limitations

- OSMのwayを対象にした初期実装です。複雑なrelation、建物の穴は未対応です。
- 緯度経度は逗子駅近傍を原点とする局所メートル近似へ変換します。都市スケールのレビューには十分ですが、測量用ではありません。
- 水域は閉じたwayを面、coastline・waterwayをカーブとして読み込みます。
- 地形の海域など、DEMが無効値のセルにはメッシュ面を作りません。DEM欠損点の道路・鉄道・河川は0 mをフォールバック値にします。
- 建物は剛体の水平基礎として代表地盤高を使うため、大きな斜面上のフットプリントでは一部が浮く・埋まる可能性があります。

## Next milestones

1. 橋・トンネル・大規模建物の個別高さ処理を追加する。
2. 逗子市オープンデータのPOI・公共施設情報をレイヤー化する。
3. 写真参照を手動レビュー用メタデータとして追加し、動的データへ拡張する。

## Attribution

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL). Terrain elevation data: 国土地理院「基盤地図情報 数値標高モデル」derived GSI Tiles. See [DATA_SOURCES.md](docs/DATA_SOURCES.md).
