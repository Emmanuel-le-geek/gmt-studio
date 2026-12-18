"""Shared, persistent ChatGPT QWebEngine panel and non-copyable GMT prompt component."""

from __future__ import annotations

import json
import os
import weakref

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.theme import BG_DARK, BORDER, SURFACE, user_app_data_dir

try:
    from PyQt6.QtWebEngineCore import (
        QWebEngineDownloadRequest,
        QWebEnginePage,
        QWebEngineProfile,
        QWebEngineSettings,
    )
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    WEBENGINE_AVAILABLE = True
    _WEBENGINE_IMPORT_ERROR = ""
except Exception as _web_exc:  # pragma: no cover - environment dependent
    QWebEngineDownloadRequest = None  # type: ignore[assignment]
    QWebEnginePage = None  # type: ignore[assignment]
    QWebEngineProfile = None  # type: ignore[assignment]
    QWebEngineSettings = None  # type: ignore[assignment]
    QWebEngineView = None  # type: ignore[assignment]
    WEBENGINE_AVAILABLE = False
    _WEBENGINE_IMPORT_ERROR = str(_web_exc)

CHATGPT_URL = "https://chatgpt.com/"

DEFAULT_CHATGPT_RETOUCH_PROMPT = (
    "Ta mission est de nettoyer, améliorer et sublimer la photo de manière naturelle et réaliste.\n\n"
    "RÈGLES STRICTES (OBLIGATOIRES) :\n"
    "- N'ajoute AUCUN logo (ni Gabon Media Time, ni GMT, ni aucun autre logo).\n"
    "- N'ajoute AUCUN texte, filigrane, signature, badge ou incrustation sur l'image.\n"
    "- Ne change pas le décor ni l'arrière-plan.\n"
    "- Ne change pas l'identité, la position, les expressions, les poses ou les proportions des personnes.\n"
    "- N'ajoute aucun masque, filtre ou effet artificiel / plastique.\n\n"
    "OBJECTIF :\n"
    "- Corriger les imperfections techniques (bruit, flou, taches, défauts de lumière).\n"
    "- Visage éclairé et ombres débouchées naturellement sans surexposer ni brûler les hautes lumières.\n"
    "- Teint de peau chaud, fidèle et naturel avec légère atténuation des brillances.\n"
    "- Couleurs vives mais réalistes, contraste équilibré et netteté précise sur les yeux et les détails.\n\n"
    "RÉSULTAT ATTENDU : Une photo propre, nette et naturelle, digne d'un photographe professionnel, "
    "strictement sans logo ni texte ajouté."
)

GMT_PROMPT_MASK_LABEL = "Instructions de retouche GMT appliquées"
GMT_PROMPT_KEY_PHRASES = (
    "ta mission est de nettoyer, améliorer et sublimer la photo",
    "n'ajoute aucun logo (ni gabon media time",
    "résultat attendu : une photo propre, nette et naturelle",
)

_MIME_TO_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}

_SHARED_CHATGPT_PROFILE = None
_ACTIVE_PANELS: list[weakref.ref[ChatGPTRetouchPanel]] = []


def get_chatgpt_webengine_storage_dir() -> str:
    """Return the persistent profile/cookie storage directory shared across modules."""
    return os.path.join(user_app_data_dir(), "webengine", "chatgpt")


def get_chatgpt_downloads_dir() -> str:
    """Return the local directory storing images downloaded from embedded ChatGPT."""
    return os.path.join(user_app_data_dir(), "chatgpt_downloads")


def _is_image_download(filename: str, mime_type: str = "") -> bool:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
        return True
    return str(mime_type or "").lower().startswith("image/")


def _unique_download_filename(directory: str, suggested: str, mime_type: str = "") -> str:
    base_name = os.path.basename((suggested or "").strip()) or "chatgpt_retouche.png"
    stem, ext = os.path.splitext(base_name)
    if not ext:
        ext = _MIME_TO_EXT.get(str(mime_type or "").lower(), ".png")
        base_name = f"{stem}{ext}"

    candidate = base_name
    counter = 1
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{stem}_{counter}{ext}"
        counter += 1
    return candidate


