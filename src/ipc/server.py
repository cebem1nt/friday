from typing import Any, Generator, Optional
from src.friday.friday import Friday
from src import log, config
from src.types import FridayReplyChunk
from src.shared import (
    FRIDAY_SOCKET_PATH,  
    FRIDAY_LOCK_PATH, 
    friday_server_is_running
)

import os, json, socketserver, socket, time, threading

class FridayThreadingUnixStreamServer(socketserver.ThreadingUnixStreamServer):
    def __init__(self, *args, task_interval: int = 60, **kwargs):
        super().__init__(*args, **kwargs)

        self.task_interval = task_interval
        self.command_lock = threading.Lock()
        self._next_task = time.monotonic() + task_interval
        
        self.fr = Friday()

    def service_actions(self):
        if time.monotonic() < self._next_task:
            return

        self.fr.idle_actions()
        self._next_task = time.monotonic() + self.task_interval

class FridayServer(socketserver.StreamRequestHandler):
    server: FridayThreadingUnixStreamServer

    def __send_json(self, response: Any):
        self.wfile.write((json.dumps(response) + '\n').encode())
        self.wfile.flush()

    def __response_error(self, msg: str):
        self.__send_json({ 
            "error": {
                "message": msg
            }
        })

    def __response(self, content: Optional[str]):
        if content is None:
            content = "ok"

        self.__send_json({
            "response": {
                "content": content
            }
        })

    def __response_stream(
        self, 
        gen: Generator[FridayReplyChunk]
    ):
        for t, chunk in gen:
            self.__send_json({
                "stream": {
                    "type": t,
                    "chunk": chunk
                }
            })

        self.__send_json({ "stream": {"type": "done"} })

    def __reload_friday(self):
        config.parse() # re-parse config
        
        self.server.fr.shut_up()
        self.server.fr = Friday()

        log.info("Friday was reloaded")

    def __match_request(self, req: dict):
        match req.get("function"):
            case "reload":         self.__response(self.__reload_friday())
            case "say":            self.__response(self.server.fr.say(req["text"]))
            case "set_model":      self.__response(self.server.fr.set_model(req["model"]))
            case "shut_up":        self.__response(self.server.fr.shut_up())
            case "listen":         self.__response(self.server.fr.listen())
            case "wipe_context":   self.__response(self.server.fr.wipe_context())
            case "done_listening": self.__response(self.server.fr.done_listening())
            case "get_messages":   self.__response(self.server.fr.get_messages(False, False))

            case "converse":
                gen = self.server.fr.converse()
                
                if not gen:
                    self.__response(None)
                else:
                    self.__response_stream(gen)

            case "reply":
                self.__response_stream(self.server.fr.reply(
                    req["prompt"],
                    req.get("images"),
                    req.get("audio"),
                    model=req.get("model"),
                    think=req.get("think"),
                    silent=req.get("silent"),
                    one_shot=req.get("one_shot"),
                    say_thinking_quote=req.get("say_thinking_quote")
                ))

            case _:
                return False

        return True

    def handle(self):
        for line in self.rfile:
            try:
                request = json.loads(line)
                log.info(f"Got request: {request}")
                
                fn = request.get("function")

                if fn == "shut_up":
                    handled = self.__match_request(request)
                else:
                    with self.server.command_lock:
                        handled = self.__match_request(request)

                if not handled:
                    log.warn(f"Unknown function: {fn}")
                    self.__response_error("Unknown request function")

            except BrokenPipeError:
                self.server.fr.unstage_turn()

            except KeyError as e:
                self.server.fr.unstage_turn()
                self.__response_error(f"Required argument is missing: {e.args[0]}")

            except Exception as exc:
                self.server.fr.unstage_turn()
                self.__response_error(f"Internal error: {exc}")
                raise exc

def serve():
    if friday_server_is_running():
        log.fatal("Friday server is already running")

    with open(FRIDAY_LOCK_PATH, "w") as f:
        f.write(str(os.getpid()))

    if os.path.exists(FRIDAY_SOCKET_PATH):
        os.unlink(FRIDAY_SOCKET_PATH)
        
    with FridayThreadingUnixStreamServer(FRIDAY_SOCKET_PATH, FridayServer) as server:
        os.chmod(FRIDAY_SOCKET_PATH, 0o600)        
        os.chdir(os.getenv("HOME"))

        log.info(f"Ready on {FRIDAY_SOCKET_PATH}")

        try:
            server.serve_forever()
        except (KeyboardInterrupt, EOFError):
            exit(0)
        finally:
            os.unlink(FRIDAY_SOCKET_PATH)