from stopmotionstudio.core.preferences import DEFAULT_PREFERENCES, PreferenceManager


def test_preferences_save_load_and_reset(tmp_path):
    path = tmp_path / "preferences.json"
    manager = PreferenceManager(path)
    manager.load()

    manager.data["theme"] = "light"
    manager.data["defaults"]["fps"] = 24
    manager.data["shortcuts"]["capture"] = "C"
    manager.save()

    reopened = PreferenceManager(path)
    reopened.load()
    assert reopened.data["theme"] == "light"
    assert reopened.data["defaults"]["fps"] == 24
    assert reopened.data["shortcuts"]["capture"] == "C"

    reopened.data["last_directory"] = str(tmp_path)
    reopened.save()

    reloaded_again = PreferenceManager(path)
    reloaded_again.load()
    assert reloaded_again.data["last_directory"] == str(tmp_path)

    reset = reopened.reset()
    assert reset == DEFAULT_PREFERENCES


def test_preferences_merge_missing_settings(tmp_path):
    path = tmp_path / "preferences.json"
    path.write_text('{"theme": "light", "defaults": {"fps": 30}}', encoding="utf-8")

    manager = PreferenceManager(path)
    data = manager.load()

    assert data["theme"] == "light"
    assert data["defaults"]["fps"] == 30
    assert data["defaults"]["width"] == 1920
    assert data["shortcuts"]["save"] == "Ctrl+S"
