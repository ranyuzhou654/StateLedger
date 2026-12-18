import json

import pytest

from scripts.export_trace import as_html


def test_embedded_trace_preserves_text_without_terminating_script():
    rows = [{"answer": "</script><img src=x onerror=alert(1)> ' & 中文"}]
    markup = as_html(rows, "<script>__TRACE_DATA__</script>")
    assert markup.count("</script>") == 1 and "<img" not in markup
    assert json.loads(markup.removeprefix("<script>").removesuffix("</script>")) == rows
    with pytest.raises(ValueError):
        as_html(rows, "missing payload")
