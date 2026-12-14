"""The static request budget covers the public viewer's files only."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_forge_files_do_not_consume_api_request_budget():
    html=(ROOT/"static/bench.html").read_text()
    assets=set(re.findall(r'(?:src|href)="([^?"]+\.(?:js|css|png|json))(?=[?"])',html))
    assets.update({"verification.json","transfer.json"})
    assert len(assets)>=10
    for name,prefix in [("forgerl.conf","/demos/forgerl/"),("forgerl-domain.conf","/")]:
        conf=(ROOT/"deploy"/name).read_text()
        assert 'limit_req zone=forgerl_api burst=24 nodelay;' in conf
        assert 'limit_req zone=forgerl_assets burst=48 nodelay;' in conf
        assert 'limit_except GET { deny all; }' in conf
        pattern=re.compile(re.search(r'location ~ (\S+) \{',conf).group(1))
        for asset in assets:
            assert (ROOT/"static"/asset).is_file()
            assert pattern.fullmatch(prefix+asset)
        for endpoint in ('','api/forgebench/versions/v0.3-pilot1','api/recruiter-live/session',
                         'api/recruiter-live/runs','api/transfer.json','assets/other.js'):
            assert not pattern.search(prefix+endpoint)
