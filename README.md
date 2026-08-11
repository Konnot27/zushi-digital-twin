# Zushi Digital Twin

JR逗子駅から逗子海岸までの回廊を対象に、無料・オープンデータだけでBlenderへ現実の地理を取り込むための最初のアルファ・パイプラインです。OSMの建物、道路、鉄道、水域を、編集可能なBlenderオブジェクトとして生成します。

## Setup and commands

Python 3.10以降とBlender 4.5 LTSを用意してください。追加のPythonパッケージは不要です。

```bash
cd zushi-digital-twin
python3 scripts/fetch_osm.py
python3 scripts/validate_geojson.py
blender --python blender/import_city.py
```

Blender GUIでは **Scripting** ワークスペースで `blender/import_city.py` を開き、**Run Script** を実行しても同じです。GeoJSONがない場合は、先にfetchコマンドを成功させてください。

## Current limitations

- OSMのwayを対象にした初期実装です。複雑なrelation、建物の穴、地形・標高は未対応です。
- 緯度経度は逗子駅近傍を原点とする局所メートル近似へ変換します。都市スケールのレビューには十分ですが、測量用ではありません。
- 水域は閉じたwayを面、coastline・waterwayをカーブとして読み込みます。

## Next milestones

1. GSI標高データを取得し、地形メッシュを追加する。
2. 逗子市オープンデータのPOI・公共施設情報をレイヤー化する。
3. 写真参照を手動レビュー用メタデータとして追加し、動的データへ拡張する。

## Attribution

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL). See [DATA_SOURCES.md](docs/DATA_SOURCES.md).
