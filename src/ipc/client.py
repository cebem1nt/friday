import socket, os, json
from contextlib import contextmanager

from src.shared import FRIDAY_SOCKET_PATH, friday_server_is_running
from src.types import FridayReplyChunk
from typing import Any, BinaryIO, Optional, Generator

class FridayClient:
    @contextmanager
    def connection(self):
        if not friday_server_is_running():
            raise RuntimeError("Friday server is not running")

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.connect(FRIDAY_SOCKET_PATH)
            with s.makefile("rwb") as stream:
                yield stream

    def __send_json(self, content: Any, con: BinaryIO):
        con.write((json.dumps(content) + "\n").encode())
        con.flush()

    def __get_response(self, con: BinaryIO) -> dict:
        line = con.readline()
        response = json.loads(line)

        if err := response.get("error"):
            raise Exception(err["message"])

        return response

    def __get_stream(
        self, 
        request: dict
    ) -> Generator[FridayReplyChunk]:
        with self.connection() as con:
            self.__send_json(request, con)
            
            while True:
                stream = self.__get_response(con)["stream"]

                if stream["type"] == "done":
                    return

                yield stream["type"], stream["chunk"]

    def reply(
        self,
        prompt: str,
        images: Optional[list[str]] = None, 
        audio: Optional[list[str]] = None,
        model: Optional[str] = None,
        think: Optional[bool] = None,
        silent: bool = False,
        one_shot: bool = False,
        say_thinking_quote: bool = True
    ) -> Generator[FridayReplyChunk]:
        
        if images:
            images = [os.path.realpath(img) for img in images]

        if audio:
            audio = [os.path.realpath(a) for a in audio]

        request = { 
            "function": "reply", 
            "prompt": prompt,
            "images": images,
            "audio": audio,
            "silent": silent,
            "model": model,
            "think": think,
            "one_shot": one_shot,
            "say_thinking_quote": say_thinking_quote
        }

        return self.__get_stream(request)

    def converse(
        self
    ) -> Optional[Generator[FridayReplyChunk]]:

        with self.connection() as con:
            self.__send_json({"function": "converse"}, con)

            response_or_stream = self.__get_response(con)

            if response_or_stream.get("response"):
                return None

            stream = response_or_stream["stream"]

            while True:
                if stream["type"] == "done":
                    return

                yield stream["type"], stream["chunk"]
                stream = self.__get_response(con)["stream"]

    def shut_up(self) -> None:
        with self.connection() as con:
            self.__send_json({"function": "shut_up"}, con)
            self.__get_response(con)

    def wipe_context(self) -> None:
        with self.connection() as con:
            self.__send_json({"function": "wipe_context" }, con)
            self.__get_response(con)

    def say(self, text: str) -> None:
        with self.connection() as con:
            self.__send_json({
                "function": "say",
                "text": text
            }, con)
            
            self.__get_response(con)

    def set_model(self, model: str) -> None:
        with self.connection() as con:
            self.__send_json({
                "function": "set_model",
                "model": model
            }, con)
            
            self.__get_response(con)

    def reload(self) -> None:
        with self.connection() as con:
            self.__send_json({"function": "reload"}, con)
            self.__get_response(con)

    def listen(self) -> None:
        with self.connection() as con:
            self.__send_json({"function": "listen"}, con)
            self.__get_response(con)

    def done_listening(self) -> str:
        with self.connection() as con:
            self.__send_json({"function": "done_listening"}, con)
            return self.__get_response(con).get("response")["content"]

    def get_messages(self) -> dict:
        with self.connection() as con:
            self.__send_json({"function": "get_messages"}, con)
            return self.__get_response(con).get("response")["content"]
