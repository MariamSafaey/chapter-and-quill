"""Copy the app's static files to public/ so Vercel serves them from its CDN.

Vercel serves a `public/` folder at the site root without invoking the Python
function, which is the right place for fonts, CSS, JS and cover images: they
never change between requests, and a CDN hit costs neither a cold start nor a
function invocation.

`app/static` stays the single source of truth. This runs in the Vercel build
(see buildCommand in vercel.json) so the copy is always the current files, and
if it ever does not run, Flask still serves /static itself from app/static.

    python build_vercel.py
"""
import filecmp
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ROOT, "app", "static")
TARGET = os.path.join(ROOT, "public", "static")


def sync(source, target):
    copied = 0
    for folder, _dirs, files in os.walk(source):
        relative = os.path.relpath(folder, source)
        destination = os.path.join(target, relative) if relative != "." else target
        os.makedirs(destination, exist_ok=True)
        for name in files:
            src = os.path.join(folder, name)
            dst = os.path.join(destination, name)
            if os.path.exists(dst) and filecmp.cmp(src, dst, shallow=False):
                continue
            shutil.copy2(src, dst)
            copied += 1
    return copied


def main():
    if not os.path.isdir(SOURCE):
        print(f"build: no static folder at {SOURCE}; nothing to copy")
        return 0
    copied = sync(SOURCE, TARGET)
    total = sum(len(files) for _folder, _dirs, files in os.walk(TARGET))
    print(f"build: public/static holds {total} files ({copied} refreshed from app/static)")
    return 0


if __name__ == "__main__":
    # A build step that fails takes the whole deploy down with it; the site
    # works without this copy, so a problem here is reported and survived.
    try:
        sys.exit(main())
    except Exception as error:
        print(f"build: could not refresh public/static ({error}); Flask will serve /static instead")
        sys.exit(0)
