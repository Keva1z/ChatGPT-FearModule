from fearModule import FearClient, Module

from handlers.chatgpt import ChatGPTBrowser, create_commands


class ChatGPTBrowserModule(Module):
    name: str = "ChatGPT Browser"
    version: str = "0.1.0"
    author: str = "Keva1z"

    def __init__(self, client: FearClient) -> None:
        super().__init__(client)
        self.browser = ChatGPTBrowser(self)

    def on_load(self) -> None:
        self.add_commands(create_commands(self.browser))

    def on_unload(self) -> None:
        self.browser.request_stop()
        super().on_unload()