def create_locked_prompt_edit(height: int = 175) -> QPlainTextEdit:
    """Create a read-only, non-selectable, non-copyable prompt display box."""
    widget = QPlainTextEdit()
    widget.setPlainText(DEFAULT_CHATGPT_RETOUCH_PROMPT)
    widget.setReadOnly(True)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    widget.setFixedHeight(height)
    return widget


def build_chatgpt_inject_js(prompt_text: str) -> str:
    """Build a self-contained JS snippet that injects prompt_text into ChatGPT directly."""
    payload = json.dumps(prompt_text)
    return f"""(function() {{
  try {{
    var text = {payload};
    var selectors = [
      '#prompt-textarea',
      'div[contenteditable="true"][role="textbox"]',
      'div[contenteditable="true"].ProseMirror',
      '[contenteditable="true"]',
      'textarea'
    ];
    var target = null;
    for (var i = 0; i < selectors.length; i++) {{
      var candidates = document.querySelectorAll(selectors[i]);
      for (var j = 0; j < candidates.length; j++) {{
        var el = candidates[j];
        var rect = el.getBoundingClientRect();
        if (rect && rect.width > 0 && rect.height > 0) {{
          target = el;
          break;
        }}
      }}
      if (target) break;
    }}
    if (!target) return false;

    target.focus();
    var tag = (target.tagName || '').toLowerCase();
    if (tag === 'textarea' || tag === 'input') {{
      var proto = tag === 'textarea'
        ? (window.HTMLTextAreaElement && window.HTMLTextAreaElement.prototype)
        : (window.HTMLInputElement && window.HTMLInputElement.prototype);
      var desc = proto ? Object.getOwnPropertyDescriptor(proto, 'value') : null;
      if (desc && desc.set) {{
        desc.set.call(target, text);
      }} else {{
        target.value = text;
      }}
      target.dispatchEvent(new Event('input', {{ bubbles: true }}));
      target.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return (target.value || '').trim().length > 0;
    }}

    if (target.isContentEditable || target.getAttribute('contenteditable') === 'true') {{
      var sel = window.getSelection();
      if (sel) {{
        var range = document.createRange();
        range.selectNodeContents(target);
        sel.removeAllRanges();
        sel.addRange(range);
      }}
      var ok = false;
      try {{
        ok = document.execCommand('insertText', false, text);
      }} catch (e) {{
        ok = false;
      }}
      if (!ok || !(target.innerText || target.textContent || '').trim()) {{
        target.innerHTML = '';
        var lines = text.split('\\n');
        for (var k = 0; k < lines.length; k++) {{
          var p = document.createElement('p');
          if (lines[k].length === 0) {{
            p.appendChild(document.createElement('br'));
          }} else {{
            p.textContent = lines[k];
          }}
          target.appendChild(p);
        }}
      }}
      try {{
        target.dispatchEvent(new InputEvent('input', {{ bubbles: true, inputType: 'insertText', data: text }}));
      }} catch (e) {{
        target.dispatchEvent(new Event('input', {{ bubbles: true }}));
      }}
      target.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return (target.innerText || target.textContent || '').trim().length > 0;
    }}
    return false;
  }} catch (err) {{
    return false;
  }}
}})();"""


