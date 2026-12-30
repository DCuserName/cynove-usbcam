#!/usr/bin/env python3
"""Exemple : voir la caméra Cynove dans le navigateur.

    python visionneuse.py [800|1280|1600]

La page s'ouvre sur http://127.0.0.1:8765. Ctrl+C pour arrêter.
"""
import json
import logging
import os
import platform
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import cynove

PORT = 8765
ICI = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("visionneuse")

# Le navigateur convertit lui-même les couleurs (UYVY vers RVB).
PAGE = """<!doctype html><html lang=fr><meta charset=utf-8><title>Caméra Cynove</title>
<style>body{margin:0;background:#16181d;color:#eee;font:16px system-ui;text-align:center}
canvas{max-width:96vw;max-height:74vh;margin:12px auto;display:block;background:#000}
button,select{font:inherit;padding:6px 14px}span{min-width:3em;text-align:left}label{display:inline-flex;gap:8px;align-items:center;margin:6px 12px}</style>
<canvas id=c width=800 height=600></canvas>
<button id=photo>Enregistrer la photo</button>
<label>Exposition auto <input type=range id=exposition min=10 max=150> <span id=vise></span></label>
<label>Pose <input type=range id=pose min=0 max=80> <span id=ms></span></label>
<label>Anti-stries <select id=antistries><option value=50>50 Hz (Europe)<option value=60>60 Hz<option value=0>Non</select></label>
<p id=s>En attente de la première image…</p><script>
const $=i=>document.getElementById(i),x=$('c').getContext('2d'),noms=['exposition','pose','antistries'];
let n=0,t0=0,attente={},occupe=false;
const pause=ms=>new Promise(f=>setTimeout(f,ms));
async function images(){for(;;){try{const r=await fetch('/image?apres='+n);
if(r.status!=200){$('s').textContent=await r.text();await pause(500);continue}
const w=+r.headers.get('X-Largeur'),h=+r.headers.get('X-Hauteur'),m=+r.headers.get('X-Numero'),d=new Uint8Array(await r.arrayBuffer());
if($('c').width!=w){$('c').width=w;$('c').height=h}
const im=x.createImageData(w,h),o=im.data;
for(let i=0,j=0;i<d.length;i+=4){const u=d[i]-128,v=d[i+2]-128,a=1.402*v,b=-.344*u-.714*v,e=1.772*u;
for(let k=1;k<4;k+=2){const y=d[i+k];o[j++]=y+a;o[j++]=y+b;o[j++]=y+e;o[j++]=255}}
x.putImageData(im,0,0);const t=performance.now();
$('s').textContent=w+' × '+h+(t0?' — '+((m-n)*1000/(t-t0)).toFixed(0)+' images/s':'');t0=t;n=m}
catch(e){$('s').textContent='Programme arrêté.';await pause(1000)}}}
const dire=()=>{$('vise').textContent=$('exposition').value;$('ms').textContent=+$('pose').value?$('pose').value+' ms':'auto';$('exposition').disabled=+$('pose').value>0};
async function envoyer(){if(occupe)return;occupe=true;let k;
while((k=Object.keys(attente)[0])){const v=attente[k];delete attente[k];try{await fetch('/reglage?nom='+k+'&v='+v)}catch(e){}await pause(80)}occupe=false}
for(const k of noms)$(k).oninput=()=>{attente[k]=$(k).value;dire();envoyer()};
fetch('/reglage').then(r=>r.json()).then(e=>{for(const k of noms)$(k).value=e[k];dire()});
$('photo').onclick=()=>$('c').toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='photo_'+n+'.png';a.click()});
images();</script></html>""".encode("utf-8")


def serveur(cam):
    class Pages(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def repondre(self, code, corps, genre, **entetes):
            self.send_response(code)
            self.send_header("Content-Type", genre)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            for nom, valeur in entetes.items():
                self.send_header("X-" + nom, str(valeur))
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):
            url = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/image":
                    image = cam.lire(apres=int(q.get("apres", 0)), delai=3)
                    self.repondre(200, image, "application/octet-stream", Largeur=cam.largeur,
                                  Hauteur=cam.hauteur, Numero=cam.numero)
                elif url.path == "/reglage":
                    if q.get("nom") in cynove.REGLAGES:
                        cam.regler(q["nom"], q["v"])
                    self.repondre(200, json.dumps(cam.reglages).encode(), "application/json")
                else:
                    self.repondre(200, PAGE, "text/html; charset=utf-8")
            except (cynove.Erreur, KeyError, ValueError) as e:
                self.repondre(503, str(e).encode("utf-8"), "text/plain; charset=utf-8")
            except ConnectionError:
                pass  # page fermée
    return ThreadingHTTPServer(("127.0.0.1", PORT), Pages)


def main():
    largeur = sys.argv[1] if len(sys.argv) > 1 else "800"
    if largeur not in ("800", "1280", "1600"):
        sys.exit("Taille possible : 800, 1280 ou 1600")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S", handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(ICI, "journal.txt"), "w", encoding="utf-8")])
    log.info("%s, Python %s", platform.platform(), platform.python_version())
    try:
        cam = cynove.Camera(int(largeur), attendre=False)
        web = serveur(cam)
    except (cynove.Erreur, OSError) as e:
        sys.exit("Erreur : %s" % e)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    adresse = "http://127.0.0.1:%d" % PORT
    log.info("Page : %s    (Ctrl+C pour arrêter)", adresse)
    if not (hasattr(os, "geteuid") and os.geteuid() == 0):
        webbrowser.open(adresse)
    try:
        while True:
            time.sleep(10)
            try:
                m = cam.mesures()
            except cynove.Erreur:
                continue  # la caméra redémarre
            log.info("%d images, %d incomplètes, %d reprises | luminosité %d/255, pose %.0f ms, gain %d",
                     cam.numero, cam.nb["courtes"], cam.reprises, m["luminosite"], m["pose_ms"], m["gain"])
    except KeyboardInterrupt:
        cam.fermer()


if __name__ == "__main__":
    main()
