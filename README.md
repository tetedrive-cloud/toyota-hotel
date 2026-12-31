# 豊田ホテル比較ツール

豊田市の定宿7軒の料金（禁煙・大人1名）を Google ホテル検索から調べて比較するツール。

| 使い方 | 料金 | しくみ |
|---|---|---|
| **iPhone（スマホ）版** | PC で1日2回（0:30・12:30ごろ）自動更新。今日から35日分・1泊 | PC が集めた結果を GitHub Pages で公開 |
| **PC 版**（start.bat） | 日付を選んだ時点の最新料金。連泊も可 | PC の Edge で直接調べる |

iPhone 版のページ: https://tetedrive-cloud.github.io/toyota-hotel/

> GitHub のクラウド（アメリカ）で集める方式は、Google が米ドル・海外向けサイトの料金しか出さないため断念した。
> 日本と同じ料金を取るため、収集は日本にある PC で行う。

## ファイル

| ファイル | 役割 |
|---|---|
| `scraper.py` | Google ホテル検索から料金を読み取る本体 |
| `collect.py` | 35日分をまとめて調べて `docs/data/prices.json` に保存 |
| `collect_upload.bat` | collect.py を実行し、結果を GitHub に送る（タスク スケジューラから自動実行） |
| `docs/index.html` | iPhone 用の画面（GitHub Pages で公開） |
| `start.bat` / `server.py` / `index.html` | PC 版 |
| `logs/collect.log` | 自動収集の最新ログ（GitHub には送らない） |

## 自動収集（タスク スケジューラ）

- タスク名: `豊田ホテル料金収集`（Windows の「タスク スケジューラ」で確認・変更できる）
- 実行時刻: 毎日 0:30 と 12:30。PC を起動しただけでは実行しない（その時刻に PC が止まっていた回は飛ばす）
- 画面が消えてロック（パスワード入力待ち）になっていても、サインインしたままなら裏で実行される
- サインアウト・シャットダウン・スリープ（ノートPCのふたを閉じる等）の間は実行されない
- 1回 40〜60 分ほど。画面には何も表示されない（裏で Edge が動く）
- PC の電源が切れている間は更新されない。iPhone では前回のデータと更新時刻がそのまま見られる

すぐに更新したいときは `collect_upload.bat` をダブルクリック（終わるまで黒い画面が出ます）。

## iPhone で使う

1. iPhone の Safari で https://tetedrive-cloud.github.io/toyota-hotel/ を開く
2. 共有ボタン →「ホーム画面に追加」

## うまく動かないとき

- **iPhone の更新時刻が古いまま**: PC で `logs/collect.log` を開いて最後の行を確認。
  - `COLLECT FAILED`: 料金がほとんど取れなかった（Google の画面構成が変わった可能性）。前回のデータはそのまま残る
  - `PUSH FAILED`: GitHub への送信に失敗（ネットワークやログインの問題）
  - どちらもログを Claude に見せれば調べられる
- **ホテルの名前が見つからない**: `scraper.py` の `HOTELS` の `query`（Google で検索する名前）を直す
