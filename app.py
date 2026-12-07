# nuca-probe: tests whether the NUCA lands site answers from this host's IP,
# replicating nuca_app.py's initial load (urllib + cookie jar + same UA),
# plus a curl variant to separate IP blocks from TLS-fingerprint blocks.
import http.cookiejar, http.server, json, os, re, subprocess, time, urllib.request, urllib.error
from urllib.parse import urlparse, parse_qs

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
ZONE = 'https://lands.nuca.gov.eg/ar/ViewZone.aspx?ID='

def count_rows(html):
    m = re.search(r'id="MainContent_grdPlots".*?</table>', html, re.S)
    if not m: return -1
    n = 0
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', m.group(0), re.S):
        if len(re.findall(r'<td[^>]*>', tr)) >= 11: n += 1
    return n

def via_urllib(zid):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [('User-Agent', UA)]
    t0 = time.time()
    try:
        with op.open(ZONE + zid, timeout=40) as resp:
            html = resp.read().decode('utf-8', 'replace')
            return {'method': 'urllib', 'ok': True, 'status': resp.status,
                    'bytes': len(html), 'rows_page1': count_rows(html),
                    'ms': int((time.time() - t0) * 1000)}
    except Exception as e:
        return {'method': 'urllib', 'ok': False, 'error': f'{type(e).__name__}: {e}',
                'ms': int((time.time() - t0) * 1000)}

def via_curl(zid):
    t0 = time.time()
    try:
        p = subprocess.run(['curl', '-s', '-A', UA, '--max-time', '40',
                            '-o', '/tmp/body.html', '-w', '%{http_code} %{size_download}',
                            ZONE + zid], capture_output=True, text=True, timeout=50)
        parts = p.stdout.split()
        html = open('/tmp/body.html', encoding='utf-8', errors='replace').read() if os.path.exists('/tmp/body.html') else ''
        return {'method': 'curl', 'ok': p.returncode == 0, 'rc': p.returncode,
                'status': parts[0] if parts else None, 'bytes': parts[1] if len(parts) > 1 else None,
                'rows_page1': count_rows(html) if html else -1,
                'stderr': p.stderr[:200], 'ms': int((time.time() - t0) * 1000)}
    except Exception as e:
        return {'method': 'curl', 'ok': False, 'error': f'{type(e).__name__}: {e}'}


def do_scrape(zid):
    import nuca_app, time as _t
    t0 = _t.time()
    try:
        rows, meta, fixed, warned, complete = nuca_app.scrape_zone(
            'https://lands.nuca.gov.eg/ar/ViewZone.aspx?ID=' + zid)
        return {'zone': zid, 'ok': True, 'rows': len(rows), 'complete': complete,
                'fixed': fixed, 'warned': warned,
                'prebooked': sum(r['prebooked'] for r in rows),
                'first': rows[0] if rows else None, 'last': rows[-1] if rows else None,
                'ms': int((_t.time() - t0) * 1000)}
    except Exception as e:
        return {'zone': zid, 'ok': False, 'error': f'{type(e).__name__}: {e}',
                'ms': int((_t.time() - t0) * 1000)}

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/scrape':
            q = parse_qs(u.query)
            zid = (q.get('id') or ['4811'])[0]
            body = json.dumps(do_scrape(zid)).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body))); self.end_headers()
            self.wfile.write(body)
        elif u.path == '/zone':
            q = parse_qs(u.query)
            zid = (q.get('id') or ['3611'])[0]
            via = (q.get('via') or ['urllib'])[0]
            res = via_curl(zid) if via == 'curl' else via_urllib(zid)
            res['zone'] = zid
            body = json.dumps(res).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body))); self.end_headers()
            self.wfile.write(body)
        else:
            body = b'nuca-probe ok'
            self.send_response(200); self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '10000'))
    http.server.ThreadingHTTPServer(('0.0.0.0', port), H).serve_forever()
