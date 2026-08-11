# Data sources and attribution

## OpenStreetMap

建物・道路・鉄道・水域のベクターデータにはOpenStreetMap（OSM）を使用します。データはOpen Database License（ODbL）に従い、成果物と表示には **© OpenStreetMap contributors** の帰属表示を残します。データベースとして再配布する場合はODbLの共有条件を確認してください。

## Overpass API

`scripts/fetch_osm.py` は公開Overpass APIへ範囲指定クエリを送ります。無料の共有サービスなので、適切なUser-Agent、最小限のクエリ、再試行時の待機を実装しています。サービス停止時には後で再実行してください。

## 国土地理院 標高タイル

地形には国土地理院「基盤地図情報 数値標高モデル」を元にした地理院標高タイルを使用します。`scripts/fetch_gsi_dem.py` は無料公開のDEM10B PNGタイル（`https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png`、ズーム14）を対象範囲へ切り出し、RGB値を国土地理院の仕様どおり0.01 m単位の標高へ復号します。無効値 `(128, 0, 0)` は欠損として保持します。

- 対象範囲: south 35.2865 / west 139.5650 / north 35.3025 / east 139.5855
- 取得結果: 240×230、標高0.00〜122.81 m、有効46,095、欠損9,105サンプル
- 出力: `data/terrain/gsi_dem.json`
- Blender Z scale: 1.0（メートル実値、誇張なし）
- 出典: 国土地理院「基盤地図情報 数値標高モデル」由来の[地理院タイル](https://maps.gsi.go.jp/development/ichiran.html)
- 技術仕様: [標高タイルの詳細仕様](https://maps.gsi.go.jp/development/demtile.html)
- 利用条件: [国土地理院コンテンツ利用規約](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html)

タイル値は標高モデルから平滑化して算出されており、元の標高点や地図から読み取る値と完全には一致しません。データの精度・更新時期・利用条件は国土地理院の最新情報を確認してください。

## Planned sources

- 逗子市オープンデータ: POI、公共施設、行政公開情報の追加候補です。各データセット固有のライセンスと更新日を記録します。

Google Maps Platform APIは使用しません。Google Street Viewを将来の目視参照に使う場合も、スクレイピングやモデルテクスチャへの埋め込みは行いません。
