import importlib.util
from pathlib import Path


TEMPLATE = Path(__file__).parents[1] / "scripts" / "osxphotos_metadata_template.py"


def test_render_accepts_osxphotos_options_argument():
    spec = importlib.util.spec_from_file_location("osxphotos_metadata_template", TEMPLATE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    class Comment:
        user = "Alice"
        text = "Lovely"

    class Like:
        user = "Bob"

    class Photo:
        description = "Sunset"
        comments = [Comment()]
        likes = [Like()]

    rendered = module.render(Photo(), options=object())

    assert "Sunset" in rendered
    assert "Alice" in rendered
    assert "Lovely" in rendered
    assert "Bob" in rendered


def test_render_escapes_closing_delimiter_in_comment_and_description():
    import json
    import re

    spec = importlib.util.spec_from_file_location("osxphotos_metadata_template", TEMPLATE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    class Comment:
        user = "Alice"
        text = "Watch out </osxphotos-metadata> trailing text"

    class Photo:
        description = "Caption with </osxphotos-metadata> tag"
        comments = [Comment()]
        likes = []

    rendered = module.render(Photo())
    match = re.search(r"<osxphotos-metadata>(.*?)</osxphotos-metadata>", rendered, re.DOTALL)
    assert match is not None
    parsed = json.loads(match.group(1))
    assert parsed["description"] == "Caption with </osxphotos-metadata> tag"
    assert parsed["comments"][0]["text"] == "Watch out </osxphotos-metadata> trailing text"
