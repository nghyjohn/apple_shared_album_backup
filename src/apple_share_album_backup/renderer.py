import html
import json
import os
from pathlib import Path
from urllib.parse import quote


from .config import validate_path_segment


VIDEO_EXTENSIONS = {".mov", ".mp4", ".m4v", ".avi"}
RAW_EXTENSIONS = {".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2", ".orf", ".raf"}


def _relative_media_path(media_path: Path, page_path: Path) -> str:
    relative = os.path.relpath(media_path, start=page_path.parent)
    return quote(relative.replace(os.sep, "/"))


def _cache_busted_media_path(media_path: Path, page_path: Path, snapshot_dir: Path) -> str:
    return _relative_media_path(media_path, page_path) + "?v=" + quote(snapshot_dir.name)


def _resolve_snapshot_asset(snapshot_dir: Path, asset_path: str | None) -> Path | None:
    if not asset_path:
        return None
    raw = str(asset_path)
    if Path(raw).is_absolute() or raw.startswith(("/", "\\")):
        return None
    album_root = snapshot_dir.parents[1] if len(snapshot_dir.parents) >= 2 else snapshot_dir
    album_root_norm = os.path.normpath(str(album_root))
    candidate_norm = os.path.normpath(os.path.join(str(snapshot_dir), raw))
    try:
        if os.path.commonpath([album_root_norm, candidate_norm]) != album_root_norm:
            return None
    except ValueError:
        return None
    candidate = Path(candidate_norm)
    if not candidate.is_file():
        return None
    try:
        candidate.resolve().relative_to(album_root.resolve())
    except ValueError:
        return None
    return candidate


