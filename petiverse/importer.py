import hashlib
import json
import os
import re
import stat
import unicodedata
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import RLock
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as DeflateError

from PIL import Image

from .pets import PetDefinition
from .social.personality import profile_for
from .sprites import Clip, Sprite

MAX_JSON = 128 * 1024
MAX_IMAGE = 20 * 1024 * 1024
MAX_ZIP = 48 * 1024 * 1024
MAX_ENTRIES = 128
FRAME_WIDTH, FRAME_HEIGHT = 192, 208
ROWS = (
    ("idle", (280, 110, 110, 140, 140, 320)),
    ("right", (120,) * 7 + (220,)),
    ("left", (120,) * 7 + (220,)),
    ("wave", (140,) * 3 + (280,)),
    ("jump", (140,) * 4 + (280,)),
    ("failed", (140,) * 7 + (240,)),
    ("wait", (150,) * 5 + (260,)),
    ("work", (120,) * 5 + (220,)),
    ("review", (150,) * 5 + (280,)),
)
STORED_ID = re.compile(r"pet-[0-9a-f]{24}")


class ImportProblem(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class PetPackage:
    name: str
    version: int
    sheet: bytes
    clips: dict[str, Clip]


def codex_pets_directory() -> Path:
    configured = os.environ.get("CODEX_HOME")
    return (
        Path(configured).expanduser() if configured else Path.home() / ".codex"
    ) / "pets"


def read_bounded(stream, maximum: int) -> bytes:
    data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ImportProblem("size")
    return data


def relative_name(value) -> str:
    if not isinstance(value, str) or len(value) > 512:
        raise ImportProblem("path")
    value = value.replace("\\", "/")
    parts = value.split("/")
    if any(
        part in {"", ".", ".."}
        or part.endswith((" ", "."))
        or any(char in '<>:"|?*' or ord(char) < 32 for char in part)
        or part.split(".")[0].upper()
        in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }
        for part in parts
    ):
        raise ImportProblem("path")
    return value


def manifest(data: bytes) -> dict:
    try:
        result = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as error:
        raise ImportProblem("manifest") from error
    if not isinstance(result, dict):
        raise ImportProblem("manifest")
    return result


def local_file(path: Path, root: Path, maximum: int) -> bytes:
    try:
        resolved = path.resolve()
    except RuntimeError as error:
        raise ImportProblem("path") from error
    if not resolved.is_relative_to(root.resolve()) or not path.is_file():
        raise ImportProblem("missing")
    with path.open("rb") as reader:
        return read_bounded(reader, maximum)


def image_candidates(metadata: dict):
    specified = metadata.get("spritesheetPath")
    if specified is not None:
        name = relative_name(specified)
        if PurePosixPath(name).suffix.lower() not in {".webp", ".png"}:
            raise ImportProblem("image")
        return (name,)
    return ("spritesheet.webp", "spritesheet.png")


def package_from_folder(json_path: Path):
    root = json_path.parent
    metadata = manifest(local_file(json_path, root, MAX_JSON))
    for name in image_candidates(metadata):
        path = root / name
        if path.exists():
            return metadata, local_file(path, root, MAX_IMAGE)
    raise ImportProblem("missing")


