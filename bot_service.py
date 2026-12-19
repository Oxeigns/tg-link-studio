"""Optional bot-only HTTP service for hosting platforms that require a port."""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import bot

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/', '/health'):
            self.send_error(404)
            return
        ready = bot.POLLING_READY
        self.send_response(200 if ready else 503)
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(b'Bot polling connected\n' if ready else b'Bot polling not yet connected\n')
    def log_message(self, format, *args):
        pass

def main():
    port=int(os.getenv('PORT','8000'))
    server=ThreadingHTTPServer(('0.0.0.0',port),HealthHandler)
    Thread(target=server.serve_forever,daemon=True).start()
    bot.log.info('Bot-only health server listening on port %d.',port)
    try:
        bot.main()
    finally:
        server.shutdown()
        server.server_close()

if __name__=='__main__':
    main()
