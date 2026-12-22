from pathlib import Path

from apple_share_album_backup.renderer import render_timeline


def test_renderer_builds_latest_and_history_pages(tmp_path: Path):
    album = tmp_path / "albums" / "album-1"
    snapshot = album / "snapshots" / "2026-12-20T03-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "manifest.json").write_text(
        '{"album_id":"album-1","album_name":"Family","run_id":"2026-12-20T03-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "photo-1.json").write_text(
        '{"id":"photo-1","filename":"photo-1.jpg","uploaded_at":"2026-12-20T02:00:00Z","comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    assert (output / "index.html").is_file()
    assert "Family" in (output / "index.html").read_text()
    assert (output / "history" / "album-1" / "2026-12-20T03-00-00Z.html").is_file()
    assert 'href="history/album-1/2026-12-20T03-00-00Z.html"' in (output / "index.html").read_text()


def test_renderer_links_media_and_displays_conversation(tmp_path: Path):
    album = tmp_path / "albums" / "album-1"
    snapshot = album / "snapshots" / "2026-12-20T03-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "photo-1.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"album-1","album_name":"Family","run_id":"2026-12-20T03-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "photo-1.json").write_text(
        '{"id":"photo-1","filename":"photo-1.jpg","uploaded_at":"2026-12-20T02:00:00Z",'
        '"description":"At the park","comments":[{"user_name":"Alice","text":"Lovely"}],'
        '"reactions":[{"user_name":"Bob"}],"components":["photo-1.jpg"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    history = (output / "history" / "album-1" / "2026-12-20T03-00-00Z.html").read_text()
    assert "photo-1.jpg" in history
    assert 'src="../../../albums/album-1/snapshots/2026-12-20T03-00-00Z/photo-1.jpg?v=2026-12-20T03-00-00Z"' in history
    assert 'href="../../index.html"' in history
    assert "At the park" in history
    assert "Alice" in history
    assert "Lovely" in history
    assert "Bob" in history

    index = (output / "index.html").read_text()
    assert 'src="../albums/album-1/snapshots/2026-12-20T03-00-00Z/photo-1.jpg?v=2026-12-20T03-00-00Z"' in index


