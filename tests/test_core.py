from dataclasses import replace
from hoi4_blender_tools import api, wire
from hoi4_blender_tools.mesh import Corner, stream, influences
from hoi4_blender_tools.wire import Document, loads, FormatError
from hoi4_blender_tools.motion import bake, Clip


def quad():
    m=wire.Block("material")
    m.put("shader","s",["PdxMeshAdvanced"])
    m.put("diff","s",["unused.dds"])
    corners=[Corner(i,(x,y,0),(0,0,1),(1,0,0,1),((x,y),(2*x,2*y))) for i,(x,y) in enumerate(((0,0),(1,0),(1,1),(0,1)))]
    return m,corners


def test_mesh():
    m,(a,b,c,d)=quad()
    def build(x):
        return stream([(a,b,c),(x,c,d)],m)
    normal=build(a)
    assert len(normal.get("p"))//3 == 4
    # Some files omit the optional bounds. Reconstruct them without changing the source.
    unboxed=build(a)
    unboxed.entries.remove(unboxed.one("aabb"))
    rebuilt=stream([(a,b,c),(a,c,d)],m,source=unboxed)
    assert not unboxed.blocks("aabb")
    assert list(rebuilt.one("aabb").get("min"))==[0,0,0]
    assert list(rebuilt.one("aabb").get("max"))==[1,1,0]
    for other in (replace(a,vertex=8),replace(a,normal=(0,1,0)),replace(a,tangent=(1,0,0,-1)),
                  replace(a,uv=((0,0),(2,-1)))):
        assert len(build(other).get("p"))//3==5
    assert influences(((0,.3),(0,.2),(1,.5)))==((0,.5),(1,.5))
    try:
        influences([(i,.2) for i in range(5)])
    except FormatError as e:
        assert "5 influences" in str(e)
    else:
        raise AssertionError("A fifth influence was discarded")
    doc=Document()
    doc.root.put("pdxasset","i",[1,0])
    shape=doc.root.add("object").add("unit")
    shape.entries.append(normal)
    doc.root.add("locator")
    payload,r=api.prepare(doc,roots=["."])
    assert r["ok"] and r["issues"][0]["code"]=="TEXTURE"
    assert loads(payload).dumps()==payload
    normal.get("tri")[5]=2
    blob,result=api.prepare(doc,scale=[2,2,2],up="Z",expected_bones=["missing"])
    assert blob is None and {"SCALE","AXIS","BONE_SET","LOOSE_VERTEX"} <= {x["code"] for x in result["issues"]}
    normal.get("tri")[5]=99
    assert not api.check(doc)["ok"]
    print("Corner seams, coincident cuts, weight merging, overflow, invalid topology, rig, axis, texture and scale checks passed")


from hoi4_blender_tools.motion import Clip, bake, schedule, FormatError
from hoi4_blender_tools.wire import loads
def test_motion():
    sample = schedule(11,35,24,30)
    assert (len(sample),sample[0],sample[-1])==(31,11,35)
    assert schedule(7,7,24,30)==(7,)
    assert len(schedule(1,25,24/1.001,30)) == 31
    identity = (0,0,0,1)
    def row(i):
        return [((i,1,2),identity,(1,)),((0,0,2),(0,0,0,(-1)**i),(1+i*0.125,)),((5,i,0),identity,(1,))]
    doc = bake(["a","b","c"], 30, (row(i) for i in range(3)))
    clip=Clip(loads(doc.dumps()))
    assert [t.flags for t in clip.tracks] == ["t","s","t"]
    assert clip.pose(2)[1] == ((0,0,2),identity,(1.25,))
    before=[clip.pose(i) for i in range(3)]
    clip.edit(1,"t",1,(8,9,10))
    clip.edit(0,"t",2,(99,1,2))
    reopened=Clip(loads(clip.doc.dumps()))
    before[1][1]=((8,9,10),identity,(1.125,))
    before[2][0]=((99,1,2),identity,(1.0,))
    assert before == [reopened.pose(i) for i in range(3)]
    reopened.arrays[0].append(6)
    try: Clip(reopened.doc)
    except FormatError: pass
    else: raise AssertionError("Trailing sample accepted")
    print("New clip, inclusive range, fractional rate, sign continuity, static promotion, scale, middle-track edit, sample-tail rejection passed")


def test_codec():
    import copy
    doc = Document()
    doc.root.put("pdxasset", "i", [1, 0])
    shape = doc.root.add("object").add("shape")
    for value in (0.25, 1.0):
        stream = shape.add("mesh")
        stream.put("p", "f", [value, -0.0, 3.0])
        stream.put("tri", "i", [])
        stream.add("material").put("shader", "s", ["PdxMeshAdvanced"])
    raw = doc.dumps()
    loaded = loads(raw)
    assert loaded.dumps() == raw
    left, right = loaded.root.one("object").one("shape").blocks()
    assert left.get("p")[0] == 0.25 and right.get("p")[0] == 1
    right.get("p")[0] = 4
    changed = loaded.dumps()
    assert raw != changed
    assert loads(changed).root.one("object").one("shape").blocks()[1].get("p")[0] == 4
    assert loads(changed).root.one("object").one("shape").blocks()[0].get("p")[0] == 0.25
    original = b'@@t@pdxasset i 2 1 0\r\n[object]\r\n\t[[shape]]\r\n\t\tx f 2 -0.0 1.23400\r\n'
    special = loads(original)
    assert special.dumps() == original
    special.root.one("object").one("shape").get("x")[1] = 4.5
    assert loads(special.dumps()).root.one("object").one("shape").get("x")[1] == 4.5
    for junk in (raw[:-1], b"@@b@[[no-parent\0", b"@@b@!"+bytes([1])+b"xi"+bytes([255])*4,
                 b"@@b@!\x01xs\x01\0\0\0\x06\0\0\0a", b"@@t@p f 3 2 4\n",b"@@b@"):
        try:
            loads(junk)
        except FormatError:
            continue
        raise AssertionError("corrupt input accepted")
    print("Codec edit and malformed-input cases passed")


if __name__ == "__main__":
    test_codec()
    test_mesh()
    test_motion()
