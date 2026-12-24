"""Geonode Scraper API как транспорт вместо прокси (с 24.12.2026).

23.11.2026 у DataImpulse кончился трафик, bazaraki и zyprus отдавали 0 лотов.
Бесплатный тариф Geonode: 1500 страниц в месяц, по одной за раз, неудачные
запросы не списываются. Поэтому свип не каждый прогон, а раз в SWEEP_EVERY_H,
и есть суточный потолок. Учёт общий для всех процессов цикла, в
data/geonode_usage.json (коммитится со state).
Ключ: env GEONODE_API_KEY; без него модуль выключен и работает старый путь.
"""
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import requests

KEY = os.environ.get('GEONODE_API_KEY', '').strip()
ENABLED = bool(KEY)
API = 'https://scraper.geonode.io/v1/extract'
DAILY_CAP = int(os.environ.get('GEONODE_DAILY_CAP') or 46)  # 46 × 31 < 1500
SWEEP_EVERY_H = 8  # при сетке 05–16 UTC это два свипа в сутки
USAGE_PATH = os.path.join(os.environ.get('CY_DATA', '/Users/dodo/cyprus-monitor-cloud/data'),
                          'geonode_usage.json')
MIN_GAP_S = 6.5  # чаще API отвечает 429 (24.12.2026)
_last = [0.0]
_lock = threading.Lock()  # тариф: concurrency 1, check_status ходит потоками


class Resp:
    def __init__(self, text, status_code):
        self.text, self.status_code = text, status_code
        self.content = text.encode('utf-8')


def _load():
    try:
        with open(USAGE_PATH) as f:
            u = json.load(f)
    except Exception:
        u = {}
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    if u.get('day') != today:
        u['day'], u['used'] = today, 0
    return u


def _save(u):
    tmp = USAGE_PATH + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(u, f)
    os.replace(tmp, USAGE_PATH)


def remaining():
    return max(0, DAILY_CAP - _load()['used'])


def hours_since_sweep():
    return (time.time() - (_load().get('last_sweep') or 0)) / 3600


def mark_sweep():
    with _lock:
        u = _load()
        u['last_sweep'] = time.time()
        _save(u)


def get(url, country, timeout=90, attempts=3):
    """HTML страницы → Resp(text, код сайта) либо None (лимит, отказ API)."""
    with _lock:
        for i in range(attempts):
            u = _load()
            if u['used'] >= DAILY_CAP:
                print(f'  geonode: daily cap {DAILY_CAP} reached', file=sys.stderr)
                return None
            code = None
            time.sleep(max(0, _last[0] + MIN_GAP_S - time.time()))
            _last[0] = time.time()
            try:
                r = requests.post(API, headers={'X-Api-Key': KEY}, timeout=timeout,
                                  json={'url': url, 'formats': ['html'],
                                        'proxy': {'type': 'residential', 'country': country}})
                d = r.json()
                if r.status_code == 200:
                    u['used'] += 1
                    _save(u)
                    html = (d.get('data') or {}).get('html') or ''
                    st = int((d.get('metadata') or {}).get('http_status') or 200)
                    if 'Just a moment' not in html[:3000]:
                        return Resp(html, st)
                    code = 'CHALLENGE'
                else:
                    err = d.get('error') or d
                    code = f'{r.status_code} {err.get("code")}'
                    if r.status_code in (401, 402, 403):  # ключ или месячный лимит
                        print(f'  geonode: {code}', file=sys.stderr)
                        return None
            except Exception as e:
                code = type(e).__name__
            print(f'  geonode try {i + 1}: {code} {url[:80]}', file=sys.stderr)
            time.sleep(3 * (i + 1))
    return None
