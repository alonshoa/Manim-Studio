"""Operator commands for the authorized stage-9 pilot; real WorkflowController/runner."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

from manim_studio.agents import CodexRunner, ExecutionPolicy
from manim_studio.agents.contracts import TERMINAL
from manim_studio.agents.store import digest, write_json
from manim_studio.research import ResearchLog
from manim_studio.research_sessions import ResearchSessions
from manim_studio.workflow_v2.controller import WorkflowController

BASE=Path(__file__).resolve().parents[1]/'output/pilots/binary-search-java-stage9'
ROOT=BASE/'project'
STORE=ROOT/'.manim-studio/workflow-v2'
os.environ['PATH']=str(Path(sys.executable).parent)+os.pathsep+os.environ.get('PATH','')
os.environ['PYTHONUTF8']='1'

REQUEST='''Create a complete Hebrew first-draft educational video for Israeli high-school students studying computer science for the Java matriculation exam. Flexible mode is explicitly selected. The operator is authorized to review and approve proposals, finish the experiment and export the first draft without further questions. Use self-contained ordinary Manim Scene classes (not slides), 16:9, 3-4 minutes total, preferably 4 or 5 independent logical scenes, at least two. Develop a motivating problem, predictions before reveals, a causal explanation of why sorting permits eliminating half the range, an explicit candidate-interval invariant, a successful trace, a not-found trace and Java implementation, then a transfer question distinguishing sorted and unsorted inputs. Students know arrays, zero-based indices, loops and Java integer division.
Use the ascending array [3,8,12,17,23,31,38,45,54,63,72,89]. Successful search: key 38, bounds (0,11), mid 5 value31; (6,11), mid8 value54; (6,7), mid6 value38, return6. Not-found: key40 gives mids5,8,6,7 then lo7>hi6, return-1. This invariant uses inclusive bounds. Show Java method binarySearch(int[] a,int key): lo=0, hi=a.length-1; while(lo<=hi) { int mid=lo+(hi-lo)/2; if(a[mid]==key) return mid; if(a[mid]<key) lo=mid+1; else hi=mid-1; } return -1. Empty input must return -1. With duplicates an arbitrary matching index is acceptable; first/last occurrence is outside scope. Explain why mid is excluded after an unequal comparison. Explain halving and O(log n), with a short comparison against linear search; do not require formal proof beyond the candidate interval.
Keep the experience a paced video, with actual animation, prediction pauses and concise Hebrew explanations on screen. There is initially no narration audio available, so the video must be understandable from its animated visual explanation and Hebrew captions. Make every important thought readable for 4-7 seconds. Avoid dense text slides. Planning only in Director/Designer; Creator alone supplies source. All actual rendering, checking, collection and application are services/operator responsibilities. Do not mark visual acceptance criteria passed without actual supplied render evidence.'''

CONSTRAINTS=[
 'Hebrew narrative for high-school Java students; preserve zero-based Java indexing and conventional left-to-right array order.',
 'Flexible mode explicitly selected; do not ask setup questions whose answers are supplied in the request.',
 'Use inclusive lo/hi bounds and while (lo <= hi), mid = lo + (hi - lo) / 2, discard mid after unequal comparison, return -1 for absent and empty input.',
 'Use ordinary Scene / manim registration only; no Slide, StudioSlide or next_slide; no external assets or network in scene source.',
 'Plan at least two and at most five independent source files; target a complete 3-4 minute first-draft video, not a slideshow fragment.',
 'Use Manim public APIs and self-contained scene files; Text with DejaVu Sans for Hebrew, Consolas for Java. Do not use Tex, MathTex or Code APIs; render formulas with separate left-to-right Text.',
 'Use a dark navy background, light readable captions, cyan candidate range, amber midpoint, green found and muted discarded values. Keep Hebrew headings, Java code and array indices in separate text objects to preserve bidi direction.',
 'Avoid clipping/overlap: headings above y=2.8, visual workspace between y=-1.7 and y=2.4, a dedicated caption area below y=-2.2; keep every object inside the frame.',
 'Every scene must be self-contained and deterministic; do not mutate shared helpers or import another scene. Include readable prediction pauses and final held states.',
]


def controller():
    return WorkflowController(STORE)


def wait_for_model(c,wid):
    while True:
        live=c.store.load(wid)
        pending=[a for t in live['tasks'].values() for a in t['attempts'] if not a['consumed']]
        if not pending or not pending[0].get('run_id'):break
        if c.runner.status(pending[0]['run_id'])['status'] in TERMINAL:
            c.status(wid)
            break
        time.sleep(2)


def save_review(c,wid):
    state=c.store.load(wid)
    status=c.status(wid)
    directory=BASE/'review';directory.mkdir(parents=True,exist_ok=True)
    write_json(directory/'status.json',status)
    task=status.get('current_task')
    for saved_task in state['tasks'].values():
        for ref in saved_task['proposed']:
            artifact=c.repo(state).get(ref)
            write_json(directory/(saved_task['task_id']+'-'+artifact['kind']+'.json'),artifact)
    if task:
        for ref in task['proposed']:
            artifact=c.repo(state).get(ref)
            write_json(directory/(task['task_id']+'-'+artifact['kind']+'.json'),artifact)
            if artifact['kind']=='production_candidate':
                (directory/(task['task_id']+'.py')).write_text(artifact['payload']['source_text'],encoding='utf-8',newline='\n')
    print(json.dumps({'workflow_id':wid,'generation':state['generation'],'lifecycle':state['lifecycle'],
        'cursor':state['cursor'],'task_id':task['task_id'] if task else None,'task_state':task['state'] if task else None,
        'phase':task.get('phase') if task else None,'next_action':status.get('next_action'),
        'last_error':status.get('last_error'),'task_error':task.get('error') if task else None,
        'context_requests':task.get('context_requests') if task else None,
        'proposed_kinds':[c.repo(state).get(r)['kind'] for r in task['proposed']] if task else [],
        'attempts':sum(len(t['attempts']) for t in state['tasks'].values()),
        'research_capture':(status.get('research') or {}).get('capture')},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action')
    parser.add_argument('--data-file',type=Path)
    parser.add_argument('--task-id')
    parser.add_argument('--wait',action='store_true')
    parser.add_argument('--start-id',default='pilot-start')
    parser.add_argument('--model',help='Explicit model for init; existing workflows keep their stored policy')
    args=parser.parse_args()
    if args.action=='init':
        if not args.model:parser.error('init requires an explicit --model')
        ROOT.mkdir(parents=True,exist_ok=True)
        (ROOT/'manim.cfg').write_text('[CLI]\npixel_width = 1280\npixel_height = 720\nframe_rate = 30\nbackground_color = #0b1224\n',encoding='utf-8')
        project={'name':'Binary search in Java — high-school video pilot','language':'he','format':'manim',
            'root':str(ROOT),'catalog_path':'catalog/scenes.yaml','mode':'flexible','request':REQUEST,
            'constraints':CONSTRAINTS,'targets':[],'project_kind':'educational','didactic_scope':'lesson',
            'registration_policy':{'deck_id':'binary-search-java','source_directory':'scenes','allow_new_scenes':True}}
        write_json(BASE/'project-request.json',project)
        c=controller()
        result=c.start(project,model=args.model,reasoning='medium',command_id=args.start_id,contract_set='specialization-v1')
        log=ResearchLog(ROOT);log.configure(True,managed=True)
        sessions=ResearchSessions(ROOT)
        prior=BASE/'pilot.json'
        if prior.exists():
            pilot=json.loads(prior.read_text(encoding='utf-8'))
            session=sessions.get(pilot['session_id'])
            if pilot['workflow_id']!=result['workflow_id']:
                write_json(BASE/('prior-'+pilot['workflow_id']+'.json'),pilot)
        else:
            session=sessions.dispatch('create',{'request_id':'binary-search-java-s9','title':'Stage 9 — binary search Java',
                'topic':'Real specialization pilot, Flexible, Hebrew, high-school Java'})
        pilot={'workflow_id':result['workflow_id'],'session_id':session['session_id'],'project_root':str(ROOT),
            'store':str(STORE),'model':args.model,'mode':'flexible','invocation_budget':16,
            'operator_capture':'unverified: no current-conversation hook source; explicitly disclosed',
            'user_authorization':'User requested Flexible pilot, no further questions, full first-draft video, finish and ZIP exports.'}
        write_json(prior,pilot)
        state=c.store.load(result['workflow_id'])
        if not state['research'].get('binding'):
            c.command(result['workflow_id'],'research-bind',command_id='research-bind',expected_generation=state['generation'],
                session_id=session['session_id'],session_revision=session['revision'],consent=True,required=False,
                experiment={'stage':9,'topic':'binary search','mode':'flexible','operator_capture':'unverified','max_invocations':16})
        print(json.dumps(pilot,ensure_ascii=False))
        return
    pilot=json.loads((BASE/'pilot.json').read_text(encoding='utf-8'))
    c=controller();wid=pilot['workflow_id']
    state=c.store.load(wid)
    if args.action=='probe':
        r=c.runner.probe(ExecutionPolicy(**state['policy']))
        print(json.dumps({k:r[k] for k in ['version','auth','policy_verification','filesystem_isolation']},ensure_ascii=False));return
    if args.action=='produce':
        for _ in range(2):
            live=c.store.load(wid)
            if sum(len(t['attempts']) for t in live['tasks'].values())>=pilot['invocation_budget']:
                raise RuntimeError('Explicit invocation budget reached')
            c.command(wid,'advance',command_id='pilot-'+str(live['generation'])+'-advance',expected_generation=live['generation'])
            wait_for_model(c,wid)
            status=c.status(wid);task=status.get('current_task')
            if not task or task['state']!='WAITING_CONTEXT':break
            questions=task['context_requests']
            if not questions or any(not any(w in json.dumps(q,ensure_ascii=False).lower() for w in ('array','מערך','ערכי')) for q in questions):break
            answer='Authoritative supplied ascending array: [3,8,12,17,23,31,38,45,54,63,72,89], at zero-based indices 0 through 11 from left to right. Use exactly these values, reconstructed locally. This is factual data from the approved project request, not an upstream change.'
            live=c.store.load(wid)
            c.command(wid,'supply-context',command_id='pilot-'+str(live['generation'])+'-supply-context',
                      expected_generation=live['generation'],answers=[{'id':q['id'],'answer':answer} for q in questions])
        save_review(c,wid)
        return
    if args.action!='status':
        data=json.loads(args.data_file.read_text(encoding='utf-8')) if args.data_file else {}
        task=state['tasks'][args.task_id] if args.task_id else c.status(wid).get('current_task')
        if args.task_id:data['task_id']=args.task_id
        if args.action=='advance' and sum(len(t['attempts']) for t in state['tasks'].values())>=pilot['invocation_budget']:
            raise RuntimeError('Explicit invocation budget reached; inspect before extending')
        if args.action=='approve':
            data['refs']=task['proposed']
            if task.get('production'):data['preview_hash']=digest(task['production']['preview'])
        if args.action=='register-scenes':data['plan_hash']=state['registration_plan']['plan_hash']
        c.command(wid,args.action,command_id='pilot-'+str(state['generation'])+'-'+args.action,
                  expected_generation=state['generation'],**data)
        if args.wait:
            wait_for_model(c,wid)
    save_review(c,wid)


if __name__=='__main__':
    main()