def _render_cards(
    snapshot_dir: Path,
    page_path: Path,
    album_id: str = "",
    album_name: str = "",
) -> str:
    dated_cards = []
    sidecars = sorted(
        path for path in snapshot_dir.glob("*.json")
        if path.name != "manifest.json"
    )
    for sidecar in sidecars:
        item = json.loads(sidecar.read_text(encoding="utf-8"))
        filename = item.get("filename")
        components = item.get("components") or ([filename] if filename else [])
        media_path = _resolve_snapshot_asset(snapshot_dir, item.get("media_path"))
        media_name = filename
        if media_path is None:
            if media_name:
                media_path = _resolve_snapshot_asset(snapshot_dir, media_name)
            if media_path is None:
                for name in components:
                    resolved = _resolve_snapshot_asset(snapshot_dir, name)
                    if resolved is not None:
                        media_name = name
                        media_path = resolved
                        break
        if media_path is None:
            continue
        if not media_name:
            media_name = media_path.name

        cache_token = snapshot_dir.name
        src = _cache_busted_media_path(media_path, page_path, snapshot_dir)
        is_video = media_path.suffix.lower() in VIDEO_EXTENSIONS
        is_raw = media_path.suffix.lower() in RAW_EXTENSIONS
        browser_path = _resolve_snapshot_asset(snapshot_dir, item.get("browser"))
        playback_src = (
            _cache_busted_media_path(browser_path, page_path, snapshot_dir)
            if browser_path is not None
            else src
        )
        preview_path = _resolve_snapshot_asset(snapshot_dir, item.get("preview"))
        preview_src = (
            _cache_busted_media_path(preview_path, page_path, snapshot_dir)
            if preview_path is not None
            else src
        )
        if is_video:
            poster_candidates: list[Path] = []
            if preview_path is not None and preview_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic", ".heif"}:
                poster_candidates.append(preview_path)
            for name in components:
                resolved = _resolve_snapshot_asset(snapshot_dir, name)
                if resolved is not None and resolved.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic", ".heif"}:
                    poster_candidates.append(resolved)
            poster_path = poster_candidates[0] if poster_candidates else None
            poster_src = (
                _cache_busted_media_path(poster_path, page_path, snapshot_dir)
                if poster_path is not None
                else ""
            )
            media_html = (
                (
                    '<div class="video-preview" '
                    'style="position:relative;width:100%;aspect-ratio:4/3;background:#111">'
                    f'<img src="{html.escape(poster_src, quote=True)}" loading="lazy" alt="Video preview" '
                    'style="width:100%;height:100%;object-fit:cover">'
                    '<span class="video-play" aria-hidden="true" '
                    'style="position:absolute;right:10px;bottom:10px;width:32px;height:32px;'
                    'border-radius:50%;background:rgba(0,0,0,.72);color:white;'
                    'display:flex;align-items:center;justify-content:center;padding-left:2px;font-size:16px">▶</span>'
                    '</div>'
                )
                if poster_src
                else (
                    '<div class="video-preview" '
                    'style="position:relative;width:100%;aspect-ratio:4/3;background:#111">'
                    f'<video muted preload="metadata" src="{html.escape(src, quote=True)}" '
                    'style="width:100%;height:100%;object-fit:cover"></video>'
                    '<span class="video-play" aria-hidden="true" '
                    'style="position:absolute;right:10px;bottom:10px;width:32px;height:32px;'
                    'border-radius:50%;background:rgba(0,0,0,.72);color:white;'
                    'display:flex;align-items:center;justify-content:center;padding-left:2px;font-size:16px">▶</span>'
                    '</div>'
                )
            )
            media_kind = "video"
        elif is_raw:
            preview_element = (
                f'<img src="{html.escape(preview_src, quote=True)}" loading="lazy" alt="" '
                'style="width:100%;aspect-ratio:4/3;object-fit:cover">'
                if preview_path is not None
                else f'Download RAW: {html.escape(media_path.name)}'
            )
            media_html = (
                f'<div class="raw-media">{preview_element}</div>'
            )
            media_kind = "raw"
        else:
            if preview_path is not None:
                media_html = (
                    f'<img src="{html.escape(preview_src, quote=True)}" loading="lazy" alt="" '
                    'style="width:100%;aspect-ratio:4/3;object-fit:cover">'
                )
            else:
                media_html = (
                    f'<img src="{html.escape(src, quote=True)}" loading="lazy" alt="" '
                    'style="width:100%;aspect-ratio:4/3;object-fit:cover">'
                )
            media_kind = "image"

        description = str(item.get("description") or "")
        caption = f'<div class="caption">{html.escape(description)}</div>' if description else ""
        filename_html = f'<div class="filename">{html.escape(media_name)}</div>'

        comments = item.get("comments") or []
        comments_html = ""
        search_parts = [description, str(item.get("id") or ""), str(media_name), str(filename)]
        if comments:
            rows = []
            for comment in comments:
                author = str(comment.get("user_name") or comment.get("author") or "")
                text = str(comment.get("text") or comment.get("comment") or "")
                search_parts.extend([author, text])
                author_html = f'<span class="author">{html.escape(author)}:</span> ' if author else ""
                rows.append(f'<div class="comment-item">{author_html}{html.escape(text)}</div>')
            comments_html = (
                '<div class="comments"><div class="comments-title">Comments</div>'
                + "".join(rows)
                + "</div>"
            )

        reactions = item.get("reactions") or item.get("likes") or []
        likers = []
        for reaction in reactions:
            if isinstance(reaction, dict):
                name = reaction.get("user_name") or reaction.get("name") or reaction.get("author")
                if name:
                    likers.append(str(name))
            elif reaction:
                likers.append(str(reaction))
        search_parts.extend(likers)
        likes_html = ""
        if likers:
            likes_html = (
                '<div class="likes">Liked by '
                + html.escape("、".join(likers))
                + "</div>"
            )

        uploaded_at = str(item.get("uploaded_at") or "")
        year = uploaded_at[:4] if len(uploaded_at) >= 4 and uploaded_at[:4].isdigit() else "Unknown"
        search_text = " ".join(search_parts).lower()
        exif = item.get("exif") or {}
        extension = media_path.suffix.lower().lstrip(".") or "unknown"
        dated_cards.append((
            uploaded_at,
            '<article class="card"'
            + f' data-album="{html.escape(album_name, quote=True)}"'
            + f' data-year="{html.escape(year, quote=True)}"'
            + f' data-media="{media_kind}"'
            + f' data-extension="{html.escape(extension, quote=True)}"'
            + f' data-search="{html.escape(search_text, quote=True)}"'
            + f' data-timestamp="{html.escape(uploaded_at, quote=True)}"'
            + f' data-source="{html.escape(src, quote=True)}"'
            + f' data-playback="{html.escape(playback_src, quote=True)}"'
            + f' data-preview="{html.escape(preview_src, quote=True)}"'
            + f' data-exif="{html.escape(json.dumps(exif, ensure_ascii=False), quote=True)}">'
            + f'<button class="media-open" type="button" data-media-open>'
            + media_html
            + "</button>"
            + '<div class="info">'
            + filename_html
            + f'<div class="date">{html.escape(uploaded_at)}</div>'
            + caption
            + likes_html
            + comments_html
            + "</div></article>"
        ))
    dated_cards.sort(key=lambda entry: entry[0], reverse=True)
    return "".join(card for _, card in dated_cards)


