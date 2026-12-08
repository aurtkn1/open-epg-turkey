import json
import random
import sys
import time
from urllib.parse import urlencode

import requests

OUTPUT = "atv.m3u8"

# ATV oynatıcısının kullandığı 1080p DAION adresi.
BASE_STREAM_URL = (
    "https://trkvz.daioncdn.net/atv/atv_1080p.m3u8"
    "?ce=3&app=d1ce2d40-5256-4550-b02e-e73c185a314e"
)

TOKEN_ENDPOINT = "https://securevideotoken.tmgrup.com.tr/webtv/secure"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "tr,tr-TR;q=0.9",
    "Origin": "https://www.atv.com.tr",
    "Referer": "https://www.atv.com.tr/",
    "X-isApp": "false",
}


def get_signed_stream_url(session):
    # ATV JavaScript'indeki RequestSecureToken() ile aynı URL yapısı.
    random_number = random.randint(1, 1_000_000)
    query = urlencode({"url": BASE_STREAM_URL})
    request_url = f"{TOKEN_ENDPOINT}?{random_number}&{query}"

    headers = {
        **HEADERS,
        "X-Rand": str(int(time.time() * 1000)),
    }

    print("ATV güvenli yayın tokenı isteniyor...")
    response = session.get(
        request_url,
        headers=headers,
        timeout=(15, 30),
    )
    response.raise_for_status()

    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError("Token servisi geçerli JSON döndürmedi.") from exc

    if data.get("Success") is not True:
        raise RuntimeError(
            f"Token servisi başarısız yanıt verdi: {data!r}"
        )

    stream_url = data.get("Url", "")
    if not stream_url.startswith("https://trkvz.daioncdn.net/atv/atv_1080p.m3u8"):
        raise RuntimeError(
            "Token yanıtındaki yayın adresi beklenen ATV 1080p adresi değil."
        )

    print("İmzalı ATV 1080p yayın adresi alındı.")
    if data.get("Time") is not None:
        print(f"Servisin bildirdiği süre: {data['Time']}")

    return stream_url


def write_playlist(stream_url):
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as file:
        file.write("#EXTM3U\n")
        file.write(
            '#EXTINF:-1 tvg-id="ATV.tr" tvg-name="ATV" '
            'group-title="Ulusal",ATV\n'
        )
        file.write(stream_url + "\n")

    print(f"{OUTPUT} güncellendi.")


def main():
    session = requests.Session()

    try:
        stream_url = get_signed_stream_url(session)
        write_playlist(stream_url)
    except (requests.RequestException, RuntimeError) as exc:
        print(f"HATA: {exc}")
        print("Mevcut atv.m3u8 dosyası korunacak.")
        sys.exit(1)


if __name__ == "__main__":
    main()