def package_from_zip(path: Path):
    if path.stat().st_size > MAX_ZIP:
        raise ImportProblem("size")
    try:
        with ZipFile(path) as archive:
            infos = archive.infolist()
            if (
                len(infos) > MAX_ENTRIES
                or sum(info.file_size for info in infos) > MAX_ZIP
            ):
                raise ImportProblem("size")
            entries = {}
            for info in infos:
                name = relative_name(
                    info.orig_filename.rstrip("/")
                    if info.is_dir()
                    else info.orig_filename
                )
                mode = stat.S_IFMT(info.external_attr >> 16)
                if (
                    mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or info.compress_type not in {ZIP_DEFLATED, ZIP_STORED}
                    or info.flag_bits & 1
                    or name.casefold() in entries
                ):
                    raise ImportProblem("archive")
                entries[name.casefold()] = info
            manifests = [
                key
                for key, info in entries.items()
                if not info.is_dir()
                and PurePosixPath(key).name == "pet.json"
                and "__macosx" not in PurePosixPath(key).parts
            ]
            if len(manifests) != 1:
                raise ImportProblem("manifest")
            json_key = manifests[0]
            with archive.open(entries[json_key]) as reader:
                metadata = manifest(read_bounded(reader, MAX_JSON))
            for name in image_candidates(metadata):
                image_info = entries.get(
                    str(PurePosixPath(json_key).parent / name.casefold())
                )
                if image_info is not None and not image_info.is_dir():
                    with archive.open(image_info) as reader:
                        return metadata, read_bounded(reader, MAX_IMAGE)
    except (
        BadZipFile,
        DeflateError,
        NotImplementedError,
        RuntimeError,
        EOFError,
    ) as error:
        raise ImportProblem("archive") from error
    raise ImportProblem("missing")


def clips_for(alpha: Image.Image) -> dict[str, Clip]:
    available = {}
    for row, (state, times) in enumerate(ROWS):
        used = 0
        for column in range(len(times)):
            x, y = column * FRAME_WIDTH, row * FRAME_HEIGHT
            if not alpha.crop((x, y, x + FRAME_WIDTH, y + FRAME_HEIGHT)).getbbox():
                break
            used += 1
        if used:
            available[state] = Clip(row, times[:used])
    if "idle" not in available:
        raise ImportProblem("idle")
    idle = available["idle"]
    right, left = available.get("right"), available.get("left")
    if right is None and left is not None:
        right = Clip(left.row, left.durations, mirror=True)
    aliases = {
        "idle": idle,
        "walking": right or idle,
        "running": right or idle,
        "sleeping": available.get("wait", idle),
        "sitting": available.get("wait", idle),
        "playing": available.get("jump", idle),
        "dragging": available.get("wait", idle),
        "falling": available.get("jump", idle),
        "happy": available.get("wave", idle),
        "confused": available.get("failed", idle),
    }
    if left is not None:
        aliases.update(walking_left=left, running_left=left)
    return aliases


def validate_package(metadata: dict, sheet: bytes) -> PetPackage:
    version = metadata.get("spriteVersionNumber")
    if version is not None and (type(version) is not int or version not in (1, 2)):
        raise ImportProblem("dimensions")
    name = next(
        (
            value
            for key in ("displayName", "name", "id", "slug")
            if isinstance(value := metadata.get(key), str) and value.strip()
        ),
        "",
    )
    name = "".join(
        char for char in name if unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
    )
    name = " ".join(name.split())[:80]
    if not name:
        raise ImportProblem("manifest")
    try:
        with Image.open(BytesIO(sheet), formats=("PNG", "WEBP")) as image:
            inferred = {1872: 1, 2288: 2}.get(image.height)
            if (
                image.width != 1536
                or not inferred
                or (version is not None and inferred != version)
            ):
                raise ImportProblem("dimensions")
            if getattr(image, "n_frames", 1) != 1:
                raise ImportProblem("image")
            alpha = image.convert("RGBA").getchannel("A")
            if alpha.getextrema()[0] != 0:
                raise ImportProblem("transparency")
            clips = clips_for(alpha)
    except (OSError, Image.DecompressionBombError, SyntaxError) as error:
        raise ImportProblem("image") from error
    return PetPackage(name, inferred, sheet, clips)


