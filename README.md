# Zushi Digital Twin

JR逗子駅から逗子海岸までの回廊を対象に、無料・オープンデータだけでBlenderへ現実の地理を取り込むためのアルファ・パイプラインです。OSMの建物、道路、鉄道、水域と、国土地理院DEMによる実標高の地形を編集可能なBlenderオブジェクトとして生成します。

## Setup and commands

Python 3.10以降とBlender 4.5 LTSを用意してください。追加のPythonパッケージは不要です。

```bash
cd zushi-digital-twin
python3 scripts/fetch_osm.py
python3 scripts/validate_geojson.py
python3 scripts/fetch_gsi_dem.py
blender --python blender/import_city.py
blender --python blender/import_terrain.py
```

Blender GUIでは **Scripting** ワークスペースで `blender/import_city.py`、続いて `blender/import_terrain.py` を実行しても同じです。都市インポータはシーンを初期化するため、必ず地形を後から読み込んでください。GeoJSONやDEMがない場合は、対応するfetchコマンドを先に成功させてください。

`fetch_gsi_dem.py` は指定範囲（south 35.2865, west 139.5650, north 35.3025, east 139.5855）の地理院標高タイル（DEM10B、ズーム14）を取得し、`data/terrain/gsi_dem.json` に切り出します。標高はメートルの実値で、`z_scale=1.0`（Z誇張なし）です。取得時とBlender読み込み時の両方で標高min/maxを表示します。再取得にはネットワーク接続が必要です。

## Current limitations

- OSMのwayを対象にした初期実装です。複雑なrelation、建物の穴は未対応です。
- 緯度経度は逗子駅近傍を原点とする局所メートル近似へ変換します。都市スケールのレビューには十分ですが、測量用ではありません。
- 水域は閉じたwayを面、coastline・waterwayをカーブとして読み込みます。
- 地形の海域など、DEMが無効値のセルにはメッシュ面を作りません。建物・道路・鉄道は現在一律Z=0で、地形表面への追従は今後の課題です。

## Next milestones

1. 建物・道路・鉄道を地形表面へ追従させる。
2. 逗子市オープンデータのPOI・公共施設情報をレイヤー化する。
3. 写真参照を手動レビュー用メタデータとして追加し、動的データへ拡張する。

## Attribution

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL). Terrain elevation data: 国土地理院「基盤地図情報 数値標高モデル」derived GSI Tiles. See [DATA_SOURCES.md](docs/DATA_SOURCES.md).
