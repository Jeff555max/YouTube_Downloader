# ARCHITECTURE.md — Техническое описание проекта Video Downloader

Документ описывает архитектуру проекта, проблемы, возникавшие при разработке, и актуальные решения. Предназначен для разработчиков и LLM-агентов, которые будут работать с этим кодом.

---

## Стек технологий

| Компонент | Технология | Причина выбора |
|-----------|-----------|----------------|
| GUI | PyQt6 | Нативный вид на Windows, богатый набор виджетов |
| Загрузка видео | yt-dlp (`yt-dlp[default]`) | Поддержка 1000+ сайтов, активно поддерживается; extra `default` ставит EJS-скрипты и зависимости |
| Обход защиты YouTube | Node.js 22+ или Deno 2.3+ | yt-dlp использует JS-среду для решения challenge-задач YouTube |
| Конвертация аудио/видео | FFmpeg | Единственный надёжный инструмент для склейки потоков и MP3 |
| Упаковка в .exe | PyInstaller | Стандарт для Python на Windows |

---

## Архитектура приложения

### Файловая структура

```
YouTube_Downloader/
├── main.py          # GUI — PyQt6 MainWindow, все виджеты, сигналы
├── downloader.py    # Логика — потоки QThread, настройки yt-dlp, cookies, форматы
├── requirements.txt
├── create_shortcut.ps1   # создаёт ярлык; путь к exe берётся от расположения скрипта
├── VideoDownloader.spec
└── dist/
    └── VideoDownloader/
        ├── VideoDownloader.exe
        └── _internal/
            ├── ffmpeg.exe        # включается из PATH при сборке
            └── yt_dlp_ejs/...    # JS-скрипты EJS
```

### Разделение ответственности

**main.py** — только UI:
- `MainWindow` — главное окно, поле URL, выбор cookies, прокси, карточка форматов, папка, прогресс
- `PROXY_PRESETS` — список готовых вариантов прокси (адрес, подпись) для выпадающего списка
- `proxy_combo` — редактируемый `QComboBox`: можно выбрать готовый пункт или ввести адрес вручную; `_on_proxy_selected()` подставляет в поле URL из `itemData` выбранного пункта
- `_normalize_proxy()` / `_save_proxy()` / `_current_proxy()` — нормализация адреса прокси (`host:port` → `http://host:port`) и сохранение в `QSettings("VideoDownloader", "VideoDownloader")` под ключом `proxy`
- `FormatButton` — кнопка-карточка для каждого формата (checkable QPushButton)
- Все сетевые операции делегируются в потоки из `downloader.py`

**downloader.py** — только логика:
- `installed_cookie_browsers()` — находит установленные браузеры (по папкам профилей)
- `_js_runtimes()` — находит Deno/Node/Bun/QuickJS и передаёт путь в yt-dlp
- `_ffmpeg_location()` — ищет `ffmpeg.exe` рядом с exe, в `_MEIPASS` (`_internal`) и в PATH
- `_cookie_candidates()` — строит порядок источников cookies: без cookies → браузеры, либо выбранный браузер/файл
- `_base_opts(cookie_source=None, proxy=None)` — общие настройки yt-dlp (без принудительных `player_client` и User-Agent); при заданном `proxy` кладёт его в `opts["proxy"]`
- `_build_format_selector()` — селектор формата: точный ID с fetch + запасные варианты по высоте
- `_friendly_error(error, used_proxy=False)` — переводит типовые ошибки yt-dlp в понятные сообщения на русском; при `used_proxy=True` ошибки соединения/прокси превращаются в подсказку «Не удалось подключиться через прокси…»
- `FetchFormatsThread(url, cookie_choice=None, proxy=None)` — получает список форматов, при необходимости перебирает cookies
- `DownloadThread(url, fmt, save_path, cookie_choice=None, cookie_source=None, proxy=None)` — скачивает выбранный формат, при ошибке доступа перебирает cookies

### Сигналы потоков

