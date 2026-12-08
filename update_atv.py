import html
import re
import sys
from urllib.parse import urljoin

import requests

PAGE_URL = "https://www.atv.com.tr/canli-yayin"
OUTPUT = "atv.m3u8"

# Chrome'da başarılı olan ATV isteğine uygun başlıklar.
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "tr,tr-TR;q=0.9",
    "Origin": "https://www.atv.com.tr",
    "Referer": "https://www.atv.com.tr/",
}

PAGE_HEADERS = {
    **BROWSER_HEADERS,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# JavaScript içindeki kaçışlı eğik çizgiler önce normalleştirilir.
URL_RE = re.compile(
    r"""(?:https?:)?//[^\s"'<>]+?\.m3u8(?:\?[^\s"'<>]*)?""",
    re.IGNORECASE,
)
SCRIPT_RE = re.compile(
    r"""<script[^>]+src=["']([^"']+)["']""",
    re.IGNORECASE,
)

FALLBACKS = [
    "https://trkvz-live.ercdn.net/atvhd/atvhd_1080p.m3u8",
    "https://trkvz-live.ercdn.net/atvhd/atvhd_720p.m3u8",
    "https://trkvz-live.ercdn.net/atvhd/atvhd.m3u8",
]


def clean_url(value):
    value = html.unescape(value)
    value = value.replace("\\/", "/").replace("\\u0026", "&")
    return value.rstrip("),;")


def extract_urls(text, base):
    normalized = text.replace("\\/", "/").replace("\\u0026", "&")
    found = []

    for raw in URL_RE.findall(normalized):
        url = clean_url(raw)

        if url.startswith("//"):
            url = "https:" + url
        elif not url.startswith("http"):
            url = urljoin(base, url)

        if ".m3u8" in url.lower():
            found.append(url)

    return found


def discover_candidates(session):
    print("ATV resmi sayfası okunuyor...")
    response = session.get(PAGE_URL, headers=PAGE_HEADERS, timeout=25)
    response.raise_for_status()
    page = response.text

    candidates = extract_urls(page, PAGE_URL)
    scripts = SCRIPT_RE.findall(page)
    print(f"Sayfada {len(scripts)} JavaScript dosyası bulundu.")

    for src in scripts[:35]:
        script_url = urljoin(PAGE_URL, html.unescape(src))
        try:
            script_response = session.get(
                script_url, headers=PAGE_HEADERS, timeout=12
            )
            if script_response.ok and "m3u8" in script_response.text.lower():
                candidates.extend(
                    extract_urls(script_response.text, script_url)
                )
        except requests.RequestException:
            continue

    candidates = list(dict.fromkeys(candidates))
    candidates.sort(
        key=lambda url: (
            "atv" not in url.lower(),
            "1080" not in url.lower(),
            "720" not in url.lower(),
        )
    )

    for url in FALLBACKS:
        if url not in candidates:
            candidates.append(url)

    return candidates


def validate_stream(session, url):
    try:
        # Range başlığı gönderilmez. Session çerezleri otomatik korur.
        response = session.get(
            url,
            headers=BROWSER_HEADERS,
            stream=True,
            timeout=(10, 20),
            allow_redirects=True,
        )

        if response.status_code != 200:
            print(f"Geçersiz HTTP {response.status_code}: {url}")
            response.close()
            return False

        first = next(response.iter_content(chunk_size=4096), b"")
        response.close()

        if b"#EXTM3U" not in first[:2048]:
            print(f"HLS başlığı bulunamadı: {url}")
            return False

        print(f"Çalışır HLS adresi doğrulandı: {url}")
        return True

    except requests.RequestException as exc:
        print(f"Adres kontrol edilemedi: {url} ({exc})")
        return False


def main():
    session = requests.Session()
    candidates = discover_candidates(session)

    print(f"Toplam {len(candidates)} aday adres kontrol edilecek.")

    for url in candidates:
        if validate_stream(session, url):
            with open(OUTPUT, "w", encoding="utf-8", newline="\n") as file:
                file.write("#EXTM3U\n")
                file.write(
                    '#EXTINF:-1 tvg-id="ATV.tr" tvg-name="ATV" '
                    'group-title="Ulusal",ATV\n'
                )
                file.write(url + "\n")
            print(f"{OUTPUT} güncellendi.")
            return

    print("HATA: Çalışan ATV HLS adresi bulunamadı. Eski dosya korunacak.")
    sys.exit(1)


if __name__ == "__main__":
    main()
