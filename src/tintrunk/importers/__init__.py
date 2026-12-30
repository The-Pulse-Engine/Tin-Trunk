"""All importers. Add a new one to the list."""

from tintrunk.importers.base import Importer, Message
from tintrunk.importers.google_chat import GoogleChat
from tintrunk.importers.instagram import Instagram
from tintrunk.importers.mbox import Mbox
from tintrunk.importers.sms import Sms
from tintrunk.importers.telegram import Telegram
from tintrunk.importers.whatsapp import WhatsApp

# Telegram is first, because its folder can hold files from a chat, also exports of other apps.
# GoogleChat is before Mbox, because a Takeout archive can hold mail too.
IMPORTERS: list[Importer] = [Telegram(), WhatsApp(), Instagram(), GoogleChat(), Mbox(), Sms()]

__all__ = ["IMPORTERS", "Importer", "Message"]