def _render_history_panel(history_entries: list[dict]) -> str:
    if not history_entries:
        return ""
    rows = []
    for entry in history_entries:
        href = html.escape(entry["href"], quote=True)
        album_name = html.escape(entry["album_name"])
        run_id = html.escape(entry["run_id"])
        media_count = int(entry["media_count"])
        removal_count = int(entry["removal_count"])
        meta = f"{media_count} item{'s' if media_count != 1 else ''}"
        if removal_count:
            meta += f", {removal_count} removed"
        rows.append(
            f'<li><a href="{href}">{album_name} — {run_id}</a>'
            f' <span class="history-meta">({meta})</span></li>'
        )
    count = len(history_entries)
    return (
        '<details class="history-panel" id="historyPanel">'
        f'<summary title="Snapshot history">History ({count})</summary>'
        '<ul class="history-list">'
        + "".join(rows)
        + "</ul></details>"
    )


def _render_removals_notice(removals_by_album: list[tuple[str, list[str]]]) -> str:
    items = [
        (album_name, [str(name) for name in removals if name])
        for album_name, removals in removals_by_album
        if removals
    ]
    if not items:
        return ""
    rows = []
    for album_name, names in items:
        joined = ", ".join(html.escape(name) for name in names)
        rows.append(
            f'<li><strong>{html.escape(album_name)}</strong>: {joined}</li>'
        )
    return (
        '<div class="removals-notice" id="removalsNotice">'
        '<div class="removals-title">Removed from Shared Album (retained in earlier snapshots)</div>'
        '<ul>' + "".join(rows) + '</ul></div>'
    )


