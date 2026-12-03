import json

from petiverse.pets import PetState
from petiverse.settings import LibraryOptions, Preferences, Profile, SettingsManager


def test_round_trip_and_no_rewrite(tmp_path):
    manager = SettingsManager(tmp_path, "ru")
    assert manager.load().first_run
    profile = Profile(
        Preferences(language="ru", click_through=True, hidden=True),
        {"ember": LibraryOptions(150, 20)},
        [PetState("ember", -120, 30, 200, 40, True)],
    )
    manager.save(profile)
    timestamp = manager.path.stat().st_mtime_ns
    manager.save(profile)
    assert manager.path.stat().st_mtime_ns == timestamp
    assert SettingsManager(tmp_path).load() == profile
    assert list(tmp_path.iterdir()) == [manager.path]


def test_recovery_preserves_damaged_settings(tmp_path):
    manager = SettingsManager(tmp_path)
    manager.path.write_bytes(b"{")
    assert manager.load() == Profile(Preferences())
    assert manager.warning
    assert not manager.path.exists()
    assert next(tmp_path.glob("settings-recovery-*.json")).read_bytes() == b"{"


def test_clamps_values_and_replaces_duplicate_ids(tmp_path):
    manager = SettingsManager(tmp_path)
    manager.path.write_text(
        json.dumps(
            {
                "version": 1,
                "preferences": {"volume": 999, "on_top": 0, "limit": -10},
                "pets": [{"id": "a" * 32, "pet_id": "ember", "size": 900}] * 2,
            }
        )
    )
    profile = manager.load()
    assert profile.preferences.volume == 100
    assert profile.preferences.on_top is True
    assert profile.preferences.limit == 1
    assert profile.pets[0].size == 384
    assert profile.pets[0].id != profile.pets[1].id
