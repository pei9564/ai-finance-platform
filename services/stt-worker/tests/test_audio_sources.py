from pathlib import Path

import pytest

from app.infrastructure.audio_sources import (
    DirectUrlSource,
    LocalFileSource,
    YtDlpError,
    YtDlpSource,
    download_with_ytdlp,
)


def test_ytdlp_source_updates_display_name_after_download(tmp_path):
    def fake_downloader(url, dest_dir):
        path = Path(dest_dir) / "影片標題.mp3"
        path.write_bytes(b"audio")
        return path

    source = YtDlpSource("http://youtube/watch?v=x", downloader=fake_downloader)
    assert source.display_name == "http://youtube/watch?v=x"  # 下載前

    with source.acquire() as path:
        assert path.exists()
        assert source.display_name == "影片標題.mp3"  # 下載後變成檔名
        workdir = path.parent
    assert not workdir.exists()  # 暫存資料夾已清掉


def test_direct_url_source_passes_title_to_downloader(tmp_path):
    seen = {}

    def fake_downloader(url, dest_dir, name_hint):
        seen["url"] = url
        seen["name_hint"] = name_hint
        path = Path(dest_dir) / "ep.mp3"
        path.write_bytes(b"audio")
        return path

    source = DirectUrlSource("http://feed/ep.mp3", "第一集", downloader=fake_downloader)
    assert source.display_name == "第一集"

    with source.acquire() as path:
        assert path.exists()
    assert seen == {"url": "http://feed/ep.mp3", "name_hint": "第一集"}


def test_local_file_source_preserves_file_until_cleanup(tmp_path):
    file_path = tmp_path / "test.m4a"
    file_path.write_bytes(b"audio data")

    source = LocalFileSource(file_path, "測試檔案")
    assert source.display_name == "測試檔案"

    with source.acquire() as path:
        assert path == file_path
        assert path.exists()

    assert file_path.exists()
    source.cleanup()
    assert not file_path.exists()


def test_ytdlp_failure_extracts_diagnostics_without_exposing_signed_url(tmp_path, monkeypatch):
    executable = tmp_path / "yt-dlp"
    executable.write_text(
        "#!/bin/sh\n"
        "echo 'ERROR: HTTP Error 403: https://example.org/watch?token=private' >&2\n"
        "exit 7\n"
    )
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(YtDlpError) as result:
        download_with_ytdlp("https://example.org/watch?token=private", tmp_path)

    assert result.value.source_host == "example.org"
    assert result.value.exit_code == 7
    assert result.value.reason == "http_403"
    assert "private" not in str(result.value)
