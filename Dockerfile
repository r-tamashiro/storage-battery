FROM python:3.12-slim-bookworm

# 日時ラベル・出典表示用の日本語フォント
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-noto-cjk \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir Pillow==11.3.0

COPY radar_gif.py /app/radar_gif.py

# 出力先。ホストのディレクトリを -v でマウントする
WORKDIR /out
ENTRYPOINT ["python", "/app/radar_gif.py"]
