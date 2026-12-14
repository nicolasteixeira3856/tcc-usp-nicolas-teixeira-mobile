"""Audit completed cold-start or memory sessions from files only; no acquisition."""
import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import statistics
import sys

from audit_assisted_0012 import (CONFIG_ROOT, ORIGINAL_APPS, ROOT, OfflineAudit,
                                 checked_config, require, sha_file, seconds_between)

CAMPAIGN = ROOT / 'artifacts/data/benchmark_runs_v2_1/assisted-20260906'
CHECKPOINT = ROOT / 'artifacts/data/refactor/0012/pause-20260906/checkpoint-01'


def csv_file(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metric', choices=['cold-start', 'memory'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit = OfflineAudit(CAMPAIGN, args.output)
    metric = args.metric
    plan = '0013' if metric == 'cold-start' else '0014'
    started = datetime.now(timezone.utc).isoformat()
    try:
        checkpoint = audit.read(CHECKPOINT / 'checkpoint_counts.json')
        inventory = audit.read(CHECKPOINT / 'sources_sha256.json')
        require(checkpoint['status'] == 'partial_checkpoint_verified', 'checkpoint_not_verified')
        campaign_path = CAMPAIGN / 'campaign.json'
        audit.source(campaign_path, inventory[campaign_path.relative_to(ROOT).as_posix()]['sha256'])
        campaign = audit.read(campaign_path)
        require(campaign['error'] == 'CampaignError:campaign_cancel_requested', 'pause_changed')
        config = checked_config(CONFIG_ROOT / (metric + '.json'), 'final')
        audit.source(CONFIG_ROOT / (metric + '.json'))
        frozen = audit.read(ROOT / config['freeze_manifest'])
        for name, digest in {**frozen['files_sha256'], **frozen['code_sha256']}.items():
            audit.source(name, digest)
        apps = audit.read(ORIGINAL_APPS)
        for app in apps['apps'].values():
            audit.source(app['path'], app['sha256'], app['bytes'])
        records = [r for r in campaign['sessions'] if r['metric'] == metric]
        require([r['session_id'] for r in records] == config['session_ids'], 'metric_calendar_changed')
        require(all(r['status'] == 'passed' for r in records), 'metric_incomplete')
        output_rows = []
        for record in records:
            require(record['config_sha256'] == sha_file(CONFIG_ROOT / (metric + '.json')), 'config_changed')
            path = audit.batch(record, config, frozen, apps)
            batch = audit.read(path)
            commands = []
            for p in sorted((path.parent / 'commands').glob('*.json')):
                if p.name[:5].isdigit():
                    commands.append((int(p.name[:5]), p.name[6:-5], p, audit.read(p)))
            for row in batch['observations']:
                selected = [(label, p, c) for i, label, p, c in commands
                            if row['command_index_start'] <= i <= row['command_index_end']]
                primary = 'am-start' if metric == 'cold-start' else 'meminfo'
                matches = [(p, c) for label, p, c in selected if label == primary]
                require(len(matches) == 1, 'ambiguous_primary_command')
                command_path, command = matches[0]
                raw = command_path.parent / command['stdout']
                value = row['metrics']['total_time_ms' if metric == 'cold-start' else 'total_pss_mb']
                item = dict(session=row['batch_id'], pair=row['pair_id'], variant=row['variant'],
                    order=row['order_in_pair'], run_id=row['run_id'], pid=row['pid'],
                    warmup=row['warmup'], included=row['included_in_final'], valid=row['valid'],
                    unit='ms' if metric == 'cold-start' else 'MB', value=value,
                    apk_sha256=row['apk_sha256'], observation_path=(path.parent / ('observation-'+row['run_id']+'.json')).relative_to(ROOT).as_posix(),
                    raw_path=raw.relative_to(ROOT).as_posix(), raw_sha256=command['stdout_sha256'],
                    pid_absent_before=True, streaming_absent=True,
                    battery_temperature_c=row['environment_before']['battery_temperature_c'],
                    thermal_status=row['environment_before']['thermal_status'])
                if metric == 'cold-start':
                    item.update(launch_state=row['metrics']['launch_state_reported'],
                                wait_time_ms_diagnostic=row['metrics']['wait_time_ms'])
                else:
                    item.update(pss_kib=row['metrics']['total_pss_kib'], pss_bytes=row['metrics']['total_pss_bytes'],
                        ready_clock_id=row['readiness']['clock_id'], ready_monotonic_us=row['readiness']['monotonic_us'],
                        visible_ids=json.dumps(row['readiness']['visible_ids']), images_decoded=True,
                        readiness_received_before_wait=True,
                        stabilization_seconds=seconds_between(row['stabilization_started_at_utc'],row['stabilization_finished_at_utc']),
                        wait_start_to_meminfo_command_seconds=seconds_between(row['stabilization_started_at_utc'], command['started_at_utc']),
                        sample_timestamp=row['memory_sample_at_utc'])
                output_rows.append(item)
            print(json.dumps({'audited_session':record['session_id'],'status':'passed'}),flush=True)
        grouped = defaultdict(dict)
        for row in output_rows:
            if row['included']:
                grouped[(row['session'],row['pair'])][row['variant']] = row
        pairs = []
        for (session,pair), values in grouped.items():
            require(set(values)=={'single_package','multi_package'},'incomplete_pair')
            single,multi=values['single_package'],values['multi_package']
            pairs.append(dict(session=session,pair=pair,single=single['value'],multi=multi['value'],
                difference_multi_minus_single=multi['value']-single['value'],unit=single['unit'],
                single_run_id=single['run_id'],multi_run_id=multi['run_id']))
        sessions=[]
        for record in records:
            selected=[p for p in pairs if p['session']==record['session_id']]
            require(len(selected)==config['observation_pairs'],'wrong_pair_count')
            sessions.append(dict(session=record['session_id'],eligible=True,retained_pairs=len(selected),
                single_mean=statistics.mean(p['single'] for p in selected),
                multi_mean=statistics.mean(p['multi'] for p in selected),
                paired_difference_mean=statistics.mean(p['difference_multi_minus_single'] for p in selected),
                unit=selected[0]['unit']))
        require(len(output_rows)==len(records)*12 and len(pairs)==len(records)*4,'wrong_totals')
        # Every inventoried acquisition file must still match the prior checkpoint.
        for name, entry in audit.sources.items():
            if name in inventory:
                require(entry == inventory[name], 'checkpoint_source_changed:'+name)
        csv_file(audit.output/'observations.csv',output_rows)
        csv_file(audit.output/'pairs.csv',pairs)
        csv_file(audit.output/'sessions.csv',sessions)
        summary={'status':'passed','plan':plan,'metric':metric,'started_at_utc':started,
            'finished_at_utc':datetime.now(timezone.utc).isoformat(),'sessions':len(records),
            'attempts':len(output_rows),'warmup_observations':sum(r['warmup'] for r in output_rows),
            'retained_observations':sum(r['included'] for r in output_rows),'retained_pairs':len(pairs),
            'invalid_observations':0,'command_records_verified':audit.command_total,
            'eligible_sessions':[r['session'] for r in sessions], 'new_acquisition':False,
            'inferential_analysis_performed':False,'inference_available_under_frozen_plan':len(sessions)>=6,
            'global_campaign_complete':False,'recollection_required':False,
            'command':[sys.executable,'-B',str(Path(__file__).resolve()),*sys.argv[1:]]}
        if metric=='memory':
            summary['stabilization_seconds_range']=[min(r['stabilization_seconds'] for r in output_rows),max(r['stabilization_seconds'] for r in output_rows)]
            summary['wait_to_meminfo_command_seconds_range']=[min(r['wait_start_to_meminfo_command_seconds'] for r in output_rows),max(r['wait_start_to_meminfo_command_seconds'] for r in output_rows)]
        audit.write('audit.json',summary)
        audit.write('findings.json',[])
        audit.source(Path(__file__))
        audit.source(ROOT/'artifacts/scripts/audit_assisted_0012.py')
        audit.write('sources_sha256.json',audit.sources)
        print(json.dumps(summary),flush=True)
        return 0
    except Exception as error:
        audit.error(audit.context,error)
        audit.write('audit_failed.json',{'errors':audit.errors,'new_acquisition':False})
        raise


if __name__=='__main__':
    sys.exit(main())
