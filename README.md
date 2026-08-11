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
python3 scripts/generate_capture_points.py
```

`build_scene.py` は地形、建物、道路、鉄道、水域を一度に生成し、`output/zushi_digital_twin.blend` へ保存します。Blender GUIでは **Scripting** ワークスペースで同ファイルを開き、**Run Script** を実行しても同じです。GeoJSONやDEMがない場合は、対応するfetchコマンドを先に成功させてください。個別確認用に `import_city.py` と `import_terrain.py` も単独実行できます。

`fetch_gsi_dem.py` は指定範囲（south 35.2865, west 139.5650, north 35.3025, east 139.5855）の地理院標高タイル（DEM10B、ズーム14）を取得し、`data/terrain/gsi_dem.json` に切り出します。標高はメートルの実値で、`z_scale=1.0`（Z誇張なし）です。取得時とBlender読み込み時の両方で標高min/maxを表示します。再取得にはネットワーク接続が必要です。

`blender/geo_utils.py` はOSMとDEMで共通の局所メートル座標変換と、DEMグリッドの双線形標高補間を提供します。建物はフットプリント頂点と重心の標高中央値を水平な地盤面として上向きにextrudeします。道路と鉄道は最大10 m間隔へ細分化して各点のDEM標高へ追従し、地形とのちらつき・埋没を避けるため道路は0.08 m、鉄道は0.12 mだけ上げます。海岸水域は0 m基準、内陸水域と河川は局所DEM標高に0.03 mを加えます。

## Field capture plan

`scripts/generate_capture_points.py` は既存のOSM道路・建物とGSI DEMを使い、必須景観カテゴリの探索アンカーを道路へスナップして `data/geojson/capture_points.geojson` を生成します。現地で迷わず撮影するための順路、優先順位、スマホ設定、地点別の向きと確認項目は [FIELD_CAPTURE_PLAN.md](docs/FIELD_CAPTURE_PLAN.md) を参照してください。

## Current limitations

- OSMのwayを対象にした初期実装です。複雑なrelation、建物の穴は未対応です。
- 緯度経度は逗子駅近傍を原点とする局所メートル近似へ変換します。都市スケールのレビューには十分ですが、測量用ではありません。
- 水域は閉じたwayを面、coastline・waterwayをカーブとして読み込みます。
- 地形の海域など、DEMが無効値のセルにはメッシュ面を作りません。DEM欠損点の道路・鉄道・河川は0 mをフォールバック値にします。
- 建物は剛体の水平基礎として代表地盤高を使うため、大きな斜面上のフットプリントでは一部が浮く・埋まる可能性があります。

## Next milestones

1. 橋・トンネル・大規模建物の個別高さ処理を追加する。
2. 現地撮影素材をCP番号で整理し、建物・道路オブジェクトへ参照リンクを追加する。
3. 逗子市オープンデータのPOI・公共施設情報をレイヤー化する。

## Attribution

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL). Terrain elevation data: 国土地理院「基盤地図情報 数値標高モデル」derived GSI Tiles. See [DATA_SOURCES.md](docs/DATA_SOURCES.md).
