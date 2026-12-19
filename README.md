# Video Downloader

Приложение для скачивания видео с **YouTube**, **RuTube** и **VK Video**. Поддерживает MP4 и MP3, выбор качества, cookies и прокси. Написано на Python + PyQt6.

## Пример реализации

- [Демонстрация проекта (видео)](https://disk.yandex.ru/i/fprdj8gsGoumMA)

*Нажмите на ссылку для просмотра видео.*

---

## Установка через Docker (рекомендуется)

Нужен только **Docker Desktop**. Python, Node.js, FFmpeg и все зависимости уже внутри контейнера. Интерфейс приложения открывается в браузере.

### 1. Установите Docker Desktop

Скачайте и установите: **https://www.docker.com/products/docker-desktop/**

Запустите Docker Desktop и дождитесь статуса **Engine running**.

### 2. Скачайте проект

```powershell
git clone https://github.com/Jeff555max/YouTube_Downloader.git
cd YouTube_Downloader
```

Если Git не установлен: на странице репозитория нажмите **Code → Download ZIP**, распакуйте архив и откройте PowerShell в полученной папке.

### 3. Запустите

```powershell
docker compose up -d --build
```

Первый запуск занимает несколько минут, повторный — несколько секунд.

### 4. Откройте приложение

Перейдите в браузере по адресу: **http://localhost:6080**

Скачанные файлы сохраняются в папку **`downloads`** рядом с проектом.

---

## Cookies

Если YouTube просит подтвердить, что вы не бот:

1. Войдите в YouTube в браузере и экспортируйте cookies в файл `cookies.txt` (расширение *Get cookies.txt LOCALLY* для Chrome/Edge или *cookies.txt* для Firefox).
2. Положите файл в папку **`cookies`** рядом с проектом: `cookies\cookies.txt`.
3. В приложении в поле **«Cookies»** выберите **«Файл cookies.txt (из папки cookies)»**.

---

## Прокси

Прокси, запущенный на компьютере, доступен из контейнера по адресу `host.docker.internal`. В выпадающем списке **«Прокси»** выберите готовый пункт **«Docker: …»** или введите адрес вручную.

В настройках прокси-клиента включите приём подключений из локальной сети (**Allow LAN** в Clash/Mihomo, «Разрешить подключения из локальной сети» в v2rayN и т.п.). Без этого контейнер не сможет подключиться к прокси.

---

## Полезные команды

```powershell
docker compose up -d --build   # запустить или пересобрать
docker compose logs -f         # логи
docker compose stop            # остановить
docker compose down            # удалить контейнер (папка downloads останется)
```

Обновление приложения:

```powershell
git pull
docker compose up -d --build
```

---

## Если Docker не запускается

- Убедитесь, что Docker Desktop запущен и работает движок (**Engine running**).
- На Windows Docker Desktop использует **WSL 2**. Если при запуске просит установить WSL, выполните в PowerShell от администратора `wsl --install`, перезагрузите компьютер и снова запустите Docker Desktop.
- Порт 6080 занят? В `docker-compose.yml` замените `"127.0.0.1:6080:6080"` на `"127.0.0.1:6081:6080"` и открывайте `http://localhost:6081`.

---

## Windows без Docker

Готовая сборка: `dist\VideoDownloader\VideoDownloader.exe`. Папку `dist\VideoDownloader` не удаляйте и не разбирайте — в ней все зависимости.

Ярлык на рабочем столе:

```powershell
powershell -ExecutionPolicy Bypass -File create_shortcut.ps1
```

Для работы YouTube нужен **Node.js 22+** (https://nodejs.org/).

### Сборка из исходников

Требования: Python 3.11+, Node.js 22+, FFmpeg в PATH.

```powershell
pip install -r requirements.txt
python main.py
python -m PyInstaller --noconfirm VideoDownloader.spec
```

Сборка создаёт `dist\VideoDownloader\VideoDownloader.exe` и автоматически включает FFmpeg и скрипты EJS.

---

## Лицензия

Проект распространяется свободно, без гарантий. Используйте только для загрузки контента, который вам разрешено скачивать.
