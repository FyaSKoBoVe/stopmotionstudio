import io
from pathlib import Path
import subprocess

from stopmotionstudio.core.export_worker import ExportWorker


def test_export_worker_captures_errors_without_separate_pipe_deadlock(monkeypatch, tmp_path):
    process_options = {}

    class FakeProcess:
        stdout = io.StringIO("encoder failed\n")

        def wait(self):
            return 1

    def fake_popen(command, **kwargs):
        process_options.update(kwargs)
        return FakeProcess()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    worker = ExportWorker(["ffmpeg"], tmp_path / "output.mp4")
    failures = []
    worker.failed.connect(failures.append)
    worker.run()

    assert process_options["stderr"] is subprocess.STDOUT
    assert failures == ["encoder failed"]