Кастомные сигналы НЕ называются `finished`/`error`, чтобы не перекрывать встроенный `QThread.finished`:

- `FetchFormatsThread`: `formats_ready(list, object)` — список форматов и источник cookies; `failed(str)`
- `DownloadThread`: `progress(int, str)`, `download_finished()`, `failed(str)`

`MainWindow` хранит ссылки на потоки (`self.fetch_thread`, `self.dl_thread`), чтобы Python не удалил объект во время работы. В `closeEvent` потокам отправляется `requestInterruption()` и ожидание `wait(2000)`.

### Почему два отдельных потока

GUI в PyQt6 замерзает, если делать сетевые запросы в главном потоке. Оба класса наследуют `QThread` и общаются с GUI только через `pyqtSignal`.

### Поток данных

1. Пользователь вставляет URL, при необходимости указывает прокси и нажимает «Получить форматы».
2. `FetchFormatsThread` перебирает кандидатов cookies (`_cookie_candidates`) и для каждого вызывает `yt_dlp.extract_info(download=False)` с переданным прокси.
3. `_parse_formats` строит список: MP3 + по одному лучшему видеоформату на каждую высоту. Если видеоформатов нет (только превью) — это считается ошибкой, и перебор cookies продолжается.
4. Успешный источник cookies (`cookie_source`) и список форматов передаются в GUI. `MainWindow` запоминает `active_cookie_source`.
5. При скачивании `DownloadThread` пробует `active_cookie_source` первым, затем остальных кандидатов. Формат задаётся селектором `_build_format_selector`. Прокси берётся из поля «Прокси» на момент нажатия «Скачать».

Поля **«Cookies»** и **«Прокси»** расположены в главном окне вне карточки форматов (которая скрыта до успешного получения форматов). Так их можно изменить до первого запроса и после ошибки доступа/прокси, не перезапуская приложение.

---

## Проблемы и их решения

### Проблема 1: FFmpeg не найден при запуске .exe

**Симптом:**
```
ERROR: You have requested merging of multiple formats but ffmpeg is not installed.
```

**Причина:** PyInstaller упаковывает Python-код в `_internal` (в PyInstaller 6 `sys._MEIPASS` указывает на `_internal`), а `ffmpeg.exe` — внешний бинарник.

**Решение:**
- Искать `ffmpeg.exe` в трёх местах: папка `VideoDownloader.exe` (`dirname(sys.executable)`), `sys._MEIPASS` (`_internal`), затем в `PATH` (`shutil.which`).
- В `VideoDownloader.spec` добавлять `ffmpeg.exe` из PATH в `binaries`, тогда он автоматически попадает в `_internal`.
- Если FFmpeg не найден при сборке, `.spec` печатает предупреждение; `ffmpeg.exe` можно положить рядом с exe вручную.

`ffmpeg_location` в yt-dlp принимает **директорию**, а не путь к файлу.

---

### Проблема 2: «Sign in to confirm you're not a bot» / HTTP Error 403

**Симптом:**
```
ERROR: [youtube] VIDEO_ID: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for authentication.
```
или
```
ERROR: unable to download video data: HTTP Error 403: Forbidden
```

**Причина:** YouTube защищается от автоматических запросов (PO Token, проверка IP, JavaScript-challenge). Устаревшие обходы перестали работать.

**Что НЕ работает (устаревшие попытки, удалены из кода):**
- Принудительный `player_client: android` (и `ios`, `web`, `tv`) через `extractor_args` — теперь возвращает только превью или «Requested format is not available».
- Подмена `User-Agent` на браузерный/Android — не помогает и мешает yt-dlp выбирать корректные заголовки.
- Отказ от cookies — на части видео/IP без них невозможно.

