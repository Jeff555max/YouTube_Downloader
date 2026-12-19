import os
import shutil
import sys

import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal


# Порядок важен: Firefox на Windows читается надёжнее всего, остальные — по убыванию.
COOKIE_BROWSERS = [
    ("firefox", "Firefox"),
    ("edge", "Edge"),
    ("chrome", "Chrome"),
    ("brave", "Brave"),
    ("opera", "Opera"),
    ("vivaldi", "Vivaldi"),
    ("chromium", "Chromium"),
]


def _env_dir(var, *parts):
    base = os.environ.get(var)
    if not base:
        return None
    return os.path.join(base, *parts)


_BROWSER_DIRS = {
    "firefox": [_env_dir("APPDATA", "Mozilla", "Firefox", "Profiles")],
    "edge": [_env_dir("LOCALAPPDATA", "Microsoft", "Edge", "User Data")],
    "chrome": [_env_dir("LOCALAPPDATA", "Google", "Chrome", "User Data")],
    "brave": [_env_dir("LOCALAPPDATA", "BraveSoftware", "Brave-Browser", "User Data")],
    "opera": [
        _env_dir("APPDATA", "Opera Software", "Opera Stable"),
        _env_dir("APPDATA", "Opera Software", "Opera GX Stable"),
    ],
    "vivaldi": [_env_dir("LOCALAPPDATA", "Vivaldi", "User Data")],
    "chromium": [_env_dir("LOCALAPPDATA", "Chromium", "User Data")],
}

_JS_RUNTIME_PATHS = {
    "deno": lambda: [
        _env_dir("USERPROFILE", ".deno", "bin", "deno.exe"),
        _env_dir("LOCALAPPDATA", "Microsoft", "WinGet", "Links", "deno.exe"),
    ],
    "node": lambda: [
        _env_dir("ProgramFiles", "nodejs", "node.exe"),
        _env_dir("ProgramFiles(x86)", "nodejs", "node.exe"),
        _env_dir("LOCALAPPDATA", "Programs", "nodejs", "node.exe"),
    ],
    "bun": lambda: [_env_dir("USERPROFILE", ".bun", "bin", "bun.exe")],
    "quickjs": lambda: [],
}


def installed_cookie_browsers():
    """Ключи браузеров, профили которых найдены на этом компьютере."""
    return [
        key for key, _ in COOKIE_BROWSERS
        if any(p and os.path.isdir(p) for p in _BROWSER_DIRS.get(key, []))
    ]


def _find_js_runtime(name):
    path = shutil.which(name)
    if path:
        return path
    for candidate in _JS_RUNTIME_PATHS.get(name, list)():
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _js_runtimes():
    runtimes = {}
    for name in ("deno", "node", "bun", "quickjs"):
        path = _find_js_runtime(name)
        if path:
            runtimes[name] = {"path": path}
    if not runtimes:
        # Пусть yt-dlp сам сообщит об отсутствии JS-среды, но не ломает запуск.
        runtimes["deno"] = {}
    return runtimes


def _ffmpeg_location():
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.dirname(sys.executable))
    else:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))
    # PyInstaller onedir распаковывает встроенные бинарники в _internal (sys._MEIPASS).
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(meipass)
    found = shutil.which("ffmpeg")
    if found:
        candidates.append(os.path.dirname(found))
    for base in candidates:
        if base and any(os.path.isfile(os.path.join(base, exe)) for exe in ("ffmpeg.exe", "ffmpeg")):
            return base
    return None


def _cookie_candidates(choice, preferred=None):
    """Список источников cookies в порядке попыток.

    choice: ("auto", None) | ("none", None) | ("browser", key) | ("file", path)
    preferred: источник, сработавший при получении форматов (пробуем первым).
    """
    mode, value = choice or ("auto", None)
    if mode == "auto":
        candidates = [None] + [("browser", b) for b in installed_cookie_browsers()]
    elif mode == "browser":
        candidates = [("browser", value)]
    elif mode == "file":
        candidates = [("file", value)]
    else:
        candidates = [None]
    if preferred is not None:
        candidates = [preferred] + [c for c in candidates if c != preferred]
    return candidates


def _apply_cookie_opts(opts, cookie_source):
    if not cookie_source:
        return
    mode, value = cookie_source
    if mode == "browser":
        opts["cookiesfrombrowser"] = (value,)
    elif mode == "file":
        opts["cookiefile"] = value


