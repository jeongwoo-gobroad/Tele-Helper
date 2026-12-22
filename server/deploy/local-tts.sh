#!/bin/sh
set -eu
cd "$HOME/tele"
umask 077
python3 -m venv --system-site-packages .venv-tts
py=.venv-tts/bin/python
"$py" -m pip install --only-binary=:all: onnxruntime==1.32.0
# 일본어 발음 변환만 써서 학습용 패키지와 외부 모델 로더는 가져오지 않아요.
"$py" -m pip install --no-deps misaki==0.7.4 fugashi==1.5.2 jaconv==0.5.0 mojimoji==0.0.13 unidic-lite==1.0.8
"$py" fetch_tts.py
"$py" -m checks.local_tts
dir="$HOME/.config/systemd/user/tele-helper.service.d"
mkdir -p "$dir"
install -m 644 deploy/local-tts.conf "$dir/local-tts.conf"
systemctl --user daemon-reload
