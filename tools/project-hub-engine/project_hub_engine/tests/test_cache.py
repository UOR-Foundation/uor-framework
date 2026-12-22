import io
import os
import tempfile
import zipfile

from project_hub_engine.addressing import Addressing, UORJSONAddressor
from project_hub_engine.cache import NormalizerCache
from project_hub_engine.manifest import build_artifact
from project_hub_engine.normalizers import TEXT, sha256_hex


RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  [{extra}]" if extra else ""))


ADDRESSING = Addressing()
ADDRESSOR = UORJSONAddressor(ADDRESSING)
BUMPED = Addressing(version="0.4.0")
ALT_PROFILE = Addressing(profile="uor-addr-2")

md = b"# Title\nbody with trailing  \nmore\n"
js = b'{"b":2,"a":1}'


def make_zip(mtime):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in [
            ("word/document.xml", b"<w:p>x</w:p>"),
            ("[Content_Types].xml", b"<T/>"),
        ]:
            info = zipfile.ZipInfo(name, date_time=mtime)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buf.getvalue()


def content_digest(artifact):
    return artifact.content.digest if artifact.content else None


c = NormalizerCache(addressing=ADDRESSING)
for name, data in [
    ("a.md", md),
    ("b.json", js),
    ("c.docx", make_zip((2026, 1, 1, 0, 0, 0))),
]:
    cold = build_artifact("s", name, data, addressor=ADDRESSOR)
    warm1 = build_artifact("s", name, data, addressor=ADDRESSOR, cache=c)
    warm2 = build_artifact("s", name, data, addressor=ADDRESSOR, cache=c)
    same = (
        cold.normalizer == warm1.normalizer == warm2.normalizer
        and content_digest(cold) == content_digest(warm1) == content_digest(warm2)
    )
    check(f"cache never changes result: {name}", same)

check("cache actually hit", c.hits >= 3, str(c.stats()))

c2 = NormalizerCache(addressing=ADDRESSING)
build_artifact("s", "a.md", md, addressor=ADDRESSOR, cache=c2)
hits_before = c2.hits
_ = build_artifact("s", "a.md", md + b"changed\n", addressor=ADDRESSOR, cache=c2)
check("changed content misses (structural invalidation)", c2.hits == hits_before)

sp = build_artifact("s", "a.md", b"one  \ntwo\n", addressor=ADDRESSOR, cache=c2)
nosp = build_artifact("s", "a.md", b"one\ntwo\n", addressor=ADDRESSOR, cache=c2)
check(
    "markdown trailing spaces still distinguished through cache",
    content_digest(sp) != content_digest(nosp),
)

c3 = NormalizerCache(addressing=ADDRESSING)
z1 = build_artifact(
    "r", "r.docx", make_zip((2026, 1, 1, 0, 0, 0)), addressor=ADDRESSOR, cache=c3
)
z2 = build_artifact(
    "r", "r.docx", make_zip((2026, 8, 13, 9, 0, 0)), addressor=ADDRESSOR, cache=c3
)
check("zip drift: bytes differ", z1.bytes_digest != z2.bytes_digest)
check("zip drift: content agrees", content_digest(z1) == content_digest(z2))
check(
    "zip drift: distinct bytes are distinct keys (no false hit)",
    c3.hits == 0,
    str(c3.stats()),
)

c4 = NormalizerCache(addressing=ADDRESSING)
b1 = build_artifact("x", "broken.json", b"{not json", addressor=ADDRESSOR, cache=c4)
b2 = build_artifact("x", "broken.json", b"{not json", addressor=ADDRESSOR, cache=c4)
check("malformed file falls back to identity", b1.content is None and b1.normalizer == "identity/1")
check("fallback is cached (no reparse)", c4.hits == 1 and b2.normalizer == "identity/1")

with tempfile.TemporaryDirectory() as directory:
    path = os.path.join(directory, "cache.json")

    saved = NormalizerCache(path=path, addressing=ADDRESSING)
    build_artifact("s", "a.md", md, addressor=ADDRESSOR, cache=saved)
    saved.save()

    reopened = NormalizerCache(path=path, addressing=ADDRESSING)
    build_artifact("s", "a.md", md, addressor=ADDRESSOR, cache=reopened)
    check("cache persists across reopen", reopened.hits == 1)

    migrated = NormalizerCache(path=path, addressing=BUMPED)
    check("version bump invalidates wholesale", migrated.invalidated)
    check(
        "post-migration lookup is a miss",
        migrated.get(sha256_hex(md), TEXT) is None,
    )

    alt_profile = NormalizerCache(path=path, addressing=ALT_PROFILE)
    check("profile change invalidates wholesale", alt_profile.invalidated)
    check(
        "post-profile-change lookup is a miss",
        alt_profile.get(sha256_hex(md), TEXT) is None,
    )

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("{truncated")
    corrupt = NormalizerCache(path=path, addressing=ADDRESSING)
    check("corrupt cache degrades to empty", len(corrupt._entries) == 0)
    build_artifact("s", "a.md", md, addressor=ADDRESSOR, cache=corrupt)
    check("corrupt cache still produces correct result", corrupt._entries != {})

with tempfile.TemporaryDirectory() as directory:
    path = os.path.join(directory, "nested", "cache.json")
    c5 = NormalizerCache(path=path, addressing=ADDRESSING)
    build_artifact("s", "a.md", md, addressor=ADDRESSOR, cache=c5)
    c5.save()
    check("save creates parent dirs", os.path.exists(path))
    check(
        "no temp files left behind",
        [name for name in os.listdir(os.path.dirname(path)) if name.endswith(".tmp")] == [],
    )

print()
passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} passed")
if passed != len(RESULTS):
    print("FAILURES:", [name for name, ok in RESULTS if not ok])
