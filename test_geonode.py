"""Проба Geonode Scraper API (бесплатно 1500 стр./мес): отдаёт ли он наши сайты
с нужными данными. Печатает только коды и счётчики; ключ в env GEONODE_API_KEY."""
import os
import re
import sys

import requests

KEY = os.environ.get('GEONODE_API_KEY', '').strip()
SITES = [
    ('bazaraki', 'CY', 'https://www.bazaraki.com/real-estate-to-rent/commercial-property/'
     'type---4/?price_min=900&price_max=8000&page=1', r'self\.__next_f\.push'),
    ('zyprus', 'CY', 'https://www.zyprus.com/search/rent/grid?type%5B5%5D=5&type%5B17%5D=17'
     '&type%5B355%5D=355&page=0', r'SQM'),
    ('imobiliare', 'RO', 'https://www.imobiliare.ro/inchirieri-spatii-comerciale/'
     'judetul-cluj/cluj-napoca', r'/oferta/'),
    ('halooglasi', 'RS', 'https://www.halooglasi.com/nekretnine/'
     'izdavanje-poslovnog-prostora/beograd?page=1', r'QuidditaEnvironment\.serverListData'),
]


def main():
    if not KEY:
        print('GEONODE_API_KEY empty')
        return 1
    for name, cc, url, marker in SITES:
        for js in (False, True):
            try:
                r = requests.post('https://scraper.geonode.io/v1/extract',
                                  headers={'X-Api-Key': KEY}, timeout=120,
                                  json={'url': url, 'formats': ['html'], 'render_js': js,
                                        'proxy': {'type': 'residential', 'country': cc}})
                d = r.json()
            except Exception as e:
                print(f'{name} js={js}: {type(e).__name__}')
                continue
            html = (d.get('data') or {}).get('html') or ''
            err = d.get('error') or d
            hits = len(re.findall(marker, html))
            print(f'{name} js={js}: api={r.status_code} '
                  f'site={(d.get("metadata") or {}).get("http_status")} kb={len(html) // 1024} '
                  f'marker={hits} scripts={html.count("<script")} '
                  f'challenge={"Just a moment" in html} charged={d.get("tokens_charged")} '
                  f'err={err.get("code") if r.status_code != 200 else None}')
            if hits:
                break
    return 0


if __name__ == '__main__':
    sys.exit(main())