def _base_opts(cookie_source=None, proxy=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "color": "no_color",
        # Без JS-среды YouTube отдаёт неполный список форматов (часто только превью).
        "js_runtimes": _js_runtimes(),
        # YouTube рвёт соединение с CDN на длинных загрузках (ошибка 10054):
        # больше повторов, возобновление по чанкам и без параллельных потоков.
        "retries": 30,
        "fragment_retries": 30,
        "retry_sleep_functions": {"http": lambda n: 3 * n},
        "socket_timeout": 30,
        "http_chunk_size": 10 * 1024 * 1024,
        "concurrent_fragment_downloads": 1,
        "skip_unavailable_fragments": True,
    }
    _apply_cookie_opts(opts, cookie_source)
    if proxy:
        opts["proxy"] = proxy
    ffmpeg = _ffmpeg_location()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    return opts


# Признаки того, что проблему могут решить cookies/вход в аккаунт.
_AUTH_MARKERS = (
    "sign in", "not a bot", "login", "log in", "cookies", "http error 403", "forbidden",
    "private video", "members-only", "join this channel", "confirm your age",
    "age-restricted", "inappropriate for some users", "po token",
    "no video formats", "only images",
)


def _auth_related(text):
    low = text.lower()
    return any(marker in low for marker in _AUTH_MARKERS)


_PROXY_MARKERS = (
    "proxy", "socks", "tunnel connection", "407", "connection refused",
    "failed to establish", "connect timeout", "network is unreachable",
    "connection reset", "connection aborted", "timed out",
)


def _friendly_error(error, used_proxy=False):
    text = str(error).strip()
    low = text.lower()
    if "sign in to confirm" in low or "not a bot" in low or "confirm you're not a bot" in low or "confirm you’re not a bot" in low:
        return (
            "YouTube требует подтвердить, что запросы отправляет человек.\n\n"
            "Что делать:\n"
            "• Войдите в YouTube в Firefox (или другом браузере) и выберите этот браузер в поле «Cookies».\n"
            "• Или экспортируйте cookies.txt и выберите «Файл cookies.txt…».\n"
            "• При режиме «Авто» просто войдите в YouTube в одном из установленных браузеров.\n\n"
            f"Техническая ошибка:\n{text}"
        )
    if "requested format is not available" in low:
        return (
            "Выбранный формат недоступен для этого видео.\n"
            "Нажмите «Получить форматы» ещё раз и выберите другой вариант.\n\n"
            f"Техническая ошибка:\n{text}"
        )
    if "no video formats" in low or "only images" in low:
        return (
            "YouTube не вернул видеодорожки (только превью).\n"
            "Обычно это значит, что YouTube ограничил доступ. Войдите в YouTube в браузере\n"
            "и выберите его в поле «Cookies» (или укажите файл cookies.txt).\n\n"
            f"Техническая ошибка:\n{text}"
        )
    if "could not copy" in low or "failed to decrypt" in low or "cookie" in low:
        return (
            "Не удалось прочитать cookies из браузера.\n"
            "Полностью закройте браузер и повторите, либо используйте Firefox / файл cookies.txt.\n\n"
            f"Техническая ошибка:\n{text}"
        )
    if "ffmpeg" in low:
        return (
            "FFmpeg не найден или не смог обработать файл.\n"
            "Проверьте, что ffmpeg.exe есть в папке приложения рядом с VideoDownloader.exe.\n\n"
            f"Техническая ошибка:\n{text}"
        )
    if used_proxy and any(marker in low for marker in _PROXY_MARKERS):
        return (
            "Не удалось подключиться через прокси.\n"
            "Проверьте адрес, порт, логин/пароль и что прокси-клиент запущен.\n"
            "Поддерживаются http://host:port, https://host:port, socks5://host:port, socks5h://host:port.\n\n"
            f"Техническая ошибка:\n{text}"
        )
    return f"Не удалось выполнить операцию.\n\nТехническая ошибка:\n{text}"


def _build_format_selector(fmt):
    """Селектор формата: сначала точный ID с fetch, затем запасные варианты."""
    if fmt.get("is_audio"):
        return "bestaudio/best"

    fid = fmt.get("format_id")
    height = fmt.get("height")
    has_audio = bool(fmt.get("has_audio"))
    parts = []

    if fid:
        if has_audio:
            parts.append(fid)
        else:
            parts += [f"{fid}+bestaudio[ext=m4a]", f"{fid}+bestaudio"]

    if height:
        parts += [
            f"bestvideo[height={height}][ext=mp4]+bestaudio[ext=m4a]",
            f"bestvideo[height={height}]+bestaudio[ext=m4a]",
            f"bestvideo[height={height}]+bestaudio",
            f"best[height={height}][ext=mp4]",
            f"best[height={height}]",
            f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]",
            f"bestvideo[height<={height}]+bestaudio",
            f"best[height<={height}]",
        ]
    parts.append("best")
    return "/".join(parts)


