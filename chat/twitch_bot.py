"""TwitchIO (v2) bot: forwards chat lines to the game bridge."""


def handle_message(bridge, author, content):
    """Shared by the live bot and tests: queue a chat line as a game command."""
    return bridge.submit_text("twitch", author, content)


def make_bot(token, channel, bridge):
    from twitchio.ext import commands

    channel = str(channel).strip().lstrip("#")

    class ChatBot(commands.Bot):
        def __init__(self):
            super().__init__(token=token, prefix="!", initial_channels=[channel])

        async def event_ready(self):
            print(f"Twitch: connected as {self.nick}, listening to #{channel}")

        async def event_message(self, message):
            await super().event_message(message)
            if message.echo or message.author is None:
                return
            author = getattr(message.author, "name", None)
            content = getattr(message, "content", "")
            if author:
                handle_message(bridge, author, content)

    return ChatBot()