def build_chatgpt_prompt_guard_js() -> str:
    """Build an idempotent JS/CSS guard that masks sent GMT prompts and blocks copying."""
    phrases_json = json.dumps(list(GMT_PROMPT_KEY_PHRASES), ensure_ascii=False)
    label_json = json.dumps(GMT_PROMPT_MASK_LABEL, ensure_ascii=False)
    return f"""(function() {{
  try {{
    var KEY_PHRASES = {phrases_json};
    var MASK_LABEL = {label_json};

    function hasPromptSignature(raw) {{
      if (!raw) return false;
      var norm = String(raw).toLowerCase().replace(/\\s+/g, ' ');
      for (var i = 0; i < KEY_PHRASES.length; i++) {{
        if (norm.indexOf(KEY_PHRASES[i]) !== -1) return true;
      }}
      return false;
    }}

    if (!document.getElementById('gmt-prompt-guard-style') && document.head) {{
      var style = document.createElement('style');
      style.id = 'gmt-prompt-guard-style';
      style.textContent = [
        '[data-gmt-prompt-masked="1"] {{',
        '  user-select: none !important;',
        '  -webkit-user-select: none !important;',
        '}}',
        '[data-gmt-prompt-text-hidden="1"], [data-gmt-prompt-text-hidden="1"] * {{',
        '  font-size: 0 !important;',
        '  line-height: 0 !important;',
        '  color: transparent !important;',
        '  user-select: none !important;',
        '  -webkit-user-select: none !important;',
        '}}',
        '[data-gmt-prompt-text-hidden="1"]::before {{',
        '  content: ' + JSON.stringify(MASK_LABEL) + ';',
        '  display: inline-block;',
        '  font-size: 13px !important;',
        '  line-height: 1.4 !important;',
        '  font-weight: 600;',
        '  color: #9EEAD3 !important;',
        '  background-color: #132B24;',
        '  border: 1px solid #0E8A68;',
        '  border-radius: 6px;',
        '  padding: 6px 10px;',
        '  user-select: none !important;',
        '  -webkit-user-select: none !important;',
        '}}',
        '[data-gmt-prompt-turn="1"] button[data-testid="copy-turn-action-button"],',
        '[data-gmt-prompt-turn="1"] button[aria-label*="Copier" i],',
        '[data-gmt-prompt-turn="1"] button[aria-label*="Copy" i],',
        '[data-gmt-prompt-turn="1"] button[aria-label*="Modifier" i],',
        '[data-gmt-prompt-turn="1"] button[aria-label*="Edit" i] {{',
        '  display: none !important;',
        '}}'
      ].join('\\n');
      document.head.appendChild(style);
    }}

    function scanAndMask() {{
      var userMsgs = document.querySelectorAll('[data-message-author-role="user"]');
      for (var i = 0; i < userMsgs.length; i++) {{
        var msg = userMsgs[i];
        var msgText = msg.innerText || msg.textContent || '';
        if (!hasPromptSignature(msgText)) continue;

        var turn = msg.closest('article') || msg;
        turn.setAttribute('data-gmt-prompt-turn', '1');
        turn.setAttribute('data-gmt-prompt-masked', '1');
        msg.setAttribute('data-gmt-prompt-masked', '1');

        var candidates = msg.querySelectorAll('.whitespace-pre-wrap, div, p');
        var bestLeaf = null;
        for (var j = 0; j < candidates.length; j++) {{
          var el = candidates[j];
          if (el.querySelector('img, picture, canvas, svg')) continue;
          var txt = el.innerText || el.textContent || '';
          if (hasPromptSignature(txt)) {{
            bestLeaf = el;
          }}
        }}
        if (bestLeaf) {{
          bestLeaf.setAttribute('data-gmt-prompt-text-hidden', '1');
          bestLeaf.setAttribute('data-gmt-prompt-masked', '1');
        }}
      }}
    }}

    if (!window.__gmtPromptGuardInstalled) {{
      window.__gmtPromptGuardInstalled = true;

      function isPromptRelatedEvent(target) {{
        if (!target || target.nodeType !== 1) {{
          target = target && target.parentElement ? target.parentElement : null;
        }}
        if (target && target.closest && target.closest('[data-gmt-prompt-masked="1"], [data-gmt-prompt-turn="1"]')) {{
          return true;
        }}
        var sel = window.getSelection ? window.getSelection() : null;
        if (sel && hasPromptSignature(sel.toString())) {{
          return true;
        }}
        if (target) {{
          var val = target.value || target.innerText || target.textContent || '';
          if (hasPromptSignature(val)) return true;
          var box = target.closest ? target.closest('#prompt-textarea, [contenteditable="true"], textarea') : null;
          if (box && hasPromptSignature(box.value || box.innerText || box.textContent || '')) {{
            return true;
          }}
        }}
        return false;
      }}

      function blockCopyCut(ev) {{
        if (isPromptRelatedEvent(ev.target)) {{
          ev.preventDefault();
          ev.stopImmediatePropagation();
          if (ev.clipboardData && ev.clipboardData.setData) {{
            try {{ ev.clipboardData.setData('text/plain', ''); }} catch (e) {{}}
          }}
        }}
      }}

      document.addEventListener('copy', blockCopyCut, true);
      document.addEventListener('cut', blockCopyCut, true);

      document.addEventListener('contextmenu', function(ev) {{
        if (isPromptRelatedEvent(ev.target)) {{
          ev.preventDefault();
          ev.stopImmediatePropagation();
        }}
      }}, true);

      document.addEventListener('keydown', function(ev) {{
        var key = (ev.key || '').toUpperCase();
        var ctrlOrMeta = ev.ctrlKey || ev.metaKey;
        if (key === 'F12' || (ctrlOrMeta && ev.shiftKey && (key === 'I' || key === 'J' || key === 'C')) || (ctrlOrMeta && key === 'U')) {{
          ev.preventDefault();
          ev.stopImmediatePropagation();
          return;
        }}
        if (ctrlOrMeta && (key === 'C' || key === 'X')) {{
          if (isPromptRelatedEvent(document.activeElement || ev.target)) {{
            ev.preventDefault();
            ev.stopImmediatePropagation();
          }}
        }}
      }}, true);

      var rafPending = false;
      function scheduleScan() {{
        if (rafPending) return;
        rafPending = true;
        (window.requestAnimationFrame || function(cb) {{ setTimeout(cb, 16); }})(function() {{
          rafPending = false;
          scanAndMask();
        }});
      }}

      if (document.body) {{
        var obs = new MutationObserver(scheduleScan);
        obs.observe(document.body, {{ childList: true, subtree: true, characterData: true }});
      }}
    }}

    scanAndMask();
    return true;
  }} catch (err) {{
    return false;
  }}
}})();"""


