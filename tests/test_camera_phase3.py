from stopmotionstudio.core.camera import GPhotoCamera, enumerate_gphoto_cameras


def test_gphoto_adapter_reports_unavailable_or_available(monkeypatch):
    monkeypatch.setattr("stopmotionstudio.core.camera.shutil.which", lambda name: None)
    devices, status = enumerate_gphoto_cameras()
    assert devices == []
    assert "non disponibile" in status


def test_gphoto_adapter_capture_requires_executable(monkeypatch):
    monkeypatch.setattr("stopmotionstudio.core.camera.shutil.which", lambda name: None)
    adapter = GPhotoCamera()
    success, message = adapter.capture_to("unused.jpg")
    assert not success
    assert "non disponibile" in message