class FetchFormatsThread(QThread):
    formats_ready = pyqtSignal(list, object)
    failed = pyqtSignal(str)

    def __init__(self, url, cookie_choice=None, proxy=None):
        super().__init__()
        self.url = url
        self.cookie_choice = cookie_choice
        self.proxy = proxy
        self.cookie_source = None

    def run(self):
        candidates = _cookie_candidates(self.cookie_choice)
        first_error = None
        for source in candidates:
            if self.isInterruptionRequested():
                return
            try:
                with yt_dlp.YoutubeDL(_base_opts(source, self.proxy)) as ydl:
                    info = ydl.extract_info(self.url, download=False)
                if self.isInterruptionRequested():
                    return
                formats = self._parse_formats(info)
                if not any(not f["is_audio"] for f in formats):
                    raise RuntimeError("No video formats returned (only previews)")
                self.cookie_source = source
                self.formats_ready.emit(formats, source)
                return
            except Exception as e:
                if first_error is None:
                    first_error = e
                # Без cookies пробуем только если ошибка похожа на блокировку/ограничение доступа.
                if source is None and not _auth_related(str(first_error)):
                    break
        if first_error is not None:
            self.failed.emit(_friendly_error(first_error, used_proxy=bool(self.proxy)))

    def _parse_formats(self, info):
        result = [{
            "label": "MP3", "ext": "mp3", "resolution": "Audio",
            "quality": "Audio", "format_id": "bestaudio/best",
            "is_audio": True, "height": None, "has_audio": True,
        }]

        by_height = {}
        for f in info.get("formats", []):
            height = f.get("height")
            if not height or f.get("vcodec", "none") == "none":
                continue
            # Предпочитаем прямые https-потоки (стабильнее m3u8), затем mp4, затем битрейт.
            score = (
                1 if f.get("protocol") == "https" else 0,
                1 if f.get("ext") == "mp4" else 0,
                f.get("tbr") or 0,
            )
            if height not in by_height or score > by_height[height]["score"]:
                by_height[height] = {
                    "format_id": f["format_id"],
                    "has_audio": f.get("acodec", "none") not in ("none", None),
                    "score": score,
                }

        for height in sorted(by_height.keys(), reverse=True):
            d = by_height[height]
            result.append({
                "label": f"{height}p", "ext": "mp4", "resolution": f"{height}p",
                "quality": "HD" if height >= 720 else "SD",
                "format_id": d["format_id"], "height": height,
                "has_audio": d["has_audio"], "is_audio": False,
            })
        return result


class DownloadThread(QThread):
    progress = pyqtSignal(int, str)
    download_finished = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, url, fmt, save_path, cookie_choice=None, cookie_source=None, proxy=None):
        super().__init__()
        self.url = url
        self.fmt = fmt
        self.save_path = save_path
        self.cookie_choice = cookie_choice
        self.cookie_source = cookie_source
        self.proxy = proxy

    def run(self):
        candidates = _cookie_candidates(self.cookie_choice, preferred=self.cookie_source)
        first_error = None
        for source in candidates:
            if self.isInterruptionRequested():
                return
            try:
                self._download_with(source)
                if self.isInterruptionRequested():
                    return
                self.download_finished.emit()
                return
            except Exception as e:
                if self.isInterruptionRequested():
                    return
                if first_error is None:
                    first_error = e
                low = str(first_error).lower()
                # Другие cookies не помогут, если ошибка не связана с доступом или форматом.
                if not _auth_related(low) and "requested format is not available" not in low:
                    break
        if first_error is not None:
            self.failed.emit(_friendly_error(first_error, used_proxy=bool(self.proxy)))

    def _download_with(self, cookie_source):
        ydl_opts = _base_opts(cookie_source, self.proxy)
        ydl_opts["outtmpl"] = os.path.join(self.save_path, "%(title)s.%(ext)s")
        ydl_opts["progress_hooks"] = [self._hook]

        if self.fmt.get("is_audio"):
            ydl_opts["format"] = "bestaudio/best"
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
        else:
            ydl_opts["format"] = _build_format_selector(self.fmt)
            ydl_opts["merge_output_format"] = "mp4"

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([self.url])

    def _hook(self, d):
        if self.isInterruptionRequested():
            raise yt_dlp.utils.DownloadCancelled("Download cancelled")
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
            downloaded = d.get("downloaded_bytes", 0)
            pct = int(downloaded / total * 100) if total else 0
            self.progress.emit(pct, f"{d.get('_speed_str', '')} | ETA: {d.get('_eta_str', '')}")
        elif d["status"] == "finished":
            self.progress.emit(100, "Обработка...")
