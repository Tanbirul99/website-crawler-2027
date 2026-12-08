"""Is this page an empty shell that only JavaScript fills in?

Rule (ARCHITECTURE §4.2): the extracted text is shorter than
``js_shell_max_chars`` **and** either an app mount node (``#root``,
``#__next``, ...) is empty or inline scripts make up more than
``js_shell_script_ratio`` of the HTML. Server-rendered React/Next.js pages
have text inside their mount node, so they never match.
"""

from dataclasses import dataclass

from selectolax.lexbor import LexborHTMLParser

from app.config import ExtractConfig

MOUNT_IDS = ("root", "__next", "app", "__nuxt", "svelte", "___gatsby", "q-app")


@dataclass(frozen=True)
class ShellSignals:
    empty_mount: bool
    script_ratio: float


def shell_signals(html: str) -> ShellSignals:
    tree = LexborHTMLParser(html)
    empty_mount = False
    for mount_id in MOUNT_IDS:
        node = tree.css_first(f"#{mount_id}")
        if node is not None and not node.text(strip=True):
            empty_mount = True
            break
    script_chars = sum(
        len(node.text() or "") for node in tree.css("script") if "src" not in node.attributes
    )
    return ShellSignals(empty_mount, script_chars / len(html) if html else 0.0)


def is_js_shell(html: str, extracted_text: str, config: ExtractConfig | None = None) -> bool:
    config = config or ExtractConfig()
    if len(extracted_text.strip()) >= config.js_shell_max_chars:
        return False
    signals = shell_signals(html)
    return signals.empty_mount or signals.script_ratio > config.js_shell_script_ratio
