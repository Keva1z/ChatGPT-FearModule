from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path
from typing import Any

from fearModule import Command, Module
from pyrogram.enums import ParseMode
from pyrogram.types import Message


CHATGPT_URL = "https://chatgpt.com/"
TELEGRAM_TEXT_LIMIT = 4000


class ChatGPTBrowser:
    """Keep a dedicated, user-controlled ChatGPT browser session open.

    The browser is only opened and navigated to ChatGPT. Prompts are never
    submitted automatically and page contents are never read or extracted.
    """

    def __init__(self, module: Module) -> None:
        self._module = module
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._page: Any = None
        self._context: Any = None
        self._startup_error: Exception | None = None

    @property
    def is_open(self) -> bool:
        return self._page is not None and not self._page.is_closed()

    @staticmethod
    def profile_path() -> Path:
        configured = os.environ.get("CHATGPT_PROFILE_DIR")
        if configured:
            return Path(configured).expanduser()
        return Path.home() / ".fearclient" / "chatgpt-browser-profile"

    def request_stop(self) -> None:
        self._stop.set()

    async def open(self) -> None:
        if self.is_open:
            await self._page.bring_to_front()
            return

        if self._task is not None and not self._task.done() and self._ready.is_set():
            self._stop.set()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

        if self._task is None or self._task.done():
            self._ready.clear()
            self._stop.clear()
            self._startup_error = None
            self._task = self._module.create_task(
                self._run(), name="chatgpt-browser-session"
            )

        try:
            await asyncio.wait_for(self._ready.wait(), timeout=60)
        except TimeoutError as exc:
            raise RuntimeError("Timed out while starting the ChatGPT browser.") from exc

        if self._startup_error is not None:
            raise RuntimeError(str(self._startup_error)) from self._startup_error
        if not self.is_open:
            raise RuntimeError("The ChatGPT browser did not stay open.")

        await self._page.bring_to_front()

    async def _run(self) -> None:
        try:
            from playwright.async_api import async_playwright

            profile = self.profile_path()
            profile.mkdir(parents=True, exist_ok=True)
            try:
                profile.chmod(0o700)
            except OSError:
                pass

            async with async_playwright() as playwright:
                self._context = await playwright.chromium.launch_persistent_context(
                    user_data_dir=str(profile),
                    headless=False,
                    viewport={"width": 1440, "height": 1000},
                    args=["--no-first-run"],
                )
                pages = self._context.pages
                self._page = pages[0] if pages else await self._context.new_page()
                await self._page.goto(
                    CHATGPT_URL,
                    wait_until="domcontentloaded",
                    timeout=60_000,
                )
                self._ready.set()
                await self._stop.wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._startup_error = exc
            self._ready.set()
            self._module.log.exception("Could not start ChatGPT browser")
        finally:
            context = self._context
            self._context = None
            self._page = None
            if context is not None:
                try:
                    await context.close()
                except Exception:
                    self._module.log.debug(
                        "Error while closing ChatGPT browser", exc_info=True
                    )

    async def close(self) -> None:
        task = self._task
        if task is None:
            return
        if not task.done():
            self._stop.set()
            try:
                await asyncio.wait_for(task, timeout=15)
            except TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self._task = None


def _split_text(value: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    chunks: list[str] = []
    remaining = value.strip()
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


def create_commands(browser: ChatGPTBrowser) -> list[Command]:
    gpt = Command.user(
        "gpt",
        "Open ChatGPT and prepare a prompt for manual submission",
        usage="<prompt>",
    )
    result = Command.user(
        "gptresult",
        "Send manually copied ChatGPT output to Telegram",
        usage="[text] or reply to a text message",
    )
    status = Command.user("gptstatus", "Show ChatGPT browser session status")
    close = Command.user("gptclose", "Close the ChatGPT browser session")

    @gpt.on_message(me_only=True)
    async def handle_gpt(client: Any, message: Message) -> None:
        client = Module.castUser(client)
        prompt = Command.arg_text(message)
        if not prompt:
            await message.edit(
                "Usage: .gpt <prompt>\n"
                "I will open the dedicated ChatGPT browser. You submit the prompt "
                "manually in the browser.",
                parse_mode=ParseMode.DISABLED,
            )
            return

        try:
            await browser.open()
        except Exception as exc:
            await message.edit(
                "Could not open ChatGPT browser.\n"
                f"{exc}\n\n"
                "Install Playwright and its Chromium browser, and make sure this "
                "host has a graphical display.",
                parse_mode=ParseMode.DISABLED,
            )
            return

        header = (
            "ChatGPT is open. Log in manually if needed, then paste and submit "
            "this prompt yourself. The module does not submit it or read the answer."
        )
        if len(prompt) + len(header) + 2 <= TELEGRAM_TEXT_LIMIT:
            await message.edit(
                f"{header}\n\n{prompt}",
                parse_mode=ParseMode.DISABLED,
            )
            return

        document = io.BytesIO(prompt.encode("utf-8"))
        document.name = "chatgpt-prompt.txt"  # type: ignore[attr-defined]
        await client.send_document(
            chat_id=message.chat.id,
            document=document,
            caption="Prompt is too long for a Telegram message. Paste it manually.",
            reply_to_message_id=message.id,
        )
        await message.edit(header, parse_mode=ParseMode.DISABLED)

    @result.on_message(me_only=True)
    async def handle_result(client: Any, message: Message) -> None:
        client = Module.castUser(client)
        value = Command.arg_text(message)
        if not value and message.reply_to_message is not None:
            replied = message.reply_to_message
            value = replied.text or replied.caption or ""

        value = value.strip()
        if not value:
            await message.edit(
                "Usage: .gptresult <text> or reply to a message containing "
                "the copied ChatGPT answer.",
                parse_mode=ParseMode.DISABLED,
            )
            return

        chunks = _split_text(value)
        await message.edit(chunks[0], parse_mode=ParseMode.DISABLED)
        for chunk in chunks[1:]:
            await client.send_message(
                chat_id=message.chat.id,
                text=chunk,
                parse_mode=ParseMode.DISABLED,
                reply_to_message_id=message.id,
            )

    @status.on_message(me_only=True)
    async def handle_status(client: Any, message: Message) -> None:
        client = Module.castUser(client)
        state = "open" if browser.is_open else "closed"
        await message.edit(
            f"ChatGPT browser: {state}\nProfile: {browser.profile_path()}",
            parse_mode=ParseMode.DISABLED,
        )

    @close.on_message(me_only=True)
    async def handle_close(client: Any, message: Message) -> None:
        client = Module.castUser(client)
        await browser.close()
        await message.edit(
            "ChatGPT browser session closed.",
            parse_mode=ParseMode.DISABLED,
        )

    return [gpt, result, status, close]
