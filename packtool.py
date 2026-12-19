"""Small packwiz-format pack manager for the Rajey Modern pack.

Commands (run from the pack folder):
  python packtool.py add <modrinth-slug> [--client]   add the newest 1.21.1 NeoForge version of a mod
  python packtool.py update [<slug>...]                update mods (all, or the ones named) to their newest version
  python packtool.py remove <slug-or-filename>         remove a mod
  python packtool.py refresh                           rebuild index.toml after hand edits (config changes etc.)
  python packtool.py import <instance-folder> <server-mods-folder>   (one-time build from an instance)

Then: bump nothing, just commit + push. Clients and the server update on their next launch/restart.
"""
import hashlib, json, os, re, shutil, sys, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "rajey-pack-tool/1.0"}
MC, LOADER = "1.21.1", "neoforge"
# files in the pack folder that are not part of the pack itself
IGNORE_TOP = {"pack.toml", "index.toml", "packtool.py", "README.md", ".git", ".gitignore",
              ".gitattributes", ".packwizignore", "prism", "dist", "__pycache__"}
IGNORE_FILES = {"config/simplebackups-common.toml"}  # server keeps its own backup settings


def api(path, body=None):
    url = "https://api.modrinth.com/v2" + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={**UA, **({"Content-Type": "application/json"} if data else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def h(path, algo):
    d = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            d.update(chunk)
    return d.hexdigest()


def q(s):
    return json.dumps(s, ensure_ascii=False)  # TOML basic strings; keep emoji etc. as UTF-8, not \u surrogates


def write_meta(folder, slug, name, filename, side, url, sha512, project_id, version_id):
    # packwiz-installer's TOML reader rejects emoji, so keep display names plain ASCII
    name = re.sub(r"\s+", " ", name.encode("ascii", "ignore").decode()).strip() or slug
    os.makedirs(os.path.join(ROOT, folder), exist_ok=True)
    txt = (f"name = {q(name)}\nfilename = {q(filename)}\nside = {q(side)}\n\n"
           f"[download]\nurl = {q(url)}\nhash-format = \"sha512\"\nhash = {q(sha512)}\n\n"
           f"[update]\n[update.modrinth]\nmod-id = {q(project_id)}\nversion = {q(version_id)}\n")
    p = os.path.join(ROOT, folder, slug + ".pw.toml")
    if os.path.exists(p):  # keep the player-choice settings when a mod is updated
        old = re.search(r"^\[option\]\n(?:(?!\[).*\n?)*", open(p, encoding="utf-8").read(), re.M)
        if old:
            txt = txt.replace("[update]\n", old.group(0).rstrip() + "\n\n[update]\n", 1)
    with open(p, "w", newline="\n", encoding="utf-8") as f:
        f.write(txt)
    return p


def read_meta(p):
    t = open(p, encoding="utf-8").read()
    g = lambda k: (re.search(rf'^{k} = "(.*)"$', t, re.M) or [None, None])[1]
    return {"name": g("name"), "filename": g("filename"), "side": g("side"), "mod-id": g("mod-id"), "version": g("version")}


def metas(folder="mods"):
    d = os.path.join(ROOT, folder)
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".pw.toml")) if os.path.isdir(d) else []


def refresh():
    entries = []
    for dp, dns, fns in os.walk(ROOT):
        rel_dir = os.path.relpath(dp, ROOT).replace("\\", "/")
        if rel_dir == ".":
            dns[:] = [d for d in dns if d not in IGNORE_TOP]
            fns = [f for f in fns if f not in IGNORE_TOP]
        for fn in fns:
            rel = (fn if rel_dir == "." else rel_dir + "/" + fn)
            if rel in IGNORE_FILES:
                continue
            e = f'[[files]]\nfile = {q(rel)}\nhash = {q(h(os.path.join(dp, fn), "sha256"))}\n'
            if fn.endswith(".pw.toml"):
                e += "metafile = true\n"
            if rel == "options.txt":
                e += "preserve = true\n"
            # player-choice mods go last, ordered by name, so the tick-box list reads well
            opt = ""
            if fn.endswith(".pw.toml"):
                t = open(os.path.join(dp, fn), encoding="utf-8").read()
                if re.search(r"^optional = true", t, re.M):
                    opt = re.search(r'^name = "(.*)"$', t, re.M)[1]
            entries.append(((opt, rel), e))
    entries.sort()
    idx = 'hash-format = "sha256"\n\n' + "\n".join(e for _, e in entries)
    with open(os.path.join(ROOT, "index.toml"), "w", newline="\n", encoding="utf-8") as f:
        f.write(idx)
    pt = os.path.join(ROOT, "pack.toml")
    t = open(pt, encoding="utf-8").read()
    t = re.sub(r'(\[index\][^\[]*?hash = ")[0-9a-f]*(")', lambda m: m.group(1) + h(os.path.join(ROOT, "index.toml"), "sha256") + m.group(2), t, flags=re.S)
    with open(pt, "w", newline="\n", encoding="utf-8") as f:
        f.write(t)
    print(f"index.toml: {len(entries)} files")


