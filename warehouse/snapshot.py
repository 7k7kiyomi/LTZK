import hashlib
import json
import os
from pathlib import Path
from .normalize import TABLES


def seal_source(root, metadata):
    """Written only after every extraction cursor and transaction succeeded."""
    root = Path(root)
    files = {}
    for table in TABLES:
        data = (root/(table+'.jsonl')).read_bytes()
        files[table] = {'sha256':hashlib.sha256(data).hexdigest(),
                        'rows':sum(bool(x.strip()) for x in data.decode('utf-8').splitlines())}
    payload = dict(metadata,complete=True,files=files)
    tmp = root/'source.tmp'
    tmp.write_text(json.dumps(payload,sort_keys=True),encoding='utf-8')
    os.replace(str(tmp),str(root/'source.json'))
