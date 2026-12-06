"""
Smart Lawyer social auto-publisher.

Runs from GitHub Actions every hour. Reads posts/schedule.json, publishes every
entry whose publish_at has passed and that is not yet in posts/published.json,
then records the result so nothing is posted twice.

Platforms: instagram (feed image, carousel, story), linkedin (text + images),
x (single post or thread, with images). TikTok is not automated: its Content
Posting API needs an app audit before posts can be public.

All credentials come from environment variables (GitHub Secrets). Set
DRY_RUN=1 to print what would be posted without calling any API.
"""
import datetime as dt
import json
import mimetypes
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SCHEDULE = ROOT / "posts" / "schedule.json"
LOG = ROOT / "posts" / "published.json"
DRY = os.getenv("DRY_RUN", "0") == "1"
ONLY = os.getenv("ONLY_ID", "").strip()  # optional: publish one id now, ignoring time

# Public base URL of the repo's raw files. Instagram fetches images from a public URL.
RAW_BASE = os.getenv("RAW_BASE", "").rstrip("/")  # e.g. https://raw.githubusercontent.com/<owner>/<repo>/main

GRAPH = "https://graph.facebook.com/" + os.getenv("META_GRAPH_VERSION", "v21.0")
LI_VERSION = os.getenv("LINKEDIN_VERSION", "202501")


def env(name):
    v = os.getenv(name, "").strip()
    if not v and not DRY:
        raise RuntimeError(f"missing secret {name}")
    return v


def public_url(path):
    if path.startswith("http"):
        return path
    if not RAW_BASE:
        raise RuntimeError("RAW_BASE is not set; Instagram needs public image URLs")
    return f"{RAW_BASE}/{path.lstrip('/')}"


def check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"{r.request.method} {r.url.split('?')[0]} -> {r.status_code}: {r.text[:500]}")
    return r.json() if r.content else {}


# ---------------- Instagram (Graph API content publishing) ----------------
def ig_wait(container_id, token):
    for _ in range(30):
        s = check(requests.get(f"{GRAPH}/{container_id}", params={"fields": "status_code", "access_token": token}))
        if s.get("status_code") in ("FINISHED", None):
            return
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram could not process media {container_id}")
        time.sleep(5)
    raise RuntimeError("Instagram media processing timed out")


def post_instagram(p):
    uid, token = env("IG_USER_ID"), env("IG_ACCESS_TOKEN")
    imgs = [public_url(i) for i in p.get("images", [])]
    kind = p.get("kind", "carousel" if len(imgs) > 1 else "image")
    if DRY:
        return {"dry_run": True, "kind": kind, "images": imgs}
    if kind == "carousel":
        children = []
        for u in imgs[:10]:
            c = check(requests.post(f"{GRAPH}/{uid}/media", data={"image_url": u, "is_carousel_item": "true", "access_token": token}))
            ig_wait(c["id"], token)
            children.append(c["id"])
        parent = check(requests.post(f"{GRAPH}/{uid}/media", data={"media_type": "CAROUSEL", "children": ",".join(children), "caption": p.get("text", ""), "access_token": token}))
    elif kind == "story":
        parent = check(requests.post(f"{GRAPH}/{uid}/media", data={"media_type": "STORIES", "image_url": imgs[0], "access_token": token}))
    else:
        parent = check(requests.post(f"{GRAPH}/{uid}/media", data={"image_url": imgs[0], "caption": p.get("text", ""), "access_token": token}))
    ig_wait(parent["id"], token)
    pub = check(requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": parent["id"], "access_token": token}))
    return {"id": pub.get("id")}


# ---------------- LinkedIn (Posts API) ----------------
def li_headers(token):
    return {"Authorization": f"Bearer {token}", "LinkedIn-Version": LI_VERSION, "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"}


def li_upload(path, token, author):
    init = check(requests.post("https://api.linkedin.com/rest/images?action=initializeUpload", headers=li_headers(token), json={"initializeUploadRequest": {"owner": author}}))["value"]
    with open(ROOT / path, "rb") as f:
        r = requests.put(init["uploadUrl"], data=f.read(), headers={"Authorization": f"Bearer {token}"})
    if r.status_code >= 400:
        raise RuntimeError(f"LinkedIn image upload failed {r.status_code}: {r.text[:300]}")
    return init["image"]


def post_linkedin(p):
    token, author = env("LINKEDIN_ACCESS_TOKEN"), env("LINKEDIN_AUTHOR_URN")  # urn:li:organization:123 or urn:li:person:abc
    imgs = p.get("images", [])
    if DRY:
        return {"dry_run": True, "images": imgs}
    body = {"author": author, "commentary": p.get("text", ""), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    ids = [li_upload(i, token, author) for i in imgs[:20]]
    if len(ids) == 1:
        body["content"] = {"media": {"id": ids[0]}}
    elif ids:
        body["content"] = {"multiImage": {"images": [{"id": i} for i in ids]}}
    r = requests.post("https://api.linkedin.com/rest/posts", headers=li_headers(token), json=body)
    check(r)
    return {"id": r.headers.get("x-restli-id")}


# ---------------- X (API v2, OAuth 1.0a user context) ----------------
def x_auth():
    from requests_oauthlib import OAuth1
    return OAuth1(env("X_API_KEY"), env("X_API_SECRET"), env("X_ACCESS_TOKEN"), env("X_ACCESS_SECRET"))


def x_upload(path, auth):
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    with open(ROOT / path, "rb") as f:
        r = requests.post("https://api.x.com/2/media/upload", auth=auth,
                          files={"media": (Path(path).name, f, mime)}, data={"media_category": "tweet_image"})
    d = check(r)
    return (d.get("data") or {}).get("id") or d.get("media_id_string")


def post_x(p):
    tweets = p.get("thread") or [{"text": p.get("text", ""), "images": p.get("images", [])}]
    if DRY:
        return {"dry_run": True, "tweets": len(tweets)}
    auth = x_auth()
    prev, ids = None, []
    for t in tweets:
        body = {"text": t["text"]}
        media = [x_upload(i, auth) for i in t.get("images", [])[:4]]
        if media:
            body["media"] = {"media_ids": media}
        if prev:
            body["reply"] = {"in_reply_to_tweet_id": prev}
        prev = check(requests.post("https://api.x.com/2/tweets", auth=auth, json=body))["data"]["id"]
        ids.append(prev)
        time.sleep(2)
    return {"ids": ids}


HANDLERS = {"instagram": post_instagram, "linkedin": post_linkedin, "x": post_x}


def main():
    posts = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    now = dt.datetime.now(dt.timezone.utc)
    failures = 0
    for p in posts:
        pid = p["id"]
        if pid in log and log[pid].get("ok"):
            continue
        if p.get("enabled", True) is False and pid != ONLY:
            continue
        due = dt.datetime.fromisoformat(p["publish_at"])
        if ONLY:
            if pid != ONLY:
                continue
        elif due > now:
            continue
        h = HANDLERS.get(p["platform"])
        if not h:
            print(f"skip {pid}: platform {p['platform']} is not automated")
            continue
        print(f"publishing {pid} ({p['platform']}, due {p['publish_at']})")
        try:
            res = h(p)
            if not DRY:
                log[pid] = {"ok": True, "at": now.isoformat(), "result": res}
            print("  ok", res)
        except Exception as e:  # keep going with the other posts; record the error
            failures += 1
            log[pid] = {"ok": False, "at": now.isoformat(), "error": str(e)[:800]}
            print("  FAILED", e)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
