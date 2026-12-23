"""Read the compiled battle settlement files of Medieval II (.world, .worldcollision,
.worldpathfinding, .worldterrain, .worldvegetation, .animinstances).

They are Boost 1.33 binary archives. The field order below was read out of the M2EX
loaders. Reader walks a file the way the engine does and records where each geometric
value sits in `marks`, so a tool can patch values in place: no record changes size.

mark = (kind, offset, count, path); kinds:
  p3/p2   positions            n3/n2   directions (normals, axes)
  e3/e2   box half extents     m44     rigid matrix, translation in the last column
  r       radius or width      sph     centre + radius      f  length along the ground
  slope   plane slopes dy/dx and dy/dz of a wall top
  stair   one stair or ladder: total length, then n points; the path holds the end offset
  ranks   the soldier slots of one wall top: the whole vec<vec<Marker>>
  dims    width and height of the grid that follows
  nrm/tan packed normals and tangents: bytes z, y, x, spare
"""
import struct

U32 = struct.Struct('<I'); I16 = struct.Struct('<h')


class FormatError(Exception):
    pass


class Reader:
    def __init__(self, data):
        self.d = data; self.o = 0; self.marks = []; self.path = []
        self.types = []; self.info = {}; self.seen = set(); self.slots = []
        n = self.u32()
        if self.take(n) != b'serialization::archive':
            raise FormatError('not a settlement archive')
        self.lib = self.take(5); self.take(4)          # library version, type sizes, endian

    # ---- primitives
    def take(self, n):
        if n < 0 or self.o + n > len(self.d):
            raise FormatError(f'read past the end at {self.o:#x} (+{n}) in {"/".join(self.path)}')
        b = self.d[self.o:self.o + n]; self.o += n; return b

    def u8(self): return self.take(1)[0]

    def u32(self):
        v = U32.unpack_from(self.d, self.o)[0] if self.o + 4 <= len(self.d) else self.take(4)
        self.o += 4; return v

    def count(self, limit=5_000_000):
        n = self.u32()
        if n > limit:
            raise FormatError(f'silly count {n} at {self.o-4:#x} in {"/".join(self.path)}')
        return n

    def string(self): return self.take(self.count(100_000)).decode('latin-1')

    def mark(self, kind, size, n=1):
        if n: self.marks.append((kind, self.o, n, '/'.join(self.path)))
        self.take(size * n)

    def raw(self, stride):
        n = self.count(); o = self.o; self.take(n * stride); return n, o

    # ---- boost layer
    def reg(self, t):
        if t not in self.types: self.types.append(t)

    def header(self, t):
        """class header: tracking flag and version, stored the first time a class is met"""
        self.reg(t)
        if t not in self.info:
            trk, ver = self.u8(), self.u8()
            if trk > 1 or ver > 20:
                raise FormatError(f'bad class header {trk},{ver} for {t} at {self.o-2:#x} in {"/".join(self.path)}')
            self.info[t] = (trk, ver)
        return self.info[t]

    def obj(self, t, *a):
        trk, ver = self.header(t)
        if trk:
            oid = self.u32()
            if oid in self.seen: return
            self.seen.add(oid)
        self.path.append(t); r = getattr(self, 'L_' + t)(ver, *a); self.path.pop(); return r

    def ptr(self, static, known=()):
        if static: self.reg(static)
        for k in known: self.reg(k)
        cid = I16.unpack(self.take(2))[0]
        if cid == -1: return None
        if cid > len(self.types): raise FormatError(f'class id {cid} at {self.o-2:#x}')
        if cid == len(self.types):
            self.reg(self.string())
        t = self.types[cid]
        trk, ver = self.header(t)
        if trk:
            oid = self.u32()
            if oid in self.seen: return None
            self.seen.add(oid)
        self.path.append(t); getattr(self, 'L_' + t)(ver); self.path.pop()

    def vec(self, t, *a):
        self.header('vec<%s>' % t)
        n = self.count()
        for i in range(n): self.obj(t, *a)
        return n

    def shared(self, t):
        self.header('sp<%s>' % t)
        impl = 'impl_' + t
        self.reg(impl)                       # registered before the pointer is read
        self.ptr(t)
        self.obj('shared_count')

    def vshared(self, t):
        self.header('vec<sp<%s>>' % t)
        for i in range(self.count()): self.shared(t)

    def L_shared_count(self, v): self.ptr(None)

    def __getattr__(self, name):
        if name.startswith('L_impl_'):
            t = name[7:]; return lambda v: self.impl_body(t)
        raise AttributeError(name)

    def impl_body(self, t):                  # sp_counted_base_impl: base, then the pointer again
        self.ptr(t)
    def L_sp_counted_base(self, v): pass

    # ---- maths
    def v3(self, kind='p3', n=1):
        for _ in range(n): self.header('V3'); self.mark(kind, 12)
    def v2(self, kind='p2', n=1):
        for _ in range(n): self.header('V2'); self.mark(kind, 8)
    def v4(self): self.header('V4'); self.take(16)
    def mat(self): self.header('M4'); self.header('V4'); self.mark('m44', 64)
    def sphere(self): self.header('Sph'); self.header('V3'); self.mark('sph', 16)
    def inl3(self, kind):                       # three floats with their count in front
        if self.count(3) != 3: raise FormatError('inline vector at %#x' % self.o)
        self.mark(kind, 12)
    def aabb(self): self.header('AABB'); self.inl3('p3'); self.inl3('p3')
    def ivec(self, t='int', size=4): self.reg('vec<%s>' % t); return self.raw(size)
    def v3vec(self, kind):
        self.header('vec<V3>'); n = self.count(); self.mark(kind, 12, n); return n
    def rawvec(self, t, stride): self.header('vec<%s>' % t); return self.raw(stride)
    def pathstr(self): self.header('Path'); return self.string()
    def strvec(self): self.header('vec<str>'); return [self.string() for _ in range(self.count())]
    def smap(self):
        self.header('map<str>'); r = {}
        for _ in range(self.count()):
            self.header('pair<str>'); k = self.string(); r[k] = self.string()
        return r

    # ---- .world
    def L_Package(self, v):
        for t in ('PolyLine', 'Box2d', 'Box3d', 'Point', 'Plane'): self.reg(t)
        self.obj('Octree')
        self.rawvec('Block', 20)
        self.vec('Node')
        self.sphere()
        self.strings = [self.pathstr() for _ in range(3)]
        self.shared('Network')
        self.shared('DebugData')
        self.vobjects()
        self.vec('BlockGroup')
        self.strvec()
        self.obj('AIHelpers')
        self.vec('AnimationSet')
        self.pathstr()
        self.vec('BlockEffectSet')
        self.vshared('LightStatic')
        self.obj('VariationGroups')
        self.obj('StringTable')
        if v > 10: self.obj('EffectSet')

    def L_Octree(self, v):
        self.u32(); self.u32(); self.mark('r', 4)
        self.vec('OctNode')

    def L_OctNode(self, v):
        self.v3()
        for _ in range(self.count(2)):
            for _ in range(self.count(2)):
                self.take(4 * self.count(2))
        self.u32(); self.u32()
        self.header('OctBox'); self.v3('p3', 2)

    def L_Node(self, v):
        for _ in range(self.count(1)): self.shared('MeshList')
        self.take(8)
        for _ in range(self.count(1)): self.obj('Lod')
        self.take(4); self.ivec()

    def L_Lod(self, v): self.ivec()

    def L_MeshList(self, v):
        self.vshared('GenMesh'); self.vshared('Material'); self.sphere()

    def L_GenMesh(self, v):
        self.shared('MeshVariations'); self.take(4)
        for t in ('SV2', 'SV3', 'SCol', 'SBool'): self.vshared(t)
        self.sphere()
        if v > 2: self.obj('BoneMap')
        else: self.strvec()

    def L_BoneMap(self, v):
        self.header('vec<pair<str,int>>')
        for _ in range(self.count()): self.header('pair<str,int>'); self.string(); self.take(4)

    def L_MeshVariations(self, v): self.vshared('Variation')

    def L_Variation(self, v):
        self.string()
        if v >= 3: self.string()
        self.rawvec('MVTri', 6); self.u8(); self.vshared('SVarBool')

    def L_SV2(self, v): self.take(4); self.rawvec('V2', 8); self.string()
    def L_SV3(self, v):
        usage = self.u32(); self.header('vec<V3>'); n = self.count(); o = self.o; self.take(12 * n)
        name = self.string()
        if n: self.marks.append(('s3', o, n, '/'.join(self.path) + '/%d:%s' % (usage, name)))
    def L_SCol(self, v):
        usage = self.u32(); n, o = self.rawvec('Colour', 4); self.string()
        if n and usage in (3, 10): self.marks.append(('nrm' if usage == 3 else 'tan', o, n, '/'.join(self.path)))
    def bits(self): self.header('bitset'); self.take(8); self.ivec('ulong')
    def L_SBool(self, v): self.take(4); self.bits(); self.string()
    L_SVarBool = L_SBool

    def L_Material(self, v):
        self.string()
        for _ in range(self.count(64)): self.string()
        self.take(16); self.rawvec('Colour', 4); self.ivec('float')
        for _ in range(self.count(64)): self.take(4); self.v4(); self.v4()

    # gateways, walkable wall tops, ladders
    def L_Network(self, v):
        self.vec('Surface'); self.vec('Line'); self.vec('Gateway')
        if v >= 2: self.vec('GatewayArea')

    def L_Entity(self, v):
        self.take(4); self.ivec()
        if v > 1: self.v3()
        else: self.mat()
        self.take(4)

    def L_Surface(self, v):
        self.obj('Entity'); self.v3('n3'); self.vec('SurfaceElement')
        self.take(4); self.mark('slope', 8); self.take(4); self.vec('Outline'); self.take(4)
        self.header('vec<vec<Marker>>'); o = self.o; k = len(self.marks); ranks = []
        for _ in range(self.count()):
            self.header('vec<Marker>'); rank = []
            for _ in range(self.count()):
                self.obj('Marker'); rank.append(struct.unpack_from('<4fB', self.d, self.o - 17))
            ranks.append(rank)
        del self.marks[k:]; self.marks.append(('ranks', o, self.o - o, ranks))

    def L_SurfaceElement(self, v):
        self.vec('ElementData'); self.take(4)
        if v < 2: self.take(4)
        self.take(4)

    def L_ElementData(self, v): self.vec('Outline')
    def L_Outline(self, v): self.vec('Segment'); self.v2()
    def L_Segment(self, v): self.v2('p2', 2); self.v2('n2', 2); self.mark('f', 4); self.take(4)
    def L_Marker(self, v): self.v2(); self.v2('n2'); self.u8()

    def L_Line(self, v):
        self.obj('Entity'); o = self.o; self.take(4); n = self.vec('LinePoint')
        self.marks.append(('stair', o, n, self.o))       # points are 16 bytes and end at self.o
        self.take(4); self.mark('r', 4); self.v3('n3', 2)

    def L_LinePoint(self, v): self.v3(); self.take(4)
    def L_Gateway(self, v):
        self.take(4); self.mark('r', 4); self.v3(); self.v3('n3'); self.take(8); self.vec('Connection')
        if v > 1: self.take(4)

    def L_Connection(self, v): self.take(8)

    def L_GatewayArea(self, v):
        self.take(4 if v else 1)                   # open, id, block, passage width, height
        self.take(8); self.mark('r', 4); self.take(4); self.ivec(); self.obj('Pathfinding')

    # objects placed in the editor: plaza, deployment lines, towers, effects points
    def vobjects(self):
        self.header('vec<GameObject*>')
        n = self.count()
        for _ in range(n): self.ptr('GameObject')
        return n

    def L_GameObject(self, v):
        name = self.string(); self.gname = name
        self.path[-1] = 'GameObject:' + name
        self.gprops = self.smap() if v > 1 else {}

    def base(self):
        self.obj('GameObject'); self.path.append(self.gname)

    def L_Box2d(self, v):
        self.base(); self.header('Box2'); self.v2()
        for _ in range(self.count(2)): self.v2('n2')
        n = self.count(2); self.mark('e2', 4 * n); self.path.pop()

    def L_Box3d(self, v):
        self.base(); self.header('Obox'); self.v3()
        for _ in range(self.count(3)): self.v3('n3')
        self.inl3('e3'); self.path.pop()

    def L_Plane(self, v):
        self.base(); self.header('PlaneCA'); self.v3('n3'); self.mark('pd', 4); self.path.pop()

    def L_Point(self, v):
        self.base(); self.mat(); self.path.pop()
        if self.gname == 'TechTreeSlot':                 # a campaign building is placed here
            self.slots.append((self.o - 64, self.gprops.get('Size', '')))
    def L_PolyLine(self, v): self.base(); self.v3vec('p3'); self.path.pop()

    def L_BlockGroup(self, v):
        n = self.string(); self.path[-1] = 'BlockGroup:' + n
        self.header('vec<vec<int>>')
        for _ in range(self.count()): self.ivec()
        self.take(4)
        for _ in range(self.count(4)): self.vobjects()

    def L_AIHelpers(self, v):
        self.vec('BlockGroup')
        if v > 1: self.vec('DefPos')

    def L_DefPos(self, v): self.v2(); self.v2('n2'); self.ivec(); self.take(8)

    def L_AnimationSet(self, v): self.smap()
    def L_BlockEffectSet(self, v): self.vec('EffectSet')
    def L_EffectSet(self, v): self.vec('Effect')
    def L_Effect(self, v):
        self.header('StrId'); self.take(4); self.mat(); self.take(5)
        self.header('map<EffData>')
        for _ in range(self.count()):
            self.header('pair<EffData>'); self.take(4); self.header('EffData'); self.take(4)

    def L_LightStatic(self, v):
        self.v3(); self.v4(); self.take(1 + 4 + 4 + 1 + 4)

    def L_VariationGroups(self, v):
        for t in ('MVG', 'VG', 'VGVar'): self.rawvec(t, 4)

    def L_StringTable(self, v): self.ivec('char', 1)

    def L_DebugData(self, v):
        for t, size, np in (('DLine', 28, 2), ('DBox', 28, 2)): self.draw(t, size, np)
        self.draw('DSphere', 20, 1); self.draw('DTri', 40, 3)
        if v > 1: self.draw('DTransform', 0x44, 0)
        if v > 3: self.vec('DBlock')

    def draw(self, t, size, np):
        self.header('vec<%s>' % t); n = self.count(); o = self.o; self.take(n * size)
        if n: self.marks.append(('dbg_' + t, o, n, '/'.join(self.path)))

    def L_DBlock(self, v): self.string(); self.string()

    # ---- .worldcollision
    def L_Collision(self, v):
        self.ptr('Octree'); self.vec('BlockOctNode')
        self.header('vec<CBlock>'); n = self.count()
        if n: self.marks.append(('cblock', self.o, n, 'Collision'))
        self.take(152 * n)
        self.vec('CollisionBlock')
        self.header('vec<SphereCA>'); n = self.count()
        if n: self.header('SphereCA'); self.mark('sph', 16, n)

    def L_BlockOctNode(self, v): self.ivec('uint'); self.take(4)
    def L_CollisionBlock(self, v): self.sphere(); self.vshared('Bsp')

    def L_Bsp(self, v):
        self.header('vec<BspNode>'); n = self.count()
        if n: self.marks.append(('bsp', self.o, n, 'Bsp'))
        self.take(20 * n)
        self.header('vec<Triangle>'); n = self.count()
        for _ in range(n): self.header('Triangle'); self.mark('tri', 36)

    # ---- the single object files
    def L_Pathfinding(self, v):
        self.marks.append(('dims', self.o, 2, '/'.join(self.path))); w, h = self.u32(), self.u32(); self.v3()
        if v < 1: raise FormatError('old pathfinding version')
        n, o = self.ivec('char', 1)                # 6 bytes a cell: three (angle, distance) lines
        self.marks.append(('grid', o, n, '%dx%d' % (w, h)))

    def L_Terrain(self, v):
        self.mark('dims', 8); self.header('vec<TVertex>'); n = self.count()
        self.marks.append(('tv', self.o, n, 'Terrain')); self.take(16 * n)
        self.aabb(); self.vec('TLayer')
        if v > 4: self.header('Macro'); self.ivec('float'); self.take(8)

    def L_TLayer(self, v):
        self.pathstr()
        for _ in range(self.count(2)): self.obj('BlendTex')

    def L_BlendTex(self, v): self.pathstr(); self.take(4)

    def L_Vegetation(self, v):
        for _ in range(self.count(4)):
            n, o = self.ivec('float')
            if n: self.marks.append(('vegf', o, n, 'Vegetation'))
        self.mark('dims', 8); self.header('vec<Proxy>'); n = self.count()
        if n: self.marks.append(('proxy', self.o, n, 'Vegetation'))
        self.take(12 * n)

    def L_AnimationInstances(self, v): self.vec('BlockAnims')
    def L_BlockAnims(self, v): self.vec('BlockAnim')
    def L_BlockAnim(self, v): self.string(); self.obj('AnimMeshes')
    def L_AnimMeshes(self, v):
        self.vec('AnimStreams'); n, o = self.ivec('char', 1)
        self.marks.append(('animdata', o, n, '/'.join(self.path))); self.take(8)

    def L_AnimStreams(self, v):
        self.vec('AnimDesc'); self.take(4)

    def L_AnimDesc(self, v): self.take(16)

    def L_Desc(self, v):
        self.name = self.string(); self.kind = self.string(); self.pathstr(); self.props = self.smap()


ROOT = {'world': 'Package', 'worldcollision': 'Collision', 'worldpathfinding': 'Pathfinding',
        'worldterrain': 'Terrain', 'worldvegetation': 'Vegetation',
        'animinstances': 'AnimationInstances', 'worldpkgdesc': 'Desc'}


def load(path):
    r = Reader(open(path, 'rb').read())
    r.obj(ROOT[path.rsplit('.', 1)[1].lower()])
    r.left = len(r.d) - r.o
    return r


if __name__ == '__main__':
    import sys, glob, traceback
    for p in sys.argv[1:]:
        for f in sorted(glob.glob(p, recursive=True)):
            if f.rsplit('.', 1)[-1].lower() not in ROOT: continue
            try:
                r = load(f); print('OK ' if r.left == 0 else 'LEFT %d' % r.left, f.split('/')[-1].split(chr(92))[-1], len(r.d), len(r.marks))
            except Exception as e:
                print('BAD', f.split('/')[-1], type(e).__name__, str(e)[:230])
