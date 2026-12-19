"""A tiny SMTP sink for development and testing.

It accepts mail on 127.0.0.1, writes every message to a folder as a .eml file
and forwards nothing. Use it to see exactly what the store sends, without a
real mail provider and without any risk of mailing a customer.

    python tools/mail_sink.py --port 2525 --out /tmp/maildrop

Then point the store at it:

    SMTP_HOST=127.0.0.1 SMTP_PORT=2525 SMTP_SECURITY=none MAIL_ASYNC=0

Open a .eml in any mail client, or read the HTML part out of it to preview.
"""
import argparse
import email
import os
import re
import socketserver
import sys
import threading
from email import policy


class Sink(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, out_dir):
        super().__init__(address, Handler)
        self.out_dir = out_dir
        self.count = 0
        self.lock = threading.Lock()
        os.makedirs(out_dir, exist_ok=True)

    def store(self, raw):
        message = email.message_from_bytes(raw, policy=policy.default)
        subject = str(message.get("Subject", "no-subject"))
        slug = re.sub(r"[^A-Za-z0-9]+", "-", subject).strip("-")[:60] or "message"
        with self.lock:
            self.count += 1
            name = f"{self.count:03d}-{slug}.eml"
            with open(os.path.join(self.out_dir, name), "wb") as fh:
                fh.write(raw)
            to = message.get("To", "?")
        print(f"[mail-sink] {name}  to={to}", flush=True)


class Handler(socketserver.StreamRequestHandler):
    def reply(self, text):
        self.wfile.write(text.encode("utf-8") + b"\r\n")

    def handle(self):
        self.reply("220 mail-sink ready")
        while True:
            line = self.rfile.readline()
            if not line:
                return
            command = line.decode("utf-8", "replace").strip()
            verb = command.upper()
            if verb.startswith("EHLO") or verb.startswith("HELO"):
                self.reply("250-mail-sink")
                self.reply("250-8BITMIME")
                self.reply("250-SMTPUTF8")
                self.reply("250 OK")
            elif verb.startswith("DATA"):
                self.reply("354 End data with <CR><LF>.<CR><LF>")
                chunks = []
                while True:
                    chunk = self.rfile.readline()
                    if not chunk or chunk.strip() == b".":
                        break
                    # undo SMTP dot-stuffing
                    if chunk.startswith(b".."):
                        chunk = chunk[1:]
                    chunks.append(chunk)
                self.server.store(b"".join(chunks))
                self.reply("250 OK queued")
            elif verb.startswith("QUIT"):
                self.reply("221 Bye")
                return
            else:
                # MAIL FROM, RCPT TO, RSET, NOOP, and anything else: accept it.
                self.reply("250 OK")


def main():
    parser = argparse.ArgumentParser(description="Write every received email to a folder.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=2525)
    parser.add_argument("--out", default="/tmp/maildrop")
    args = parser.parse_args()
    with Sink((args.host, args.port), args.out) as server:
        print(f"[mail-sink] listening on {args.host}:{args.port}, writing to {args.out}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("[mail-sink] stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
