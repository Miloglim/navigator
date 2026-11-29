"""Diagnose quality alerts and replay only failures with a safe technical recovery path."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


SAFE_REPLAY_TYPES = {
    'agent_timeout', 'provider_throttled', 'technical_failure', 'execution_stall',
}
FORBIDDEN_ACTIONS = ['auto_approve', 'edit_price', 'guess_business_value', 'rewrite_master_data']


def _json_object(text):
    raw = str(text or '').strip()
    if raw.startswith('```'):
        lines = raw.splitlines()
        if len(lines) >= 3:
            raw = '\n'.join(lines[1:-1]).strip()
    start, end = raw.find('{'), raw.rfind('}')
    if start < 0 or end <= start:
        raise ValueError('诊断结果不是 JSON 对象')
    value = json.loads(raw[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError('诊断结果必须是 JSON 对象')
    return value


def build_packet(store, runtime, issue):
    detail = store.detail(issue['run_id'], include_events=False)
    source = detail.get('source') or {}
    artifact_dir = Path(runtime) / 'artifacts' / issue['run_id']
    tasks = []
    for task in detail.get('tasks') or []:
        result = task.get('result')
        if not isinstance(result, (dict, list)):
            result = {'type': type(result).__name__, 'preview': str(result or '')[:300]}
        tasks.append({
            'stage': task.get('stage'), 'status': task.get('status'),
            'attempt': task.get('attempt'), 'failure_kind': task.get('failure_kind'),
            'error': str(task.get('error') or '')[:800], 'result': result,
        })
    return {
        'issue_id': issue['id'], 'run_id': issue['run_id'], 'stage': issue.get('stage'),
        'type': issue.get('type'), 'severity': issue.get('severity'),
        'category': issue.get('category'), 'reason': issue.get('reason'),
        'group_name': issue.get('group_name'), 'message_id': issue.get('message_id'),
        'attempts': issue.get('attempts'),
        'run_status': detail.get('status'),
        'source': {
            'text': str(source.get('text') or '')[:4000],
            'sender': source.get('sender'), 'message_time': source.get('message_time'),
            'group': source.get('group') or {},
        },
        'tasks': tasks,
        'artifacts': {
            'path': str(artifact_dir),
            'exists': artifact_dir.is_dir(),
            'files': sorted(path.name for path in artifact_dir.iterdir())[:100] if artifact_dir.is_dir() else [],
        },
        'allowed_actions': ['diagnose', 'propose_fix', 'safe_technical_replay'],
        'forbidden_actions': FORBIDDEN_ACTIONS,
    }


def diagnose(runtime, packet, settings):
    folder = Path(runtime) / 'issues' / packet['issue_id']
    folder.mkdir(parents=True, exist_ok=True)
    output_path = folder / 'result.json'
    prompt = (
        '你是运价解析链的告警分析员。只做诊断，不改文件、不改主数据、不放行运价。\n'
        '只根据下面工单判断，不得猜测价格、港口、日期或船司。\n'
        + json.dumps(packet, ensure_ascii=False)
        + '\n只输出 JSON：{"diagnosis":"一句话根因","category":"technical|master_data|rule|business",'
          '"confidence":0-1,"auto_fixable":true|false,"proposed_actions":["..."],'
          '"files":["..."],"replay_plan":["..."],"risks":["..."]}。'
    )
    command = [settings['codex_exe'], 'exec', '--ephemeral', '--sandbox', 'read-only',
               '--skip-git-repo-check', '-C', str(folder), '-m', settings['model'],
               '-o', str(output_path), '-']
    options = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    process = subprocess.run(command, input=prompt, text=True, encoding='utf-8', errors='replace',
                             capture_output=True, timeout=600, check=False, **options)
    raw = output_path.read_text(encoding='utf-8', errors='replace').strip() if output_path.is_file() else ''
    if not raw:
        raw = process.stdout
    if process.returncode and not raw:
        raise RuntimeError('Codex 诊断失败: ' + (process.stderr or '')[:500])
    result = _json_object(raw)
    if not result.get('diagnosis'):
        raise ValueError('诊断结果缺少 diagnosis')
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def _matches(issue, diagnosis):
    if diagnosis.get('auto_fixable') is not True:
        return False
    return issue.get('type') in SAFE_REPLAY_TYPES and diagnosis.get('category') == 'technical'


def process_one(store, runtime, settings, invoke=False, dry_run=False, replay=True, issue_id=None):
    issue = store.claim_issue('issue-worker', issue_id=issue_id)
    if not issue:
        return {'claimed': False}
    folder = Path(runtime) / 'issues' / issue['id']
    folder.mkdir(parents=True, exist_ok=True)
    packet = build_packet(store, runtime, issue)
    packet_path = folder / 'packet.json'
    packet_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding='utf-8')
    if dry_run:
        return {'claimed': True, 'issue': store.update_issue(
            issue['id'], 'OPEN', resolution='dry-run packet', actor='issue-worker',
            detail='packet generated (dry-run)', packet_path=str(packet_path))}

    try:
        if invoke:
            if not settings.get('codex_exe'):
                raise ValueError('Codex CLI 未配置')
            diagnosis = diagnose(runtime, packet, settings)
        else:
            diagnosis = {
                'diagnosis': '未调用诊断模型；仅按安全技术回放白名单判断',
                'category': 'technical' if issue.get('type') in SAFE_REPLAY_TYPES else 'business',
                'auto_fixable': issue.get('type') in SAFE_REPLAY_TYPES,
                'proposed_actions': ['safe_technical_replay'] if issue.get('type') in SAFE_REPLAY_TYPES else [],
                'replay_plan': [], 'risks': [],
            }
        diagnosed = store.update_issue(
            issue['id'], 'DIAGNOSED', resolution=json.dumps(diagnosis, ensure_ascii=False)[:3000],
            actor='issue-worker', detail=str(diagnosis.get('diagnosis') or '')[:1000],
            packet_path=str(packet_path))
        if not replay:
            return {'claimed': True, 'issue': diagnosed}
        if not _matches(issue, diagnosis):
            return {'claimed': True, 'issue': store.update_issue(
                issue['id'], 'ESCALATED',
                resolution='需要业务或代码判断，禁止自动猜价格、港口或日期',
                actor='issue-worker', detail='unsafe auto-fix rejected')}

        replay_count = store.replay_issue(issue['run_id'], issue['stage'])
        if replay_count <= 0:
            raise ValueError('当前轮次没有可安全重跑的失败阶段')
        return {'claimed': True, 'issue': store.update_issue(
            issue['id'], 'REPLAYING', resolution=str(diagnosis.get('diagnosis') or '技术问题安全回放')[:1000],
            actor='issue-worker', detail='safe technical replay queued')}
    except Exception as exc:
        return {'claimed': True, 'issue': store.update_issue(
            issue['id'], 'ESCALATED', resolution=str(exc)[:1000],
            actor='issue-worker', detail='diagnosis or replay failed')}


def reconcile(store, quality_state=None):
    alerts = (quality_state or store.quality_state()).get('quality_alerts') or []
    return store.reconcile_replaying_issues(alerts)
