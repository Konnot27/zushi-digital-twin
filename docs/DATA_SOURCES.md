# Data sources and attribution

## OpenStreetMap

建物・道路・鉄道・水域のベクターデータにはOpenStreetMap（OSM）を使用します。データはOpen Database License（ODbL）に従い、成果物と表示には **© OpenStreetMap contributors** の帰属表示を残します。データベースとして再配布する場合はODbLの共有条件を確認してください。

## Overpass API

`scripts/fetch_osm.py` は公開Overpass APIへ範囲指定クエリを送ります。無料の共有サービスなので、適切なUser-Agent、最小限のクエリ、再試行時の待機を実装しています。サービス停止時には後で再実行してください。

## Planned sources

- 国土地理院（GSI）: 標高・基盤地図情報を取得し、次段階で地形へ利用する予定です。利用規約・出典表示をデータ取得時に確認します。
- 逗子市オープンデータ: POI、公共施設、行政公開情報の追加候補です。各データセット固有のライセンスと更新日を記録します。

Google Maps Platform APIは使用しません。Google Street Viewを将来の目視参照に使う場合も、スクレイピングやモデルテクスチャへの埋め込みは行いません。
