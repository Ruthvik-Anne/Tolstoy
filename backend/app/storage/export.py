from __future__ import annotations

import html
import io
import json
import zipfile

from app.storage.fs_store import NovelFileStore


def export_markdown(store: NovelFileStore) -> str:
    meta = store.load_metadata()
    sb = store.load_storyboard()
    parts = [f"# {meta.title}", ""]
    if meta.subtitle:
        parts.extend([f"*{meta.subtitle}*", ""])
    if meta.author:
        parts.extend([f"**Author:** {meta.author}", ""])
    if meta.premise:
        parts.extend([meta.premise, ""])
    parts.append("---\n")
    for ch in sorted(sb.chapters, key=lambda c: c.number):
        prose = store.load_chapter_prose(ch.id).strip()
        parts.append(f"## Chapter {ch.number}: {ch.title}\n")
        parts.append(prose if prose else "*[No prose drafted yet.]*")
        parts.append("\n---\n")
    return "\n".join(parts)


def export_txt(store: NovelFileStore) -> str:
    meta = store.load_metadata()
    sb = store.load_storyboard()
    lines = [meta.title.upper(), "=" * max(12, len(meta.title)), ""]
    if meta.author:
        lines.extend([f"By {meta.author}", ""])
    for ch in sorted(sb.chapters, key=lambda c: c.number):
        prose = store.load_chapter_prose(ch.id).strip()
        lines.extend(["", f"CHAPTER {ch.number}: {ch.title}", "-" * 40, "", prose or "[Draft pending]"])
    return "\n".join(lines)


def export_json_bundle(store: NovelFileStore) -> str:
    sb = store.load_storyboard()
    bundle = {
        "metadata": store.load_metadata().model_dump(mode="json"),
        "storyboard": sb.model_dump(mode="json"),
        "chapters_prose": {ch.id: store.load_chapter_prose(ch.id) for ch in sb.chapters},
        "characters": [c.model_dump(mode="json") for c in store.load_characters()],
        "npc_groups": [g.model_dump(mode="json") for g in store.load_npc_groups()],
        "progress_deltas": [d.model_dump(mode="json") for d in store.load_progress_deltas()],
        "power_systems": [s.model_dump(mode="json") for s in store.load_power_systems()],
        "world": store.load_world().model_dump(mode="json"),
        "plot": store.load_plot().model_dump(mode="json"),
        "timeline": store.load_timeline().model_dump(mode="json"),
        "regression_tests": [t.model_dump(mode="json") for t in store.load_regression_tests()],
        "style_sheet": store.load_style_sheet().model_dump(mode="json"),
        "release": store.load_release_config().model_dump(mode="json"),
        "notes": [n.model_dump(mode="json") for n in store.load_notes()],
        "review_pins": [p.model_dump(mode="json") for p in store.load_review_pins()],
        "dpo_pairs": [p.model_dump(mode="json") for p in store.load_dpo_pairs()],
    }
    return json.dumps(bundle, indent=2, ensure_ascii=False)


def export_html(store: NovelFileStore) -> str:
    meta = store.load_metadata()
    sb = store.load_storyboard()
    chapter_blocks: list[str] = []
    for ch in sorted(sb.chapters, key=lambda c: c.number):
        prose = store.load_chapter_prose(ch.id).strip()
        paras = "".join(f"<p>{html.escape(p.strip())}</p>" for p in prose.split("\n\n") if p.strip())
        chapter_blocks.append(
            f"<section><h2>Chapter {ch.number}: {html.escape(ch.title)}</h2>{paras or '<p><em>[Draft pending]</em></p>'}</section>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(meta.title)}</title>
<style>
  body {{ font-family: Georgia, serif; max-width: 720px; margin: 2rem auto; padding: 0 1.25rem; line-height: 1.7; color: #1c1917; }}
  h1 {{ font-size: 2.2rem; margin-bottom: 0.25rem; }}
  .meta {{ color: #57534e; margin-bottom: 2rem; }}
  section {{ margin-top: 2.5rem; border-top: 1px solid #e7e5e4; padding-top: 1.5rem; }}
  p {{ margin: 0.9rem 0; }}
</style>
</head>
<body>
  <h1>{html.escape(meta.title)}</h1>
  <p class="meta">By {html.escape(meta.author)} · {html.escape(meta.genre)}</p>
  {''.join(chapter_blocks)}
</body>
</html>"""


def export_epub_bytes(store: NovelFileStore) -> bytes:
    """Produces a clean, standards-compliant EPUB 3 archive using only stdlib zipfile."""
    meta = store.load_metadata()
    sb = store.load_storyboard()
    chapters = sorted(sb.chapters, key=lambda c: c.number)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # mimetype must be stored uncompressed first
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
            "</container>",
        )
        manifest_items = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>']
        spine_items: list[str] = []
        nav_links: list[str] = []

        for idx, ch in enumerate(chapters, start=1):
            fname = f"ch_{idx:04d}.xhtml"
            prose = store.load_chapter_prose(ch.id).strip()
            paras = "".join(f"<p>{html.escape(p.strip())}</p>" for p in prose.split("\n\n") if p.strip())
            xhtml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml"><head>'
                f"<title>Chapter {ch.number}: {html.escape(ch.title)}</title></head>"
                f"<body><h1>Chapter {ch.number}: {html.escape(ch.title)}</h1>{paras}</body></html>"
            )
            zf.writestr(f"OEBPS/{fname}", xhtml)
            manifest_items.append(f'<item id="ch{idx}" href="{fname}" media-type="application/xhtml+xml"/>')
            spine_items.append(f'<itemref idref="ch{idx}"/>')
            nav_links.append(f'<li><a href="{fname}">Chapter {ch.number}: {html.escape(ch.title)}</a></li>')

        nav_xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            f"<head><title>{html.escape(meta.title)}</title></head>"
            f'<body><nav epub:type="toc"><h1>Contents</h1><ol>{"".join(nav_links)}</ol></nav></body></html>'
        )
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml)

        opf = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="uid">urn:tolstoy:{meta.id}</dc:identifier>'
            f"<dc:title>{html.escape(meta.title)}</dc:title>"
            f"<dc:creator>{html.escape(meta.author)}</dc:creator>"
            "<dc:language>en</dc:language>"
            "</metadata>"
            f'<manifest>{"".join(manifest_items)}</manifest>'
            f'<spine>{"".join(spine_items)}</spine>'
            "</package>"
        )
        zf.writestr("OEBPS/content.opf", opf)
    return buf.getvalue()


def export_dpo_jsonl(store: NovelFileStore) -> str:
    pairs = store.load_dpo_pairs()
    lines = [
        json.dumps(
            {
                "prompt": p.instruction,
                "chosen": p.chosen,
                "rejected": p.rejected,
                "chapter_id": p.chapter_id,
                "created_at": p.created_at,
            },
            ensure_ascii=False,
        )
        for p in pairs
    ]
    return "\n".join(lines) + ("\n" if lines else "")
