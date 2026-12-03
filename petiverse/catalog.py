import json
import re
from dataclasses import dataclass
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event
from time import monotonic, time
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PIL import Image

from .importer import (
    FRAME_HEIGHT,
    FRAME_WIDTH,
    MAX_IMAGE,
    MAX_JSON,
    manifest,
    read_bounded,
    validate_package,
)
from .sprites import Clip, Sprite

HOST = "assets.petdex.dev"
MANIFESTS = (
    f"https://{HOST}/manifests/petdex-v2.json",
    f"https://{HOST}/manifests/petdex-v1.json",
)
FIELDS = [
    "slug",
    "displayName",
    "kind",
    "submittedBy",
    "spritesheet",
    "petJson",
    "zip",
    "spriteVersionNumber",
]
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,159}")
MAX_MANIFEST = 8 * 1024 * 1024
CACHE_AGE = 12 * 3600


@dataclass(frozen=True)
class CatalogPet:
    slug: str
    name: str
    category: str
    author: str
    image: str
    metadata: str
    version: int


def trusted_url(url, base=None, *, host=HOST):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) <= 32 for c in url):
        raise ValueError("Invalid Petdex URL")
    target = urljoin(base.rstrip("/") + "/", url) if base else url
    parts = urlsplit(target)
    if (
        parts.scheme != "https"
        or parts.netloc != host
        or (parts.path and not parts.path.startswith("/"))
        or parts.fragment
    ):
        raise ValueError("Invalid Petdex URL")
    return target


class PetdexRedirects(HTTPRedirectHandler):
    def __init__(self, host):
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(
            req, fp, code, msg, headers, trusted_url(newurl, host=self.host)
        )


def fetch(url, limit, *, host=HOST, cancelled=None):
    request = Request(
        trusted_url(url, host=host),
        headers={"User-Agent": "Petiverse/0.2", "Accept-Encoding": "identity"},
    )
    opener = build_opener(ProxyHandler(), PetdexRedirects(host))
    deadline = monotonic() + 35
    try:
        return fetch_response(opener, request, limit, deadline, cancelled)
    except HTTPException as error:
        raise OSError("Incomplete Petdex response") from error


