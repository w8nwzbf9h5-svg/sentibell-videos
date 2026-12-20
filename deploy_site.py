# Sends site/ext.js to sentibell.com. No secrets: the site accepts it only with this repository's GitHub identity token.
import hashlib, json, os, urllib.error, urllib.request

SITE = "https://sentibell.com"
UA = "sentibell-videos (github actions)"
data = open("site/ext.js", "rb").read()
req = urllib.request.Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.request.quote(SITE, safe=""),
                             headers={"Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"], "User-Agent": UA})
with urllib.request.urlopen(req, timeout=30) as r:
    token = json.loads(r.read())["value"]
req = urllib.request.Request(SITE + "/__ci/ext.js", data=data, method="POST",
                             headers={"Authorization": "Bearer " + token, "User-Agent": UA, "Content-Type": "text/javascript; charset=utf-8", "X-Sha256": hashlib.sha256(data).hexdigest()})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        print(r.status, r.read().decode())
except urllib.error.HTTPError as e:
    raise SystemExit("upload failed: %s %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))
