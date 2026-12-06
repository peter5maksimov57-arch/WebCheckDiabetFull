import threading
import time
import webbrowser

import uvicorn


HOST = "127.0.0.1"
PORT = 8000


def open_application(server: uvicorn.Server):
    # Открываем вкладку только после того, как сервер начал принимать запросы.
    while not server.should_exit:
        if server.started:
            webbrowser.open(f"http://{HOST}:{PORT}/")
            return
        time.sleep(0.1)


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config("main:app", host=HOST, port=PORT))
    threading.Thread(target=open_application, args=(server,), daemon=True).start()
    server.run()
