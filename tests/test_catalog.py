import json

import pytest

from petiverse.catalog import (
    FIELDS,
    HOST,
    MANIFESTS,
    CatalogRepository,
    parse_manifest,
    trusted_url,
)
from petiverse.importer import ImportManager


def compact():
    return json.dumps(
        {
            "v": 2,
            "total": 1,
            "assetBase": f"https://{HOST}",
            "fields": FIELDS,
            "pets": [
                [
                    "demo",
                    "Demo",
                    "creature",
                    "Author",
                    "pets/demo.webp",
                    "pets/demo.json",
                    None,
                    1,
                ]
            ],
        }
    ).encode()


@pytest.mark.parametrize(
    "url",
    [
        "http://assets.petdex.dev/a",
        "https://assets.petdex.dev.evil.net/a",
        "https://assets.petdex.dev@evil.net/a",
    ],
)
def test_download_origin_is_restricted(url):
    with pytest.raises(ValueError):
        trusted_url(url)


def test_catalog_cache_preview_install_and_offline(tmp_path, make_package):
    folder = make_package()
    image = (folder / "spritesheet.png").read_bytes()
    metadata = (folder / "pet.json").read_bytes()
    remote = parse_manifest(compact())["demo"]
    responses = {
        MANIFESTS[0]: compact(),
        remote.image: image,
        remote.metadata: metadata,
    }
    importer = ImportManager(tmp_path / "library")
    repository = CatalogRepository(
        tmp_path / "cache", importer, lambda url, limit: responses[url]
    )
    entries, offline = repository.entries()
    assert entries["demo"] == remote and not offline
    preview, _ = repository.preview(remote)
    assert preview.path.is_file() and preview.clips["idle"].durations
    pet = repository.install(remote)
    assert pet.catalog_slug == "demo"
    assert importer.scan() == ([pet], [])

    def disconnected(url, limit):
        raise OSError("Network unavailable")

    repository.download = disconnected
    assert repository.entries(force=True) == (entries, True)
    assert repository.preview(remote)[0] == preview
