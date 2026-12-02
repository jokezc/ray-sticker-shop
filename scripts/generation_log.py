"""One append-only, human-readable actual generation log per project/album."""
import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.Lock()

def fingerprint(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

def append(directory, data):
    p = Path(directory)
    p.mkdir(parents=True, exist_ok=True)
    for k in ('prompt', 'tool', 'status'):
        if not isinstance(data.get(k), str) or not data[k].strip():
            raise ValueError('缺少实际记录字段：' + k)
    if data['status'] not in ('succeeded', 'failed'):
        raise ValueError('status必须为succeeded或failed')
    outputs = data.get('outputs', [])
    if data['status'] == 'succeeded' and not outputs:
        raise ValueError('成功记录必须提供实际输出路径')
    for f in outputs:
        if data['status'] == 'succeeded' and not Path(f).is_file():
            raise ValueError('输出文件不存在：' + str(f))
    record = dict(data)
    record.update(id=uuid.uuid4().hex, recorded_at=datetime.now(timezone.utc).isoformat())
    record['model'] = data.get('model') or '工具未返回'
    record['references'] = [{'path': str(Path(f).resolve()), 'sha256': fingerprint(f)} for f in data.get('references', [])]
    record['outputs'] = [{'path': str(Path(f).resolve()), 'sha256': fingerprint(f)} for f in outputs]
    block = '\n## ' + record['id'] + '\n\n```json\n' + json.dumps(record, ensure_ascii=False, indent=2) + '\n```\n'
    with _lock:
        log = p / '生图记录.md'
        if not log.exists():
            log.write_text('# 实际生图记录\n\n按实际调用追加；不是提示词计划。记录时间不等于生成时间，历史缺失不补造。\n', encoding='utf-8')
        with log.open('a', encoding='utf-8') as f:
            f.write(block)
    return record['id']
