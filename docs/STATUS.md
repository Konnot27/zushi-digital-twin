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
- 共通座標変換とDEM双線形補間（`blender/geo_utils.py`）
- フットプリント代表地盤高から上向きにextrudeする建物
- 最大10 m間隔でDEMへ追従する道路（+0.08 m）・鉄道（+0.12 m）
- 海岸0 m基準、内陸水域・河川DEM追従（+0.03 m）の水域処理
- 一発生成と`.blend`保存を行う`blender/build_scene.py`
- CP01〜CP14のKartaView・Wikimedia Commons公開画像メタデータ監査
- 100 m圏の画像索引62レコード（54ユニーク、景観関連16レコード）
- 景観再現可用性判定: A=0、B=4（CP01/09/10/12）、C=10
- ファイル別ライセンス・作者・帰属・距離・撮影日・headingの保存
- 監査結果から生成する14地点の最終現地撮影ミッション
- CP01開始・CP10終了の最短直線順（2.43 km、実歩行見込2.8〜3.2 km）
- 必須写真84枚、動画390秒、余裕撮影28枚のCSVチェックリスト
- C判定10地点を主対象、B判定4地点をWeb未確認要素だけに限定した撮影仕様

## IN PROGRESS

- Overpass APIからの初回実データ取得
- 取得済みGeoJSONを使ったBlenderシーン確認
- Blender実行環境での完成シーン読み込み確認
- C判定10地点の現地撮影と、B判定4地点の不足方向・現況差分撮影
- `checklist.csv`を使った必須28行（写真・動画）＋任意14行（ディテール）の現地進捗記録

## NEXT

- 橋・トンネル・大規模斜面建物の個別標高処理
- CP01/10/12/09の順でWeb画像を仮モデル参照へ適用
- 逗子市オープンデータによるPOIレイヤー
- relation・複雑なポリゴン・詳細な道路幅の改善

## Validation notes

- `scripts/fetch_gsi_dem.py` によるネットワーク取得は成功。
- `python3 -m py_compile` による対象Pythonファイルの構文チェックは成功。初回はmacOSシステムPythonの既定pycache先への権限制限で失敗したため、`PYTHONPYCACHEPREFIX=/private/tmp/zushi-gsi-pycache` を指定して再実行した。
- DEM JSONの寸法、行幅、min/max、有効サンプル数、`z_scale=1.0` の整合性チェックは成功。
- この環境には`blender`コマンドがなく、Blenderでの実読み込み確認は未実施。クラッシュは発生していない。
- DEMの欠損は主に海域に相当し、インポータは4隅すべてに標高があるセルだけを面にする。
- 共通モジュールを含む全Pythonファイルの構文チェックは成功。
- DEM既存グリッド点の補間値一致（4.24 m）、局所座標の往復、線分細分化をPythonで検証済み。
- Blender CLIがないため`output/zushi_digital_twin.blend`の生成確認は未実施。Blenderクラッシュは発生していない。
- KartaView・Wikimedia CommonsはAPIキーなしで照会成功。全CPの最終結果に取得エラーなし。
- MapillaryはGraph APIトークンが未提供のため未照会。登録・トークン取得・課金サービス利用は行っていない。
- Google Street Viewは自動照会・取得・保存・テクスチャ利用を行っていない。
- ミッションGeoJSON・CSVを監査JSONから生成し、CP数、B/C内訳、必須列、座標一致、撮影量を検証済み。