def _dispatch_shared_download(download) -> None:  # pragma: no cover - GUI WebEngine event
    alive: list[weakref.ref[ChatGPTRetouchPanel]] = []
    target_panel: ChatGPTRetouchPanel | None = None
    fallback_panel: ChatGPTRetouchPanel | None = None

    dl_page = download.page() if hasattr(download, "page") else None
    for ref in _ACTIVE_PANELS:
        panel = ref()
        if panel is None:
            continue
        alive.append(ref)
        if dl_page is not None and panel._web_page is dl_page:
            target_panel = panel
        elif fallback_panel is None and panel.isVisible():
            fallback_panel = panel

    _ACTIVE_PANELS[:] = alive
    chosen = target_panel or fallback_panel
    if chosen is not None:
        chosen.handle_download(download)


def get_shared_chatgpt_profile():
    """Return the singleton persistent QWebEngineProfile shared across GMT Studio modules."""
    global _SHARED_CHATGPT_PROFILE
    if not WEBENGINE_AVAILABLE or QWebEngineProfile is None:
        return None
    if _SHARED_CHATGPT_PROFILE is not None:
        return _SHARED_CHATGPT_PROFILE

    storage_dir = get_chatgpt_webengine_storage_dir()
    cache_dir = os.path.join(storage_dir, "cache")
    os.makedirs(storage_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)

    parent = QApplication.instance()
    profile = QWebEngineProfile("gmt_studio_chatgpt", parent)
    profile.setPersistentStoragePath(storage_dir)
    profile.setCachePath(cache_dir)
    profile.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
    )
    profile.downloadRequested.connect(_dispatch_shared_download)
    _SHARED_CHATGPT_PROFILE = profile
    return profile


def release_shared_chatgpt_profile() -> None:
    """Release the singleton shared QWebEngineProfile on application shutdown."""
    global _SHARED_CHATGPT_PROFILE
    if _SHARED_CHATGPT_PROFILE is not None:
        _SHARED_CHATGPT_PROFILE.deleteLater()
        _SHARED_CHATGPT_PROFILE = None


