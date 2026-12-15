"""Builds the LiffnerLab website into _site/.

Reads the text files in data/, fetches the publication list from ORCID
(falling back to data/publications_fallback.json if ORCID can't be reached),
and fills in the page templates in templates/.

Run locally with:  python build.py
"""

import html
import json
import re
import shutil
import sys
import urllib.request
from datetime import date
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "_site"
HEADERS = {"Accept": "application/json", "User-Agent": "lab-website-builder"}


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def md(text):
    """Tiny formatter: *italic* and [link text](url). Everything else is escaped."""
    if not text:
        return Markup("")
    s = html.escape(str(text), quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    return Markup(s)


def get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def norm(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def crossref_authors(doi):
    try:
        msg = get_json(f"https://api.crossref.org/works/{doi}")["message"]
        out = []
        for a in msg.get("author", []):
            fam = a.get("family", "")
            initials = "".join(p[0] for p in re.split(r"[\s\-.]+", a.get("given", "")) if p)
            if fam:
                out.append(f"{fam} {initials}".strip())
        return out
    except Exception:
        return []


def fetch_orcid(orcid, fallback):
    """Return a list of works from ORCID, or None if ORCID can't be reached."""
    try:
        groups = get_json(f"https://pub.orcid.org/v3.0/{orcid}/works")["group"]
    except Exception as e:
        print(f"ORCID unavailable ({e}); using fallback list.", file=sys.stderr)
        return None
    known_authors = {(p.get("doi") or "").lower(): p["authors"] for p in fallback}
    works = []
    for g in groups:
        s = g["work-summary"][0]
        doi = None
        for ext in (s.get("external-ids") or {}).get("external-id", []):
            if ext.get("external-id-type") == "doi":
                doi = ext.get("external-id-value", "").lower().replace("https://doi.org/", "")
                break
        year = ((s.get("publication-date") or {}).get("year") or {}).get("value")
        journal = (s.get("journal-title") or {}).get("value") or ""
        works.append({
            "title": s["title"]["title"]["value"].rstrip("."),
            "journal": journal,
            "year": int(year) if year else 0,
            "doi": doi,
            "type": s.get("type", ""),
            "authors": known_authors.get(doi or "", None),
        })
    for w in works:
        if w["authors"] is None:
            w["authors"] = crossref_authors(w["doi"]) if w["doi"] else []
    return works


def split_publications(works):
    def is_preprint(w):
        j = w["journal"].lower()
        return w.get("type") == "preprint" or "rxiv" in j or (w["doi"] or "").startswith("10.1101/")

    published = [w for w in works if not is_preprint(w)]
    titles = {norm(w["title"]) for w in published}
    # Keep a preprint only until its journal version appears.
    preprints = [w for w in works if is_preprint(w) and norm(w["title"]) not in titles]
    key = lambda w: (-w["year"], w["title"])
    return sorted(published, key=key), sorted(preprints, key=key)


def format_authors(authors, highlight="Liffner", limit=None):
    names = list(authors)
    if limit and len(names) > limit:
        names = names[: limit - 1] + ["…", names[-1]]
    parts = [f"<strong>{html.escape(n)}</strong>" if n.startswith(highlight) else html.escape(n) for n in names]
    return Markup(", ".join(parts))



KINDS = {".docx": "Word", ".xlsx": "Excel", ".pptx": "PowerPoint", ".pdf": "PDF", ".png": "PNG image", ".jpg": "JPEG image", ".zip": "Zip"}


def human_size(n):
    for unit in ["bytes", "kB", "MB", "GB"]:
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "kB") or n >= 10 else f"{n:.1f} {unit}"
        n /= 1000


def file_type(path):
    path = Path(path)
    kind = KINDS.get(path.suffix.lower(), path.suffix.lstrip(".").upper())
    return f"{kind} · {human_size(path.stat().st_size)}" if path.exists() else kind


def add_workshop_bundles(workshop, kit):
    """Zip only the files each workshop format needs, and fill in file types and sizes."""
    import zipfile
    for stage in workshop.get("stages", []):
        for sec in stage.get("sections", []):
            for f in sec.get("files", []):
                src = OUT / f["href"] if f.get("href") else kit / f["file"]
                f.setdefault("type", file_type(src))
    common = workshop.get("bundle_common", [])
    for fmt in workshop.get("formats", []):
        if not fmt.get("zip"):
            continue
        name = fmt["zip"]
        dest = OUT / "static" / "workshop" / f"{name}.zip"
        files = common + fmt.get("bundle", [])
        readme = (f"EXPANSION MICROSCOPY WORKSHOP: {fmt['name']} version\n\n"
                  f"Everything specific to running the {fmt['name'].lower()} workshop ({fmt['days']}, lab manual {fmt['manual']}).\n"
                  "Text in [square brackets] is a placeholder for you to fill in.\n"
                  "The teaching slides, facilitator resources, advertising kit and organiser workbook are in the full kit:\n"
                  "https://liffnerlab.github.io/LiffnerLabWebsite/workshop.html\n\n"
                  "Files:\n" + "\n".join("  " + f for f in files) + "\n")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{name}/README.txt", readme)
            for f in files:
                z.write(kit / f, f"{name}/{f}")
        fmt["zip_href"] = f"static/workshop/{name}.zip"
        fmt["zip_size"] = human_size(dest.stat().st_size)
    full = OUT / "static" / "workshop" / "ExM_Workshop_Resources.zip"
    if full.exists():
        workshop["full_size"] = human_size(full.stat().st_size)

def main():
    site = load("site.yml")
    fallback = json.load(open(DATA / "publications_fallback.json", encoding="utf-8"))
    works = fetch_orcid(site["orcid"], fallback) or fallback
    hidden = {str(d).lower() for d in (load("hidden_publications.yml") or [])}
    works = [w for w in works if (w.get("doi") or "").lower() not in hidden]
    published, preprints = split_publications(works)

    by_doi = {(w["doi"] or "").lower(): w for w in published + preprints}
    featured = [by_doi[d.lower()] for d in (load("featured.yml") or []) if d.lower() in by_doi]

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    env.filters["md"] = md
    env.filters["authors"] = format_authors
    ctx = dict(
        workshop=load("workshop.yml") or {},
        resources=load("resources.yml") or {},
        site=site,
        research=load("research.yml") or [],
        expansion=load("expansion.yml") or {},
        people=load("people.yml") or {},
        news=load("news.yml") or [],
        gallery=load("gallery.yml") or [],
        featured=featured,
        published=published,
        preprints=preprints,
        year=date.today().year,
        build_id=__import__("time").strftime("%Y%m%d%H%M%S"),
    )

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "static", OUT / "static")
    # Zip the ExM workshop kit so it can be downloaded in one go
    kit = OUT / "static" / "workshop" / "ExM_Workshop_Resources"
    if kit.exists():
        import shutil as _sh
        _sh.make_archive(str(OUT / "static" / "workshop" / "ExM_Workshop_Resources"), "zip", root_dir=kit.parent, base_dir=kit.name)
        add_workshop_bundles(ctx["workshop"], kit)
    for page in ["index.html", "publications.html", "news.html", "workshop.html", "resources.html"]:
        (OUT / page).write_text(env.get_template(page).render(**ctx, page=page), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    cname = ROOT / "CNAME"
    if cname.exists():
        shutil.copy(cname, OUT / "CNAME")
    print(f"Built {len(published)} publications, {len(preprints)} preprints, {len(featured)} featured.")


if __name__ == "__main__":
    main()
