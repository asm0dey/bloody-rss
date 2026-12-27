"""Saves the newest article of each feed. Usage: save_pages.py NAME=FEED_URL... Skips pages already saved."""
import concurrent.futures, pathlib, re, subprocess, sys, time
import xml.etree.ElementTree as ET

OUT = pathlib.Path("trials/private/pages")
OUT.mkdir(parents=True, exist_ok=True)

def get(url):
    r = subprocess.run(["build/save_page", url], capture_output=True, timeout=60)
    return r.returncode, r.stdout, r.stderr.decode().strip().splitlines()[0] if r.stderr else ""

def newest(xml):
    root = ET.fromstring(re.sub(rb"^\s+", b"", xml))
    for e in root.iter():
        if e.tag.split("}")[-1] in ("item", "entry"):
            for l in e:
                if l.tag.split("}")[-1] == "link" and l.get("rel", "alternate") == "alternate":
                    return (l.get("href") or l.text or "").strip()

def one(arg):
    name, feed = arg.split("=", 1)
    file = OUT / f"{name}.html"
    if file.exists(): return f"{name}: already saved"
    try:
        code, body, why = get(feed)
        if code: return f"{name}: FEED {why[:150]}"
        link = newest(body)
        time.sleep(2)
        code, body, why = get(link)
        if code: return f"{name}: PAGE {link} {why[:150]}"
        file.write_bytes(body)
        return f"{name}: {len(body)} bytes {why[:200]}"
    except Exception as e:
        return f"{name}: {type(e).__name__} {e}"[:200]

with concurrent.futures.ThreadPoolExecutor(8) as pool:
    for line in pool.map(one, sys.argv[1:]): print(line, flush=True)
