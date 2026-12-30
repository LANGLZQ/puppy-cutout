import os, sys, tempfile, unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),".."))
from cutoutcore import core
def sample(w=40,h=30):
    px=[]
    for y in range(h):
        for x in range(w):
            px.append((200,30,30,255) if 10<=x<30 and 8<=y<22 else (255,255,255,255))
    return w,h,px
class T(unittest.TestCase):
    def test_solid_cutout(self):
        w,h,px=sample(); out,info=core.cutout_solid(w,h,px,32)
        self.assertEqual(out[0][3],0); self.assertEqual(out[15*w+20][3],255); self.assertGreater(info["removed_ratio"],0.5)
    def test_interior_same_color_kept(self):
        # 主体内部与背景同色但被包围，洪水填充不应误删
        w,h=20,20; px=[(0,0,0,255)]*(w*h)
        for y in range(5,15):
            for x in range(5,15): px[y*w+x]=(255,255,255,255)
        px[10*w+10]=(0,0,0,255)
        out,_=core.cutout_solid(w,h,px,10); self.assertEqual(out[10*w+10][3],255)
    def test_png_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            w,h,px=sample(); p=os.path.join(d,"x.png"); core.write_png(p,w,h,px)
            w2,h2,px2=core.read_image(p); self.assertEqual((w2,h2),(w,h)); self.assertEqual(px2[15*w+20][:3],(200,30,30))
    def test_ppm_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            w,h,px=sample(); p=os.path.join(d,"x.ppm"); core.write_ppm(p,w,h,px)
            self.assertEqual(core.read_image(p)[:2],(w,h))
    def test_pgm_ascii(self):
        w,h,px=core.read_pnm(b"P2\n2 1\n255\n0 128\n"); self.assertEqual(px[1][:3],(128,128,128))
    def test_composite_white(self):
        out=core.composite(1,1,[(0,0,0,0)],(255,255,255)); self.assertEqual(out[0],(255,255,255,255))
    def test_cutout_file_transparent(self):
        with tempfile.TemporaryDirectory() as d:
            w,h,px=sample(); src=os.path.join(d,"in.ppm"); core.write_ppm(src,w,h,px)
            out=os.path.join(d,"out.png"); r=core.cutout_file(src,out,prefer_rembg=False)
            self.assertIn("solid",r["engine"]); _,_,px2=core.read_image(out); self.assertEqual(px2[0][3],0)
            self.assertRaises(FileExistsError,core.cutout_file,src,out,prefer_rembg=False)
    def test_batch(self):
        with tempfile.TemporaryDirectory() as d:
            src=os.path.join(d,"in"); os.makedirs(src); w,h,px=sample()
            core.write_ppm(os.path.join(src,"a.ppm"),w,h,px); core.write_ppm(os.path.join(src,"b.ppm"),w,h,px)
            q=core.BatchQueue(); self.assertEqual(q.add_folder(src),2)
            self.assertEqual(q.run(os.path.join(d,"out")),2)
            self.assertTrue(all(i["status"]=="完成" for i in q.items))
    def test_batch_failure_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            q=core.BatchQueue(); q.add(os.path.join(d,"nope.ppm"))
            self.assertEqual(q.run(os.path.join(d,"out")),0); self.assertEqual(q.items[0]["status"],"失败")

