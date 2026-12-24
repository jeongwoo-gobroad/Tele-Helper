from hashlib import sha256
from pathlib import Path

import requests
from tele.train_level import install
from tele.vision import DIGEST, MODEL, MODEL_URL
from tqdm import tqdm


def download(path: Path):
    if path.exists() and sha256(path.read_bytes()).hexdigest() == DIGEST:
        return
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".part")
    with requests.get(MODEL_URL, stream=True, timeout=(8, 60)) as r:
        r.raise_for_status()
        with (
            tmp.open("wb") as f,
            tqdm(
                total=int(r.headers.get("Content-Length", 0)), unit="B", unit_scale=True
            ) as progress,
        ):
            for block in r.iter_content(128 * 1024):
                progress.update(f.write(block))
    if sha256(tmp.read_bytes()).hexdigest() != DIGEST:
        tmp.unlink()
        raise ValueError("Model checksum mismatch")
    tmp.replace(path)


if __name__ == "__main__":
    download(MODEL)
    install()
