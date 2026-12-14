"""Verify physical release and restore only the explicitly authorized brightness."""
import argparse
from pathlib import Path
import socket
import sys

from benchmark_runtime import CommandRunner, write_json
from campaign_0012 import ROOT, now, read_json, sha
from collect_benchmark_v2 import Android
from session_0012 import process_alive


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--campaign', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    runner = CommandRunner(args.output / 'commands')
    android = Android(Path.home()/'AppData/Local/Android/sdk/platform-tools/adb.exe', 'XXXXXXXXXXX', runner)
    campaign = read_json(args.campaign/'campaign.json') if (args.campaign/'campaign.json').exists() else {}
    report = dict(status='checking', at_utc=now(), changes_authorized={'screen_brightness':'204'},
                  campaign_status=campaign.get('status'), owner_pid=campaign.get('owner_pid'), checks={})
    try:
        if campaign.get('owner_pid') and process_alive(campaign['owner_pid']):
            raise ValueError('coordinator_still_alive')
        if campaign.get('status') in ('running','preparing'):
            raise ValueError('coordinator_state_requires_review')
        for key, argv in {
            'device':('get-state',), 'reverse':('reverse','--list'),
            'single_pid':('shell','pidof','br.usp.tcc.singlepackage'),
            'multi_pid':('shell','pidof','br.usp.tcc.multipackage'),
            'brightness_before_restore':('shell','settings','get','system','screen_brightness'),
            'brightness_mode':('shell','settings','get','system','screen_brightness_mode'),
            'stay_on_while_plugged_in':('shell','settings','get','global','stay_on_while_plugged_in'),
        }.items():
            record, stdout, stderr = android.call(*argv, label='release-'+key, check=False)
            report['checks'][key]={'exit_code':record['exit_code'],'stdout':stdout.strip(),'stderr':stderr.strip()}
        previous=read_json(ROOT/'artifacts/data/refactor/0023/authorized-brightness-preflight/receipt.json')
        if previous.get('brightness_changed') is not True or previous.get('before')!='204' or previous.get('after')!='163':
            raise ValueError('authorized_brightness_provenance_missing')
        current=report['checks']['brightness_before_restore']['stdout']
        if current=='163':
            android.call('shell','settings','put','system','screen_brightness','204',label='restore-authorized-brightness')
        elif current!='204':
            raise ValueError('brightness_changed_externally_restore_requires_review')
        report['brightness_after_restore']=android.call('shell','settings','get','system','screen_brightness',label='verify-restored-brightness')[1].strip()
        report['brightness_restored']=report['brightness_after_restore']=='204'
        report['locks_present']={str(p.relative_to(ROOT)):p.exists() for p in [ROOT/'artifacts/data/.campaign-0012.lock',ROOT/'artifacts/data/.benchmark-v2.lock']}
        with socket.socket() as s:
            s.settimeout(1);report['host_port_8765_free']=s.connect_ex(('127.0.0.1',8765))!=0
        checks=report['checks']
        ok=(checks['device']['stdout']=='device' and checks['reverse']['stdout']==''
            and all(checks[k]['exit_code']==1 and checks[k]['stdout']=='' for k in ['single_pid','multi_pid'])
            and checks['brightness_mode']['stdout']=='0' and checks['stay_on_while_plugged_in']['stdout']=='15'
            and report['brightness_restored'] and report['host_port_8765_free'] and not any(report['locks_present'].values()))
        if not ok:raise ValueError('physical_cleanup_check_failed')
        report.update(status='passed', finished_at_utc=now(), pc_energy_or_gui_automation=False)
    except Exception as error:
        report.update(status='needs_review',error=type(error).__name__+':'+str(error),finished_at_utc=now())
    write_json(args.output/'physical_release.json',report)
    print(__import__('json').dumps(report,ensure_ascii=False))
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':
    raise SystemExit(main())
