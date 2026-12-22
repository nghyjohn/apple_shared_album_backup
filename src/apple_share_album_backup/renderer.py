# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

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
                    '<div class="video-preview">'
                    f'<img class="card-media" src="{html.escape(poster_src, quote=True)}" loading="lazy" alt="Video preview">'
                    '<span class="video-play" aria-hidden="true">▶</span>'
                    '</div>'
                )
                if poster_src
                else (
                    '<div class="video-preview">'
                    f'<video muted preload="metadata" class="card-media" src="{html.escape(src, quote=True)}"></video>'
                    '<span class="video-play" aria-hidden="true">▶</span>'
                    '</div>'
                )
            )
            media_kind = "video"
        elif is_raw:
            preview_element = (
                f'<img class="card-media" src="{html.escape(preview_src, quote=True)}" loading="lazy" alt="">'
                if preview_path is not None
                else f'<span class="raw-badge">RAW</span><span>Download RAW: {html.escape(media_path.name)}</span>'
            )
            media_html = (
                f'<div class="raw-media">{preview_element}</div>'
            )
            media_kind = "raw"
        else:
            if preview_path is not None:
                media_html = (
                    f'<img class="card-media" src="{html.escape(preview_src, quote=True)}" loading="lazy" alt="">'
                )
            else:
                media_html = (
                    f'<img class="card-media" src="{html.escape(src, quote=True)}" loading="lazy" alt="">'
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

    theme_dropdown_html = """<details class="multi-filter theme-picker" id="themeToggle">
      <summary aria-label="Select theme"><span class="filter-label" id="themeLabel">◐ Auto</span><span class="filter-caret" aria-hidden="true">▾</span></summary>
      <div class="filter-menu theme-menu" role="menu" aria-label="Theme">
        <div class="filter-menu-header"><span>Theme</span></div>
        <button type="button" class="theme-option" role="menuitemradio" data-theme-choice="system" aria-checked="true"><span class="theme-swatch swatch-system" aria-hidden="true"></span><span class="theme-option-text">Auto (System)</span><span class="theme-check" aria-hidden="true">✓</span></button>
        <button type="button" class="theme-option" role="menuitemradio" data-theme-choice="light" aria-checked="false"><span class="theme-swatch swatch-light" aria-hidden="true"></span><span class="theme-option-text">☀ Light</span><span class="theme-check" aria-hidden="true">✓</span></button>
        <button type="button" class="theme-option" role="menuitemradio" data-theme-choice="dark" aria-checked="false"><span class="theme-swatch swatch-dark" aria-hidden="true"></span><span class="theme-option-text">☾ Dark</span><span class="theme-check" aria-hidden="true">✓</span></button>
        <button type="button" class="theme-option" role="menuitemradio" data-theme-choice="cyberpunk" aria-checked="false"><span class="theme-swatch swatch-cyberpunk" aria-hidden="true"></span><span class="theme-option-text">⚡ Cyberpunk 2077</span><span class="theme-check" aria-hidden="true">✓</span></button>
        <button type="button" class="theme-option" role="menuitemradio" data-theme-choice="eva" aria-checked="false"><span class="theme-swatch swatch-eva" aria-hidden="true"></span><span class="theme-option-text">⟁ Evangelion</span><span class="theme-check" aria-hidden="true">✓</span></button>
      </div>
    </details>"""

    if controls:
        topbar_html = f"""<header class="topbar" id="topBar">
  <div class="topbar-brand">
    <h1 class="brand-title">{html.escape(title)}</h1>
    <span id="resultCount" class="result-count"></span>
  </div>
  <div class="toolbar">
    <details class="multi-filter" id="albumFilter" data-filter="album">
      <summary aria-label="Album"><span class="filter-label">All albums</span><span class="filter-caret" aria-hidden="true">▾</span></summary>
      <div class="filter-menu">
        <div class="filter-menu-header">
          <span>Albums</span>
          <button type="button" class="filter-clear" data-clear="album" disabled>All</button>
        </div>
        <div class="filter-options" role="group" aria-label="Albums"></div>
      </div>
    </details>
    <details class="multi-filter" id="yearFilter" data-filter="year">
      <summary aria-label="Year"><span class="filter-label">All years</span><span class="filter-caret" aria-hidden="true">▾</span></summary>
      <div class="filter-menu">
        <div class="filter-menu-header">
          <span>Years</span>
          <button type="button" class="filter-clear" data-clear="year" disabled>All</button>
        </div>
        <div class="filter-options" role="group" aria-label="Years"></div>
      </div>
    </details>
    <details class="multi-filter" id="extensionFilter" data-filter="extension">
      <summary aria-label="Media extension"><span class="filter-label">All types</span><span class="filter-caret" aria-hidden="true">▾</span></summary>
      <div class="filter-menu">
        <div class="filter-menu-header">
          <span>Types</span>
          <button type="button" class="filter-clear" data-clear="extension" disabled>All</button>
        </div>
        <div class="filter-options" role="group" aria-label="Types"></div>
      </div>
    </details>
    <input id="searchInput" type="search" placeholder="Search…" aria-label="Search">
    <select id="pageSize" aria-label="Items per page">
      <option value="100">100 / pg</option>
      <option value="200">200 / pg</option>
      <option value="500">500 / pg</option>
      <option value="all">All</option>
    </select>
    {history_html}
    {theme_dropdown_html}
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
    {theme_dropdown_html}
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
const themeLabel = document.getElementById('themeLabel');
const scrollTopBtn = document.getElementById('scrollTopBtn');
const historyPanel = document.getElementById('historyPanel');

const THEME_KEY = 'themePreference';
const THEMES = ['light', 'dark', 'cyberpunk', 'eva'];
const THEME_LABELS = { system: '◐ Auto', light: '☀ Light', dark: '☾ Dark', cyberpunk: '⚡ CP2077', eva: '⟁ EVA-01' };
const darkMediaQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

function getSystemTheme() {
  return darkMediaQuery && darkMediaQuery.matches ? 'dark' : 'light';
}

function applyThemeChoice(choice) {
  const pref = THEMES.includes(choice) ? choice : 'system';
  const resolved = pref === 'system' ? getSystemTheme() : pref;
  document.body.dataset.theme = resolved;
  if (themeLabel) themeLabel.textContent = THEME_LABELS[pref];
  if (themeToggle) {
    themeToggle.querySelectorAll('[data-theme-choice]').forEach(btn => {
      const selected = btn.dataset.themeChoice === pref;
      btn.setAttribute('aria-checked', String(selected));
      btn.classList.toggle('is-selected', selected);
    });
  }
}

function syncThemeWithPreference() {
  let saved = 'system';
  try {
    const raw = localStorage.getItem(THEME_KEY);
    if (THEMES.includes(raw)) saved = raw;
  } catch (_) {}
  applyThemeChoice(saved);
}

if (themeToggle) {
  themeToggle.querySelectorAll('[data-theme-choice]').forEach(btn => {
    btn.addEventListener('click', () => {
      const choice = btn.dataset.themeChoice;
      try {
        if (choice === 'system') {
          localStorage.removeItem(THEME_KEY);
        } else if (THEMES.includes(choice)) {
          localStorage.setItem(THEME_KEY, choice);
        }
      } catch (_) {}
      applyThemeChoice(choice);
      themeToggle.open = false;
    });
  });
  document.addEventListener('click', event => {
    if (themeToggle.open && !themeToggle.contains(event.target)) {
      themeToggle.open = false;
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && themeToggle.open) {
      themeToggle.open = false;
    }
  });
}
if (darkMediaQuery) {
  const onSystemThemeChange = () => syncThemeWithPreference();
  if (typeof darkMediaQuery.addEventListener === 'function') {
    darkMediaQuery.addEventListener('change', onSystemThemeChange);
  } else if (typeof darkMediaQuery.addListener === 'function') {
    darkMediaQuery.addListener(onSystemThemeChange);
  }
}
syncThemeWithPreference();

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

const filterPanels = [albumFilter, yearFilter, extensionFilter, historyPanel, themeToggle].filter(Boolean);
const selectedAlbums = new Set();
const selectedYears = new Set();
const selectedExtensions = new Set();

filterPanels.forEach(panel => {
  panel.addEventListener('toggle', () => {
    if (!panel.open) return;
    filterPanels.forEach(other => {
      if (other !== panel && other.open) other.open = false;
    });
  });
});

document.addEventListener('click', event => {
  filterPanels.forEach(panel => {
    if (panel.open && !panel.contains(event.target)) panel.open = false;
  });
});

document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  filterPanels.forEach(panel => {
    if (panel.open) panel.open = false;
  });
});

function countByDataset(cards, key) {
  const counts = new Map();
  for (const card of cards) {
    const val = card.dataset[key];
    if (val === undefined) continue;
    counts.set(val, (counts.get(val) || 0) + 1);
  }
  return counts;
}

function updateMultiFilter(panel, entries, selectedSet, emptyLabel, pluralName, formatLabel) {
  const validValues = new Set(entries.map(([value]) => value));
  for (const value of Array.from(selectedSet)) {
    if (!validValues.has(value)) selectedSet.delete(value);
  }

  const optionsEl = panel.querySelector('.filter-options');
  const signature = entries.map(([value, count]) => `${value}:${count}`).join('\u0000');
  if (optionsEl.dataset.sig !== signature) {
    optionsEl.dataset.sig = signature;
    optionsEl.replaceChildren();
    if (!entries.length) {
      const empty = document.createElement('div');
      empty.className = 'filter-empty';
      empty.textContent = 'No options';
      optionsEl.appendChild(empty);
    } else {
      for (const [value, count] of entries) {
        const row = document.createElement('label');
        row.className = 'filter-option';
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.value = value;
        checkbox.checked = selectedSet.has(value);
        checkbox.addEventListener('change', () => {
          if (checkbox.checked) selectedSet.add(value);
          else selectedSet.delete(value);
          applyFilters();
        });
        const text = document.createElement('span');
        text.className = 'filter-option-text';
        text.textContent = formatLabel(value);
        const badge = document.createElement('span');
        badge.className = 'filter-option-count';
        badge.textContent = String(count);
        row.append(checkbox, text, badge);
        optionsEl.appendChild(row);
      }
    }
  } else {
    optionsEl.querySelectorAll('input[type="checkbox"]').forEach(checkbox => {
      checkbox.checked = selectedSet.has(checkbox.value);
    });
  }

  const labelEl = panel.querySelector('.filter-label');
  const clearBtn = panel.querySelector('.filter-clear');
  if (selectedSet.size === 0) {
    labelEl.textContent = emptyLabel;
    panel.classList.remove('is-active');
    if (clearBtn) clearBtn.disabled = true;
  } else if (selectedSet.size === 1) {
    const [only] = selectedSet;
    labelEl.textContent = formatLabel(only);
    panel.classList.add('is-active');
    if (clearBtn) clearBtn.disabled = false;
  } else {
    labelEl.textContent = `${selectedSet.size} ${pluralName}`;
    panel.classList.add('is-active');
    if (clearBtn) clearBtn.disabled = false;
  }
}

function applyFilters() {
  const albumCounts = countByDataset(allCards, 'album');
  const albumEntries = [...albumCounts.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  updateMultiFilter(albumFilter, albumEntries, selectedAlbums, 'All albums', 'albums', v => v);

  const albumScoped = selectedAlbums.size
    ? allCards.filter(card => selectedAlbums.has(card.dataset.album))
    : allCards;

  const yearCounts = countByDataset(albumScoped, 'year');
  const yearEntries = [...yearCounts.entries()].sort((a, b) => b[0].localeCompare(a[0]));
  updateMultiFilter(yearFilter, yearEntries, selectedYears, 'All years', 'years', v => v);

  const yearScoped = selectedYears.size
    ? albumScoped.filter(card => selectedYears.has(card.dataset.year))
    : albumScoped;

  const extCounts = countByDataset(yearScoped, 'extension');
  const extEntries = [...extCounts.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  updateMultiFilter(extensionFilter, extEntries, selectedExtensions, 'All types', 'types', v => v.toUpperCase());

  const query = searchInput.value.trim().toLowerCase().normalize();
  filteredCards = yearScoped.filter(card => {
    return (selectedExtensions.size === 0 || selectedExtensions.has(card.dataset.extension))
      && (!query || card.dataset.search.includes(query));
  });
  currentPage = 1;
  renderPage(false);
}

albumFilter.querySelector('.filter-clear').addEventListener('click', () => {
  selectedAlbums.clear();
  applyFilters();
});
yearFilter.querySelector('.filter-clear').addEventListener('click', () => {
  selectedYears.clear();
  applyFilters();
});
extensionFilter.querySelector('.filter-clear').addEventListener('click', () => {
  selectedExtensions.clear();
  applyFilters();
});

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

searchInput.addEventListener('input', applyFilters);
pageSize.addEventListener('change', applyFilters);
applyFilters();
</script>
"""

    dark_theme_vars = """  color-scheme: dark;
  --bg: #070a12;
  --bg-glow-1: rgba(56, 189, 248, .14);
  --bg-glow-2: rgba(129, 140, 248, .13);
  --bg-glow-3: rgba(14, 165, 233, .08);
  --surface: rgba(17, 22, 34, .74);
  --surface-strong: rgba(18, 23, 36, .90);
  --control-bg: rgba(255, 255, 255, .06);
  --control-hover: rgba(255, 255, 255, .12);
  --text: #f1f5f9;
  --muted: #94a3b8;
  --border: rgba(148, 163, 184, .16);
  --border-strong: rgba(56, 189, 248, .45);
  --specular: rgba(255, 255, 255, .11);
  --accent: #38bdf8;
  --cyber: #818cf8;
  --accent-soft: rgba(56, 189, 248, .14);
  --focus-ring: rgba(56, 189, 248, .30);
  --shadow-card: 0 8px 22px rgba(0, 0, 0, .42), inset 0 1px 0 rgba(255, 255, 255, .05);
  --shadow-hover: 0 18px 36px rgba(0, 0, 0, .60), 0 0 22px rgba(56, 189, 248, .18);
  --shadow-dock: 0 16px 38px rgba(0, 0, 0, .64), 0 0 26px rgba(56, 189, 248, .16), inset 0 1px 0 rgba(255, 255, 255, .12);
  --comment-bg: rgba(255, 255, 255, .045);
  --like-bg: rgba(251, 113, 133, .12);
  --like-border: rgba(251, 113, 133, .28);
  --like-text: #fda4af;
  --warn-bg: rgba(66, 46, 14, .74);
  --warn-border: rgba(245, 158, 11, .38);
  --raw-bg: linear-gradient(135deg, #111827, #1e293b);"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-store, no-cache, must-revalidate">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file: data:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>{html.escape(title)}</title>
<style>
:root {{
  color-scheme: light;
  --bg: #eef2f8;
  --bg-glow-1: rgba(0, 113, 227, .10);
  --bg-glow-2: rgba(6, 182, 212, .09);
  --bg-glow-3: rgba(99, 102, 241, .06);
  --surface: rgba(255, 255, 255, .74);
  --surface-strong: rgba(255, 255, 255, .88);
  --control-bg: rgba(255, 255, 255, .78);
  --control-hover: rgba(255, 255, 255, .98);
  --text: #0f172a;
  --muted: #5b667a;
  --border: rgba(15, 23, 42, .10);
  --border-strong: rgba(0, 113, 227, .34);
  --specular: rgba(255, 255, 255, .82);
  --accent: #0071e3;
  --cyber: #06b6d4;
  --accent-soft: rgba(0, 113, 227, .10);
  --focus-ring: rgba(0, 113, 227, .24);
  --shadow-card: 0 4px 16px rgba(15, 23, 42, .06), 0 1px 2px rgba(15, 23, 42, .04);
  --shadow-hover: 0 14px 30px rgba(0, 113, 227, .14), 0 2px 8px rgba(15, 23, 42, .08);
  --shadow-dock: 0 12px 32px rgba(15, 23, 42, .16), inset 0 1px 0 rgba(255, 255, 255, .78);
  --comment-bg: rgba(15, 23, 42, .035);
  --like-bg: rgba(244, 63, 94, .09);
  --like-border: rgba(244, 63, 94, .22);
  --like-text: #e11d48;
  --warn-bg: rgba(254, 243, 199, .78);
  --warn-border: rgba(217, 119, 6, .32);
  --raw-bg: linear-gradient(135deg, #e2e8f0, #cbd5e1);
}}
@media (prefers-color-scheme: dark) {{
  body:not([data-theme="light"]):not([data-theme="cyberpunk"]):not([data-theme="eva"]) {{
{dark_theme_vars}
  }}
}}
body[data-theme="dark"] {{
{dark_theme_vars}
}}
body[data-theme="cyberpunk"] {{
  color-scheme: dark;
  --bg: #05060b;
  --bg-glow-1: rgba(252, 238, 10, .10);
  --bg-glow-2: rgba(255, 0, 60, .14);
  --bg-glow-3: rgba(0, 240, 255, .10);
  --surface: rgba(11, 13, 21, .88);
  --surface-strong: rgba(12, 15, 24, .96);
  --control-bg: rgba(252, 238, 10, .06);
  --control-hover: rgba(252, 238, 10, .16);
  --text: #f5f7ff;
  --muted: #8b9bb4;
  --border: rgba(252, 238, 10, .32);
  --border-strong: rgba(0, 240, 255, .78);
  --specular: rgba(252, 238, 10, .18);
  --accent: #fcee0a;
  --cyber: #00f0ff;
  --cp-red: #ff003c;
  --accent-soft: rgba(252, 238, 10, .14);
  --focus-ring: rgba(0, 240, 255, .36);
  --shadow-card: 0 10px 26px rgba(0, 0, 0, .68), 0 0 0 1px rgba(252, 238, 10, .18);
  --shadow-hover: 0 16px 34px rgba(0, 0, 0, .78), 0 0 22px rgba(0, 240, 255, .28);
  --shadow-dock: 0 14px 36px rgba(0, 0, 0, .80), 0 0 24px rgba(252, 238, 10, .20);
  --comment-bg: rgba(0, 240, 255, .05);
  --like-bg: rgba(255, 0, 60, .14);
  --like-border: rgba(255, 0, 60, .50);
  --like-text: #ff4d79;
  --warn-bg: rgba(255, 0, 60, .14);
  --warn-border: rgba(255, 0, 60, .55);
  --raw-bg: linear-gradient(135deg, #0b0e18, #191026);
}}
body[data-theme="eva"] {{
  color-scheme: dark;
  --bg: #080410;
  --bg-glow-1: rgba(123, 44, 191, .22);
  --bg-glow-2: rgba(255, 106, 0, .14);
  --bg-glow-3: rgba(98, 255, 46, .09);
  --surface: rgba(18, 9, 31, .90);
  --surface-strong: rgba(20, 10, 35, .96);
  --control-bg: rgba(123, 44, 191, .16);
  --control-hover: rgba(255, 106, 0, .20);
  --text: #f3ecff;
  --muted: #a695c4;
  --border: rgba(157, 78, 221, .42);
  --border-strong: rgba(255, 106, 0, .82);
  --specular: rgba(98, 255, 46, .16);
  --accent: #62ff2e;
  --cyber: #ff6a00;
  --eva-purple: #9d4edd;
  --eva-red: #ff1e27;
  --accent-soft: rgba(98, 255, 46, .14);
  --focus-ring: rgba(255, 106, 0, .38);
  --shadow-card: 0 10px 26px rgba(0, 0, 0, .68), 0 0 0 1px rgba(157, 78, 221, .22);
  --shadow-hover: 0 16px 34px rgba(0, 0, 0, .78), 0 0 22px rgba(98, 255, 46, .22);
  --shadow-dock: 0 14px 36px rgba(0, 0, 0, .82), 0 0 22px rgba(255, 106, 0, .22);
  --comment-bg: rgba(123, 44, 191, .12);
  --like-bg: rgba(255, 30, 39, .14);
  --like-border: rgba(255, 30, 39, .52);
  --like-text: #ff5c62;
  --warn-bg: rgba(255, 106, 0, .14);
  --warn-border: rgba(255, 106, 0, .62);
  --raw-bg: linear-gradient(135deg, #130824, #220d38);
}}
* {{ box-sizing: border-box }}
body {{
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
  margin: 0;
  min-height: 100vh;
  padding-bottom: 76px;
  color: var(--text);
  background-color: var(--bg);
  background-image:
    radial-gradient(900px 420px at 8% -6%, var(--bg-glow-1), transparent 62%),
    radial-gradient(760px 400px at 92% 0%, var(--bg-glow-2), transparent 60%),
    radial-gradient(640px 380px at 50% 105%, var(--bg-glow-3), transparent 65%);
  background-attachment: fixed;
  transition: background-color .25s ease, color .2s ease;
}}
.topbar {{
  position: relative;
  z-index: 50;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 18px;
  background: var(--surface);
  backdrop-filter: blur(22px) saturate(180%);
  -webkit-backdrop-filter: blur(22px) saturate(180%);
  border-bottom: 1px solid var(--border);
  box-shadow: inset 0 1px 0 var(--specular);
}}
.topbar::after {{
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 1px;
  background: linear-gradient(90deg, transparent 0%, var(--accent) 28%, var(--cyber) 72%, transparent 100%);
  opacity: .55;
  pointer-events: none;
}}
.topbar-brand {{ display: flex; align-items: center; gap: 9px; flex-shrink: 0; min-width: 0 }}
.brand-title {{
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  letter-spacing: -.02em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 240px;
}}
.subtitle {{ color: var(--muted); font-size: .8rem; font-variant-numeric: tabular-nums; white-space: nowrap }}
.result-count {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--accent-soft);
  border: 1px solid var(--border);
  color: var(--accent);
  font-size: .74rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.result-count:empty {{ display: none }}
.result-count::before {{
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--cyber);
  box-shadow: 0 0 8px var(--cyber);
}}
.nav-link {{
  color: var(--accent);
  text-decoration: none;
  font-size: .82rem;
  font-weight: 600;
  white-space: nowrap;
  padding: 5px 10px;
  border-radius: 999px;
  background: var(--accent-soft);
  transition: background .18s ease, transform .15s ease;
}}
.nav-link:hover {{ background: var(--control-hover); text-decoration: none }}
.toolbar {{ display: flex; align-items: center; flex-wrap: nowrap; gap: 6px; min-width: 0; flex: 1; justify-content: flex-end }}
.toolbar > select,.toolbar > input,.toolbar > button,.multi-filter summary,.history-panel summary,.page-button {{
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--control-bg);
  color: var(--text);
  padding: 5px 10px;
  font-family: inherit;
  font-size: .8rem;
  font-weight: 500;
  line-height: 1.2;
  height: 31px;
  box-shadow: inset 0 1px 0 var(--specular);
  transition: border-color .18s ease, background .18s ease, box-shadow .18s ease, transform .14s ease;
}}
.toolbar > select:hover,.toolbar > input:hover,.toolbar > button:hover,.multi-filter summary:hover,.history-panel summary:hover,.page-button:hover:not(:disabled) {{
  background: var(--control-hover);
  border-color: var(--border-strong);
}}
.toolbar > select:focus,.toolbar > input:focus,.toolbar > button:focus-visible,.multi-filter summary:focus-visible,.history-panel summary:focus-visible,.page-button:focus-visible,.page-jump:focus {{
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--focus-ring);
}}
.toolbar > button,.page-button {{ cursor: pointer; white-space: nowrap }}
.toolbar > select option {{ background: var(--bg); color: var(--text) }}
.toolbar > button:active,.page-button:active:not(:disabled) {{ transform: scale(.96) }}
.page-button:disabled {{ opacity: .38; cursor: default }}
#pageSize {{ max-width: 112px }}
#searchInput {{ flex: 1 1 140px; min-width: 108px; max-width: 240px }}
#searchInput::placeholder {{ color: var(--muted) }}
.multi-filter {{ position: relative; flex-shrink: 0 }}
.multi-filter summary {{
  list-style: none;
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  max-width: 152px;
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
}}
.multi-filter summary::-webkit-details-marker {{ display: none }}
.multi-filter[open] summary,.multi-filter.is-active summary {{
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
}}
.filter-label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap }}
.filter-caret {{ font-size: .72rem; opacity: .75; transition: transform .16s ease; flex-shrink: 0 }}
.multi-filter[open] .filter-caret {{ transform: rotate(180deg) }}
.filter-menu {{
  position: absolute;
  left: 0;
  top: calc(100% + 8px);
  z-index: 60;
  min-width: 210px;
  max-width: min(88vw, 300px);
  background: var(--surface-strong);
  backdrop-filter: blur(26px) saturate(190%);
  -webkit-backdrop-filter: blur(26px) saturate(190%);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow-dock);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}}
.filter-menu-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 6px 6px;
  border-bottom: 1px solid var(--border);
  font-size: .7rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--muted);
}}
.filter-clear {{
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--control-bg);
  color: var(--accent);
  font-family: inherit;
  font-size: .7rem;
  font-weight: 600;
  padding: 2px 9px;
  cursor: pointer;
}}
.filter-clear:hover:not(:disabled) {{ background: var(--accent-soft); border-color: var(--accent) }}
.filter-clear:disabled {{ opacity: .4; cursor: default }}
.filter-options {{
  max-height: 52vh;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
}}
.filter-option {{
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  cursor: pointer;
  font-size: .82rem;
  user-select: none;
  transition: background .14s ease;
}}
.filter-option:hover {{ background: var(--accent-soft) }}
.filter-option input[type="checkbox"] {{
  width: 15px;
  height: 15px;
  margin: 0;
  accent-color: var(--accent);
  cursor: pointer;
  flex-shrink: 0;
}}
.filter-option-text {{ flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }}
.filter-option-count {{
  font-size: .72rem;
  font-variant-numeric: tabular-nums;
  color: var(--muted);
  background: var(--comment-bg);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 1px 7px;
  flex-shrink: 0;
}}
.filter-empty {{ padding: 8px; font-size: .8rem; color: var(--muted); text-align: center }}
.theme-menu {{ left: auto; right: 0; min-width: 215px }}
.theme-option {{
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: .82rem;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: background .14s ease, color .14s ease;
}}
.theme-option:hover {{ background: var(--accent-soft); color: var(--accent) }}
.theme-option.is-selected {{ background: var(--accent-soft); color: var(--accent); font-weight: 600 }}
.theme-option-text {{ flex: 1; white-space: nowrap }}
.theme-check {{ opacity: 0; font-size: .78rem; font-weight: 700; color: var(--accent) }}
.theme-option.is-selected .theme-check {{ opacity: 1 }}
.theme-swatch {{
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid var(--border-strong);
  flex-shrink: 0;
}}
.swatch-system {{ background: linear-gradient(135deg, #f8fafc 50%, #0f172a 50%) }}
.swatch-light {{ background: linear-gradient(135deg, #ffffff, #dbeafe) }}
.swatch-dark {{ background: linear-gradient(135deg, #0b1120, #38bdf8) }}
.swatch-cyberpunk {{ background: linear-gradient(135deg, #fcee0a 45%, #ff003c 75%, #00f0ff 100%) }}
.swatch-eva {{ background: linear-gradient(135deg, #5a189a 40%, #62ff2e 72%, #ff6a00 100%) }}
.history-panel {{ position: relative; flex-shrink: 0 }}
.history-panel summary {{ list-style: none; display: inline-flex; align-items: center; gap: 5px; cursor: pointer; white-space: nowrap }}
.history-panel summary::-webkit-details-marker {{ display: none }}
.history-panel[open] summary {{ border-color: var(--accent); background: var(--accent-soft); color: var(--accent) }}
.history-list {{
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  z-index: 60;
  min-width: 290px;
  max-width: min(90vw, 430px);
  max-height: 60vh;
  overflow: auto;
  margin: 0;
  padding: 8px;
  list-style: none;
  background: var(--surface-strong);
  backdrop-filter: blur(26px) saturate(190%);
  -webkit-backdrop-filter: blur(26px) saturate(190%);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow-dock);
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: .82rem;
}}
.history-list li {{ padding: 6px 10px; border-radius: 8px; transition: background .15s ease }}
.history-list li:hover {{ background: var(--accent-soft) }}
.history-list a {{ color: var(--accent); text-decoration: none; font-weight: 600 }}
.history-list a:hover {{ text-decoration: underline }}
.history-meta {{ color: var(--muted); font-size: .82em; font-variant-numeric: tabular-nums }}
.removals-notice {{
  max-width: 1520px;
  margin: 12px auto 0;
  padding: 10px 16px;
  background: var(--warn-bg);
  backdrop-filter: blur(14px);
  border: 1px solid var(--warn-border);
  border-radius: 12px;
  font-size: .83rem;
}}
.removals-title {{ font-weight: 600; margin-bottom: 4px }}
.removals-notice ul {{ margin: 0; padding-left: 18px }}
.gallery {{
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 14px;
  max-width: 1560px;
  margin: 14px auto;
  padding: 0 16px;
}}
.card {{
  background: var(--surface);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: var(--shadow-card);
  transition: transform .22s cubic-bezier(.22, 1, .36, 1), border-color .22s ease, box-shadow .22s ease;
}}
.card:hover {{
  transform: translateY(-3px);
  border-color: var(--border-strong);
  box-shadow: var(--shadow-hover);
}}
.media-open {{
  display: block;
  width: 100%;
  border: 0;
  padding: 0;
  background: #0b0f19;
  cursor: pointer;
  overflow: hidden;
  position: relative;
}}
.card-media {{
  display: block;
  width: 100%;
  aspect-ratio: 4/3;
  object-fit: cover;
  transition: transform .35s cubic-bezier(.22, 1, .36, 1);
}}
.card:hover .card-media {{ transform: scale(1.035) }}
.video-preview {{ position: relative; width: 100%; aspect-ratio: 4/3; background: #090d16; overflow: hidden }}
.video-preview .card-media {{ height: 100% }}
.video-play {{
  position: absolute;
  right: 10px;
  bottom: 10px;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: rgba(15, 23, 42, .56);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid rgba(255, 255, 255, .36);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  padding-left: 2px;
  font-size: 13px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, .35);
  transition: transform .2s ease, background .2s ease, border-color .2s ease, box-shadow .2s ease;
}}
.card:hover .video-play {{
  transform: scale(1.08);
  background: linear-gradient(135deg, var(--accent), var(--cyber));
  border-color: rgba(255, 255, 255, .65);
  box-shadow: 0 0 16px var(--focus-ring);
}}
.raw-media {{
  min-height: 195px;
  aspect-ratio: 4/3;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px;
  background: var(--raw-bg);
  color: var(--text);
  font-size: .82rem;
  font-weight: 500;
}}
.raw-badge {{
  padding: 3px 9px;
  border-radius: 999px;
  font-size: .7rem;
  font-weight: 700;
  letter-spacing: .08em;
  background: var(--accent-soft);
  color: var(--accent);
  border: 1px solid var(--border-strong);
}}
.info {{ padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 6px }}
.filename {{
  font-family: "SF Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .72rem;
  color: var(--muted);
  overflow-wrap: anywhere;
}}
.date {{ color: var(--muted); font-size: .74rem; font-variant-numeric: tabular-nums }}
.caption {{ font-weight: 600; font-size: .88rem; line-height: 1.38; letter-spacing: -.01em }}
.likes {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  align-self: flex-start;
  color: var(--like-text);
  background: var(--like-bg);
  border: 1px solid var(--like-border);
  border-radius: 8px;
  padding: 3px 8px;
  font-size: .77rem;
  font-weight: 500;
}}
.likes::before {{ content: "♥"; font-size: .82em }}
.comments {{
  background: var(--comment-bg);
  border: 1px solid var(--border);
  border-left: 2px solid var(--accent);
  border-radius: 9px;
  padding: 7px 10px;
  font-size: .78rem;
  line-height: 1.4;
}}
.comments-title {{
  font-weight: 700;
  font-size: .68rem;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--muted);
  margin-bottom: 4px;
}}
.comment-item {{ margin-bottom: 4px }}
.comment-item:last-child {{ margin-bottom: 0 }}
.author {{ color: var(--accent); font-weight: 600 }}
.bottom-bar {{ position: fixed;
  left: 50%;
  transform: translateX(-50%);
  bottom: 14px;
  z-index: 30;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 999px;
  background: var(--surface-strong);
  backdrop-filter: blur(26px) saturate(190%);
  -webkit-backdrop-filter: blur(26px) saturate(190%);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-dock);
  max-width: calc(100vw - 20px);
  overflow-x: auto;
}}
.bottom-bar .page-button {{ border-radius: 999px; padding: 5px 12px }}
.pagination {{ display: flex; align-items: center; gap: 6px; font-size: .8rem; font-variant-numeric: tabular-nums }}
.pagination label {{ white-space: nowrap; color: var(--muted); font-weight: 500 }}
.page-jump {{
  width: 54px;
  height: 31px;
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 4px 6px;
  background: var(--control-bg);
  color: var(--text);
  font-family: inherit;
  font-size: .8rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: center;
}}
.page-total {{ white-space: nowrap; color: var(--muted); font-variant-numeric: tabular-nums }}
.bar-divider {{ width: 1px; height: 18px; background: var(--border); flex-shrink: 0 }}
.top-button {{
  font-weight: 600;
  border-color: transparent;
  background: linear-gradient(135deg, var(--accent), var(--cyber));
  color: #fff;
  box-shadow: 0 2px 12px var(--focus-ring);
}}
.top-button:hover {{
  background: linear-gradient(135deg, var(--accent), var(--cyber));
  border-color: rgba(255, 255, 255, .35);
  filter: brightness(1.08);
}}
dialog {{
  width: min(1140px, 92vw);
  max-height: 92vh;
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 0;
  background: var(--surface-strong);
  backdrop-filter: blur(26px) saturate(180%);
  -webkit-backdrop-filter: blur(26px) saturate(180%);
  color: var(--text);
  box-shadow: 0 28px 80px rgba(0, 0, 0, .55);
  overflow: hidden;
}}
dialog[open] {{ animation: dialogIn .18s cubic-bezier(.22, 1, .36, 1) }}
@keyframes dialogIn {{
  from {{ opacity: 0; transform: scale(.96) translateY(6px) }}
  to {{ opacity: 1; transform: scale(1) translateY(0) }}
}}
dialog::backdrop {{
  background: rgba(5, 8, 18, .76);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}}
.dialog-grid {{ display: grid; grid-template-columns: minmax(0, 2fr) minmax(270px, 1fr); max-height: 92vh }}
.dialog-media {{
  min-height: 320px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: radial-gradient(circle at center, #141a29 0%, #05070d 100%);
  padding: 16px;
}}
.dialog-sidebar {{ display: flex; flex-direction: column; min-height: 0; max-height: 92vh; border-left: 1px solid var(--border) }}
.dialog-details {{ overflow: auto; padding: 18px 20px; flex: 1 }}
.dialog-details h3 {{
  margin: 0 0 10px;
  font-size: .74rem;
  text-transform: uppercase;
  letter-spacing: .09em;
  color: var(--accent);
}}
.dialog-details dl {{ margin: 0 }}
.dialog-details dt {{
  font-size: .7rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: .05em;
  color: var(--muted);
  margin-top: 10px;
}}
.dialog-details dd {{
  margin: 2px 0 0;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border);
  font-family: "SF Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .78rem;
  overflow-wrap: anywhere;
}}
.dialog-actions {{
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 18px;
  border-top: 1px solid var(--border);
}}
.dialog-actions a {{
  color: #fff;
  background: linear-gradient(135deg, var(--accent), var(--cyber));
  text-decoration: none;
  font-size: .8rem;
  font-weight: 600;
  padding: 7px 14px;
  border-radius: 999px;
  transition: filter .16s ease;
}}
.dialog-actions a:hover {{ filter: brightness(1.08) }}
.dialog-actions button {{
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--control-bg);
  color: var(--text);
  padding: 7px 14px;
  font-family: inherit;
  font-size: .8rem;
  font-weight: 600;
  cursor: pointer;
}}
.dialog-actions button:hover {{ background: var(--control-hover); border-color: var(--border-strong) }}
body[data-theme="cyberpunk"] {{
  font-family: "SF Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background-image:
    linear-gradient(rgba(0, 240, 255, .035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(0, 240, 255, .035) 1px, transparent 1px),
    radial-gradient(880px 420px at 8% -6%, var(--bg-glow-1), transparent 60%),
    radial-gradient(760px 400px at 92% 0%, var(--bg-glow-2), transparent 58%),
    radial-gradient(640px 380px at 50% 105%, var(--bg-glow-3), transparent 64%);
  background-size: 28px 28px, 28px 28px, auto, auto, auto;
}}
body[data-theme="cyberpunk"]::before {{
  content: "";
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 9999;
  background: repeating-linear-gradient(
    0deg,
    rgba(0, 0, 0, 0) 0px,
    rgba(0, 0, 0, 0) 2px,
    rgba(0, 240, 255, .022) 3px
  );
}}
body[data-theme="cyberpunk"] .topbar::after {{
  height: 2px;
  background: linear-gradient(90deg, var(--cp-red) 0%, var(--accent) 38%, var(--cyber) 76%, var(--cp-red) 100%);
  opacity: .92;
  box-shadow: 0 0 12px rgba(252, 238, 10, .55);
}}
body[data-theme="cyberpunk"] .brand-title {{
  text-transform: uppercase;
  letter-spacing: .09em;
  color: var(--accent);
  text-shadow: 0 0 12px rgba(252, 238, 10, .42);
}}
body[data-theme="cyberpunk"] .brand-title::before {{
  content: "// ";
  color: var(--cp-red);
  text-shadow: 0 0 10px rgba(255, 0, 60, .65);
}}
body[data-theme="cyberpunk"] .subtitle {{
  text-transform: uppercase;
  letter-spacing: .05em;
  color: var(--cyber);
}}
body[data-theme="cyberpunk"] .result-count {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--cyber);
  background: rgba(0, 240, 255, .10);
  border-color: rgba(0, 240, 255, .45);
}}
body[data-theme="cyberpunk"] .result-count::before {{
  background: var(--cp-red);
  box-shadow: 0 0 8px var(--cp-red);
}}
body[data-theme="cyberpunk"] .toolbar > select,
body[data-theme="cyberpunk"] .toolbar > input,
body[data-theme="cyberpunk"] .toolbar > button,
body[data-theme="cyberpunk"] .multi-filter summary,
body[data-theme="cyberpunk"] .history-panel summary,
body[data-theme="cyberpunk"] .page-button,
body[data-theme="cyberpunk"] .page-jump {{
  border-radius: 2px;
  letter-spacing: .04em;
  text-transform: uppercase;
  font-size: .75rem;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 7px 100%, 0 calc(100% - 7px));
}}
body[data-theme="cyberpunk"] .toolbar > input {{ text-transform: none }}
body[data-theme="cyberpunk"] .toolbar > input::placeholder {{ text-transform: uppercase; letter-spacing: .06em; color: rgba(0, 240, 255, .55) }}
body[data-theme="cyberpunk"] .toolbar > select option {{
  background: #090c14;
  color: var(--accent);
  font-family: inherit;
}}
body[data-theme="cyberpunk"] #themeToggle summary {{
  background: var(--accent);
  color: #05060b;
  border-color: var(--accent);
  font-weight: 800;
  box-shadow: 0 0 14px rgba(252, 238, 10, .45);
}}
body[data-theme="cyberpunk"] #themeToggle summary:hover,
body[data-theme="cyberpunk"] #themeToggle[open] summary {{
  background: var(--cp-red);
  border-color: var(--cp-red);
  color: #fff;
  box-shadow: 0 0 16px rgba(255, 0, 60, .65);
}}
body[data-theme="cyberpunk"] .theme-option {{
  border-radius: 2px;
  font-size: .78rem;
  letter-spacing: .04em;
  text-transform: uppercase;
}}
body[data-theme="cyberpunk"] .theme-option:hover,
body[data-theme="cyberpunk"] .theme-option.is-selected {{
  background: rgba(252, 238, 10, .14);
  color: var(--accent);
  box-shadow: inset 2px 0 0 var(--accent);
}}
body[data-theme="cyberpunk"] .theme-swatch {{ border-radius: 2px }}
body[data-theme="cyberpunk"] .filter-menu,
body[data-theme="cyberpunk"] .history-list,
body[data-theme="cyberpunk"] .removals-notice {{
  border-radius: 2px;
  border-color: rgba(252, 238, 10, .45);
}}
body[data-theme="cyberpunk"] .filter-menu-header {{
  color: var(--accent);
  letter-spacing: .09em;
  border-bottom-color: rgba(252, 238, 10, .28);
}}
body[data-theme="cyberpunk"] .filter-clear {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--cyber);
  border-color: rgba(0, 240, 255, .45);
}}
body[data-theme="cyberpunk"] .filter-clear:hover:not(:disabled) {{
  background: var(--accent);
  border-color: var(--accent);
  color: #05060b;
}}
body[data-theme="cyberpunk"] .filter-option {{
  border-radius: 2px;
  font-size: .78rem;
  letter-spacing: .04em;
  color: var(--text);
}}
body[data-theme="cyberpunk"] .filter-option:hover {{
  background: rgba(252, 238, 10, .14);
  color: var(--accent);
  box-shadow: inset 2px 0 0 var(--accent);
}}
body[data-theme="cyberpunk"] .filter-option:has(input:checked) {{
  color: var(--accent);
  background: rgba(252, 238, 10, .08);
}}
body[data-theme="cyberpunk"] .filter-option-text {{ letter-spacing: .04em }}
body[data-theme="cyberpunk"] .filter-option-count {{
  border-radius: 2px;
  color: var(--cyber);
  background: rgba(0, 240, 255, .10);
  border-color: rgba(0, 240, 255, .38);
}}
body[data-theme="cyberpunk"] .filter-empty {{
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--muted);
}}
body[data-theme="cyberpunk"] .history-list li {{
  border-radius: 2px;
  font-size: .77rem;
  letter-spacing: .03em;
}}
body[data-theme="cyberpunk"] .history-list li:hover {{
  background: rgba(252, 238, 10, .12);
  box-shadow: inset 2px 0 0 var(--accent);
}}
body[data-theme="cyberpunk"] .history-list a {{ color: var(--cyber) }}
body[data-theme="cyberpunk"] .history-list a:hover {{ color: var(--accent); text-decoration: none }}
body[data-theme="cyberpunk"] .history-meta {{ color: var(--muted); letter-spacing: .03em }}
body[data-theme="cyberpunk"] .removals-title {{
  color: var(--cp-red);
  text-transform: uppercase;
  letter-spacing: .07em;
  font-size: .76rem;
}}
body[data-theme="cyberpunk"] .removals-notice strong {{ color: var(--accent) }}
body[data-theme="cyberpunk"] .card {{
  border-radius: 2px;
  border-top: 2px solid var(--accent);
  clip-path: polygon(0 0, 100% 0, 100% calc(100% - 14px), calc(100% - 14px) 100%, 0 100%);
}}
body[data-theme="cyberpunk"] .card:hover {{
  border-color: var(--cyber);
  border-top-color: var(--cp-red);
}}
body[data-theme="cyberpunk"] .filename {{ color: var(--cyber); letter-spacing: .04em }}
body[data-theme="cyberpunk"] .date {{ letter-spacing: .04em }}
body[data-theme="cyberpunk"] .caption {{ font-size: .84rem; letter-spacing: .01em }}
body[data-theme="cyberpunk"] .video-play {{
  border-radius: 2px;
  border-color: var(--accent);
  color: var(--accent);
  background: rgba(5, 6, 11, .78);
}}
body[data-theme="cyberpunk"] .card:hover .video-play {{
  background: var(--accent);
  color: #05060b;
  border-color: var(--accent);
  box-shadow: 0 0 16px rgba(252, 238, 10, .65);
}}
body[data-theme="cyberpunk"] .likes,
body[data-theme="cyberpunk"] .comments,
body[data-theme="cyberpunk"] .raw-badge,
body[data-theme="cyberpunk"] .nav-link {{
  border-radius: 2px;
}}
body[data-theme="cyberpunk"] .likes {{ font-size: .74rem; letter-spacing: .03em }}
body[data-theme="cyberpunk"] .comments-title {{ color: var(--accent); letter-spacing: .09em }}
body[data-theme="cyberpunk"] .author {{ color: var(--cyber) }}
body[data-theme="cyberpunk"] .bottom-bar {{
  border-radius: 2px;
  border-color: rgba(252, 238, 10, .50);
  clip-path: polygon(12px 0, 100% 0, 100% calc(100% - 12px), calc(100% - 12px) 100%, 0 100%, 0 12px);
}}
body[data-theme="cyberpunk"] .pagination label,
body[data-theme="cyberpunk"] .page-total {{
  text-transform: uppercase;
  font-size: .74rem;
  letter-spacing: .06em;
}}
body[data-theme="cyberpunk"] .page-total {{ color: var(--cyber) }}
body[data-theme="cyberpunk"] .top-button,
body[data-theme="cyberpunk"] .dialog-actions a {{
  background: var(--accent);
  color: #05060b;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: .05em;
  border-radius: 2px;
  box-shadow: 0 0 14px rgba(252, 238, 10, .42);
}}
body[data-theme="cyberpunk"] .top-button:hover,
body[data-theme="cyberpunk"] .dialog-actions a:hover {{
  background: var(--cp-red);
  color: #fff;
  filter: none;
  box-shadow: 0 0 18px rgba(255, 0, 60, .65);
}}
body[data-theme="cyberpunk"] dialog {{
  border-radius: 2px;
  border-color: var(--accent);
  box-shadow: 0 28px 80px rgba(0, 0, 0, .82), 0 0 28px rgba(252, 238, 10, .20);
}}
body[data-theme="cyberpunk"] .dialog-details h3 {{ color: var(--accent); letter-spacing: .12em }}
body[data-theme="cyberpunk"] .dialog-details dt {{ color: var(--cyber); letter-spacing: .08em }}
body[data-theme="cyberpunk"] .dialog-actions button {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .05em;
  font-size: .75rem;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 7px 100%, 0 calc(100% - 7px));
}}
body[data-theme="eva"] {{
  font-family: "SF Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background-image:
    linear-gradient(rgba(255, 106, 0, .05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 106, 0, .05) 1px, transparent 1px),
    radial-gradient(880px 440px at 10% -6%, var(--bg-glow-1), transparent 62%),
    radial-gradient(760px 420px at 92% 0%, var(--bg-glow-2), transparent 60%),
    radial-gradient(640px 380px at 50% 105%, var(--bg-glow-3), transparent 64%);
  background-size: 24px 24px, 24px 24px, auto, auto, auto;
}}
body[data-theme="eva"] .topbar {{
  border-bottom: 1px solid rgba(255, 106, 0, .55);
  box-shadow: inset 0 2px 0 rgba(98, 255, 46, .45);
}}
body[data-theme="eva"] .topbar::after {{
  height: 4px;
  bottom: -4px;
  opacity: .92;
  background: repeating-linear-gradient(
    -45deg,
    var(--cyber) 0px,
    var(--cyber) 8px,
    #080410 8px,
    #080410 16px
  );
  box-shadow: 0 2px 10px rgba(255, 106, 0, .35);
}}
body[data-theme="eva"] .brand-title {{
  font-family: "Hiragino Mincho ProN", "Yu Mincho", "Times New Roman", Georgia, serif;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: #fff;
  text-shadow: 0 0 12px rgba(157, 78, 221, .65);
}}
body[data-theme="eva"] .brand-title::before {{
  content: "NERV // ";
  font-family: "SF Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .78em;
  color: var(--cyber);
  letter-spacing: .10em;
  text-shadow: 0 0 10px rgba(255, 106, 0, .65);
}}
body[data-theme="eva"] .subtitle {{
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--cyber);
}}
body[data-theme="eva"] .result-count {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--accent);
  background: rgba(98, 255, 46, .10);
  border-color: rgba(98, 255, 46, .52);
}}
body[data-theme="eva"] .result-count::before {{
  background: var(--cyber);
  box-shadow: 0 0 8px var(--cyber);
}}
body[data-theme="eva"] .toolbar > select,
body[data-theme="eva"] .toolbar > input,
body[data-theme="eva"] .toolbar > button,
body[data-theme="eva"] .multi-filter summary,
body[data-theme="eva"] .history-panel summary,
body[data-theme="eva"] .page-button,
body[data-theme="eva"] .page-jump {{
  border-radius: 2px;
  letter-spacing: .04em;
  text-transform: uppercase;
  font-size: .75rem;
}}
body[data-theme="eva"] .toolbar > input {{ text-transform: none }}
body[data-theme="eva"] .toolbar > input::placeholder {{
  text-transform: uppercase;
  letter-spacing: .06em;
  color: rgba(255, 106, 0, .65);
}}
body[data-theme="eva"] .toolbar > select option {{
  background: #12091f;
  color: var(--accent);
  font-family: inherit;
}}
body[data-theme="eva"] #themeToggle summary {{
  background: #5a189a;
  color: var(--accent);
  border-color: var(--accent);
  font-weight: 800;
  box-shadow: 0 0 12px rgba(98, 255, 46, .35);
}}
body[data-theme="eva"] #themeToggle summary:hover,
body[data-theme="eva"] #themeToggle[open] summary {{
  background: var(--cyber);
  border-color: var(--cyber);
  color: #080410;
  box-shadow: 0 0 16px rgba(255, 106, 0, .65);
}}
body[data-theme="eva"] .theme-option {{
  border-radius: 2px;
  font-size: .78rem;
  letter-spacing: .04em;
  text-transform: uppercase;
}}
body[data-theme="eva"] .theme-option:hover,
body[data-theme="eva"] .theme-option.is-selected {{
  background: rgba(255, 106, 0, .14);
  color: var(--accent);
  box-shadow: inset 2px 0 0 var(--cyber);
}}
body[data-theme="eva"] .theme-swatch {{ border-radius: 2px }}
body[data-theme="eva"] .filter-menu,
body[data-theme="eva"] .history-list {{
  border-radius: 2px;
  border-color: rgba(255, 106, 0, .55);
  box-shadow: var(--shadow-dock), inset 0 2px 0 rgba(98, 255, 46, .45);
}}
body[data-theme="eva"] .filter-menu-header {{
  color: var(--cyber);
  letter-spacing: .10em;
  border-bottom-color: rgba(255, 106, 0, .35);
}}
body[data-theme="eva"] .filter-clear {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--accent);
  border-color: rgba(98, 255, 46, .50);
}}
body[data-theme="eva"] .filter-clear:hover:not(:disabled) {{
  background: var(--accent);
  border-color: var(--accent);
  color: #080410;
}}
body[data-theme="eva"] .filter-option {{
  border-radius: 2px;
  font-size: .78rem;
  letter-spacing: .04em;
  color: var(--text);
}}
body[data-theme="eva"] .filter-option:hover {{
  background: rgba(255, 106, 0, .14);
  color: var(--accent);
  box-shadow: inset 2px 0 0 var(--cyber);
}}
body[data-theme="eva"] .filter-option:has(input:checked) {{
  color: var(--accent);
  background: rgba(98, 255, 46, .10);
}}
body[data-theme="eva"] .filter-option-count {{
  border-radius: 2px;
  color: var(--cyber);
  background: rgba(255, 106, 0, .12);
  border-color: rgba(255, 106, 0, .42);
}}
body[data-theme="eva"] .filter-empty {{
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--muted);
}}
body[data-theme="eva"] .history-list li {{
  border-radius: 2px;
  font-size: .77rem;
  letter-spacing: .03em;
}}
body[data-theme="eva"] .history-list li:hover {{
  background: rgba(255, 106, 0, .14);
  box-shadow: inset 2px 0 0 var(--accent);
}}
body[data-theme="eva"] .history-list a {{ color: var(--cyber) }}
body[data-theme="eva"] .history-list a:hover {{ color: var(--accent); text-decoration: none }}
body[data-theme="eva"] .history-meta {{ color: var(--muted); letter-spacing: .03em }}
body[data-theme="eva"] .removals-notice {{
  border-radius: 2px;
  border-color: rgba(255, 106, 0, .62);
  border-left: 4px solid var(--eva-red);
}}
body[data-theme="eva"] .removals-title {{
  color: var(--cyber);
  text-transform: uppercase;
  letter-spacing: .08em;
  font-size: .76rem;
}}
body[data-theme="eva"] .removals-notice strong {{ color: var(--accent) }}
body[data-theme="eva"] .card {{
  border-radius: 2px;
  border-top: 2px solid var(--accent);
  border-bottom: 2px solid rgba(157, 78, 221, .60);
}}
body[data-theme="eva"] .card:hover {{
  border-color: var(--cyber);
  border-top-color: var(--cyber);
}}
body[data-theme="eva"] .filename {{ color: var(--cyber); letter-spacing: .04em }}
body[data-theme="eva"] .date {{ letter-spacing: .04em }}
body[data-theme="eva"] .caption {{ font-size: .84rem; letter-spacing: .01em }}
body[data-theme="eva"] .video-play {{
  border-radius: 2px;
  border-color: var(--accent);
  color: var(--accent);
  background: rgba(18, 9, 31, .84);
}}
body[data-theme="eva"] .card:hover .video-play {{
  background: var(--cyber);
  color: #080410;
  border-color: var(--cyber);
  box-shadow: 0 0 16px rgba(255, 106, 0, .65);
}}
body[data-theme="eva"] .likes,
body[data-theme="eva"] .comments,
body[data-theme="eva"] .raw-badge,
body[data-theme="eva"] .nav-link {{
  border-radius: 2px;
}}
body[data-theme="eva"] .likes {{ font-size: .74rem; letter-spacing: .03em }}
body[data-theme="eva"] .comments {{ border-left-color: var(--cyber) }}
body[data-theme="eva"] .comments-title {{ color: var(--cyber); letter-spacing: .09em }}
body[data-theme="eva"] .author {{ color: var(--accent) }}
body[data-theme="eva"] .bottom-bar {{
  border-radius: 2px;
  border-color: rgba(255, 106, 0, .58);
  box-shadow: var(--shadow-dock), inset 0 1px 0 rgba(98, 255, 46, .35);
}}
body[data-theme="eva"] .pagination label,
body[data-theme="eva"] .page-total {{
  text-transform: uppercase;
  font-size: .74rem;
  letter-spacing: .06em;
}}
body[data-theme="eva"] .page-total {{ color: var(--cyber) }}
body[data-theme="eva"] .top-button,
body[data-theme="eva"] .dialog-actions a {{
  background: var(--accent);
  color: #080410;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: .06em;
  border-radius: 2px;
  box-shadow: 0 0 14px rgba(98, 255, 46, .38);
}}
body[data-theme="eva"] .top-button:hover,
body[data-theme="eva"] .dialog-actions a:hover {{
  background: var(--cyber);
  color: #080410;
  filter: none;
  box-shadow: 0 0 18px rgba(255, 106, 0, .65);
}}
body[data-theme="eva"] dialog {{
  border-radius: 2px;
  border-color: var(--cyber);
  box-shadow: 0 28px 80px rgba(0, 0, 0, .85), 0 0 28px rgba(157, 78, 221, .28);
}}
body[data-theme="eva"] .dialog-details h3 {{ color: var(--cyber); letter-spacing: .12em }}
body[data-theme="eva"] .dialog-details dt {{ color: var(--accent); letter-spacing: .08em }}
body[data-theme="eva"] .dialog-actions button {{
  border-radius: 2px;
  text-transform: uppercase;
  letter-spacing: .05em;
  font-size: .75rem;
}}
@media (max-width: 960px) {{
  .topbar {{ flex-wrap: wrap }}
  .toolbar {{ flex-wrap: wrap; justify-content: flex-start }}
  .history-list,.theme-menu {{ left: 0; right: auto }}
}}
@media (max-width: 800px) {{
  .dialog-grid {{ grid-template-columns: 1fr }}
  .dialog-sidebar {{ border-left: 0; border-top: 1px solid var(--border) }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ transition: none !important; animation: none !important }}
}}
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
    <div class="dialog-sidebar">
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
