import json

import pytest
from PIL import Image, ImageDraw


@pytest.fixture
def make_package(tmp_path):
    def create(
        version=1, extension="png", config="pet.json", dirname="package", *, left=True
    ):
        package = tmp_path / dirname
        package.mkdir()
        atlas = Image.new("RGBA", (1536, 1872 if version == 1 else 2288))
        draw = ImageDraw.Draw(atlas)
        for row, count in ((0, 6), (1, 8), (2, 8 if left else 0), (3, 4)):
            for col in range(count):
                x, y = 192 * col + 20, 208 * row + 30
                draw.ellipse((x, y, x + 80, y + 110), fill=(240, 129, 73, 255))
        sheet = package / f"spritesheet.{extension}"
        atlas.save(sheet, lossless=True)
        (package / config).write_text(
            json.dumps(
                {
                    "id": "test",
                    "displayName": "Test pet",
                    "spritesheetPath": sheet.name,
                    "spriteVersionNumber": version,
                }
            ),
            encoding="utf-8",
        )
        return package

    return create
