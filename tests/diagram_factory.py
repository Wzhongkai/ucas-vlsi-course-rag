"""测试用矢量绘图器。只根据调用方给出的拓扑绘图，不读取题库文件。"""
import pymupdf as pdf


def raster(page, scale=1, fmt='png'):
    return page.get_pixmap(matrix=pdf.Matrix(scale,scale)).tobytes(fmt)


def static_gate(network, scale=1., font='tiro', width=1.5, cut=False, omit=None,
                pullup=None, offset=0, fmt='png'):
    """下拉网络中 list 表示串联，tuple 表示并联，字符串为栅极标注。"""
    def dual(t):
        if isinstance(t,str):
            return t
        return (tuple if isinstance(t,list) else list)(dual(e) for e in t)

    def size(t):
        if isinstance(t,str):
            return 148,130
        sizes=[size(e) for e in t]
        w,h=zip(*sizes)
        return (max(w),sum(h)) if isinstance(t,list) else (sum(w),max(h)+42)

    up=dual(network) if pullup is None else pullup
    u,uh=size(up)
    d,dh=size(network)
    x=offset+max(u,d)/2+50
    with pdf.open() as doc:
        page=doc.new_page(width=x*2+55,height=uh+dh+175)
        def wire(x1,y1,x2,y2):
            page.draw_line((x1,y1),(x2,y2),width=width)
        def draw(t,x,y,p):
            w,h=size(t)
            if isinstance(t,str):
                m=y+h/2
                wire(x-32,m-40,x-32,m+40)
                wire(x-48,m-28,x-48,m+28)
                wire(x-32,m-24,x,m-24)
                wire(x-32,m+24,x,m+24)
                wire(x,y,x,m-24)
                wire(x,m+24,x,y+h)
                wire(x-99,m,x-(60 if p else 48),m)
                if p:page.draw_circle((x-54,m),6,width=width)
                if t!=omit or not p:
                    page.insert_text((x-92,m-7),t,fontname=font,fontsize=22)
            elif isinstance(t,list):
                for e in t:
                    draw(e,x,y,p)
                    y+=size(e)[1]
            else:
                pos=x-w/2
                for e in t:
                    ew,eh=size(e)
                    col=pos+ew/2
                    draw(e,col,y+21,p)
                    wire(col,y,col,y+21)
                    wire(col,y+21+eh,col,y+h)
                    wire(x,y,col,y)
                    wire(x,y+h,col,y+h)
                    pos+=ew

        draw(up,x,65,True)
        mid=90+uh
        draw(network,x,mid+25,False)
        wire(x,36,x,65)
        wire(x-20,36,x+20,36)
        page.insert_text((x-18,28),'VDD',fontsize=16)
        wire(x,mid-25,x,mid)
        wire(x,mid+(16 if cut else 0),x,mid+25)
        wire(x,mid,x*2-17,mid)
        page.insert_text((x*2-10,mid+6),'Out',fontsize=16)
        base=mid+25+dh
        wire(x,base,x,base+25)
        for i in range(3):
            wire(x-17+5*i,base+25+6*i,x+17-5*i,base+25+6*i)
        return raster(page,scale,fmt)


def inverters(n=3, scale=1., cut=False):
    with pdf.open() as doc:
        page=doc.new_page(width=n*165+64,height=174)
        for i in range(n):
            x=40+165*i
            page.draw_polyline([(x,48),(x,126),(x+76,87),(x,48)],width=2)
            page.draw_circle((x+83,87),7,width=2)
            if i==0:page.draw_line((x-33,87),(x,87),width=2)
            page.draw_line((x+90,87),(x+165-(36 if cut and i==0 else 0),87),width=2)
        return raster(page,scale)


def rc_problem(r,c,scale=1):
    with pdf.open() as doc:
        page=doc.new_page(width=640,height=150)
        page.insert_text((21,52),'RC time constant',fontname='helv',fontsize=30)
        page.insert_text((21,106),f'R = {r} kOhm    C = {c} pF',fontname='helv',fontsize=32)
        return raster(page,scale)


def selector(reverse=False,missing=False,scale=1,control='P',nor=False, inputs='ABC', font='tiro'):
    """独立绘制两级静态门和选择开关。变换控制极性、尺寸、串并联和标号。"""
    with pdf.open() as doc:
        pg=doc.new_page(width=770,height=800)
        def wire(x,y,X,Y):
            pg.draw_line((x,y),(X,Y),width=1.45)
        def text(x,y,c,inv=False):
            pg.insert_text((x,y),c,fontname=font,fontsize=22)
            if inv:wire(x-1,y-19,x+15,y-19)
        def mos(x,y,p,label=''):
            wire(x,y-40,x,y+40)
            wire(x-16,y-28,x-16,y+28)
            wire(x,y-24,x+32,y-24)
            wire(x,y+24,x+32,y+24)
            if p:pg.draw_circle((x-22,y),6)
            wire(x-66,y,x-(28 if p else 16),y)
            if label:text(x-60,y-8,label)
        def bank(x,y,p,series):
            if series:
                mos(x,y-62,p,inputs[0])
                mos(x,y+62,p,inputs[1])
                wire(x+32,y-38,x+32,y+38)
            else:
                for j,c in [(-65,inputs[0]),(65,inputs[1])]:
                    mos(x+j,y,p,c)
                    for d in (-1,1):wire(x+j+32,y+d*24,x+j+32,y+d*86)
                for d in (-1,1):wire(x-33,y+d*86,x+97,y+d*86)
        bank(340,148,True,nor)
        bank(340,314,False,not nor)
        wire(372,62,372,36)
        wire(372,400,372,433)
        wire(372,231,564,231)
        mos(124,480,True)
        mos(124,608,False)
        wire(156,504,156,584)
        wire(58,480,58,608)
        wire(22,544,58,544)
        text(25,536,inputs[2])
        wire(156,544,564,544)
        for y in [231,544]:
            wire(564,y-40,564,y+40)
            wire(620,y-40,620,y+40)
            for sign in (-1,1):
                wire(552,y+40*sign,632,y+40*sign)
                wire(564,y+56*sign,620,y+56*sign)
            pg.draw_circle((592,y+62),6)
            wire(620,y,680,y)
        wire(680,231,680,544)
        wire(680,390,726,390)
        wire(592,110,592,175)
        wire(592,299,592,488)
        wire(592,612,592,669)
        wire(511,370,592,370)
        text(604,151,control,not reverse)
        text(548,361,control,reverse)
        if not missing:text(604,648,control,not reverse)
        return raster(pg,scale)