import struct as _struct
def make_bmp24(w,h,px):
    stride=((24*w+31)//32)*4; rows=b""
    for y in range(h-1,-1,-1):
        row=b"".join(bytes((px[y*w+x][2],px[y*w+x][1],px[y*w+x][0])) for x in range(w))
        rows+=row+b"\x00"*(stride-len(row))
    header=b"BM"+_struct.pack("<IHHI",54+len(rows),0,0,54)+_struct.pack("<IiiHHIIiiII",40,w,h,1,24,0,len(rows),2835,2835,0,0)
    return header+rows

class T2(unittest.TestCase):
    """2026-12-23 本轮：渐变背景/贴边主体/去溢色/裁剪方图阴影/BMP/批量防撞名等"""
    def test_gradient_background(self):
        w,h=60,40; px=[]
        for y in range(h):
            for x in range(w):
                bg=255-int(x/w*70)
                px.append((200,30,30,255) if 20<=x<40 and 10<=y<30 else (bg,bg,bg,255))
        out,info=core.cutout_solid(w,h,px,32)
        self.assertEqual(out[0][3],0); self.assertEqual(out[w-1][3],0)
        self.assertEqual(out[20*w+30],(200,30,30,255)); self.assertEqual(info["bbox"],(20,10,39,29))
    def test_subject_touching_corner(self):
        # 旧版四角平均被贴角主体污染，整图 removed=0；边框中位+环段播种应正常
        w,h=40,30; px=[(255,255,255,255)]*(w*h)
        for y in range(h):
            for x in range(w):
                if x<12 and y<12: px[y*w+x]=(0,0,0,255)
                if 18<=x<30 and 10<=y<22: px[y*w+x]=(200,30,30,255)
        self.assertEqual(core.border_color(w,h,px),(255,255,255))
        out,info=core.cutout_solid(w,h,px,32)
        self.assertGreater(info["removed_ratio"],0.5)
        self.assertEqual(out[0][3],255); self.assertEqual(out[(h-1)*w+w-1][3],0)
    def test_despill_edge(self):
        # 白底红主体，边缘一圈为半混合色 (227,142,142)；去溢色后应更接近真红而非粉白
        w,h=30,30; px=[(255,255,255,255)]*(w*h)
        for y in range(9,21):
            for x in range(9,21): px[y*w+x]=(227,142,142,255)
        for y in range(11,19):
            for x in range(11,19): px[y*w+x]=(200,30,30,255)
        out,_=core.cutout_solid(w,h,px,64,despill=True)
        edge=out[9*w+15]
        self.assertTrue(0<edge[3]<255)
        self.assertLess(edge[1],142)  # 绿色通道被拉回，粉白光晕减弱
        out2,_=core.cutout_solid(w,h,px,64,despill=False)
        self.assertEqual(out2[9*w+15][:3],(227,142,142))
    def test_erode_shrinks_alpha(self):
        w,h,px=sample(); out,_=core.cutout_solid(w,h,px,32,erode=2)
        self.assertEqual(out[8*w+20][3],0)      # 主体最上两行被收掉
        self.assertEqual(out[15*w+20][3],255)   # 内部不受影响
    def test_warning_when_nothing_removed(self):
        w,h=20,20; px=[(10,200,10,255)]*(w*h)
        for y in range(5,15):
            for x in range(5,15): px[y*w+x]=(200,30,30,255)
        # 背景绿、容差极小仍应去掉绿底；改用全图同色测“几乎全去掉”警告
        _,info=core.cutout_solid(w,h,[(255,255,255,255)]*(w*h),32)
        self.assertIn("几乎全图",info["warning"])
    def test_trim_and_canvas_shadow(self):
        w,h,px=sample(); out,_=core.cutout_solid(w,h,px,32)
        tw,th,tp,box=core.trim(w,h,out,pad=2)
        self.assertEqual((tw,th),(24,18))
        cw,ch,cp=core.fit_canvas(w,h,out,200,bg_color="white",shadow=True)
        self.assertEqual((cw,ch),(200,200)); self.assertEqual(cp[0],(255,255,255,255))
        self.assertEqual(cp[100*200+100][:3],(200,30,30))
        below=cp[162*200+100]
        self.assertLess(below[0],255)  # 主体下方有柔和阴影（灰），不是纯白
    def test_canvas_transparent_keeps_rgb(self):
        w,h,px=sample(); out,_=core.cutout_solid(w,h,px,32)
        cw,ch,cp=core.fit_canvas(w,h,out,"120x80")
        self.assertEqual((cw,ch),(120,80)); self.assertEqual(cp[0][3],0)
        self.assertEqual(cp[40*120+60],(200,30,30,255))
    def test_parse_color_and_canvas(self):
        self.assertEqual(core.parse_color("#f00"),(255,0,0))
        self.assertEqual(core.parse_color("white"),(255,255,255))
        self.assertIsNone(core.parse_color("transparent"))
        self.assertRaises(ValueError,core.parse_color,"999,0,0")
        self.assertRaises(ValueError,core.parse_color,"banana")
        self.assertEqual(core.parse_canvas("1000"),(1000,1000))
        self.assertRaises(ValueError,core.parse_canvas,"10")
    def test_bmp_stdlib(self):
        w,h,px=sample()
        w2,h2,px2=core.read_bmp(make_bmp24(w,h,px))
        self.assertEqual((w2,h2),(w,h)); self.assertEqual(px2[15*w+20][:3],(200,30,30))
        self.assertEqual(px2[0][:3],(255,255,255))
    def test_mask_only_and_trim_file(self):
        with tempfile.TemporaryDirectory() as d:
            w,h,px=sample(); src=os.path.join(d,"in.ppm"); core.write_ppm(src,w,h,px)
            out=os.path.join(d,"mask.png")
            r=core.cutout_file(src,out,prefer_rembg=False,mask_only=True,trim_flag=True,pad=0)
            self.assertEqual((r["width"],r["height"]),(20,14))
            _,_,mp=core.read_image(out); self.assertEqual(mp[7*20+10][:3],(255,255,255))
    def test_batch_collision_dedup_recursive(self):
        with tempfile.TemporaryDirectory() as d:
            src=os.path.join(d,"in"); sub=os.path.join(src,"sub"); os.makedirs(sub)
            w,h,px=sample()
            core.write_ppm(os.path.join(src,"a.ppm"),w,h,px)
            core.write_png(os.path.join(src,"a.png"),w,h,px)  # 同 stem 不同扩展名
            core.write_ppm(os.path.join(sub,"c.ppm"),w,h,px)
            q=core.BatchQueue()
            self.assertEqual(q.add_folder(src),2)
            self.assertEqual(q.add_folder(src),0)  # 去重
            self.assertEqual(q.add_folder(src,recursive=True),1)
            self.assertEqual(q.run(os.path.join(d,"out"),overwrite=True),3)
            outputs=[i["output"] for i in q.items]
            self.assertEqual(len(set(outputs)),3)
            self.assertEqual(q.summary(),{"完成":3})
    @unittest.skipUnless(os.name=="posix","假 rembg 脚本仅 POSIX")
    def test_rembg_path_honors_bg_and_canvas(self):
        # 旧 bug：rembg 路径忽略换底色。放一个假 rembg 输出透明 PNG，验证后处理生效
        with tempfile.TemporaryDirectory() as d:
            bindir=os.path.join(d,"bin"); os.makedirs(bindir)
            proj=os.path.abspath(os.path.join(os.path.dirname(__file__),".."))
            script=os.path.join(bindir,"rembg")
            with open(script,"w") as f:
                f.write("#!/usr/bin/env python3\nimport sys\nsys.path.insert(0,%r)\n"
                        "from cutoutcore import core\nw,h=40,30\n"
                        "px=[(200,30,30,255) if 10<=x<30 and 8<=y<22 else (0,0,0,0) "
                        "for y in range(h) for x in range(w)]\ncore.write_png(sys.argv[-1],w,h,px)\n"%proj)
            os.chmod(script,0o755)
            w,h,px=sample(); src=os.path.join(d,"in.ppm"); core.write_ppm(src,w,h,px)
            out=os.path.join(d,"out.png"); old=os.environ.get("PATH","")
            os.environ["PATH"]=bindir+os.pathsep+old
            try:
                r=core.cutout_file(src,out,bg_color="white",canvas=100,shadow=True)
            finally:
                os.environ["PATH"]=old
            self.assertEqual(r["engine"],"rembg")
            ow,oh,op=core.read_image(out)
            self.assertEqual((ow,oh),(100,100)); self.assertEqual(op[0][:3],(255,255,255))
            self.assertEqual(op[50*100+50][:3],(200,30,30))
if __name__=="__main__": unittest.main()
