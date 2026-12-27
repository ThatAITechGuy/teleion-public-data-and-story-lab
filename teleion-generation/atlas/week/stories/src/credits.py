from pathlib import Path as P
import sys,json,os,hashlib
sys.path.insert(0,str(P('../publish/src').resolve()))
from metadata import write
tracks={
 'lens':dict(name='One Disk',base='One-Disk',duration=40,title='Why Does a Black Hole Seem to Have Two Rings?',
 intro='A flat disk can look like an arch. Switch off the bending of light, change the angle, and follow a single ray from the far side of the disk.',
 extra='This original Three.js illustration uses ray paths around a non-rotating black hole. The straight-ray image is a geometric comparison. The side view follows a calculated light path toward a distant observer. The disk texture, glow and apparent motion are illustrative.',
 chapters=[('00:00','Where does the arch come from?'),('00:11','A disk seen with straight rays'),('00:25','Follow the light from the far side')],
 sources=[('Null-ray equation used here, Eric Bruneton, section 3.3','https://ebruneton.github.io/black_hole_shader/paper.pdf'),('Scientific context, NASA Goddard','https://svs.gsfc.nasa.gov/14576/')],
 social='Count the rings. Now turn off the lensing. A forty-second look at how gravity changes our view of one flat disk.',tags='#BlackHole #Space #ThreeJS',
 subtitles=[(.02,2.3,'[A low pulse and a glassy note]'),(2.43,4.97,'See that arch of light','above the black hole?'),(6.26,8.21,'It looks like a second ring.'),(10.64,13.14,"Let’s switch off the bending of light."),(15.02,17.62,'Now you can see the shape of the disk.'),(18.22,19.48,'It’s flat.'),(20.88,22.28,'[A gentle sweeping sound]'),(22.35,24.29,'Turn the bending back on.'),(26.01,28.23,'Some light from the far side'),(28.23,30.39,'takes a curved path to the camera.'),(30.69,32.48,'It arrives from above,'),(33.35,35.98,'so that’s where the far edge appears.'),(36.31,37.51,'One disk.'),(37.78,39.64,'Two ways to see it.')]),
 'spots':dict(name='One Thousandth',base='One-Thousandth',duration=40,title='One Thousandth Apart | Which Pattern Survives?',
 intro='Two tiny squares. Identical grids. Which patch spreads? A change from 0.059 to 0.060 in one removal rate gives the two runs sharply different endings.',
 extra='We reran a Gray–Scott system on two 256 × 256 periodic grids. The feed stays at 0.020. We used the same initial perturbation in both runs. At step 20,000, 14.04% of A and 0% of B lay below U = 0.5. These values describe this numerical experiment. The relief and color represent computed fields.',
 chapters=[('00:00','Pick a side'),('00:11','Change one rate'),('00:21','The spots spread or fade')],
 sources=[('John E. Pearson, Complex Patterns in a Simple System','https://arxiv.org/abs/patt-sol/9304003')],
 social='Two patches on identical grids. Pick one before the reveal. A change of just 0.001 in a single rate separates the two runs.',tags='#Patterns #Simulation #ThreeJS',
 subtitles=[(.38,1.71,'Pick a side.'),(1.82,5.48,'Which of these two patches','will spread across the screen?'),(5.81,8.49,'Both begin with the same tiny square,'),(8.73,10.56,'on identical grids.'),(11.64,15.15,'We changed the rate at which','one substance disappears.'),(15.29,16.3,'The difference?'),(16.33,19.75,'Zero point zero zero one.'),(21.25,22.76,'Watch the right side.'),(23,25,'Its first few spots fade away.'),(25.36,28.52,'On the left, the spots divide,'),(28.67,30.13,'and the gaps fill in.'),(30.86,32.83,'After twenty thousand steps,'),(32.88,36.77,'about fourteen percent of that grid','falls below our threshold.'),(37.03,38.2,'On the right?'),(38.55,39.71,'Zero.')]),
 'night':dict(name='Nightline',base='Nightline',duration=48,title='Nightline | A Rainy Neon Drive with Original Drift Phonk',
 intro='One copper coupe. One waterfront circuit. A tunnel of light opens onto a rain-soaked city as the second drop arrives.',
 extra='Original, fictional 3D car and environment built with Three.js. The camera cuts, dashboard lights and reflections respond to features measured in the instrumental. No footage from another video is included.',
 chapters=[('00:00','Ignition'),('00:12','Along the waterfront'),('00:24','Through the tunnel'),('00:36','Last bend')],sources=[],
 social='Rain on the tarmac, city lights on the hood and a fresh drift-phonk track. Every frame was rendered in 3D.',tags='#Phonk #CarAnimation #ThreeJS',
 subtitles=[(.2,4.61,'[Rain, a low engine and metallic bells]'),(5.44,8,'[A switch clicks. The engine rises.]'),(8.14,13.38,'[Bass and drums drop into the beat.]'),(15.01,19.24,'[Tires hiss across the wet road.]'),(24.16,28.9,'[The beat softens inside the tunnel.]'),(29,31.85,'[A train rattles overhead.]'),(32,37.61,'[Heavy bass and bright bells return.]'),(40.2,45.6,'[The engine sweeps past.]'),(46,47.94,'[The last beat trails off in rain.]')])
}
def copytext(key):
 f=tracks[key];name=f['base']
 write(P('films'),name,f)
 p=P('films')/(name+'.txt')
 if key!='night':p.write_text(p.read_text().replace('Original instrumental music and sound effects generated with OpenAI Sound. No narration.','Narration, original instrumental music and sound effects generated with OpenAI Sound.'))
 else:p.write_text(p.read_text().replace('\n\nData and research credits\n',''))
 path=P('films')/(name+'-social.txt')
 if key!='night':path.write_text(path.read_text().replace('AI-generated music and sound design','AI-generated narration, music and sound design'))
if __name__=='__main__':
 for k in tracks:copytext(k)

