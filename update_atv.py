import html
import re
import sys
from urllib.parse import urljoin

import requests

PAGE_URL = "https://www.atv.com.tr/canli-yayin"
OUTPUT = "atv.m3u8"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    "Referer": "https://www.atv.com.tr/",
}

URL_RE = re.compile(
    r'https?:\\?/\\?/[^\s"\'<>\\]+?\.m3u8(?:\?[^\s"\'<>\\]*)?',
    re.IGNORECASE,
)
SCRIPT_RE = re.compile(r'<script[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)

SIGNED_URL = "https://trkvz.daioncdn.net/atv/atv_1080p.m3u8?e=1796813249&st=D3L7Vof98Kw7j3OWEct4MQ&sid=8zie7tc0upq0&app=d1ce2d40-5256-4550-b02e-e73c185a314e&ce=3"

FALLBACKS = [
    "https://trkvz-live.ercdn.net/atvhd/atvhd_1080p.m3u8",
    "https://trkvz-live.ercdn.net/atvhd/atvhd_720p.m3u8",
    "https://trkvz-live.ercdn.net/atvhd/atvhd.m3u8",
]


def clean_url(value):
    value = html.unescape(value).replace("\\/", "/").replace("\\u0026", "&")
    value = value.rstrip("),;")
    return value


def extract_urls(text, base):
    found = []
    for raw in URL_RE.findall(text):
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
    response = session.get(PAGE_URL, headers=HEADERS, timeout=25)
    response.raise_for_status()
    page = response.text

    candidates = [SIGNED_URL]
    candidates.extend(extract_urls(page, PAGE_URL))

    scripts = SCRIPT_RE.findall(page)
    print(f"Sayfada {len(scripts)} JavaScript dosyası bulundu.")

    for src in scripts[:35]:
        script_url = urljoin(PAGE_URL, html.unescape(src))
        try:
            r = session.get(script_url, headers=HEADERS, timeout=12)
            if r.ok and "m3u8" in r.text.lower():
                candidates.extend(extract_urls(r.text, script_url))
        except requests.RequestException:
            continue

    # ATV oynatıcı adresleri önce; daha yüksek kalite önce denenir.
    candidates = list(dict.fromkeys(candidates))
    candidates.sort(
        key=lambda u: (
            "atv" not in u.lower(),
            "1080" not in u.lower(),
            "720" not in u.lower(),
        )
    )

    for url in FALLBACKS:
        if url not in candidates:
            candidates.append(url)

    return candidates


def validate_stream(session, url):
    try:
        headers = dict(HEADERS)
        headers["Accept"] = "*/*"
        headers["Range"] = "bytes=0-4095"
        response = session.get(
            url,
            headers=headers,
            stream=True,
            timeout=(10, 18),
            allow_redirects=True,
        )

        if response.status_code not in (200, 206):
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
                file.write('#EXTINF:-1 tvg-id="ATV.tr" tvg-name="ATV" group-title="Ulusal",ATV\n')
                file.write(url + "\n")
            print(f"{OUTPUT} güncellendi.")
            return

    print("HATA: Çalışan ATV HLS adresi bulunamadı. Eski dosya korunacak.")
    sys.exit(1)


if __name__ == "__main__":
    main()
