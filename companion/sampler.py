"""Create a short, install-free sampler from the verified gallery."""
import io
import wave
import zipfile

from gallery import metadata

ROLES = ('Innkeeper','Apprentice','Old soldier','Orchard keeper','Scout','Tracker',
         'Smith','Widow','Miner','Healer','Rider','Cook')


def sample(z, output):
    index = {item['role']:item['file'] for item in metadata()}
    with wave.open(output,'wb') as out:
        out.setparams((1,2,24000,0,'NONE',''))
        for role in ROLES:
            with wave.open(io.BytesIO(z.read(index[role])),'rb') as src:
                assert (src.getnchannels(),src.getsampwidth(),src.getframerate())==(1,2,24000)
                print(role,index[role],round(src.getnframes()/24000,2))
                out.writeframes(src.readframes(src.getnframes()))
                out.writeframes(bytes(2*9600))
        print('Sampler duration',round(out.getnframes()/24000,2))


if __name__=='__main__':
    with zipfile.ZipFile('LOTROVoice-Listening-Room.zip') as z:
        sample(z,'LOTROVoice-12-scenes.wav')
