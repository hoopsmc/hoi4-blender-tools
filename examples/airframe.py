"""Original single-seat scout demonstration, authored in metres."""
from math import sin,cos,pi,sqrt,tau
import numpy as np

# Airframe points use a span along X, with the nose along negative Y.
def unit(x):
    return x/np.linalg.norm(x)

def path(*p):
    return np.array(p,dtype=float)

def model():
    vertices=[]
    faces=[]
    mats=[]
    def point(v):
        vertices.append(tuple(float(x) for x in v))
        return len(vertices)-1
    def face(v,m):
        faces.append(tuple(v))
        mats.append(m)
    def loft(rows,m,closed=True,caps=True):
        table=[[point(v) for v in row] for row in rows]
        for j,(a,b) in enumerate(zip(table,table[1:])):
            assert len(a)==len(b)
            for i in range(len(a) if closed else len(a)-1):
                k=(i+1)%len(a)
                face((a[i],a[k],b[k],b[i]),m(j,i) if callable(m) else m)
        if caps:
            face(list(reversed(table[0])),m(0,0) if callable(m) else m)
            face(table[-1],m(len(table)-2,0) if callable(m) else m)
    def tube(a,b,r,m,n=10,r2=None):
        a,b=path(*a),path(*b)
        d=unit(b-a)
        u=unit(np.cross(d,(0,0,1) if abs(d[2])<0.92 else (0,1,0)))
        v=np.cross(d,u)
        loft([[p+rad*(cos(t)*u+sin(t)*v) for t in np.arange(n)*tau/n]
              for p,rad in ((a,r),(b,r if r2 is None else r2))],m)
    def line(points,r,m,n=6):
        for a,b in zip(points,points[1:]):tube(a,b,r,m,n)
    def oval(y,z,w,h,n=32):
        return [(w*sin(t),y,z+h*cos(t)) for t in np.arange(n)*tau/n]
    sections=[(-3.55,.14,.475,.485),(-3.46,.125,.516,.545),(-3.04,.10,.553,.618),
              (-2.86,.096,.568,.645),(-2.44,.095,.59,.68),(-1.85,.087,.612,.713),
              (-1.6,.085,.625,.74),(-1.14,.085,.627,.76),(-.98,.08,.622,.767),
              (-.28,.08,.611,.772),(.28,.11,.563,.729),(.57,.125,.534,.692),
              (1.42,.156,.444,.586),(1.78,.17,.415,.538),(1.9,.178,.4,.518),
              (2.37,.19,.348,.469),(2.47,.197,.34,.452),(3.45,.26,.238,.322),
              (4.38,.292,.138,.222),(4.83,.32,.102,.185),(5.06,.347,.071,.135),
              (5.24,.386,.017,.041)]
    def fuselage(j,i):
        if j==0:return 'Gold'
        if j==13 or j==15:return 'Ink'
        if j==14:return 'Ivory'
        if 10<=i<22:return 'Mist'
        return 'Blue' if j not in (2,6,10,17) else 'Blue2'
    loft([oval(*s) for s in sections],fuselage)
    # Thin panel breaks and a forward cowling rim.
    for j in (2,4,6,8,11,17,19):
        y,z,w,h=sections[j]
        loft([oval(y-.007,z,w+.003,h+.003),oval(y+.007,z,w+.003,h+.003)],'Seam',caps=False)
    loft([oval(y,.146,w,w) for y,w in [(-3.565,.478),(-3.603,.454),(-3.608,.379)]],'Ink')
    loft([oval(y,.146,w,w) for y,w in [(-4.146,.025),(-4.115,.11),(-4.05,.203),(-3.96,.28),(-3.78,.355),(-3.66,.385),(-3.635,.384)]],
         lambda j,i:'Brass' if j==0 else 'Gold')
    # Propeller blades with thickness and washout.
    for k in range(3):
        q=tau*k/3+.185
        stations=[]
        for r,w,offset,pitch in [(.29,.048,0,.72),(.47,.092,.01,.58),(.82,.14,.03,.35),
                                  (1.23,.134,.05,.21),(1.51,.092,.052,.15),(1.63,.068,.04,.13),
                                  (1.663,.03,.034,.1)]:
            row=[]
            for a in np.arange(10)*tau/10:
                lateral=offset+w*cos(a)
                row.append((sin(q)*r+cos(q)*lateral,-3.676+pitch*lateral+.021*sin(a),.146+cos(q)*r-sin(q)*lateral))
            stations.append(row)
        loft(stations,lambda j,i:'Gold' if j>=4 else 'Ink')
    # Cooling intake, vents and exhaust stubs.
    loft([oval(y,z,w,h) for y,z,w,h in [(-3.19,-.348,.35,.175),(-3.07,-.379,.378,.21),
                                            (-2.54,-.411,.356,.24),(-1.87,-.443,.242,.171),(-1.62,-.48,.1,.07)]],'Mist')
    loft([oval(-3.205,-.365,.3,.135),oval(-3.17,-.364,.301,.136)],'Ink')
    for s in (-1,1):
        for j in range(6):
            y=-3.02+j*.164
            x=s*(.516+j*.013)
            tube((x,y,.265),(x+s*.147,y+.085,.244),.064,'Exhaust',12,.054)
            tube((x+s*.149,y+.086,.244),(x+s*.155,y+.091,.243),.044,'Ink')
        for j in range(5):
            y=-1.52+j*.071
            tube((s*.611,y,-.021),(s*.621,y-.041,.187),.017,'Seam')
    # Framed canopy. Each bulkhead is an ellipse cut at its lower rail.
    glass=[(-1.36,.452,.78,.871),(-1.14,.461,.68,1.099),(-.93,.473,.66,1.303),
           (-.54,.487,.659,1.377),(-.15,.473,.67,1.371),(.22,.432,.693,1.28),
           (.61,.377,.725,1.059),(.99,.31,.752,.851)]
    def panes(st):
        y,w,base,top=st
        return [(w*sin(a),y,base+(top-base)*cos(a)) for a in np.linspace(-pi/2,pi/2,13)]
    loft([panes(st) for st in glass],lambda j,i: 'Blue2' if j==6 else 'Glass')
    for j in (0,2,4,5,6):
        line(panes(glass[j]),.022,'Rail')
    for i in (0,3,9,12):
        line([panes(st)[i] for st in glass],.019,'Rail')
    # Tapered wing and tail surfaces, with actual airfoil cross sections.
    def wing(x,tail=False):
        a=abs(x)
        if tail:
            r=a/2.1
            return 3.275+.82*r**1.5,4.822-.166*r*r,.294+.093*r,.089*(1-.5*r)
        r=a/5.68
        return -2.104+.595*r+.151*r**5,.92-.775*r-.301*r**6,-.251+.431*r,.202*(1-.635*r)
    def station(x,r,tail=False,lower=False):
        a,b,z,h=wing(x,tail)
        return (x,a+(b-a)*r,z+(1 if not lower else -.68)*h*sqrt(max(0,4*r*(1-r)))*(1.33-.85*r))
    def section(x,tail=False):
        u=[0,.022,.061,.125,.225,.347,.47,.621,.74,.812,.942,1.]
        return [station(x,r,tail) for r in u]+[station(x,r,tail,True) for r in u[-2:0:-1]]
    for s in (-1,1):
        rails=[.26,.78,1.07,1.46,1.495,1.809,1.85,2.095,2.45,3.01,3.53,4.08,4.75,5.08,5.33,5.49,5.605,5.666]
        def wing_paint(j,i):
            if j in (3,5):return 'Ink'
            if j==4:return 'Ivory'
            if j>=14:return 'Gold'
            if i>=11:return 'Mist'
            if i==0 and 8<=j<=13:return 'Gold'
            if i>=8 and j>=7:return 'Blue2'
            return 'Blue' if j not in (2,8,10) else 'Blue2'
        loft([section(s*x) for x in rails],wing_paint)
        loft([section(s*x,True) for x in (.035,.64,1.245,1.61,1.926,2.056,2.09)],lambda j,i: 'Gold' if j>=5 else 'Blue2' if i>=8 else 'Blue')
        for tx in (.8,1.06,2.46,3.53,5.08):
            line([station(s*tx,r) for r in np.linspace(.035,.98,15)],.0065,'Seam',5)
        for t in (.178,.786):
            line([station(s*x,t) for x in rails[1:-1]],.009,'Seam')
        # Original concentric markings follow the curved wing skin.
        def mark(x,y,lift):
            a,b,z,h=wing(x)
            u=(y-a)/(b-a)
            px,py,pz=station(x,u)
            return px,py,pz+lift
        for ri,ro,m in ((.002,.175,'Gold'),(.175,.325,'Ivory'),(.325,.52,'Ink'),(.52,.548,'Ivory')):
            loft([[mark(s*4.209+r*cos(t),-.839+r*sin(t),.012) for t in np.arange(48)*tau/48] for r in (ri,ro)],m,caps=False)
        # Flush inspection covers and wing lamps.
        for tx in (2.74,2.965,3.19):
            a,b,z,h=wing(tx)
            tube((s*tx,a-.022,z),(s*tx,a+.063,z),.045,'Exhaust',12)
            tube((s*tx,a-.026,z),(s*tx,a-.022,z),.033,'Ink',12)
        x,y,z=station(s*5.58,.22)
        tube((x,y,z-.025),(x,y,z+.016),.056,'Red' if s<0 else 'Lamp',14)
    # Tapering vertical tail with a rudder line and a painted cap.
    fin=[(.32,3.33,5.07,.119),(.565,3.509,5.114,.106),(.891,3.82,5.106,.094),
         (1.44,4.19,5.066,.068),(1.783,4.382,5.01,.051),(1.876,4.495,4.954,.039),
         (1.956,4.633,4.841,.018)]
    loft([[(w*sin(t),(a+b)/2-(b-a)/2*cos(t),z) for t in np.arange(24)*tau/24] for z,a,b,w in fin],
        lambda j,i:'Gold' if j>=4 else 'Blue2' if 8<=i<=16 else 'Blue')
    for s in (-1,1):
        line([(s*w*.86,a+.761*(b-a),z) for z,a,b,w in fin],.009,'Seam')
        # Main gear, tyre profile, hydraulic leg and hub on both sides.
        x=s*1.387
        y=-1.425
        z=-1.543
        tube((x-s*.19,-1.167,-.26),(x-s*.086,y,z),.069,'Rail',12)
        tube((x-s*.162,-1.247,-.69),(x-s*.112,y+.05,-1.317),.084,'Steel',14)
        tube((x-s*.138,y+.1,-.971),(x-s*.662,-.584,-.264),.029,'Rail')
        tube((x-s*.204,y,z),(x+s*.113,y,z),.079,'Steel')
        def ring(o,r):
            return [(x+o,y+r*sin(t),z+r*cos(t)) for t in np.arange(32)*tau/32]
        loft([ring(o,r) for o,r in ((-.105,.199),(-.116,.284),(-.093,.361),(-.064,.385),(.064,.385),(.093,.361),(.116,.284),(.105,.199))],'Rubber')
        for side in (-1,1):
            loft([ring(side*.111,.216),ring(side*.126,.167),ring(side*.123,.118)],'Steel')
            loft([ring(side*.125,.091),ring(side*.141,.073)],'Rail')
            for t in np.arange(6)*tau/6:
                p=(x+side*.126,y+.138*sin(t),z+.138*cos(t))
                tube(p,(p[0]+side*.012,p[1],p[2]),.014,'Ink',6)
    # Small rear wheel, mast, cable and the pitot tube.
    tube((0,4.178,.167),(0,4.39,-.248),.053,'Rail')
    tube((-.066,4.39,-.317),(.066,4.39,-.317),.175,'Rubber',20)
    tube((-.069,4.39,-.317),(.069,4.39,-.317),.082,'Steel',16)
    tube((0,1.056,.721),(0,1.285,1.502),.035,'Rail',8,.016)
    tube((0,1.284,1.498),(0,4.621,1.851),.006,'Seam',5)
    tube((3.473,-1.582,.007),(3.473,-2.36,.02),.019,'Steel',8,.009)
    assert len(faces)==len(mats)
    return vertices,faces,mats

PALETTE={
    'Blue':'405962','Blue2':'475f65','Mist':'92a4a8','Ivory':'ebdfc3',
    'Gold':'eea32b','Brass':'b27021','Ink':'1c292f','Seam':'24383e',
    'Steel':'96a6a8','Rail':'526568','Exhaust':'614941','Rubber':'24292b',
    'Glass':'284957','Red':'b53d2f','Lamp':'4fada2',
}
