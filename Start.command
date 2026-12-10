#!/bin/bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo 'Установите Python 3.9–3.12 с python.org и запустите файл снова.'
  exit 1
fi

supported_python() {
  "$1" -c 'import sys; raise SystemExit(not ((3, 9) <= sys.version_info[:2] <= (3, 12)))' 2>/dev/null
}

if ! supported_python python3; then
  echo 'Для проекта нужен Python 3.9–3.12. Найдена версия:'
  python3 --version
  exit 1
fi

for GRADE_TOOL in curl lsof open; do
  if ! command -v "$GRADE_TOOL" >/dev/null 2>&1; then
    echo "Не найдена системная команда $GRADE_TOOL. Используйте ручной запуск из README."
    exit 1
  fi
done

# Занятый порт не освобождаем автоматически и чужую страницу не открываем.
if ! python3 -c 'import socket; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", 8514)); s.close()' 2>/dev/null; then
  echo 'Порт 8514 уже занят. Возможно, приложение открыто в другом окне Терминала.'
  echo 'Остановите предыдущий запуск через Ctrl+C и повторите команду.'
  echo 'Для другого порта используйте ручной запуск из README.'
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! supported_python .venv/bin/python; then
  echo 'Окружение .venv не запускается с Python 3.9–3.12.'
  echo 'Переместите или удалите только папку .venv и запустите команду снова.'
  exit 1
fi
if ! .venv/bin/python -c 'import streamlit, matplotlib; raise SystemExit(streamlit.__version__ != "1.50.0" or matplotlib.__version__ != "3.9.4")' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
fi

.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8514 --server.headless true --browser.gatherUsageStats false &
GRADE_SERVER_PID=$!

cleanup() {
  kill "$GRADE_SERVER_PID" 2>/dev/null || true
  wait "$GRADE_SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

GRADE_READY=false
for GRADE_ATTEMPT in {1..60}; do
  if ! kill -0 "$GRADE_SERVER_PID" 2>/dev/null; then
    wait "$GRADE_SERVER_PID" || true
    echo 'Не удалось запустить приложение. Причина указана в сообщениях выше.'
    exit 1
  fi
  # Проверяем, что порт слушает именно запущенный нами процесс Python.
  if lsof -nP -a -p "$GRADE_SERVER_PID" -iTCP:8514 -sTCP:LISTEN >/dev/null 2>&1 &&
     curl --silent --fail --connect-timeout 1 --max-time 1 http://127.0.0.1:8514/_stcore/health >/dev/null; then
    GRADE_READY=true
    open http://127.0.0.1:8514 || echo 'Откройте http://127.0.0.1:8514 в браузере.'
    echo 'Приложение запущено: http://127.0.0.1:8514. Для остановки нажмите Ctrl+C.'
    break
  fi
  sleep 0.5
done

if [ "$GRADE_READY" != true ]; then
  echo 'Не удалось дождаться готовности приложения. Этот запуск будет остановлен.'
  echo 'Посмотрите сообщения выше или используйте ручной запуск из README.'
  exit 1
fi
wait "$GRADE_SERVER_PID"
