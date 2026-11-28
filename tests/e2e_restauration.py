"""Serveur réel (runserver + base fichier) : la restauration doit répondre 302, jamais 400.
Lancé par test_restauration_e2e.py."""
import os, sys, threading, time, re, http.client, urllib.parse, uuid
sys.path.insert(0, os.getcwd())
os.environ.update(KIS_DATA_DIR=sys.argv[1], DEBUG="False", KIS_LOCAL_TOKEN="tok123",
                  DJANGO_SETTINGS_MODULE="techplanner.settings")
import django; django.setup()
from django.core.management import call_command
call_command("migrate", interactive=False, verbosity=0)
from django.contrib.auth import get_user_model
get_user_model().objects.create_superuser("kis","k@l","x"*20)
import core.licence_utils as lu, core.middleware as mw
mw.check_license = lambda *a, **k: True
from core import backup_utils as bu
bu.creer_sauvegarde("manuel"); bu.creer_sauvegarde_auto()
PORT=8765
threading.Thread(target=lambda: call_command("runserver", f"127.0.0.1:{PORT}", use_reloader=False, use_threading=True), daemon=True).start()
time.sleep(4)
cookies={}
def req(method, path, body=None, headers=None):
    h={"Cookie":"; ".join(f"{k}={v}" for k,v in cookies.items())}; h.update(headers or {})
    c=http.client.HTTPConnection("127.0.0.1",PORT); c.request(method,path,body,h); r=c.getresponse(); data=r.read().decode("utf8","replace")
    for v in r.msg.get_all("Set-Cookie") or []:
        k,_,rest=v.partition("="); cookies[k]=rest.split(";")[0]
    return r.status, r.getheader("Location"), data
print(req("GET","/__bootstrap/?t=tok123")[:2])
s,_,html=req("GET","/parametres/sauvegardes/"); print("page",s)
m=re.search(r'name="chemin" value="([^"]+)"',html); print(m and m.group(1))
tok=cookies.get("csrftoken")
body=urllib.parse.urlencode({"csrfmiddlewaretoken":tok,"chemin":m.group(1)})
s,loc,d=req("POST","/parametres/sauvegardes/restaurer/",body,{"Content-Type":"application/x-www-form-urlencoded","Referer":f"http://127.0.0.1:{PORT}/"}); print("restaurer",s,loc)
if s==302:
    s,loc,d=req("GET",loc); print("suite",s,loc); 
    if s>=400: print(d[:300])
else: print(d[:400])
for p in ["/","/parametres/sauvegardes/"]:
    s,loc,d=req("GET",p); print(p,s,loc)
