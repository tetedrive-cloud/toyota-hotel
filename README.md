# 豊田ホテル比較ツール

豊田市の定宿7軒の料金（禁煙・大人1名）を Google ホテル検索から調べて比較するツール。

| 使い方 | 料金 | 必要なもの |
|---|---|---|
| **iPhone（スマホ）版** | 毎日5時・17時に自動更新（今日から35日分・1泊） | GitHub（無料） |
| **PC 版**（start.bat） | 日付を選んだ時点の最新料金。連泊も可 | PC の Edge |

## ファイル

| ファイル | 役割 |
|---|---|
| `scraper.py` | Google ホテル検索から料金を読み取る本体（PC・クラウド共通） |
| `collect.py` | 35日分をまとめて調べて `docs/data/prices.json` に保存（クラウド用） |
| `docs/index.html` | iPhone 用の画面（GitHub Pages で公開） |
| `.github/workflows/collect.yml` | 毎朝 collect.py を自動実行する設定 |
| `start.bat` / `server.py` / `index.html` | PC 版 |

---

## iPhone 版の初期設定（最初の1回だけ）

### 1. GitHub アカウントを作る
https://github.com/signup で無料アカウントを作成する。

### 2. リポジトリ（保存場所）を作る
1. GitHub 右上の「＋」→「New repository」
2. Repository name: `toyota-hotel`（任意）
3. **Public** を選ぶ（無料で Web ページを公開するには Public が必要）
4. 他はそのままで「Create repository」

> Public なので、ホテル名・料金・プログラムは誰でも見られる状態になります（個人情報は含みません）。

### 3. ファイルをアップロードする
このフォルダのファイルを GitHub に送る（Claude に「GitHub にアップロードして」と頼めば代行できます）。

### 4. Web ページの公開を有効にする
1. リポジトリの「Settings」→ 左メニュー「Pages」
2. Source:「Deploy from a branch」、Branch:「main」「/docs」→「Save」
3. 数分後、同じ画面に `https://（ユーザー名）.github.io/toyota-hotel/` と表示される

### 5. 料金の自動収集を動かす
1. リポジトリの「Actions」タブ → 有効化のボタンが出たら押す
2. 左の「collect-prices」→ 右の「Run workflow」→「Run workflow」
3. 初回は 30〜60 分ほどで完了（緑のチェックになる）。以後は毎日5時・17時に自動実行

### 6. iPhone のホーム画面に追加
1. iPhone の Safari で `https://（ユーザー名）.github.io/toyota-hotel/` を開く
2. 共有ボタン →「ホーム画面に追加」

---

## うまく動かないとき

- **Actions が赤い×になる**: Google にアクセスを制限されたか、Google の画面構成が変わった可能性があります。Actions の実行ログを Claude に見せてください。
- **金額が古い**: 画面右上の「○/○ ○:○ 更新」を確認。取得に失敗した日は前回のデータを表示しています。
- **ホテルの名前が見つからない**: `scraper.py` の `HOTELS` の `query`（Google で検索する名前）を直します。