def newest(project, loaders=(LOADER,)):
    vs = api(f"/project/{project}/version?" + urllib.parse.urlencode({"loaders": json.dumps(list(loaders)), "game_versions": json.dumps([MC])}))
    vs = [v for v in vs if v["version_type"] == "release"] or vs
    return vs[0] if vs else None


def primary(v):
    return next((f for f in v["files"] if f.get("primary")), v["files"][0])


def cmd_add(slug, side="both"):
    proj = api(f"/project/{slug}")
    loaders = (LOADER,) if proj["project_type"] == "mod" else ("minecraft", "iris", "optifine", "vanilla", LOADER)
    folder = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}.get(proj["project_type"], "mods")
    if folder != "mods":
        side = "client"
    v = newest(proj["id"], loaders)
    if not v:
        sys.exit(f"No {MC} {LOADER} version of {slug} on Modrinth.")
    f = primary(v)
    write_meta(folder, proj["slug"], proj["title"], f["filename"], side, f["url"], f["hashes"]["sha512"], proj["id"], v["id"])
    print(f"added {proj['title']} {v['version_number']} ({side})")
    for dep in v.get("dependencies", []):
        if dep["dependency_type"] == "required" and dep.get("project_id"):
            have = any(read_meta(p)["mod-id"] == dep["project_id"] for p in metas())
            if not have:
                print(f"  needs dependency {dep['project_id']} -> adding")
                cmd_add(dep["project_id"], side)
    refresh()


def cmd_update(names):
    for p in metas("mods") + metas("resourcepacks") + metas("shaderpacks"):
        m = read_meta(p)
        slug = os.path.basename(p)[:-8]
        if names and slug not in names:
            continue
        if not m["mod-id"]:
            continue
        if re.search(r"^pin = true", open(p, encoding="utf-8").read(), re.M) and slug not in names:
            print(f"pinned, skipped: {m['name']}")
            continue
        loaders = (LOADER,) if "/mods/" in p.replace("\\", "/") else ("minecraft", "iris", "optifine", "vanilla", LOADER)
        v = newest(m["mod-id"], loaders)
        if v and v["id"] != m["version"]:
            f = primary(v)
            write_meta(os.path.basename(os.path.dirname(p)), slug, m["name"], f["filename"], m["side"], f["url"], f["hashes"]["sha512"], m["mod-id"], v["id"])
            print(f"updated {m['name']}: {m['filename']} -> {f['filename']}")
    refresh()


def cmd_remove(key):
    for p in metas("mods") + metas("resourcepacks") + metas("shaderpacks"):
        if os.path.basename(p)[:-8] == key or read_meta(p)["filename"] == key:
            os.remove(p); print("removed", p); refresh(); return
    for folder in ("mods", "resourcepacks", "shaderpacks"):
        fp = os.path.join(ROOT, folder, key)
        if os.path.exists(fp):
            os.remove(fp); print("removed", fp); refresh(); return
    sys.exit("not found: " + key)


def cmd_import(inst, server_mods):
    server = set(os.listdir(server_mods))
    for folder in ("mods", "resourcepacks", "shaderpacks"):
        src = os.path.join(inst, folder)
        files = [f for f in sorted(os.listdir(src)) if os.path.isfile(os.path.join(src, f)) and not f.endswith(".txt")]
        sha1 = {h(os.path.join(src, f), "sha1"): f for f in files}
        found = api("/version_files", {"hashes": list(sha1), "algorithm": "sha1"})
        projects = {}
        ids = list({v["project_id"] for v in found.values()})
        for i in range(0, len(ids), 100):
            for pr in api("/projects?" + urllib.parse.urlencode({"ids": json.dumps(ids[i:i + 100])})):
                projects[pr["id"]] = pr
        used = set()
        for s1, fn in sha1.items():
            side = ("both" if fn in server else "client") if folder == "mods" else "client"
            v = found.get(s1)
            if v:
                f = next(x for x in v["files"] if x["hashes"]["sha1"] == s1)
                pr = projects[v["project_id"]]
                slug = pr["slug"] if pr["slug"] not in used else pr["slug"] + "-" + v["id"][:4]
                used.add(slug)
                write_meta(folder, slug, pr["title"], fn, side, f["url"], f["hashes"]["sha512"], pr["id"], v["id"])
            else:
                os.makedirs(os.path.join(ROOT, folder), exist_ok=True)
                shutil.copy2(os.path.join(src, fn), os.path.join(ROOT, folder, fn))
                print(f"  not on Modrinth, file included directly: {folder}/{fn} ({side})")
        print(f"{folder}: {len(files)} files, {len(found)} via Modrinth")
    for d in ("config", "defaultconfigs"):
        s = os.path.join(inst, d)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(ROOT, d), dirs_exist_ok=True)
    refresh()


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit()
    c = a[0]
    if c == "add":
        cmd_add(a[1], "client" if "--client" in a else "both")
    elif c == "update":
        cmd_update(a[1:])
    elif c == "remove":
        cmd_remove(a[1])
    elif c == "refresh":
        refresh()
    elif c == "import":
        cmd_import(a[1], a[2])
    else:
        print(__doc__)