def test_index_includes_album_year_media_search_pagination_and_theme_controls(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-20T03-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "photo-1.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-20T03-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "photo-1.json").write_text(
        '{"id":"photo-1","filename":"photo-1.jpg","uploaded_at":"2025-06-01T12:00:00Z",'
        '"comments":[{"user_name":"Alice","text":"Birthday"}],"reactions":[],"components":["photo-1.jpg"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    index = (output / "index.html").read_text()
    assert 'id="albumFilter"' in index
    assert 'id="yearFilter"' in index
    assert 'id="extensionFilter"' in index
    assert 'id="searchInput"' in index
    assert 'id="pageSize"' in index
    assert 'id="themeToggle"' in index
    assert 'id="pageJump"' in index
    assert 'id="previousPage"' in index
    assert 'id="nextPage"' in index
    assert "Birthday" in index
    assert 'id="extensionFilter"' in index
    assert 'mediaDialog.addEventListener' in index
    assert 'data-search' in index
    assert 'filename' in index


def test_video_cards_do_not_autoplay_and_dialog_clears_media_on_close(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T00-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "clip.mp4").write_bytes(b"video")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T00-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "clip.mp4.json").write_text(
        '{"id":"clip.mp4","filename":"clip.mp4","uploaded_at":"2025-06-01T12:00:00Z",'
        '"comments":[],"reactions":[],"components":["clip.mp4"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert 'controls preload="metadata"' not in index
    assert 'data-media-open' in index
    assert "dialogPreview.replaceChildren()" in index
    assert "pause();" in index
    assert "removeAttribute('src')" in index
    assert "document.createElement('video')" in index
    assert "dialogPreview.innerHTML =" not in index
    assert "Content-Security-Policy" in index


def test_video_card_uses_available_poster_preview(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T00-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "clip.mp4").write_bytes(b"video")
    (snapshot / "clip.jpg").write_bytes(b"poster")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T00-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "clip.mp4.json").write_text(
        '{"id":"clip.mp4","filename":"clip.mp4","uploaded_at":"2025-06-01T12:00:00Z",'
        '"comments":[],"reactions":[],"components":["clip.mp4","clip.jpg"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert 'alt="Video preview"' in index
    assert "clip.jpg" in index


def test_video_card_uses_metadata_preview_when_no_poster(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T00-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "clip.mp4").write_bytes(b"video")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T00-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "clip.mp4.json").write_text(
        '{"id":"clip.mp4","filename":"clip.mp4","uploaded_at":"2025-06-01T12:00:00Z",'
        '"comments":[],"reactions":[],"components":["clip.mp4"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert '<video muted preload="metadata"' in index
    assert 'src="../albums/' in index
    assert 'controls' not in index.split('<div class="gallery"', 1)[1].split("</div>", 1)[0]


def test_renderer_links_raw_dng_media(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T02-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "IMG_8615.DNG").write_bytes(b"dng")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T02-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "IMG_8615.DNG.json").write_text(
        '{"id":"IMG_8615.DNG","filename":"IMG_8615.DNG","uploaded_at":"2025-06-01T12:00:00Z",'
        '"comments":[],"reactions":[],"components":["IMG_8615.DNG"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    index = (output / "index.html").read_text()
    assert "Download RAW: IMG_8615.DNG" in index
    assert 'data-media="raw"' in index
    assert 'id="mediaDialog"' in index
    assert "EXIF" in index


def test_rendered_media_urls_include_snapshot_cache_token(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T06-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "IMG_9081.MOV").write_bytes(b"mov")
    (snapshot / "IMG_9081.browser.mp4").write_bytes(b"mp4")
    (snapshot / "IMG_9081.preview.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T06-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "IMG_9081.MOV.json").write_text(
        '{"id":"IMG_9081.MOV","filename":"IMG_9081.MOV","uploaded_at":"2024-09-29T09:05:01Z",'
        '"browser":"IMG_9081.browser.mp4","preview":"IMG_9081.preview.jpg",'
        '"components":["IMG_9081.MOV"],"comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert "?v=2026-12-21T06-00-00Z" in index
    assert 'data-extension="mov"' in index


def test_renderer_uses_text_nodes_for_exif_dialog(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T07-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "photo.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T07-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "photo.jpg.json").write_text(
        '{"id":"photo","filename":"photo.jpg","uploaded_at":"2025-06-01T12:00:00Z",'
        '"exif":{"EXIF:Make":"<img src=x onerror=alert(1)>"},"components":["photo.jpg"]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert "dialogDetails.replaceChildren()" in index
    assert "description.textContent = String(value)" in index
    assert "dialogDetails.innerHTML = '<h3>EXIF</h3>'" not in index


def test_renderer_links_shared_media_and_derived_renditions(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    media_dir = album / "media"
    derived_dir = album / "derived" / "abcdef1234567890"
    snapshot = album / "snapshots" / "2026-12-21T08-00-00Z"
    media_dir.mkdir(parents=True)
    derived_dir.mkdir(parents=True)
    snapshot.mkdir(parents=True)

    (media_dir / "IMG_9081.MOV").write_bytes(b"mov")
    (derived_dir / "IMG_9081.browser.mp4").write_bytes(b"mp4")
    (derived_dir / "IMG_9081.preview.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T08-00-00Z","media_count":1,"removals":[]}'
    )
    (snapshot / "IMG_9081.MOV.json").write_text(
        '{"id":"IMG_9081.MOV","filename":"IMG_9081.MOV","uploaded_at":"2024-09-29T09:05:01Z",'
        '"media_path":"../../media/IMG_9081.MOV",'
        '"browser":"../../derived/abcdef1234567890/IMG_9081.browser.mp4",'
        '"preview":"../../derived/abcdef1234567890/IMG_9081.preview.jpg",'
        '"components":["IMG_9081.MOV"],"comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    index = (output / "index.html").read_text()
    history = (output / "history" / "baby" / "2026-12-21T08-00-00Z.html").read_text()

    assert 'data-source="../albums/baby/media/IMG_9081.MOV?v=2026-12-21T08-00-00Z"' in index
    assert 'data-playback="../albums/baby/derived/abcdef1234567890/IMG_9081.browser.mp4?v=2026-12-21T08-00-00Z"' in index
    assert 'src="../albums/baby/derived/abcdef1234567890/IMG_9081.preview.jpg?v=2026-12-21T08-00-00Z"' in index
    assert 'data-source="../../../albums/baby/media/IMG_9081.MOV?v=2026-12-21T08-00-00Z"' in history
    assert 'data-playback="../../../albums/baby/derived/abcdef1234567890/IMG_9081.browser.mp4?v=2026-12-21T08-00-00Z"' in history


def test_renderer_ignores_asset_paths_outside_album_directory(tmp_path: Path):
    secret = tmp_path / "secret.jpg"
    secret.write_bytes(b"secret")

    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T08-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"2026-12-21T08-00-00Z","media_count":2,"removals":[]}'
    )
    (snapshot / "traversal.json").write_text(
        '{"id":"traversal","filename":"secret.jpg","uploaded_at":"2025-06-01T12:00:00Z",'
        '"media_path":"../../../../secret.jpg","components":["secret.jpg"]}'
    )
    (snapshot / "absolute.json").write_text(
        '{"id":"absolute","filename":"secret.jpg","uploaded_at":"2025-06-01T12:00:00Z",'
        f'"media_path":"{secret.as_posix()}","components":["secret.jpg"]}}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text()

    assert "secret.jpg" not in index


def test_renderer_rejects_path_traversal_run_id(tmp_path: Path):
    album = tmp_path / "albums" / "baby"
    snapshot = album / "snapshots" / "2026-12-21T08-00-00Z"
    snapshot.mkdir(parents=True)
    (snapshot / "manifest.json").write_text(
        '{"album_id":"baby","album_name":"Baby","run_id":"../escaped","media_count":0,"removals":[]}'
    )

    try:
        render_timeline(tmp_path, tmp_path / "site")
    except ValueError as error:
        assert "run ID" in str(error)
    else:
        raise AssertionError("path traversal run_id must fail render_timeline")


def test_renderer_isolates_same_run_id_across_albums_and_renders_history_and_removals(tmp_path: Path):
    run_id = "2026-12-22T09-00-00Z"
    for album_id, album_name, fname, removals in [
        ("family", "Family", "fam.jpg", ["old-fam.jpg"]),
        ("travel", "Travel", "trip.jpg", []),
    ]:
        media_dir = tmp_path / "albums" / album_id / "media"
        snapshot = tmp_path / "albums" / album_id / "snapshots" / run_id
        media_dir.mkdir(parents=True)
        snapshot.mkdir(parents=True)
        (media_dir / fname).write_bytes(b"jpg")
        (snapshot / "manifest.json").write_text(
            f'{{"album_id":"{album_id}","album_name":"{album_name}","run_id":"{run_id}",'
            f'"media_count":1,"removals":{removals!r}}}'.replace("'", '"')
        )
        (snapshot / f"{fname}.json").write_text(
            f'{{"id":"{fname}","filename":"{fname}","uploaded_at":"2026-12-22T08:00:00Z",'
            f'"media_path":"../../media/{fname}","components":["{fname}"],"comments":[],"reactions":[]}}'
        )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    family_history = output / "history" / "family" / f"{run_id}.html"
    travel_history = output / "history" / "travel" / f"{run_id}.html"
    assert family_history.is_file()
    assert travel_history.is_file()
    assert "fam.jpg" in family_history.read_text()
    assert "trip.jpg" in travel_history.read_text()
    assert "old-fam.jpg" in family_history.read_text()

    index = (output / "index.html").read_text()
    assert 'id="historyPanel"' in index
    assert f'href="history/family/{run_id}.html"' in index
    assert f'href="history/travel/{run_id}.html"' in index
    assert 'id="removalsNotice"' in index
    assert "old-fam.jpg" in index


def test_renderer_uses_single_line_topbar_and_fixed_bottom_bar(tmp_path: Path):
    run_id = "2026-12-22T10-00-00Z"
    media_dir = tmp_path / "albums" / "family" / "media"
    snapshot = tmp_path / "albums" / "family" / "snapshots" / run_id
    media_dir.mkdir(parents=True)
    snapshot.mkdir(parents=True)
    (media_dir / "photo.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        f'{{"album_id":"family","album_name":"Family","run_id":"{run_id}","media_count":1,"removals":[]}}'
    )
    (snapshot / "photo.jpg.json").write_text(
        '{"id":"photo","filename":"photo.jpg","uploaded_at":"2026-12-22T09:00:00Z",'
        '"media_path":"../../media/photo.jpg","components":["photo.jpg"],"comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    index = (output / "index.html").read_text()
    topbar_section = index.split('<header class="topbar" id="topBar">', 1)[1].split("</header>", 1)[0]
    for control_id in (
        'id="resultCount"',
        'id="albumFilter"',
        'id="yearFilter"',
        'id="extensionFilter"',
        'id="searchInput"',
        'id="pageSize"',
        'id="historyPanel"',
        'id="themeToggle"',
    ):
        assert control_id in topbar_section

    bottom_bar_section = index.split('<nav class="bottom-bar" id="bottomBar"', 1)[1].split("</nav>", 1)[0]
    for control_id in (
        'id="pagination"',
        'id="previousPage"',
        'id="pageJump"',
        'id="pageTotal"',
        'id="nextPage"',
        'id="scrollTopBtn"',
    ):
        assert control_id in bottom_bar_section

    assert ".bottom-bar { position: fixed;" in index
    assert ".innerHTML =" not in index

    history = (output / "history" / "family" / f"{run_id}.html").read_text()
    history_bottom = history.split('<nav class="bottom-bar" id="bottomBar"', 1)[1].split("</nav>", 1)[0]
    assert 'href="../../index.html"' in history_bottom
    assert 'id="scrollTopBtn"' in history_bottom


def test_renderer_is_fully_offline_with_zero_external_dependencies(tmp_path: Path):
    run_id = "2026-12-22T10-05-00Z"
    media_dir = tmp_path / "albums" / "family" / "media"
    snapshot = tmp_path / "albums" / "family" / "snapshots" / run_id
    media_dir.mkdir(parents=True)
    snapshot.mkdir(parents=True)
    (media_dir / "photo.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        f'{{"album_id":"family","album_name":"Family","run_id":"{run_id}","media_count":1,"removals":[]}}'
    )
    (snapshot / "photo.jpg.json").write_text(
        '{"id":"photo","filename":"photo.jpg","uploaded_at":"2026-12-22T09:00:00Z",'
        '"media_path":"../../media/photo.jpg","components":["photo.jpg"],"comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)

    for page_path in (
        output / "index.html",
        output / "history" / "family" / f"{run_id}.html",
    ):
        html_text = page_path.read_text(encoding="utf-8")
        assert "<link " not in html_text
        assert "@import" not in html_text
        assert "http://" not in html_text
        assert "https://" not in html_text
        assert "default-src 'none'" in html_text
        assert "-apple-system" in html_text
        assert "backdrop-filter:" in html_text
        assert "prefers-color-scheme: dark" in html_text
        assert "@media (prefers-color-scheme: dark)" in html_text
        assert "z-index: 50;" in html_text
        assert "darkMediaQuery.addEventListener('change'" in html_text
        assert "localStorage.removeItem(THEME_KEY)" in html_text


def test_renderer_supports_multi_select_and_cascading_filters(tmp_path: Path):
    run_id = "2026-12-22T10-20-00Z"
    for album_id, album_name, fname, uploaded_at in [
        ("family", "Family", "fam.jpg", "2026-06-01T10:00:00Z"),
        ("travel", "Travel", "trip.mov", "2024-03-15T10:00:00Z"),
    ]:
        media_dir = tmp_path / "albums" / album_id / "media"
        snapshot = tmp_path / "albums" / album_id / "snapshots" / run_id
        media_dir.mkdir(parents=True)
        snapshot.mkdir(parents=True)
        (media_dir / fname).write_bytes(b"media")
        (snapshot / "manifest.json").write_text(
            f'{{"album_id":"{album_id}","album_name":"{album_name}","run_id":"{run_id}","media_count":1,"removals":[]}}'
        )
        (snapshot / f"{fname}.json").write_text(
            f'{{"id":"{fname}","filename":"{fname}","uploaded_at":"{uploaded_at}",'
            f'"media_path":"../../media/{fname}","components":["{fname}"],"comments":[],"reactions":[]}}'
        )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text(encoding="utf-8")

    assert '<details class="multi-filter" id="albumFilter"' in index
    assert '<details class="multi-filter" id="yearFilter"' in index
    assert '<details class="multi-filter" id="extensionFilter"' in index
    assert "checkbox.type = 'checkbox'" in index
    assert "const selectedAlbums = new Set();" in index
    assert "const selectedYears = new Set();" in index
    assert "const selectedExtensions = new Set();" in index
    assert "countByDataset(albumScoped, 'year')" in index
    assert "countByDataset(yearScoped, 'extension')" in index
    assert ".innerHTML =" not in index


def test_renderer_includes_offline_cyberpunk_and_evangelion_theme_modes(tmp_path: Path):
    run_id = "2026-12-22T10-25-00Z"
    media_dir = tmp_path / "albums" / "family" / "media"
    snapshot = tmp_path / "albums" / "family" / "snapshots" / run_id
    media_dir.mkdir(parents=True)
    snapshot.mkdir(parents=True)
    (media_dir / "photo.jpg").write_bytes(b"jpg")
    (snapshot / "manifest.json").write_text(
        f'{{"album_id":"family","album_name":"Family","run_id":"{run_id}","media_count":1,"removals":[]}}'
    )
    (snapshot / "photo.jpg.json").write_text(
        '{"id":"photo","filename":"photo.jpg","uploaded_at":"2026-12-22T09:00:00Z",'
        '"media_path":"../../media/photo.jpg","components":["photo.jpg"],"comments":[],"reactions":[]}'
    )

    output = tmp_path / "site"
    render_timeline(tmp_path, output)
    index = (output / "index.html").read_text(encoding="utf-8")

    assert 'body[data-theme="cyberpunk"]' in index
    assert 'body[data-theme="eva"]' in index
    assert "#fcee0a" in index
    assert "#00f0ff" in index
    assert "#ff003c" in index
    assert "#62ff2e" in index
    assert "#ff6a00" in index
    assert "#9d4edd" in index
    assert "const THEMES = ['light', 'dark', 'cyberpunk', 'eva'];" in index
    assert '<details class="multi-filter theme-picker" id="themeToggle">' in index
    for choice in ("system", "light", "dark", "cyberpunk", "eva"):
        assert f'data-theme-choice="{choice}"' in index
    assert "⚡ CP2077" in index
    assert "⟁ EVA-01" in index
    assert "NERV // " in index
    assert "http://" not in index
    assert "https://" not in index

    history = (output / "history" / "family" / f"{run_id}.html").read_text(encoding="utf-8")
    assert '<details class="multi-filter theme-picker" id="themeToggle">' in history
    assert 'data-theme-choice="eva"' in history