**Актуальное решение:**
1. **Не переопределять `player_client` и `User-Agent`.** yt-dlp 2026.12.12 сам выбирает рабочие клиенты (`tv_samsung`, `visionos` и др.) и обновляет этот список с каждым релизом.
2. **Дать yt-dlp JS-среду.** `_js_runtimes()` находит `deno`, `node`, `bun`, `quickjs` (в PATH и стандартных папках) и передаёт `{"js_runtimes": {"node": {"path": ...}}}`. Для Node нужен Node.js 22+ (проверено на 24.15). `yt-dlp[default]` содержит EJS-скрипты.
3. **Cookies с автоматическим fallback.** По умолчанию режим «Авто»: сначала запрос без cookies; если ошибка похожа на блокировку (`_auth_related`), перебираются установленные браузеры в порядке `COOKIE_BROWSERS`: Firefox → Edge → Chrome → Brave → Opera → Vivaldi → Chromium. Пользователь может выбрать браузер вручную или файл `cookies.txt`.
4. **Не кэшировать ошибки:** если fetch сработал с cookies из Firefox, download пробует Firefox первым.
5. **Обновлять yt-dlp** при поломке: `pip install --upgrade "yt-dlp[default]"` + пересборка.

**Важно про cookies браузеров на Windows:**
- Firefox читается надёжно (проверено).
- Chrome/Brave могут падать с `Failed to decrypt with DPAPI` (App-Bound Encryption, issue #10927).
- Edge/Opera могут падать с `Could not copy Chrome cookie database` (issue #7271), если браузер запущен.
- Поэтому Firefox первый в списке, а в ошибках есть подсказка использовать Firefox или файл `cookies.txt`.

---

### Проблема 3: «Requested format is not available» / только превью

**Симптом:**
```
ERROR: [youtube] VIDEO_ID: Requested format is not available.
```
или список форматов содержит только `sb0…sb3` (storyboard) / `mhtml`.

**Причина:**
- Старый код принудительно использовал `android` → `ios` → `web`. На актуальном YouTube эти клиенты без PO Token возвращают только превью, поэтому скачивание `bestaudio/best` или `format_id` падает с «Requested format is not available».
- Даже если fetch что-то вернул, `format_id` мог не существовать у клиента, выбранного при download.

**Решение:**
1. Использовать настройки yt-dlp по умолчанию (без `player_client`).
2. `_parse_formats` проверяет, что в результате есть хотя бы один реальный видеоформат; иначе выбрасывается ошибка `No video formats returned (only previews)` и перебирается следующий источник cookies.
3. `_build_format_selector` сначала пробует точный `format_id` с fetch, а затем запасные варианты:
   - `fid+bestaudio[ext=m4a]`, `fid+bestaudio` (для видео без звука)
   - `bestvideo[height=H][ext=mp4]+bestaudio[ext=m4a]`, `best[height=H]` и т.п.
   - `bestvideo[height<=H]+bestaudio`, `best[height<=H]`, `best`
   Это гарантирует, что при исчезновении конкретного ID yt-dlp возьмёт лучший доступный вариант ≤ выбранной высоты.

**Выбор лучшего формата на высоту** (`_parse_formats`): ключ `(protocol == "https", ext == "mp4", tbr)`. Сначала предпочитаются прямые https-потоки (стабильнее m3u8), затем mp4, затем максимальный битрейт. Для 360p часто выбирается `18` (muxed mp4, уже со звуком), для 720p+ — видео-only + `bestaudio[ext=m4a]`.

---

### Проблема 4: Видео без звука

**Симптом:** скачанный MP4 не содержит аудиодорожки.

**Причина:** YouTube отдаёт видео и аудио отдельными DASH-потоками; для склейки нужен FFmpeg.

**Решение:**
- FFmpeg обязателен (см. проблему 1)
- `ydl_opts["merge_output_format"] = "mp4"`
- Для видео-only форматов селектор добавляет `+bestaudio[ext=m4a]` (запасной — `+bestaudio`)
- Для MP3: `format = "bestaudio/best"` + постпроцессор `FFmpegExtractAudio` (mp3, 192 kbps)

Проверено через `ffprobe`: итоговый MP4 содержит `h264` + `aac`, MP3 — `mp3`.

---

### Проблема 5: PyInstaller и данные yt-dlp / EJS

**Симптом:** после сборки приложение запускается, но YouTube снова отдаёт только превью или падает JS challenge.

**Причина:** PyInstaller не собирает `.js`-файлы пакетов автоматически. yt-dlp использует:
- `yt_dlp_ejs/yt/solver/core.min.js`, `lib.min.js` (EJS-решатели)
- `yt_dlp/extractor/youtube/jsc/_builtin/vendor/*.js` (встроенные vendor-скрипты)

**Решение:** в `VideoDownloader.spec`:
```python
datas = (
    [('downloader.py', '.')]
    + collect_data_files('yt_dlp', includes=['**/*.js'])
    + collect_data_files('yt_dlp_ejs', includes=['**/*.js'])
)
hiddenimports = ['yt_dlp_ejs.yt.solver']
```
Сборка только через `.spec`: `python -m PyInstaller --noconfirm VideoDownloader.spec` (не через `--add-data`, иначе `.spec` перезапишется и JS-данные/FFmpeg потеряются).

---

### Проблема 6: Устаревание yt-dlp в собранном .exe

**Симптом:** через несколько месяцев после сборки приложение снова перестаёт работать, хотя `pip`-версия обновлена.

**Причина:** `.exe` содержит свою копию `yt-dlp` внутри `_internal`; обновление пакета в Python не меняет собранный exe.

**Решение:** после `pip install --upgrade "yt-dlp[default]"` обязательно пересобрать exe. `requirements.txt` задаёт минимальную версию `yt-dlp[default]>=2026.12.12`. При проблемах с YouTube сначала обновить и пересобрать.

---

### Проблема 7: QThread — перекрытие сигнала `finished` и падение при закрытии

**Симптом:** возможные предупреждения/падения при завершении потока или закрытии окна.

**Причина:** в старом коде `FetchFormatsThread.finished = pyqtSignal(list)` и `DownloadThread.finished = pyqtSignal()` перекрывали встроенный `QThread.finished`.

**Решение:**
- Кастомные сигналы переименованы: `formats_ready`, `download_finished`, `failed`
- UI-обработчики подключены к ним
- `closeEvent` вызывает `requestInterruption()`; в `DownloadThread._hook` при прерывании выбрасывается `yt_dlp.utils.DownloadCancelled`
- Ссылки на потоки хранятся в `MainWindow`

---

### Проблема 8: Таймаут при скачивании

**Симптом:**
```
ERROR: [download] Got error: The read operation timed out.
```

**Решение:** в `_base_opts()`:
```python
"retries": 10,
"fragment_retries": 10,
"retry_sleep_functions": {"http": lambda n: 3 * n},  # 3с, 6с, 9с...
"socket_timeout": 30,
```

---

### Проблема 9: Загрузка через прокси

**Симптом:** у пользователя медленный/ограниченный доступ к YouTube (обрывы соединения после ~30 МБ), нужен прокси.

**Решение:**
- Поле **«Прокси»** — редактируемый выпадающий список (`QComboBox#proxy_combo`) в главном окне под строкой Cookies. Пункт «Без прокси (напрямую)» (data `""`) или пустое поле — подключение напрямую.
- Готовые варианты задаются списком `PROXY_PRESETS` в `main.py`: HTTP `127.0.0.1:8080`/`3128`, HTTPS `8443`, SOCKS5/SOCKS5h `1080`, Tor `9050`, Clash `7890`/`7891`, v2rayN `10809`/`10808`. В списке показываются подписи, а при выборе (`activated` → `_on_proxy_selected`) в поле подставляется сам URL из `itemData` и сохраняется. Пользователь может ввести свой адрес — `setEditable(True)`, `InsertPolicy.NoInsert`, кнопка очистки на `lineEdit()`.
- Адрес передаётся в yt-dlp нативно через `opts["proxy"]` (в `YoutubeDL` превращается в `proxies={"all": proxy}`) — работает и для запросов форматов, и для скачивания, включая HLS-фрагменты и FFmpeg.
- Поддерживаются `http://`, `https://`, `socks4://`, `socks5://`, `socks5h://`; SOCKS реализован внутри `yt_dlp.socks`, пакет PySocks не нужен.
- Адрес без схемы (`host:port`) нормализуется в `http://host:port` в `_normalize_proxy()` при выборе пункта, потере фокуса (`lineEdit().editingFinished`) или перед запросом (`_current_proxy()`).
- Значение сохраняется в `QSettings("VideoDownloader", "VideoDownloader")`, ключ `proxy`, и восстанавливается при следующем запуске (`setCurrentText`).
- `_friendly_error(error, used_proxy=True)` распознаёт маркеры ошибок прокси/сети (`proxy`, `socks`, `407`, `connection refused`, `connection reset`, `timed out` и др.) и выводит русскую подсказку с примерами адресов.
- Проверено: в выпадающем списке 11 пунктов; выбор пункта подставляет URL и сохраняется, после перезапуска значение восстанавливается; ручной ввод `127.0.0.1:8888` нормализуется в `http://127.0.0.1:8888`; пункт «Без прокси» очищает поле и настройку. Локальными тестовыми прокси-серверами проверены HTTP CONNECT и SOCKS5 (`socks5h://`); недоступный прокси (`http://127.0.0.1:9`) даёт понятную ошибку.

---

## Что важно знать при доработке

1. **Не возвращайте принудительный `player_client` и кастомный User-Agent** — именно они ломают извлечение форматов на актуальном YouTube. Пусть yt-dlp сам выбирает клиентов.
2. **`ffmpeg_location`** в yt-dlp принимает папку, а не путь к файлу.
3. **Cookies:** Firefox — самый надёжный источник на Windows; Chromium-браузеры могут быть зашифрованы/заблокированы. При добавлении новых браузеров проверять имена в `yt-dlp` (`SUPPORTED_BROWSERS`).
4. **`js_runtimes`** — словарь `{имя: {"path": путь_к_exe}}`; Node требует версии 22+ (проверка в yt-dlp `NodeJsRuntime.MIN_SUPPORTED_VERSION = (22, 0, 0)`).
5. **PyInstaller** собирать только через `.spec`; после обновления yt-dlp пересобирать exe.
6. **QThread:** не называть кастомные сигналы `finished`/`error`; не обновлять UI из потока напрямую.
7. **`sys.frozen`** — True в exe; `sys._MEIPASS` в onedir PyInstaller 6 указывает на `_internal`.
8. **Режимы cookies в GUI:**
   - `("auto", None)` — по умолчанию: без cookies → установленные браузеры
   - `("none", None)` — только без cookies
   - `("browser", key)` — конкретный браузер
   - `("file", path)` — файл Netscape `cookies.txt`
9. **Прокси:** `proxy` — обычная опция yt-dlp (`opts["proxy"]`), не нужно дублировать её в `proxies` вручную. Поле прокси и селектор cookies должны оставаться видимыми до получения форматов; `_current_proxy()` сохраняет значение в `QSettings` перед каждым запросом. При добавлении новых сетевых ошибок в `_friendly_error` не забывайте про маркеры в `_PROXY_MARKERS`.
10. **Выпадающий список прокси:** `proxy_combo` — редактируемый `QComboBox`; не подключайте `currentIndexChanged`/`currentTextChanged` к `_save_proxy()` — нормализация должна срабатывать только при выборе пункта (`activated`), потере фокуса (`lineEdit().editingFinished`) или запросе, иначе ручной ввод `host:port` будет искажаться на полпути. Список готовых адресов задаётся в `PROXY_PRESETS` (`main.py`).
11. **`create_shortcut.ps1`** определяет путь от `$MyInvocation.MyCommand.Path` — не возвращайте жёсткий путь, чтобы проект работал из любой папки на другом ПК.
12. **Проверка после изменений:** запуск `python main.py`, выбор прокси из списка и ручной ввод, получение форматов и скачивание на коротком видео, затем сборка и проверка `dist\VideoDownloader\VideoDownloader.exe`.
