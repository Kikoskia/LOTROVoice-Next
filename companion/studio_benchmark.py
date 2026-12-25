"""Developer audition and latency benchmark. Synthetic lines only."""
import json
import sys
import time
import wave
from pathlib import Path
from direction import plan

LINE = 'I thought I had lost you.'
SCENES = [
    ('Ryan','Human',m,LINE) for m in ('Natural','Relieved','Angry','Hushed','Sorrowful','Joyful')
] + [
    ('Aiden','Ranger','Hushed','Stay close. Something is moving in the trees.'),
    ('Serena','Elf','Sorrowful','I remember the orchard before the winter came.'),
    ('Uncle_Fu','Dwarf','Resolute','Stone remembers every blow. So do I.'),
    ('Vivian','Hobbit','Joyful','You found my little dog! Come here, you terrible rascal!'),
    ('Dylan','Rider','Urgent','Ride for the bridge! We have to warn them!'),
    ('Sohee','Human','Afraid','Did you hear that? I thought we were alone.'),
    ('Eric','Wizard','Ominous','Some doors are sealed for a very good reason.'),
    ('Ono_Anna','Hobbit','Warm','Come and sit by the fire. There is plenty to go around.'),
    ('Aiden','Orc','Angry','You let them escape! Find them!'),
    ('Ryan','Elf','Curious','Why would a star vanish from the sky?'),
]


def main(model, dest):
    from acting_worker import Actor
    dest.mkdir(exist_ok=True,parents=True)
    t = time.perf_counter()
    actor = Actor(model)
    print('Loaded in',round(time.perf_counter()-t,2),sorted(actor.speakers),flush=True)
    for idx,(name,role,mode,text) in enumerate(SCENES):
        filename = dest/f'{idx:02d}-{name}-{mode}.wav'
        spec = dict(actor=name,role=role,mode=mode)
        job, = list(plan(text,spec,1.,'Balanced',1.))
        if filename.is_file():
            continue
        try:
            stats = actor.render(job,filename)
            print(filename.name,json.dumps(stats),flush=True)
        except ValueError as exc:
            print(filename.name,exc,flush=True)


def combine(dest):
    with wave.open(str(dest/'Studio.wav'),'wb') as out:
        out.setparams((1,2,24000,0,'NONE',''))
        for idx,(name,role,mode,text) in enumerate(SCENES):
            with wave.open(str(dest/f'{idx:02d}-{name}-{mode}.wav')) as src:
                out.writeframes(src.readframes(src.getnframes()))
                out.writeframes(bytes(24000))


if __name__=='__main__':
    destination = Path(sys.argv[2])
    main(Path(sys.argv[1]),destination)
    combine(destination)
