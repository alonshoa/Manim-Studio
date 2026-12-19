"""Speech and assembly services for approved stage-9 scene renders."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import numpy as np

BASE=Path(__file__).resolve().parents[1]/'output/pilots/binary-search-java-stage9'
ROOT=BASE/'project'
AUDIO=ROOT/'deliverables/narration'
VOICE='he-IL-AvriNeural'

# Spoken adaptation of the approved caption/storyboard; timings are chapter-local.
PLAN={
 'search_motivation':(20,[
 (0,4,'מחפשים את שלושים ושמונה במערך המסודר הזה.'),
 (4,8,'אפשר לבדוק תא אחר תא.'),
 (8,13,'איזו בדיקה יכולה ללמד אותנו על תאים רבים?'),
 (13,20,'שלושים ושמונה גדול משלושים ואחת. מה ידוע על התאים שמשמאל?')]),
 'safe_elimination':(35,[
 (0,7,'אילו תאים אפשר לפסול? האם גם את האמצע?'),
 (7,12,'כל הערכים עד האמצע קטנים מהמפתח שלושים ושמונה.'),
 (12,17,'האמצע כבר נבדק. מוציאים אותו ומתקדמים.'),
 (17,22,'אם קיימת התאמה, לפחות אחת נשארת בתחום, כולל הקצוות.'),
 (22,27,'מחוץ לתחום כבר נשללה התאמה.'),
 (27,31,'ואם ערך האמצע גדול מהמפתח?'),
 (31,35,'פוסלים אותו ואת כל מה שמימינו.')]),
 'successful_trace':(35,[
 (0,6,"מחשבים אמצע בתחום שנותר. בג'אווה זו חלוקת שלמים."),
 (6,11,'מהו האמצע, ומה יהיה התחום הבא?'),
 (11,18,'האמצע באינדקס שמונה. ערכו חמישים וארבע, ולכן הגבול הימני נעשה שבע.'),
 (18,23,'מהו האמצע בין שש לשבע בחלוקת שלמים?'),
 (23,29,'נמצאה התאמה באינדקס שש.'),
 (29,35,'מחזירים את האינדקס שש, ולא את הערך שבתא.')]),
 'absence_and_java':(85,[
 (0,4,'קטן מארבעים. ממשיכים מימין.'),
 (4,8,'גדול מארבעים. ממשיכים משמאל.'),
 (8,12,'נשאר רק אינדקס שבע.'),
 (12,17,'נותר תא יחיד. האם כבר עוצרים?'),
 (17,22,'עדיין בודקים אותו. ארבעים וחמש אינו ארבעים.'),
 (22,26,'תחום ריק מחזיר מינוס אחת.'),
 (26,30,'ממשיכים לבדוק כל עוד התחום אינו ריק.'),
 (30,34,'מתחילים בכל המערך.'),
 (34,38,'כל עוד נשאר תחום, מחשבים אמצע.'),
 (38,42,'בשוויון מחזירים אינדקס.'),
 (42,46,'מוציאים אמצע שכבר נבדק.'),
 (46,53,'במערך החדש, חפשו תשע ושבע. מהם האמצעים והתוצאות?'),
 (53,58,'בחיפוש תשע, מוחזר אינדקס אחת.'),
 (58,63,'בחיפוש שבע, התחום מתרוקן ומוחזר כישלון.'),
 (63,68,'מה יקרה במערך ריק?'),
 (68,73,'כבר בהתחלה אין תחום. הלולאה אינה מתחילה.'),
 (73,75,'ראשון?'),
 (75,79,'לאו דווקא הראשון.'),
 (79,85,'אותו תחום מועמדים מסביר הצלחה, כישלון וקלט ריק.')]),
 'cost_and_transfer':(60,[
 (0,6,'כל השוואה לא שווה משאירה בערך חצי מהאפשרויות.'),
 (6,12,'סופרים הקטנות: עלות לוגריתמית, לעומת עלות ליניארית במקרה הגרוע.'),
 (12,17,'כיצד משתנה העבודה כשמכפילים את גודל המערך?'),
 (17,23,'בבינארי, בקירוב עוד צעד. בסדרתי, בקירוב פי שניים.'),
 (23,30,'באיזה מערך הפסילה בטוחה? היכן נפספס את עשר? הציעו חיפוש אמין.'),
 (30,35,'במערך המסודר, האמצע הוא התא המבוקש.'),
 (35,41,'במערך השני, ההשוואה לעשרים ושתיים פוסלת בטעות את עשר שמימין.'),
 (41,47,'בחיפוש יחיד במערך שאינו מסודר, חיפוש סדרתי הוא פתרון אמין.'),
 (47,53,'למיון יש עלות. חיפוש לוגריתמי מניח סדר קיים.'),
 (53,60,'הסדר מצדיק את הפסילה. התחום שומר את האפשרויות עד למציאה או לריקון.')])}


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def file_hash(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(args):
    result=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if result.returncode:raise RuntimeError(result.stderr[-5000:])
    return result.stdout
def duration(path):
    return float(json.loads(run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(path)]))['format']['duration'])


async def speech():
    import edge_tts
    AUDIO.mkdir(parents=True,exist_ok=True)
    semaphore=asyncio.Semaphore(3)
    manifest=[]
    async def create(scene,index,start,end,text):
        key=hashlib.sha256((VOICE+'|-5%|'+text).encode()).hexdigest()[:12]
        path=AUDIO/f'{scene}-{index:02}-{key}.mp3'
        async with semaphore:
            if not path.exists() or path.stat().st_size==0:
                await edge_tts.Communicate(text,VOICE,rate='-5%').save(str(path))
            seconds=duration(path)
            item={'scene_id':scene,'index':index,'start':start,'end':end,'text':text,
                  'audio':str(path),'duration':seconds,'required_tempo':max(1,seconds/(end-start-.35)),
                  'sha256':file_hash(path)}
            manifest.append(item)
            print(json.dumps({'speech':scene,'segment':index,'seconds':seconds,'tempo':round(item['required_tempo'],3)}),flush=True)
    await asyncio.gather(*(create(scene,i,start,end,text) for scene,(_,rows) in PLAN.items()
                           for i,(start,end,text) in enumerate(rows,1)))
    manifest.sort(key=lambda r:(list(PLAN).index(r['scene_id']),r['index']))
    write(AUDIO/'speech-manifest.json',{'voice':VOICE,'rate':'-5%','segments':manifest,
        'speech_listened_to':False,'note':'Audio input is unavailable to this assistant; codec, duration and text are checked.'})
    print(json.dumps({'segments':len(manifest),'needs_timing_review':[r for r in manifest if r['required_tempo']>1.3]},ensure_ascii=False))


def stamp(value):
    ms=round(value*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'


def assemble(build_dir):
    pilot=read(BASE/'pilot.json')
    state=read(Path(pilot['store'])/'workflows'/pilot['workflow_id']/'state.json')
    assert state['stages']['production']['status']=='APPROVED'
    expected={r['scene_id']:r for record in state['registrations'].values() for r in record['registrations']}
    build=read(build_dir/'manifest.json')
    assert build['status']=='success'
    speech=read(AUDIO/'speech-manifest.json')['segments']
    out=ROOT/'deliverables';out.mkdir(exist_ok=True)
    rate=48000
    chapters=[];subtitles=[];total=0
    for item in build['scene_builds']:
        scene=item['target'].split('/')[-1]
        chapter_root=build_dir.parent/item['path']
        artifacts=read(chapter_root/'artifacts.json')['artifacts']
        candidates=[chapter_root/a['path'] for a in artifacts if a['kind']=='video'
                    and Path(a['path']).stem==expected[scene]['class_name'] and 'partial_movie_files' not in a['path']]
        assert len(candidates)==1,(scene,candidates)
        video=candidates[0];seconds=duration(video)
        scale=seconds/PLAN[scene][0]
        assert .97<=scale<=1.08,(scene,'render timing differs from approved storyboard',seconds)
        mix=np.zeros(round(seconds*rate),dtype=np.float32)
        for segment in (r for r in speech if r['scene_id']==scene):
            assert file_hash(segment['audio'])==segment['sha256']
            start=segment['start']*scale+.12
            available=(segment['end']-segment['start'])*scale-.35
            tempo=max(1,segment['duration']/available)
            assert tempo<=1.3,(scene,segment['index'],'shorten speech before assembly',tempo)
            raw=AUDIO/f'{scene}-{segment["index"]:02}.pcm'
            run(['ffmpeg','-v','error','-y','-i',segment['audio'],'-af',f'atempo={tempo:.6f}',
                 '-ar',str(rate),'-ac','1','-f','s16le',str(raw)])
            samples=np.frombuffer(raw.read_bytes(),dtype='<i2').astype(np.float32)
            pos=round(start*rate)
            assert pos+len(samples)<=len(mix),(scene,segment['index'],'speech exceeds chapter')
            mix[pos:pos+len(samples)]+=samples
            subtitles.append((total+start,total+start+len(samples)/rate,segment['text']))
        wav=out/f'{scene}.wav'
        with wave.open(str(wav),'wb') as wavefile:
            wavefile.setnchannels(1);wavefile.setsampwidth(2);wavefile.setframerate(rate)
            wavefile.writeframes(np.clip(mix,-32767,32767).astype('<i2').tobytes())
        chapter=out/f'{scene}-narrated.mp4'
        run(['ffmpeg','-v','error','-y','-i',str(video),'-i',str(wav),'-map','0:v:0','-map','1:a:0',
             '-c:v','copy','-c:a','aac','-b:a','128k','-t',str(seconds),'-movflags','+faststart',str(chapter)])
        chapters.append({'scene_id':scene,'source_video':str(video),'source_sha256':file_hash(video),
            'source_python_sha256':file_hash(ROOT/expected[scene]['source_path']),
            'start':total,'duration':seconds,'output':str(chapter),'sha256':file_hash(chapter)})
        total+=seconds
    concat=out/'concat.txt'
    concat.write_text(''.join("file '"+str(Path(c['output']).resolve()).replace('\\','/')+"'\n" for c in chapters),encoding='utf-8')
    metadata=out/'chapters.ffmeta'
    metadata.write_text(';FFMETADATA1\n'+''.join('[CHAPTER]\nTIMEBASE=1/1000\nSTART='+str(round(c['start']*1000))+
        '\nEND='+str(round((c['start']+c['duration'])*1000))+'\ntitle='+c['scene_id']+'\n' for c in chapters),encoding='utf-8')
    movie=out/'binary-search-java-first-draft.mp4'
    run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-i',str(metadata),
         '-map_metadata','1','-map_chapters','1','-c','copy','-movflags','+faststart',str(movie)])
    (out/'he-narration.srt').write_text('\n\n'.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{text}'
        for i,(a,b,text) in enumerate(subtitles,1))+'\n',encoding='utf-8')
    write(out/'assembly-receipt.json',{'workflow_id':pilot['workflow_id'],'edition_id':state['current_edition'],
        'build_id':build['build_id'],'build_manifest_sha256':file_hash(build_dir/'manifest.json'),
        'chapters':chapters,'movie':str(movie),'sha256':file_hash(movie),'duration':duration(movie),
        'voice':VOICE,'subtitle_segments':len(subtitles),'audio_listened_to':False})
    assert all(file_hash(c['source_video'])==c['source_sha256'] for c in chapters)
    print(json.dumps({'movie':str(movie),'seconds':duration(movie),'chapters':len(chapters),'sha256':file_hash(movie)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['tts','assemble'])
    parser.add_argument('--build-dir',type=Path)
    args=parser.parse_args()
    if args.action=='tts':asyncio.run(speech())
    else:
        if args.build_dir is None:parser.error('assemble requires the exact approved delivery build directory')
        assemble(args.build_dir.resolve())
