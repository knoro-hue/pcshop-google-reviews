# pcshop-google-reviews

**📊 ビューアー: [REPORT.md](REPORT.md)**（毎週月曜に自動更新）

ドスパラ / パソコン工房 / アプライド / ソフマップ / ツクモ 各店の Google ★評価・口コミ件数を
Google Places API (New) で毎週取得し、`data/reviews.csv` に追記する。

## セットアップ
1. Google Cloud でプロジェクト作成 → 請求先アカウント（カード）登録
2. 「Places API (New)」を有効化 → APIキー発行（APIの制限: Places API (New) のみ）
3. 割り当て: Place Details のリクエスト数/日 を 300 に制限（超過課金の防止）
4. 予算とアラート: 予算 1円・しきい値 1% でメール通知
5. GitHub Settings → Secrets and variables → Actions → `GOOGLE_MAPS_API_KEY` を登録
6. Actions → google-reviews → Run workflow（mode=discover）で店舗一覧作成
7. `data/stores.csv` を確認し、無関係な店舗は `active` を `0` に
8. 以降、毎週月曜 00:17 JST に自動で collect（口コミトラッカーへの反映は月曜 02:46 頃）

## 無料枠対策
- `MONTHLY_LIMIT`（既定 950）を超える回は collect を自動スキップ
- 月曜が5回ある月は5回目がスキップされる場合あり

## データ
`data/reviews.csv`: date, chain, place_id, name, rating, user_rating_count
（取得失敗時は rating / user_rating_count が空欄）
