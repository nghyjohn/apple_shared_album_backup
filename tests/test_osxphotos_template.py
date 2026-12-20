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
