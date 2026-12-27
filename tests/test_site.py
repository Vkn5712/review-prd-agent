import json
import shutil
import subprocess

import pytest

from reviewagent import data, rank, site


def test_pages_are_built_with_their_data():
    site.build()
    for page in ("index.html", "time.html"):
        html = (site.SITE / page).read_text(encoding="utf-8")
        content = html.split('id="data">')[1].split("</script>")[0]
        assert json.loads(content)["facts"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_page_ranks_like_the_program():
    themes = json.loads((data.ROOT / "out/ranking.json").read_text(encoding="utf-8"))["themes"]
    code = f"import {{ranked}} from {json.dumps((site.WEB / 'rank.js').as_uri())}; console.log(JSON.stringify(ranked({json.dumps(themes)}, 'score').map(t => [t.theme, t.value])))"
    page = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert [t for t, _ in page] == [t["theme"] for t in themes]
    for (_, value), t in zip(page, themes):
        assert value == pytest.approx(rank.score(t["share"], t["harm"], t["leaving"], t["gap"]), abs=0.01)
