"""Install the fixed Kitten TTS 2 Mini revision and its notices on the device."""

import hashlib
import tempfile
from pathlib import Path

import requests
from tele.services.local_tts import MODEL_DIR
from tqdm import tqdm

REVISION = "8e89ae2a718ee4bb893c67d67657e520e6112faf"
BASE = f"https://huggingface.co/KittenML/kitten-tts-2-mini/resolve/{REVISION}/"
FILES = {
    "README.md": "eb07691a9fa4606f340853ea66858fea85d97226c65f5ce8008fedce30a7fd7f",
    "config.json": "fb960637bf495a6cd363044ca4fb5d358cb7eba7fb3eb233c1914455f64e72fa",
    "vocab.json": "b007200ac2a7973ac25c509f8346815076b9d9f33758cb0bfe4de99e2f58f851",
    "g2p/cmu_misaki_us.json": "ae564e1a76df3501058a5ec99d135d016759c9475042fb6c3811374daee1ef04",
    "voices_ko.npz": "d3d5295000153ad90f7a321769cd4647b8db42612feaf6e3d6e765f1c35b9daf",
    "voices_ja.npz": "17293773d30660c39120541586451aa66c0a8e8b58590e38381e22dc1bf6d271",
    "voices_en.npz": "5c18573d075f53f6f218c2056dfc84ad10e976e81e23d55e5a7a6adc6e9135a4",
    "kitten_tts_2_mini.onnx": "fa821c1cdd8f7fbfdbd5d1cae0a767673871d62696b85af7db059a9bd26b42d2",
    "LICENSE": "787aa312b93eee80b636f35652469df29efdb7582239d6a9c088467555a3c7fd",
    "g2p/LICENSE-CMUdict": "bd4ce8e44170a5f9f481310ca85c51de3c4f851a65e679b40e603b143bd3542a",
}
NOTICES = {
    "LICENSE": "https://raw.githubusercontent.com/KittenML/KittenTTS/7dbd28f8d5183a2c1657675977813c91fb6d2c0c/LICENSE",
    "g2p/LICENSE-CMUdict": "https://raw.githubusercontent.com/cmusphinx/cmudict/74790861f652b15e4ac49015a90074ad62a27690/LICENSE",
}


def download(root=MODEL_DIR):
    for name, digest in FILES.items():
        path = root / name
        if path.is_file():
            with path.open("rb") as current:
                if hashlib.file_digest(current, "sha256").hexdigest() == digest:
                    continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            tmp = Path(folder) / "download"
            checksum = hashlib.sha256()
            with requests.get(NOTICES.get(name, BASE + name), stream=True, timeout=(10, 90)) as response:
                response.raise_for_status()
                size = int(response.headers.get("Content-Length", 0)) or None
                with tmp.open("wb") as out, tqdm(desc=name, total=size, unit="B", unit_scale=True) as bar:
                    for block in response.iter_content(128 * 1024):
                        checksum.update(block)
                        bar.update(out.write(block))
            if checksum.hexdigest() != digest:
                raise ValueError(f"Unexpected SHA-256 for {name}")
            tmp.replace(path)


if __name__ == "__main__":
    download()
