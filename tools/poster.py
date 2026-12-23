#!/usr/bin/env python3
"""Bake demos/models/poster.webp and poster-tall.webp — the still a visitor
looks at while the room is on its way.

A poster only works if the room dissolves in exactly behind it, so this shoots
the real page at the arrival pose and the hour a first visit lands on, with the
interface and the vignette off because both are drawn over the poster too.

The shapes follow from fit() in room-3d.html. A landscape viewport keeps its
vertical field and gains width, so the wide frame is shot wider than any phone
and object-fit:cover trims the sides back to what the room will show. The tall
one is shot at the widest common phone shape for the same reason.

Needs Pillow, playwright and an installed Chrome:

    python3 tools/poster.py
"""
import functools, http.server, io, os, sys, threading
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = [('poster', 1720, 780, 1280, False), ('poster-tall', 480, 800, 720, True)]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    from playwright.sync_api import sync_playwright
    srv = http.server.ThreadingHTTPServer(
        ('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/room-3d.html#t=21.7&w=clear' % srv.server_port
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', args=['--ignore-gpu-blocklist'])
        for name, w, h, out_w, touch in SHOTS:
            pg = b.new_page(viewport={'width': w, 'height': h},
                            device_scale_factor=2, has_touch=touch, is_mobile=touch)
            pg.goto(url, wait_until='networkidle')
            pg.add_style_tag(content='#ui,#vig,#load,#rotate{display:none!important}')
            pg.wait_for_timeout(2500)           # the last props fade in
            im = Image.open(io.BytesIO(pg.screenshot())).convert('RGB')
            im = im.resize((out_w, round(out_w * im.height / im.width)), Image.LANCZOS)
            out = os.path.join(ROOT, 'demos/models/%s.webp' % name)
            im.save(out, 'WEBP', quality=62, method=6)
            print('%-28s %dx%d  %.0f kB' % (os.path.relpath(out, ROOT), *im.size,
                                            os.path.getsize(out) / 1024))
            pg.close()
        b.close()
    srv.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