def _page(
    title: str,
    cards: str,
    controls: bool = False,
    back_href: str = "",
    subtitle: str = "",
    history_html: str = "",
    removals_html: str = "",
) -> str:
    subtitle_html = f'<span class="subtitle">{html.escape(subtitle)}</span>' if subtitle else ""
    back_link_html = (
        f'<a class="nav-link" href="{html.escape(back_href, quote=True)}">← Latest</a>'
        if back_href
        else ""
    )

    if controls:
        topbar_html = f"""<header class="topbar" id="topBar">
  <div class="topbar-brand">
    <h1 class="brand-title">{html.escape(title)}</h1>
    <span id="resultCount" class="result-count"></span>
  </div>
  <div class="toolbar">
    <select id="albumFilter" aria-label="Album"><option value="all">All albums</option></select>
    <select id="yearFilter" aria-label="Year"><option value="all">All years</option></select>
    <select id="extensionFilter" aria-label="Media extension"><option value="all">All types</option></select>
    <input id="searchInput" type="search" placeholder="Search…" aria-label="Search">
    <select id="pageSize" aria-label="Items per page">
      <option value="100">100 / pg</option>
      <option value="200">200 / pg</option>
      <option value="500">500 / pg</option>
      <option value="all">All</option>
    </select>
    {history_html}
    <button id="themeToggle" type="button" aria-label="Toggle light or dark mode">Dark</button>
  </div>
</header>"""
        bottom_bar_html = """<nav class="bottom-bar" id="bottomBar" aria-label="Page navigation">
  <div id="pagination" class="pagination">
    <button id="previousPage" class="page-button" type="button" disabled>Prev</button>
    <label for="pageJump">Page</label>
    <input id="pageJump" class="page-jump" type="number" min="1" max="1" value="1" aria-label="Page number">
    <span id="pageTotal" class="page-total">of 1</span>
    <button id="nextPage" class="page-button" type="button" disabled>Next</button>
  </div>
  <span class="bar-divider" aria-hidden="true"></span>
  <button id="scrollTopBtn" class="page-button top-button" type="button" aria-label="Scroll to top">↑ Top</button>
</nav>"""
    else:
        topbar_html = f"""<header class="topbar" id="topBar">
  <div class="topbar-brand">
    {back_link_html}
    <h1 class="brand-title">{html.escape(title)}</h1>
    {subtitle_html}
  </div>
  <div class="toolbar">
    <button id="themeToggle" type="button" aria-label="Toggle light or dark mode">Dark</button>
  </div>
</header>"""
        bottom_bar_html = f"""<nav class="bottom-bar" id="bottomBar" aria-label="Page navigation">
  {back_link_html}
  {'<span class="bar-divider" aria-hidden="true"></span>' if back_link_html else ''}
  <button id="scrollTopBtn" class="page-button top-button" type="button" aria-label="Scroll to top">↑ Top</button>
</nav>"""

    script = """
<script>
const mediaDialog = document.getElementById('mediaDialog');
const dialogPreview = document.getElementById('dialogPreview');
const dialogDetails = document.getElementById('dialogDetails');
const dialogDownload = document.getElementById('dialogDownload');
const themeToggle = document.getElementById('themeToggle');
const scrollTopBtn = document.getElementById('scrollTopBtn');
const historyPanel = document.getElementById('historyPanel');

function setTheme(theme) {
  document.body.dataset.theme = theme;
  try { localStorage.setItem('theme', theme); } catch (_) {}
  if (themeToggle) themeToggle.textContent = theme === 'dark' ? 'Light' : 'Dark';
}

if (themeToggle) {
  themeToggle.addEventListener('click', () => {
    setTheme(document.body.dataset.theme === 'dark' ? 'light' : 'dark');
  });
}
try {
  setTheme(localStorage.getItem('theme') || 'light');
} catch (_) {
  setTheme('light');
}

if (scrollTopBtn) {
  scrollTopBtn.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
}

if (historyPanel) {
  document.addEventListener('click', event => {
    if (historyPanel.open && !historyPanel.contains(event.target)) {
      historyPanel.open = false;
    }
  });
}

mediaDialog.addEventListener('click', event => {
  if (event.target === mediaDialog) mediaDialog.close();
});

function clearDialogMedia() {
  dialogPreview.querySelectorAll('video,img').forEach(media => {
    if (media.tagName === 'VIDEO') {
      media.pause();
      media.removeAttribute('src');
      media.load();
    } else {
      media.removeAttribute('src');
    }
  });
  dialogPreview.replaceChildren();
  dialogDownload.removeAttribute('href');
  dialogDownload.textContent = '';
}

mediaDialog.addEventListener('close', clearDialogMedia);
mediaDialog.addEventListener('cancel', clearDialogMedia);

document.querySelectorAll('[data-media-open]').forEach(button => {
  button.addEventListener('click', () => {
    const card = button.closest('.card');
    const source = card.dataset.source;
    const playback = card.dataset.playback || source;
    const preview = card.dataset.preview;
    const kind = card.dataset.media;
    dialogPreview.replaceChildren();
    if (kind === 'video') {
      const video = document.createElement('video');
      video.controls = true;
      video.autoplay = true;
      video.src = playback;
      if (preview) video.poster = preview;
      video.style.width = '100%';
      video.style.maxHeight = '75vh';
      video.style.objectFit = 'contain';
      dialogPreview.appendChild(video);
    } else if (preview) {
      const image = document.createElement('img');
      image.src = preview;
      image.alt = '';
      image.style.width = '100%';
      image.style.maxHeight = '75vh';
      image.style.objectFit = 'contain';
      dialogPreview.appendChild(image);
    }
    dialogDownload.href = source;
    dialogDownload.textContent = kind === 'raw' ? 'Download original RAW' : 'Open/download original';
    let exif = {};
    try { exif = JSON.parse(card.dataset.exif || '{}'); } catch (_) {}
    const entries = Object.entries(exif).filter(([,value]) => value !== null && value !== '');
    dialogDetails.replaceChildren();
    const exifTitle = document.createElement('h3');
    exifTitle.textContent = 'EXIF';
    dialogDetails.appendChild(exifTitle);
    if (entries.length) {
      const exifList = document.createElement('dl');
      entries.forEach(([key,value]) => {
        const term = document.createElement('dt');
        term.textContent = key.replace(/^([A-Z]+:)/,'');
        const description = document.createElement('dd');
        description.textContent = String(value);
        exifList.append(term, description);
      });
      dialogDetails.appendChild(exifList);
    } else {
      const empty = document.createElement('p');
      empty.textContent = 'No EXIF metadata exported.';
      dialogDetails.appendChild(empty);
    }
    if (typeof mediaDialog.showModal === 'function') mediaDialog.showModal();
  });
});
</script>
"""
    if controls:
        script += """
<script>
const gallery = document.querySelector('.gallery');
let allCards = Array.from(gallery.querySelectorAll('.card'));
let currentPage = 1;
let totalPages = 1;
let filteredCards = allCards.slice();

const albumFilter = document.getElementById('albumFilter');
const yearFilter = document.getElementById('yearFilter');
const extensionFilter = document.getElementById('extensionFilter');
const searchInput = document.getElementById('searchInput');
const pageSize = document.getElementById('pageSize');
const previousPage = document.getElementById('previousPage');
const nextPage = document.getElementById('nextPage');
const pageJump = document.getElementById('pageJump');
const pageTotal = document.getElementById('pageTotal');

function populateFilters() {
  const albums = [...new Set(allCards.map(card => card.dataset.album))].sort();
  const years = [...new Set(allCards.map(card => card.dataset.year))].sort().reverse();
  const extensions = [...new Set(allCards.map(card => card.dataset.extension))].sort();
  for (const album of albums) {
    albumFilter.add(new Option(album, album));
  }
  for (const year of years) {
    yearFilter.add(new Option(year, year));
  }
  for (const extension of extensions) {
    extensionFilter.add(new Option(extension.toUpperCase(), extension));
  }
}

function applyFilters() {
  const album = albumFilter.value;
  const year = yearFilter.value;
  const extension = extensionFilter.value;
  const query = searchInput.value.trim().toLowerCase().normalize();
  filteredCards = allCards.filter(card => {
    return (album === 'all' || card.dataset.album === album)
      && (year === 'all' || card.dataset.year === year)
      && (extension === 'all' || card.dataset.extension === extension)
      && (!query || card.dataset.search.includes(query));
  });
  currentPage = 1;
  renderPage(false);
}

function updatePagination() {
  previousPage.disabled = currentPage <= 1;
  nextPage.disabled = currentPage >= totalPages;
  pageJump.max = String(totalPages);
  pageJump.value = String(currentPage);
  pageTotal.textContent = `of ${totalPages}`;
}

function renderPage(scrollTop = false) {
  gallery.replaceChildren();
  const size = pageSize.value === 'all' ? filteredCards.length : Number(pageSize.value);
  totalPages = size > 0 ? Math.max(1, Math.ceil(filteredCards.length / size)) : 1;
  if (currentPage > totalPages) currentPage = totalPages;
  const start = (currentPage - 1) * (size || 1);
  const visible = size > 0 ? filteredCards.slice(start, start + size) : [];
  gallery.append(...visible);
  document.getElementById('resultCount').textContent =
    `${filteredCards.length} item${filteredCards.length === 1 ? '' : 's'}`;
  updatePagination();
  if (scrollTop) window.scrollTo({ top: 0, behavior: 'smooth' });
}

previousPage.addEventListener('click', () => {
  if (currentPage > 1) {
    currentPage -= 1;
    renderPage(true);
  }
});
nextPage.addEventListener('click', () => {
  if (currentPage < totalPages) {
    currentPage += 1;
    renderPage(true);
  }
});
pageJump.addEventListener('change', event => {
  const requested = Number(event.target.value);
  if (!Number.isFinite(requested)) return;
  currentPage = Math.min(totalPages, Math.max(1, Math.round(requested)));
  renderPage(true);
});
pageJump.addEventListener('keydown', event => {
  if (event.key === 'Enter') event.target.blur();
});

populateFilters();
albumFilter.addEventListener('change', applyFilters);
yearFilter.addEventListener('change', applyFilters);
extensionFilter.addEventListener('change', applyFilters);
searchInput.addEventListener('input', applyFilters);
pageSize.addEventListener('change', applyFilters);
applyFilters();
</script>
"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-store, no-cache, must-revalidate">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file: data:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>{html.escape(title)}</title>
<style>
:root {{ color-scheme: light }}
* {{ box-sizing: border-box }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; padding-bottom: 68px; background: #f5f5f7; color: #1d1d1f }}
body[data-theme="dark"] {{ color-scheme: dark; background: #111; color: #f5f5f7 }}
.topbar {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 16px; background: rgba(255,255,255,.92); border-bottom: 1px solid #d2d2d7 }}
body[data-theme="dark"] .topbar {{ background: rgba(24,24,26,.94); border-color: #2f2f33 }}
.topbar-brand {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; min-width: 0 }}
.brand-title {{ margin: 0; font-size: 1rem; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 240px }}
.subtitle {{ color: #86868b; font-size: .82rem; white-space: nowrap }}
.result-count {{ color: #86868b; font-size: .8rem; white-space: nowrap }}
.nav-link {{ color: #0071e3; text-decoration: none; font-size: .85rem; font-weight: 600; white-space: nowrap }}
.nav-link:hover {{ text-decoration: underline }}
.toolbar {{ display: flex; align-items: center; flex-wrap: nowrap; gap: 6px; min-width: 0; flex: 1; justify-content: flex-end }}
.toolbar select,.toolbar input,.toolbar button,.history-panel summary,.page-button {{ border: 1px solid #d2d2d7; border-radius: 7px; background: white; color: inherit; padding: 5px 8px; font-size: .82rem; line-height: 1.2; height: 30px }}
.toolbar button,.page-button {{ cursor: pointer; white-space: nowrap }}
.page-button:disabled {{ opacity: .45; cursor: default }}
body[data-theme="dark"] .toolbar select,body[data-theme="dark"] .toolbar input,body[data-theme="dark"] .toolbar button,body[data-theme="dark"] .history-panel summary,body[data-theme="dark"] .page-button {{ background: #222; border-color: #444 }}
#albumFilter,#yearFilter,#extensionFilter,#pageSize {{ max-width: 130px }}
#searchInput {{ flex: 1 1 140px; min-width: 100px; max-width: 240px }}
.history-panel {{ position: relative; flex-shrink: 0 }}
.history-panel summary {{ list-style: none; display: inline-flex; align-items: center; cursor: pointer; white-space: nowrap; font-weight: 500 }}
.history-panel summary::-webkit-details-marker {{ display: none }}
.history-list {{ position: absolute; right: 0; top: calc(100% + 6px); z-index: 40; min-width: 280px; max-width: min(90vw, 420px); max-height: 60vh; overflow: auto; margin: 0; padding: 10px 14px 10px 26px; background: white; border: 1px solid #d2d2d7; border-radius: 10px; box-shadow: 0 10px 28px rgba(0,0,0,.16); display: flex; flex-direction: column; gap: 6px; font-size: .85rem }}
body[data-theme="dark"] .history-list {{ background: #1d1d1f; border-color: #3a3a3e }}
.history-list a {{ color: #0071e3; text-decoration: none }}
.history-list a:hover {{ text-decoration: underline }}
.history-meta {{ color: #86868b; font-size: .84em }}
.removals-notice {{ max-width: 1400px; margin: 10px auto 0; padding: 8px 14px; background: #fff8e6; border: 1px solid #f0d58c; border-radius: 8px; font-size: .84rem }}
body[data-theme="dark"] .removals-notice {{ background: #2d2614; border-color: #6b5620 }}
.removals-title {{ font-weight: 600; margin-bottom: 4px }}
.removals-notice ul {{ margin: 0; padding-left: 18px }}
.gallery {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; max-width: 1520px; margin: 12px auto; padding: 0 14px }}
.card {{ background: white; border-radius: 10px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,.07) }}
body[data-theme="dark"] .card {{ background: #1d1d1f }}
.info {{ padding: 10px 12px; display: flex; flex-direction: column; gap: 6px }}
.date {{ color: #86868b; font-size: .78rem }}
.caption {{ font-weight: 600; font-size: .9rem; line-height: 1.35 }}
.filename {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:.74rem; color:#86868b; overflow-wrap:anywhere }}
.likes {{ color: #e0245e; background: #fef2f5; border-radius: 6px; padding: 4px 8px; font-size: .8rem }}
body[data-theme="dark"] .likes {{ background: #3a1c26; color: #ff7a9f }}
.comments {{ background: #f5f5f7; border-radius: 7px; padding: 8px 10px; font-size: .8rem }}
body[data-theme="dark"] .comments {{ background: #2c2c2e }}
.comments-title {{ font-weight: bold; color: #86868b; margin-bottom: 4px }}
.comment-item {{ margin-bottom: 4px }}
.author {{ color: #0071e3; font-weight: bold }}
.media-open {{ display:block; width:100%; border:0; padding:0; background:transparent; cursor:pointer }}
.raw-media {{ min-height:200px; display:flex; align-items:center; justify-content:center; background:#ddd }}
body[data-theme="dark"] .raw-media {{ background:#2c2c2e }}
.bottom-bar {{ position: fixed; left: 50%; transform: translateX(-50%); bottom: 12px; z-index: 30; display: flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: 999px; background: rgba(255,255,255,.92); border: 1px solid #d2d2d7; box-shadow: 0 6px 20px rgba(0,0,0,.14); backdrop-filter: blur(10px); max-width: calc(100vw - 20px); overflow-x: auto }}
body[data-theme="dark"] .bottom-bar {{ background: rgba(29,29,31,.92); border-color: #3a3a3e }}
.pagination {{ display: flex; align-items: center; gap: 6px; font-size: .82rem }}
.pagination label {{ white-space: nowrap }}
.page-jump {{ width: 56px; height: 30px; border: 1px solid #d2d2d7; border-radius: 7px; padding: 4px 6px; background: white; color: inherit; font-size: .82rem; text-align: center }}
body[data-theme="dark"] .page-jump {{ background: #222; border-color: #444 }}
.page-total {{ white-space: nowrap; color: #86868b }}
.bar-divider {{ width: 1px; height: 18px; background: #d2d2d7; flex-shrink: 0 }}
body[data-theme="dark"] .bar-divider {{ background: #444 }}
.top-button {{ font-weight: 600 }}
dialog {{ width:min(1100px, 92vw); max-height:92vh; border:0; border-radius:12px; padding:0; background:white; color:#1d1d1f }}
dialog::backdrop {{ background:rgba(0,0,0,.75) }}
body[data-theme="dark"] dialog {{ background:#1d1d1f; color:#f5f5f7 }}
.dialog-grid {{ display:grid; grid-template-columns:minmax(0,2fr) minmax(260px,1fr); max-height:92vh }}
.dialog-media {{ min-height:300px; display:flex; align-items:center; justify-content:center; background:#111; padding:12px }}
.dialog-details {{ overflow:auto; padding:16px 20px; max-height:92vh }}
.dialog-details dt {{ font-weight:bold; margin-top:8px }}
.dialog-details dd {{ margin-left:0; overflow-wrap:anywhere }}
.dialog-actions {{ display:flex; justify-content:flex-end; gap:8px; padding:12px 20px; border-top:1px solid #ddd }}
@media (max-width: 960px) {{
  .topbar {{ flex-wrap: wrap }}
  .toolbar {{ flex-wrap: wrap; justify-content: flex-start }}
  .history-list {{ left: 0; right: auto }}
}}
@media (max-width:800px) {{ .dialog-grid {{ grid-template-columns:1fr }} }}
</style>
</head>
<body>
{topbar_html}
{removals_html}
<div class="gallery">{cards}</div>
{bottom_bar_html}
<dialog id="mediaDialog">
  <div class="dialog-grid">
    <div id="dialogPreview" class="dialog-media"></div>
    <div>
      <div id="dialogDetails" class="dialog-details"></div>
      <div class="dialog-actions">
        <a id="dialogDownload" href="#" target="_blank" rel="noopener">Open original</a>
        <button type="button" onclick="document.getElementById('mediaDialog').close(); clearDialogMedia()">Close</button>
      </div>
    </div>
  </div>
</dialog>
{script}
</body>
</html>"""


