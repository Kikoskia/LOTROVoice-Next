"""Run with the Studio Python, the local model and an empty output directory."""
import json
from pathlib import Path
import sys
import time
from acting_worker import Actor
from direction import plan
from studio_benchmark import SCENES

IDENTITIES = [
    ('Ryan','Ranger','Hushed','Worn','They are close. Stay where I can see you.'),
    ('Ryan','Elf','Sorrowful','Silver','They are close. Stay where I can see you.'),
    ('Ryan','Human','Urgent','Brass','They are close. Stay where I can see you.'),
    ('Vivian','Hobbit','Warm','Sunny','You came back! I kept a place for you.'),
    ('Vivian','Human','Relieved','Velvet','You came back! I kept a place for you.'),
    ('Vivian','Elf','Sorrowful','Silver','You came back! I kept a place for you.'),
    ('Aiden','Human','Follow dialogue','Worn','Keep your voice down. They are near. Run! Get to the bridge!'),
    ('Serena','Human','Follow dialogue','Clear','I feared the worst. Thank goodness you are safe.'),
]+[('Ryan','Human','Natural',style,'There is still time to reach the river before nightfall.')
   for style in ('Worn','Silver','Brass')]+[
    ('Aiden','Ranger','Hushed','Worn','Stay out of sight. The guards have been searching the old road all morning, and there is only one way left to cross the river.'),
]


def benchmark(folder, dest):
    dest.mkdir(exist_ok=True,parents=True)
    start = time.perf_counter()
    actor = Actor(folder,True)
    print('Load',time.perf_counter()-start,flush=True)
    print('Warm up',actor.render(dict(text='Good morning.',actor='Ryan',instruction='Speak calmly.',
                                     level=1.,gap=0,seed=123,engine='Live'),None),flush=True)
    scenes = [(a,r,m,'Original',t) for a,r,m,t in SCENES]+IDENTITIES
    for idx,(name,role,mode,colour,line) in enumerate(scenes):
        record = dict(actor=name,role=role,mode=mode,colour=colour)
        for part,job in enumerate(plan(line,record,1.,'Balanced',1.)):
            target = dest/f'{idx:02d}-{part}.wav'
            packets = []
            stats = actor.render(dict(job,engine='Live'),target,packets.append)
            assert target.read_bytes()[44:]==b''.join(packets)
            print(json.dumps(dict(file=target.name,text=job['text'],mood=job['mood'],**stats)),flush=True)


if __name__=='__main__':
    benchmark(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
