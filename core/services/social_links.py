from typing import NamedTuple
from urllib.parse import urlsplit

from .normalize import clean_cover_url as clean_https_url


class LinkKind(NamedTuple):
    code: str
    label: str
    icon: str
    hosts: tuple[str, ...] = ()

    @property
    def placeholder(self) -> str:
        return f"https://{self.hosts[0]}/…" if self.hosts else "https://…"

    def accepts(self, url: str) -> bool:
        if not self.hosts:
            return True
        host = (urlsplit(url).hostname or "").lower()
        return any(host == allowed or host.endswith(f".{allowed}") for allowed in self.hosts)


LINK_KINDS = (
    LinkKind("website", "Сайт", "globe"),
    LinkKind("instagram", "Instagram", "instagram", ("instagram.com",)),
    LinkKind("facebook", "Facebook", "facebook", ("facebook.com", "fb.com")),
    LinkKind("youtube", "YouTube", "youtube", ("youtube.com", "youtu.be")),
    LinkKind("telegram", "Telegram", "send", ("t.me", "telegram.me")),
    LinkKind("tiktok", "TikTok", "music-2", ("tiktok.com",)),
    LinkKind("x", "X (Twitter)", "at-sign", ("x.com", "twitter.com")),
    LinkKind("goodreads", "Goodreads", "book-open", ("goodreads.com",)),
)
LINK_KINDS_BY_CODE = {kind.code: kind for kind in LINK_KINDS}


def clean_link(kind: LinkKind, raw: str) -> str:
    url = clean_https_url(raw)
    return url if url and kind.accepts(url) else ""