def ensure_running(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise OSError("Petdex operation cancelled")


def fetch_response(opener, request, limit, deadline, cancelled=None):
    ensure_running(cancelled)
    with opener.open(request, timeout=8) as response:
        header = response.headers.get("Content-Length")
        length = int(header) if header is not None else None
        if length is not None and not 0 <= length <= limit:
            raise ValueError("Response too large")
        result = bytearray()
        while monotonic() < deadline:
            ensure_running(cancelled)
            part = response.read1(min(65536, limit + 1 - len(result)))
            ensure_running(cancelled)
            if not part:
                if length is not None and len(result) != length:
                    raise OSError("Incomplete Petdex response")
                return bytes(result)
            result.extend(part)
            if len(result) > limit:
                raise ValueError("Response too large")
    raise TimeoutError("Petdex download exceeded time limit")


def parse_manifest(raw):
    payload = manifest(raw)
    rows = payload.get("pets")
    if (
        not isinstance(rows, list)
        or len(rows) > 20000
        or payload.get("total", len(rows)) != len(rows)
    ):
        raise ValueError("Invalid Petdex manifest")
    compact = payload.get("v") == 2
    if compact and payload.get("fields") != FIELDS:
        raise ValueError("Unknown Petdex manifest schema")
    base = trusted_url(payload.get("assetBase")) if compact else None
    result = {}
    for raw_row in rows:
        if compact:
            if not isinstance(raw_row, list) or len(raw_row) != len(FIELDS):
                continue
            row = dict(zip(FIELDS, raw_row))
        elif isinstance(raw_row, dict):
            row = raw_row
        else:
            continue
        slug, name = row.get("slug"), row.get("displayName")
        version = row.get("spriteVersionNumber", 1)
        if (
            not isinstance(slug, str)
            or not SLUG.fullmatch(slug)
            or not isinstance(name, str)
            or not name.strip()
            or type(version) is not int
            or version not in (1, 2)
        ):
            continue
        try:
            image = trusted_url(
                row.get("spritesheet" if compact else "spritesheetUrl"), base
            )
            metadata = trusted_url(
                row.get("petJson" if compact else "petJsonUrl"), base
            )
        except ValueError:
            continue
        category, author = row.get("kind"), row.get("submittedBy")
        result[slug] = CatalogPet(
            slug,
            " ".join(name.split())[:100],
            category[:60] if isinstance(category, str) else "",
            " ".join(author.split())[:100] if isinstance(author, str) else "",
            image,
            metadata,
            version,
        )
    if rows and not result:
        raise ValueError("No compatible catalog entries")
    return result


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            staging = Path(stream.name)
            stream.write(data)
        staging.replace(path)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


class CatalogRepository:
    def __init__(self, cache_dir, importer, download=fetch):
        self.cache = cache_dir
        self.importer = importer
        self.download = download
        self.cancelled = Event()

    def read(self, url, limit, *, host=HOST):
        ensure_running(self.cancelled)
        if self.download is fetch or host != HOST:
            data = fetch(url, limit, host=host, cancelled=self.cancelled)
        else:
            data = self.download(url, limit)
        ensure_running(self.cancelled)
        return data

    def entries(self, force=False):
        ensure_running(self.cancelled)
        path = self.cache / "manifest.json"
        cached = None
        try:
            if path.stat().st_size <= MAX_MANIFEST:
                cached = parse_manifest(path.read_bytes())
                if not force and time() - path.stat().st_mtime < CACHE_AGE:
                    return cached, False
        except (OSError, ValueError, RecursionError):
            pass
        for endpoint in MANIFESTS:
            try:
                raw = self.read(endpoint, MAX_MANIFEST)
                entries = parse_manifest(raw)
            except (OSError, ValueError, RecursionError):
                continue
            try:
                atomic_write(path, raw)
            except OSError:
                pass
            return entries, False
        ensure_running(self.cancelled)
        if cached is not None:
            return cached, True
        raise OSError("Petdex manifest unavailable")

    def package(self, pet):
        metadata = manifest(self.read(pet.metadata, MAX_JSON))

        metadata.setdefault("displayName", pet.name)
        image = self.read(pet.image, MAX_IMAGE)
        return metadata, validate_package(metadata, image)

    def preview(self, pet):
        from hashlib import sha256

        key = sha256(f"{pet.image}\n{pet.metadata}\n{pet.version}".encode()).hexdigest()
        destination = self.cache / "previews" / f"{key}.png"
        description_file = destination.with_suffix(".json")
        try:
            with description_file.open("rb") as reader:
                saved = manifest(read_bounded(reader, MAX_JSON))
            durations = tuple(saved["durations"])
            if not 1 <= len(durations) <= 6 or any(
                type(n) is not int or not 1 <= n <= 1000 for n in durations
            ):
                raise ValueError
            description = saved["description"]
            if not isinstance(description, str) or len(description) > 600:
                raise ValueError
            if destination.stat().st_size > 1024 * 1024:
                raise ValueError
            with Image.open(destination, formats=("PNG",)) as cached:
                if cached.size != (96 * len(durations), 104):
                    raise ValueError
                cached.verify()
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            SyntaxError,
            Image.DecompressionBombError,
        ):
            metadata, package = self.package(pet)
            durations = package.clips["idle"].durations
            target = Image.new("RGBA", (96 * len(durations), 104))
            with Image.open(BytesIO(package.sheet)) as source:
                for i in range(len(durations)):
                    box = (i * FRAME_WIDTH, 0, (i + 1) * FRAME_WIDTH, FRAME_HEIGHT)
                    frame = (
                        source.crop(box)
                        .convert("RGBA")
                        .resize((96, 104), Image.Resampling.NEAREST)
                    )
                    target.paste(frame, (96 * i, 0))
            description = metadata.get("description")
            description = (
                " ".join(description.split())[:600]
                if isinstance(description, str)
                else ""
            )
            buffer = BytesIO()
            target.save(buffer, format="PNG")
            ensure_running(self.cancelled)
            atomic_write(destination, buffer.getvalue())
            atomic_write(
                description_file,
                json.dumps(
                    {
                        "description": description,
                        "durations": durations,
                    },
                    ensure_ascii=False,
                ).encode(),
            )
            self.prune_previews()
        return Sprite(destination, 96, 104, {"idle": Clip(0, durations)}), description

    def prune_previews(self):
        paths = sorted(
            (self.cache / "previews").glob("*.png"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for path in paths[80:]:
            path.unlink(missing_ok=True)
            path.with_suffix(".json").unlink(missing_ok=True)

    def install(self, pet):
        _, package = self.package(pet)
        ensure_running(self.cancelled)
        return self.importer.install_package(package, pet.slug)
