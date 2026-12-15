"""前日の雨雲レーダー（気象庁 高解像度降水ナウキャスト）からアニメGIFを作る。

使い方:
    python radar_gif.py                       # 前日分を radar_YYYYMMDD.gif に出力
    python radar_gif.py --date 2026-12-14 --out radar.gif

他のスクリプトから:
    from radar_gif import build_radar_gif
    path = build_radar_gif()  # 前日分

依存: Pillow
"""
from __future__ import annotations

import argparse
import io
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

JST = timezone(timedelta(hours=9))

# 沖縄本島を囲む範囲（緯度経度）
DEFAULT_BBOX = (127.60, 26.03, 128.35, 26.92)  # (西, 南, 東, 北)
DEFAULT_ZOOM = 10
STEP_MIN = 30
FRAME_MS = 150
RADAR_ALPHA = 0.85
REQUEST_INTERVAL = 0.2
USER_AGENT = "radar-gif/1.0"

JMA_URL = ("https://www.jma.go.jp/bosai/jmatile/data/nowc/"
           "{t}/none/{t}/surf/hrpns/{z}/{x}/{y}.png")
GSI_URL = "https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png"
TILE = 256

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
]


def _lonlat_to_px(lon: float, lat: float, z: int) -> tuple[float, float]:
    """経度緯度 → ズームzの世界ピクセル座標（Webメルカトル）。"""
    n = TILE * 2 ** z
    x = (lon + 180.0) / 360.0 * n
    r = math.radians(lat)
    y = (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n
    return x, y


_last_req = 0.0


def _fetch(url: str) -> bytes | None:
    """URLを取得。404ならNone。それ以外のエラーは1回だけ再試行。"""
    global _last_req
    for attempt in range(2):
        wait = REQUEST_INTERVAL - (time.monotonic() - _last_req)
        if wait > 0:
            time.sleep(wait)
        _last_req = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt:
                raise
        except urllib.error.URLError:
            if attempt:
                raise
        time.sleep(2)
    return None


def _stitch(url_tmpl: str, z: int, tx: range, ty: range, **kw) -> Image.Image | None:
    """タイルをつなぎ合わせて1枚のRGBA画像にする。1枚も無ければNone。"""
    canvas = Image.new("RGBA", (len(tx) * TILE, len(ty) * TILE), (0, 0, 0, 0))
    got = 0
    for i, x in enumerate(tx):
        for j, y in enumerate(ty):
            data = _fetch(url_tmpl.format(z=z, x=x, y=y, **kw))
            if data is None:
                continue
            canvas.paste(Image.open(io.BytesIO(data)).convert("RGBA"), (i * TILE, j * TILE))
            got += 1
    return canvas if got else None


def _font(size: int) -> ImageFont.ImageFont:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_radar_gif(
    target: date | None = None,
    out_path: str | Path | None = None,
    bbox: tuple[float, float, float, float] = DEFAULT_BBOX,
    zoom: int = DEFAULT_ZOOM,
    step_min: int = STEP_MIN,
) -> Path:
    """target（JSTの日付、省略時は前日）の雨雲レーダーGIFを作りパスを返す。"""
    if target is None:
        target = datetime.now(JST).date() - timedelta(days=1)
    out = Path(out_path or f"radar_{target:%Y%m%d}.gif")

    west, south, east, north = bbox
    x0, y0 = _lonlat_to_px(west, north, zoom)
    x1, y1 = _lonlat_to_px(east, south, zoom)
    tx = range(int(x0 // TILE), int(x1 // TILE) + 1)
    ty = range(int(y0 // TILE), int(y1 // TILE) + 1)
    crop = (int(x0 - tx.start * TILE), int(y0 - ty.start * TILE),
            int(x1 - tx.start * TILE), int(y1 - ty.start * TILE))

    base = _stitch(GSI_URL, zoom, tx, ty)
    if base is None:
        raise RuntimeError("背景地図を取得できませんでした")
    # 雨雲の色と区別しやすいよう、背景は薄いグレーにする
    base = base.crop(crop).convert("L").point(lambda v: 140 + v * 115 // 255).convert("RGBA")
    w, h = base.size

    font_l = _font(max(14, w // 22))
    font_s = _font(max(10, w // 40))

    frames: list[Image.Image] = []
    missing = 0
    start = datetime(target.year, target.month, target.day, tzinfo=JST)
    for k in range(24 * 60 // step_min):
        t_jst = start + timedelta(minutes=step_min * k)
        t_utc = t_jst.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")
        radar = _stitch(JMA_URL, zoom, tx, ty, t=t_utc)
        if radar is None:
            # 雨の無い範囲のタイルは404になる。広域（z4）の有無でデータ自体の有無を判定
            lx, ly = _lonlat_to_px((west + east) / 2, (south + north) / 2, 4)
            if _fetch(JMA_URL.format(t=t_utc, z=4, x=int(lx // TILE), y=int(ly // TILE))) is None:
                missing += 1
                continue
            radar = Image.new("RGBA", base.size, (0, 0, 0, 0))
        else:
            radar = radar.crop(crop)
        if RADAR_ALPHA < 1:
            a = radar.getchannel("A").point(lambda v: int(v * RADAR_ALPHA))
            radar.putalpha(a)

        frame = base.copy()
        frame.alpha_composite(radar)
        d = ImageDraw.Draw(frame)
        label = t_jst.strftime("%Y/%m/%d %H:%M JST")
        d.text((10, 8), label, font=font_l, fill="black",
               stroke_width=3, stroke_fill="white")
        credit = "出典: 気象庁 / 国土地理院"
        cw = d.textlength(credit, font=font_s)
        d.text((w - cw - 8, h - font_s.size - 10), credit, font=font_s,
               fill="black", stroke_width=2, stroke_fill="white")
        frames.append(frame.convert("RGB").quantize(colors=128, dither=Image.Dither.NONE))

    total = 24 * 60 // step_min
    if not frames:
        raise RuntimeError(f"{target} のレーダー画像を1枚も取得できませんでした（保持期間切れの可能性）")
    if missing:
        print(f"警告: {missing}/{total} コマ取得できませんでした", file=sys.stderr)

    frames[0].save(out, save_all=True, append_images=frames[1:],
                   duration=FRAME_MS, loop=0, optimize=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="前日の雨雲レーダーGIFを作成")
    ap.add_argument("--date", help="対象日 YYYY-MM-DD（JST、省略時は前日）")
    ap.add_argument("--out", help="出力先 .gif")
    ap.add_argument("--zoom", type=int, default=DEFAULT_ZOOM)
    ap.add_argument("--step", type=int, default=STEP_MIN, help="コマ間隔（分、5の倍数）")
    args = ap.parse_args()
    target = date.fromisoformat(args.date) if args.date else None
    path = build_radar_gif(target, args.out, zoom=args.zoom, step_min=args.step)
    print(f"{path} ({path.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
