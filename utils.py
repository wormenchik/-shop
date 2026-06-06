"""
Utility functions for working with Telegram premium emoji.

Premium emoji storage format in DB:
  - Regular emoji:  "🔥"
  - Premium emoji:  "🔥\x1F5368324170671202286"
  (Unit separator \x1F between fallback char and custom_emoji_id)

In message text (HTML):
  <tg-emoji emoji-id="5368324170671202286">🔥</tg-emoji>
  → aiogram generates this automatically via message.html_text

In buttons:
  icon_custom_emoji_id = "5368324170671202286"
  button text = just the label (NO emoji char — icon_custom_emoji_id shows it)
"""

SEP = "\x1F"


def pack_emoji(char: str, custom_emoji_id: str | None) -> str:
    """Pack emoji char + optional premium ID into DB storage string."""
    if custom_emoji_id:
        return f"{char}{SEP}{custom_emoji_id}"
    return char


def unpack_emoji(stored: str) -> tuple[str, str | None]:
    """Unpack DB storage string into (char, custom_emoji_id | None)."""
    if stored and SEP in stored:
        parts = stored.split(SEP, 1)
        return parts[0], parts[1]
    return stored or "", None


def extract_emoji_from_message(message) -> str:
    """
    Extract a single emoji from a message, detecting premium emoji via entities.
    Returns packed storage string:
      - Regular emoji: "🔥"
      - Premium emoji: "🔥\x1F5368324170671202286"
    """
    text = message.text or ""
    entities = message.entities or []

    for entity in entities:
        if entity.type == "custom_emoji" and entity.custom_emoji_id:
            # Use aiogram's proper UTF-16-aware text extraction
            raw = _extract_entity_text(text, entity)
            return pack_emoji(raw, entity.custom_emoji_id)

    # No custom emoji found — return the whole text stripped (regular emoji)
    return text.strip()


def extract_text_from_message(message) -> str:
    """
    Extract full formatted text from message as HTML, preserving:
    - Bold, italic, underline, strikethrough, code, pre
    - Links
    - Premium emoji as <tg-emoji emoji-id="...">char</tg-emoji>

    Uses aiogram's built-in html_text property which correctly handles
    UTF-16 entity offsets.
    """
    # aiogram's html_text handles everything correctly including UTF-16 offsets
    # and custom emoji → <tg-emoji emoji-id="...">char</tg-emoji>
    return message.html_text or ""


def _extract_entity_text(text: str, entity) -> str:
    """
    Extract text slice for an entity using proper UTF-16 offset handling.
    Telegram uses UTF-16 code unit offsets/lengths, Python uses Unicode code points.
    """
    # Encode to UTF-16-LE to get correct byte positions
    encoded = text.encode("utf-16-le")
    start = entity.offset * 2
    end = (entity.offset + entity.length) * 2
    return encoded[start:end].decode("utf-16-le")
