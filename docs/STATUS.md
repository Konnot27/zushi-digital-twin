# Status

## DONE

- OSM→GeoJSON取得スクリプト（建物・道路・鉄道・水域）
- 標準ライブラリだけを使うGeoJSON検証
- Blenderの編集可能な建物・道路・鉄道・水域インポータ
- ローカルメートル座標、地面、太陽、カメラの基本シーン
- 国土地理院DEM10B標高タイルの取得・切り出し（240×230サンプル）
- OSMレイヤと同じ局所メートルXY座標での地形メッシュ生成
- 実標高Z、誇張なし（Z scale 1.0）
- 取得データの標高範囲確認: 0.00 m〜122.81 m（有効46,095、欠損9,105サンプル）

## IN PROGRESS

- Overpass APIからの初回実データ取得
- 取得済みGeoJSONを使ったBlenderシーン確認
- Blender実行環境での地形読み込み確認

## NEXT

- 建物・道路・鉄道の地形表面への追従
- 逗子市オープンデータによるPOIレイヤー
- relation・複雑なポリゴン・詳細な道路幅の改善

## Validation notes

- `scripts/fetch_gsi_dem.py` によるネットワーク取得は成功。
- `python3 -m py_compile` による対象Pythonファイルの構文チェックは成功。初回はmacOSシステムPythonの既定pycache先への権限制限で失敗したため、`PYTHONPYCACHEPREFIX=/private/tmp/zushi-gsi-pycache` を指定して再実行した。
- DEM JSONの寸法、行幅、min/max、有効サンプル数、`z_scale=1.0` の整合性チェックは成功。
- この環境には`blender`コマンドがなく、Blenderでの実読み込み確認は未実施。クラッシュは発生していない。
- DEMの欠損は主に海域に相当し、インポータは4隅すべてに標高があるセルだけを面にする。
