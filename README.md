# radar_gif — 前日の雨雲レーダーGIF作成

気象庁「雨雲の動き」（高解像度降水ナウキャスト）の画像から、前日の雨雲レーダーのアニメGIFを作ります。蓄電池実績のX投稿に添付するためのものです。

- 範囲: 沖縄本島
- 時間: 前日 00:00〜23:30（日本時間）を30分刻み、48コマ
- 出力: 約550×720px、1〜3MB程度（Xの上限15MB以内）
- 背景: 国土地理院 淡色地図（グレー表示）
- 各コマに日時ラベル（JST）と出典「出典: 気象庁 / 国土地理院」を表示

## 必要なもの

- Python 3.9 以上
- Pillow

```
pip install Pillow
```

日本語フォント（Noto Sans CJK など）がないと、ラベルが正しく表示されません。Ubuntu / Debian では次のコマンドで入れられます。

```
sudo apt install fonts-noto-cjk
```

## Dockerで使う（Ubuntu）

PythonやフォントをUbuntuに入れずに使えます。必要なのは Docker だけです。

### 1. イメージを作る（初回と radar_gif.py を変更したとき）

`Dockerfile` と `radar_gif.py` があるディレクトリで実行します。

```
docker build -t radar-gif .
```

### 2. GIFを作る

```
# 前日分を ./output/radar_YYYYMMDD.gif に出力
mkdir -p output
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output:/out" radar-gif

# 日付・ファイル名を指定
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output:/out" radar-gif --date 2026-12-14 --out radar.gif
```

- `-v "<ホストのディレクトリ>:/out"` で指定したディレクトリにGIFが保存されます。
- `--user "$(id -u):$(id -g)"` を付けると、GIFが root ではなく自分の所有になります。
- `radar-gif` の後ろには、下の「コマンドラインから」と同じオプションを付けられます。

### 毎朝の自動実行（cron の例）

```
# 毎朝7時に前日分を /home/user/radar/radar.gif に作成
0 7 * * * docker run --rm --user 1000:1000 -v /home/user/radar:/out radar-gif --out radar.gif >> /home/user/radar/cron.log 2>&1
```

cron では `$(id -u)` などが使えない場合があるため、UID・GIDは数字で書いてください（`id -u` / `id -g` で確認できます）。

## 使い方（Pythonで直接実行する場合）

### コマンドラインから

```
# 前日分を radar_YYYYMMDD.gif に出力
python radar_gif.py

# 日付と出力先を指定
python radar_gif.py --date 2026-12-14 --out radar.gif
```

| オプション | 説明 | 既定値 |
|---|---|---|
| `--date` | 対象日 `YYYY-MM-DD`（日本時間） | 前日 |
| `--out` | 出力するGIFのパス | `radar_YYYYMMDD.gif` |
| `--zoom` | 地図のズームレベル（最大10） | 10 |
| `--step` | コマの間隔（分、5の倍数） | 30 |

生成には3分ほどかかります。気象庁への負荷を抑えるため、リクエストごとに0.2秒待っているからです。

### Pythonから

```python
from radar_gif import build_radar_gif

path = build_radar_gif()  # 前日分。作成したGIFのPathを返す
# path = build_radar_gif(date(2026, 12, 14), "radar.gif")
```

範囲を変えたいときは `bbox=(西経度, 南緯度, 東経度, 北緯度)` を渡します。既定値は `radar_gif.py` の `DEFAULT_BBOX` です。

### 毎朝の自動実行（cron の例）

```
# 毎朝7時に前日分を作成
0 7 * * * cd /path/to/dir && python radar_gif.py --out radar.gif
```

## 注意事項

- 過去の画像は数日分（確認時点で3日前までは取得でき、7日前は取得できなかった）しか残りません。保持期間は公式に保証されておらず、変わる可能性があるため、翌朝に前日分を作る運用にしてください。
- 取得できなかったコマは飛ばし、標準エラーに警告を出します。1コマも取得できなかった場合は `RuntimeError` になります。
- 雨が降っていない範囲の画像は「データなし（404）」で返ってきます。データが本当に無いのか、雨が無いだけなのかは、広域の画像があるかどうかで判断しています。
- 画像を使うときは、気象庁と国土地理院の出典表示が必要です（GIF内に表示済み）。