class ImportManager:
    def __init__(self, library: Path):
        self.library = library
        self._lock = RLock()

    def read(self, source: Path) -> PetPackage:
        try:
            if source.is_dir():
                parts = package_from_folder(source / "pet.json")
            elif source.suffix.lower() == ".json":
                parts = package_from_folder(source)
            elif source.suffix.lower() == ".zip":
                parts = package_from_zip(source)
            else:
                raise ImportProblem("type")
            return validate_package(*parts)
        except (OSError, ValueError) as error:
            if isinstance(error, ImportProblem):
                raise
            raise ImportProblem("read") from error

    def install(self, source: Path) -> PetDefinition:
        return self.install_package(self.read(source))

    def install_package(
        self, package: PetPackage, catalog_slug: str | None = None
    ) -> PetDefinition:
        provenance = b"\0" + catalog_slug.encode() if catalog_slug else b""
        digest = hashlib.sha256(
            package.name.encode() + b"\0" + package.sheet + provenance
        ).hexdigest()
        pet_id = f"pet-{digest[:24]}"
        target = self.library / pet_id
        extension = ".png" if package.sheet.startswith(b"\x89PNG") else ".webp"
        filename = f"spritesheet{extension}"
        manifest_bytes = json.dumps(
            {
                "id": pet_id,
                "displayName": package.name,
                "spritesheetPath": filename,
                "spriteVersionNumber": package.version,
                "catalogSlug": catalog_slug,
            },
            ensure_ascii=False,
        ).encode()
        with self._lock:
            self.library.mkdir(parents=True, exist_ok=True)
            if target.is_symlink() or target.resolve().parent != self.library.resolve():
                raise ImportProblem("path")
            self._write_package(
                target, {filename: package.sheet, "pet.json": manifest_bytes}
            )
        return self.definition(target, package, filename, catalog_slug)

    def _write_package(self, target: Path, files: dict[str, bytes]) -> None:
        existing = target.is_dir()
        updates = files.copy()
        if existing:
            for name, data in files.items():
                try:
                    if local_file(target / name, target, len(data)) == data:
                        del updates[name]
                except (OSError, ImportProblem):
                    continue
        if not updates:
            return
        with TemporaryDirectory(prefix=".import-", dir=self.library) as directory:
            staging = Path(directory) / "pet"
            staging.mkdir()
            for name, data in updates.items():
                (staging / name).write_bytes(data)
            if existing:
                for name in updates:
                    (staging / name).replace(target / name)
            else:
                staging.rename(target)

    @staticmethod
    def definition(
        folder: Path, package: PetPackage, filename: str, catalog_slug=None
    ) -> PetDefinition:
        return PetDefinition(
            folder.name,
            package.name,
            Sprite(
                folder / filename,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                package.clips,
            ),
            personality=profile_for(
                package.name, catalog_slug if isinstance(catalog_slug, str) else None
            ),
            catalog_slug=catalog_slug if isinstance(catalog_slug, str) else None,
        )

    def scan(self) -> tuple[list[PetDefinition], list[str]]:
        definitions: list[PetDefinition] = []
        errors: list[str] = []
        if not self.library.is_dir():
            return definitions, errors
        for folder in sorted(self.library.iterdir()):
            if (
                not folder.is_dir()
                or folder.is_symlink()
                or not STORED_ID.fullmatch(folder.name)
            ):
                continue
            try:
                metadata = manifest(local_file(folder / "pet.json", folder, MAX_JSON))
                filename = image_candidates(metadata)[0]
                package = validate_package(
                    metadata, local_file(folder / filename, folder, MAX_IMAGE)
                )
                definitions.append(
                    self.definition(
                        folder, package, filename, metadata.get("catalogSlug")
                    )
                )
            except (ImportProblem, OSError):
                errors.append(folder.name)
        return definitions, errors

    def remove(self, pet_id: str):
        if not STORED_ID.fullmatch(pet_id):
            raise ImportProblem("path")
        with self._lock:
            folder = self.library / pet_id
            tombstone = self.library / f".removed-{pet_id}"
            if tombstone.exists():
                rmtree(tombstone)
            folder.rename(tombstone)
            try:
                rmtree(tombstone)
            except OSError:
                pass  # The renamed folder is already outside the library index.

    def codex_sources(self) -> list[Path]:
        root = codex_pets_directory()
        if not root.is_dir():
            return []
        return sorted(
            folder
            for folder in root.iterdir()
            if folder.is_dir()
            and not folder.is_symlink()
            and (folder / "pet.json").is_file()
        )