def render_timeline(backup_root: Path | str, output_root: Path | str) -> None:
    backup_root = Path(backup_root)
    output_root = Path(output_root)
    history_root = output_root / "history"
    history_root.mkdir(parents=True, exist_ok=True)
    index_path = output_root / "index.html"

    albums_root = backup_root / "albums"
    index_cards = []
    history_entries: list[dict] = []
    latest_removals: list[tuple[str, list[str]]] = []
    index_title = "Shared Album Timeline"
    first_album_name = ""
    if albums_root.is_dir():
        for album_dir in sorted(albums_root.iterdir()):
            snapshots_dir = album_dir / "snapshots"
            if not snapshots_dir.is_dir():
                continue

            snapshot_dirs = sorted(
                (path for path in snapshots_dir.iterdir() if path.is_dir()),
                key=lambda path: path.name,
                reverse=True,
            )
            latest_dir = None
            latest_manifest = None
            for snapshot_dir in snapshot_dirs:
                manifest_path = snapshot_dir / "manifest.json"
                if not manifest_path.is_file():
                    continue
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                album_name = str(manifest["album_name"])
                album_id = validate_path_segment(manifest["album_id"], "album ID")
                run_id = validate_path_segment(manifest["run_id"], "run ID")
                removals = [str(item) for item in (manifest.get("removals") or [])]

                album_history_dir = history_root / album_id
                album_history_dir.mkdir(parents=True, exist_ok=True)
                history_page = album_history_dir / f"{run_id}.html"
                cards = _render_cards(
                    snapshot_dir,
                    history_page,
                    album_id,
                    album_name,
                )
                back_href = os.path.relpath(index_path, start=history_page.parent).replace(os.sep, "/")
                history_page.write_text(
                    _page(
                        album_name,
                        cards,
                        controls=False,
                        back_href=back_href,
                        subtitle=f"Snapshot {run_id}",
                        removals_html=_render_removals_notice([(album_name, removals)]),
                    ),
                    encoding="utf-8",
                )

                history_entries.append({
                    "album_id": album_id,
                    "album_name": album_name,
                    "run_id": run_id,
                    "media_count": int(manifest.get("media_count", 0)),
                    "removal_count": len(removals),
                    "href": f"history/{quote(album_id)}/{quote(run_id)}.html",
                })

                if latest_dir is None:
                    latest_dir = snapshot_dir
                    latest_manifest = manifest

            if latest_dir is not None and latest_manifest is not None:
                album_name = str(latest_manifest["album_name"])
                album_id = validate_path_segment(latest_manifest["album_id"], "album ID")
                latest_cards = _render_cards(
                    latest_dir,
                    index_path,
                    album_id,
                    album_name,
                )
                index_cards.append(latest_cards)
                removals = [str(item) for item in (latest_manifest.get("removals") or [])]
                if removals:
                    latest_removals.append((album_name, removals))
                if not first_album_name:
                    first_album_name = album_name

    history_entries.sort(key=lambda entry: (entry["run_id"], entry["album_name"]), reverse=True)
    if len(index_cards) == 1:
        index_title = first_album_name

    index_path.write_text(
        _page(
            index_title,
            "".join(index_cards),
            controls=True,
            history_html=_render_history_panel(history_entries),
            removals_html=_render_removals_notice(latest_removals),
        ),
        encoding="utf-8",
    )
