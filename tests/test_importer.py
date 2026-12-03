import json
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from petiverse.importer import MAX_JSON, ImportManager, ImportProblem
from petiverse.sprites import AnimationEngine, SpriteLoader


def test_codex_folder_and_deduplication(tmp_path, make_package, qapp):
    folder = make_package()
    manager = ImportManager(tmp_path / "library")
    first = manager.install(folder)
    assert manager.install(folder / "pet.json") == first
    assert first.name == "Test pet"
    assert first.sprite.path.parent.parent == manager.library
    frame, flipped = AnimationEngine(first.sprite, SpriteLoader()).frame(
        "running", 0, -1
    )
    assert (frame.width(), frame.height(), flipped) == (192, 208, False)
    assert manager.scan() == ([first], [])
    manager.remove(first.id)
    assert manager.scan() == ([], [])
    assert folder.is_dir()


def test_nested_petdex_webp_zip(tmp_path, make_package, qapp):
    folder = make_package(2, "webp", left=False)
    archive = tmp_path / "petdex.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as output:
        output.write(folder / "pet.json", "nested/pet.json")
        output.write(folder / "spritesheet.webp", "nested/spritesheet.webp")
    installed = ImportManager(tmp_path / "library").install(archive)
    loader = SpriteLoader()
    frame, flipped = AnimationEngine(installed.sprite, loader).frame("walking", 0, -1)
    assert not frame.isNull() and flipped
    assert installed.sprite.clips["sleeping"] == installed.sprite.clips["idle"]


def test_arbitrary_manifest_filename_and_local_codex_discovery(
    tmp_path, make_package, monkeypatch
):
    home = tmp_path / ".custom-codex"
    folder = make_package(config="my-pet.json")
    imported = ImportManager(tmp_path / "library")
    assert imported.read(folder / "my-pet.json").name == "Test pet"
    target = home / "pets" / "Test pet"
    target.parent.mkdir(parents=True)
    folder.rename(target)
    (target / "my-pet.json").rename(target / "pet.json")
    monkeypatch.setenv("CODEX_HOME", str(home))
    assert imported.codex_sources() == [target]
    assert imported.install(target).name == "Test pet"


@pytest.mark.parametrize(
    "filename", ["../escape", "/root", "C:/file", "one/../../file", "dir/CON"]
)
def test_archive_paths_are_checked_before_writing(tmp_path, filename):
    archive = tmp_path / "pet.zip"
    with ZipFile(archive, "w") as output:
        output.writestr(filename, "invalid")
    manager = ImportManager(tmp_path / "library")
    with pytest.raises(ImportProblem, match="path"):
        manager.install(archive)
    assert not manager.library.exists()


def test_archive_symlinks_are_rejected(tmp_path):
    archive = tmp_path / "pet.zip"
    link = ZipInfo("spritesheet.png")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(archive, "w") as output:
        output.writestr(link, "outside")
    with pytest.raises(ImportProblem, match="archive"):
        ImportManager(tmp_path / "library").install(archive)


def test_rejects_bad_dimensions_large_json_and_bad_zip(tmp_path, make_package):
    folder = make_package()
    manager = ImportManager(tmp_path / "library")
    path = folder / "pet.json"
    metadata = json.loads(path.read_text())
    metadata["spriteVersionNumber"] = 2
    path.write_text(json.dumps(metadata))
    with pytest.raises(ImportProblem, match="dimensions"):
        manager.read(folder)
    path.write_bytes(b" " * (MAX_JSON + 1))
    with pytest.raises(ImportProblem, match="size"):
        manager.read(folder)
    archive = tmp_path / "damaged.zip"
    archive.write_bytes(b"bad data")
    with pytest.raises(ImportProblem, match="archive"):
        manager.read(archive)


def test_manifest_cannot_follow_absolute_external_file(tmp_path, make_package):
    folder = make_package()
    path = folder / "pet.json"
    metadata = json.loads(path.read_text())
    metadata["spritesheetPath"] = "../spritesheet.png"
    path.write_text(json.dumps(metadata))
    with pytest.raises(ImportProblem, match="path"):
        ImportManager(tmp_path / "library").read(folder)