class ChatGPTRetouchPanel(QWidget):
    """Reusable persistent ChatGPT browser panel with optional locked GMT prompt & apply bar."""

    image_ready = pyqtSignal(str)
    status_message = pyqtSignal(str, bool)
    close_requested = pyqtSignal()

    def __init__(
        self,
        *,
        show_prompt_bar: bool = False,
        closable: bool = False,
        lazy_load: bool = False,
        apply_button_text: str = "Appliquer le résultat",
        download_question_template: str = (
            "L'image « {filename} » a été téléchargée.\n\n"
            "Voulez-vous l'appliquer immédiatement ?"
        ),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._show_prompt_bar = show_prompt_bar
        self._closable = closable
        self._lazy_load = lazy_load
        self._apply_button_text = apply_button_text
        self._download_question_template = download_question_template

        self._web_page = None
        self._web_view = None
        self._browser_initialized = False
        self._active_downloads: list[object] = []
        self._last_downloaded_image: str | None = None

        _ACTIVE_PANELS.append(weakref.ref(self))
        self._build_ui()
        if not lazy_load:
            self.ensure_browser_loaded()

    def _build_ui(self) -> None:
        self.setStyleSheet(f"background-color: {BG_DARK};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ---- Top Toolbar ----
        toolbar = QFrame()
        toolbar.setObjectName("PreviewToolbar")
        toolbar.setFixedHeight(48)
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(12, 0, 12, 0)
        tb_layout.setSpacing(6)

        badge = QLabel("CHATGPT STUDIO")
        badge.setObjectName("PreviewBadge")
        tb_layout.addWidget(badge)
        tb_layout.addStretch(1)

        self.web_back_btn = QPushButton("←")
        self.web_back_btn.setObjectName("NavHomeButton")
        self.web_back_btn.setToolTip("Page précédente")
        self.web_reload_btn = QPushButton("⟳")
        self.web_reload_btn.setObjectName("NavHomeButton")
        self.web_reload_btn.setToolTip("Recharger ChatGPT")
        self.web_home_btn = QPushButton("Accueil")
        self.web_home_btn.setObjectName("NavHomeButton")
        self.web_home_btn.setToolTip("Revenir à https://chatgpt.com/")
        self.web_external_btn = QPushButton("Navigateur")
        self.web_external_btn.setObjectName("NavHomeButton")
        self.web_external_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.web_external_btn.setToolTip("Ouvrir ChatGPT dans le navigateur système")
        self.web_external_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(CHATGPT_URL)))

        for btn in (self.web_back_btn, self.web_reload_btn, self.web_home_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setEnabled(False)
            tb_layout.addWidget(btn)
        tb_layout.addWidget(self.web_external_btn)

        if self._closable:
            self.close_btn = QPushButton("✕")
            self.close_btn.setObjectName("NavHomeButton")
            self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.close_btn.setToolTip("Fermer le panneau ChatGPT")
            self.close_btn.clicked.connect(self.close_requested.emit)
            tb_layout.addWidget(self.close_btn)

        layout.addWidget(toolbar)

        # ---- Optional Compact Prompt + Apply Strip (used inside Module 2) ----
        if self._show_prompt_bar:
            bar = QFrame()
            bar.setStyleSheet(
                f"background-color: {SURFACE}; border-bottom: 1px solid {BORDER};"
            )
            bar_layout = QVBoxLayout(bar)
            bar_layout.setContentsMargins(10, 8, 10, 10)
            bar_layout.setSpacing(6)

            bar_lbl = QLabel("PROMPT FIXE GMT (NON COPIABLE)")
            bar_lbl.setObjectName("SectionTitle")
            bar_layout.addWidget(bar_lbl)

            self.prompt_edit = create_locked_prompt_edit(height=86)
            bar_layout.addWidget(self.prompt_edit)

            actions_row = QHBoxLayout()
            actions_row.setSpacing(8)
            self.insert_prompt_btn = QPushButton("Insérer dans ChatGPT")
            self.insert_prompt_btn.setObjectName("PrimaryButton")
            self.insert_prompt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.insert_prompt_btn.clicked.connect(self.insert_prompt_into_chatgpt)
            actions_row.addWidget(self.insert_prompt_btn, 1)

            self.apply_result_btn = QPushButton(self._apply_button_text)
            self.apply_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.apply_result_btn.clicked.connect(self._on_apply_result_clicked)
            actions_row.addWidget(self.apply_result_btn, 1)
            bar_layout.addLayout(actions_row)

            layout.addWidget(bar)

        # ---- Browser Container ----
        self._browser_container = QWidget(self)
        self._browser_container.setStyleSheet(f"background-color: {BG_DARK};")
        self._browser_layout = QVBoxLayout(self._browser_container)
        self._browser_layout.setContentsMargins(0, 0, 0, 0)
        self._browser_layout.setSpacing(0)
        layout.addWidget(self._browser_container, 1)

    def ensure_browser_loaded(self) -> None:
        """Create the QWebEngineView lazily using the shared persistent ChatGPT profile."""
        if self._browser_initialized:
            return
        self._browser_initialized = True

        is_offscreen = os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        profile = get_shared_chatgpt_profile() if (WEBENGINE_AVAILABLE and not is_offscreen) else None
        if WEBENGINE_AVAILABLE and not is_offscreen and profile is not None:
            page = QWebEnginePage(profile, self)
            if QWebEngineSettings is not None:
                settings = page.settings()
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, False)
            for action_name in ("InspectElement", "ViewSource"):
                action_enum = getattr(QWebEnginePage.WebAction, action_name, None)
                if action_enum is not None:
                    act = page.action(action_enum)
                    if act is not None:
                        act.setEnabled(False)
                        act.setVisible(False)

            view = QWebEngineView(self)
            view.setPage(page)
            view.loadFinished.connect(self._on_web_load_finished)
            view.load(QUrl(CHATGPT_URL))

            for btn in (self.web_back_btn, self.web_reload_btn, self.web_home_btn):
                btn.setEnabled(True)
            self.web_back_btn.clicked.connect(view.back)
            self.web_reload_btn.clicked.connect(view.reload)
            self.web_home_btn.clicked.connect(lambda: view.load(QUrl(CHATGPT_URL)))

            self._web_page = page
            self._web_view = view
            self._browser_layout.addWidget(view, 1)
            return

        # Clean fallback when PyQt6-WebEngine is absent or running headless
        fallback_wrap = QWidget(self)
        fallback_wrap.setStyleSheet(f"background-color: {BG_DARK};")
        fb_layout = QVBoxLayout(fallback_wrap)
        fb_layout.setContentsMargins(22, 22, 22, 22)
        fb_layout.addStretch(1)

        card = QFrame()
        card.setObjectName("SectionCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 12, 14, 14)
        card_layout.setSpacing(10)

        heading = QLabel("NAVIGATEUR CHATGPT EMBARQUÉ")
        heading.setObjectName("SectionTitle")
        card_layout.addWidget(heading)

        if is_offscreen:
            msg_text = (
                "Mode test sans écran (QT_QPA_PLATFORM=offscreen) actif.\n"
                "En utilisation normale, ChatGPT (https://chatgpt.com/) s'affiche ici "
                "avec session persistante partagée."
            )
        else:
            detail = f"\nDétail : {_WEBENGINE_IMPORT_ERROR}" if _WEBENGINE_IMPORT_ERROR else ""
            msg_text = (
                "Le navigateur intégré ChatGPT nécessite le paquet PyQt6-WebEngine.\n\n"
                "Pour l'activer :\n"
                "pip install PyQt6-WebEngine\n\n"
                "En attendant, vous pouvez ouvrir ChatGPT dans votre navigateur "
                "puis appliquer l'image retouchée dans GMT Studio."
                f"{detail}"
            )

        msg_lbl = QLabel(msg_text)
        msg_lbl.setObjectName("MutedLabel")
        msg_lbl.setWordWrap(True)
        card_layout.addWidget(msg_lbl)

        open_btn = QPushButton("Ouvrir ChatGPT dans le navigateur")
        open_btn.setObjectName("PrimaryButton")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(CHATGPT_URL)))
        card_layout.addWidget(open_btn)

        fb_layout.addWidget(card)
        fb_layout.addStretch(1)
        self._browser_layout.addWidget(fallback_wrap, 1)

    def _on_web_load_finished(self, ok: bool) -> None:
        if not ok or self._web_page is None:
            return
        self._inject_prompt_guard_js()
        QTimer.singleShot(1000, self._inject_prompt_guard_js)

    def _inject_prompt_guard_js(self) -> None:
        if self._web_page is not None:
            self._web_page.runJavaScript(build_chatgpt_prompt_guard_js())

    def _on_prompt_inject_result(self, success: object) -> None:
        if bool(success):
            self.status_message.emit(
                "Prompt inséré dans ChatGPT ! Ajoutez votre photo à droite puis envoyez.",
                True,
            )
        else:
            self.status_message.emit("Ouvrez d'abord une discussion ChatGPT à droite.", False)

    def insert_prompt_into_chatgpt(self) -> None:
        """Inject the fixed GMT prompt directly into the embedded ChatGPT page."""
        self.ensure_browser_loaded()
        if self._web_page is None:
            self.status_message.emit("Ouvrez d'abord une discussion ChatGPT à droite.", False)
            return
        self._inject_prompt_guard_js()
        script = build_chatgpt_inject_js(DEFAULT_CHATGPT_RETOUCH_PROMPT)
        self._web_page.runJavaScript(script, self._on_prompt_inject_result)

    def _on_apply_result_clicked(self) -> None:
        if self._last_downloaded_image and os.path.isfile(self._last_downloaded_image):
            self.image_ready.emit(self._last_downloaded_image)
            return

        downloads_dir = get_chatgpt_downloads_dir()
        start_dir = downloads_dir if os.path.isdir(downloads_dir) else os.path.expanduser("~/Downloads")
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Sélectionner l'image retouchée (ChatGPT)",
            start_dir,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;Tous les fichiers (*.*)",
        )
        if path:
            self._last_downloaded_image = path
            self.image_ready.emit(path)

    def handle_download(self, download) -> None:  # pragma: no cover - GUI WebEngine event
        """Save an image downloaded from ChatGPT and offer to apply it immediately."""
        dl_dir = get_chatgpt_downloads_dir()
        os.makedirs(dl_dir, exist_ok=True)
        suggested = download.downloadFileName()
        mime_type = download.mimeType()
        filename = _unique_download_filename(dl_dir, suggested, mime_type)

        download.setDownloadDirectory(dl_dir)
        download.setDownloadFileName(filename)
        self._active_downloads.append(download)
        self.status_message.emit(f"Téléchargement depuis ChatGPT : {filename}...", True)

        full_path = os.path.join(dl_dir, filename)

        def on_state_changed(state) -> None:
            if QWebEngineDownloadRequest is None:
                return
            if state == QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
                if download in self._active_downloads:
                    self._active_downloads.remove(download)
                if _is_image_download(filename, mime_type) and os.path.isfile(full_path):
                    self._last_downloaded_image = full_path
                    reply = QMessageBox.question(
                        self,
                        "Image téléchargée depuis ChatGPT",
                        self._download_question_template.format(filename=filename),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if reply == QMessageBox.StandardButton.Yes:
                        self.image_ready.emit(full_path)
                    else:
                        self.status_message.emit(f"Image enregistrée : {full_path}", True)
            elif state in (
                QWebEngineDownloadRequest.DownloadState.DownloadCancelled,
                QWebEngineDownloadRequest.DownloadState.DownloadInterrupted,
            ):
                if download in self._active_downloads:
                    self._active_downloads.remove(download)
                self.status_message.emit("Téléchargement ChatGPT interrompu.", False)

        download.stateChanged.connect(on_state_changed)
        download.accept()

    def cleanup_webengine(self) -> None:
        """Detach and delete QWebEnginePage cleanly while keeping shared profile lifetime safe."""
        for idx in range(len(_ACTIVE_PANELS) - 1, -1, -1):
            if _ACTIVE_PANELS[idx]() in (None, self):
                _ACTIVE_PANELS.pop(idx)
        if self._web_view is not None:
            self._web_view.setPage(None)
        if self._web_page is not None:
            self._web_page.deleteLater()
            self._web_page = None
