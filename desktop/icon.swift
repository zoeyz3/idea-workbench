import AppKit
let output = URL(fileURLWithPath:CommandLine.arguments[1])
func color(_ hex:Int) -> NSColor {
    return NSColor(srgbRed:CGFloat((hex>>16)&255)/255,green:CGFloat((hex>>8)&255)/255,blue:CGFloat(hex&255)/255,alpha:1)
}
func gradient(_ list:[Int],_ shape:NSBezierPath,_ angle:CGFloat){
    NSGradient(colors:list.map(color))!.draw(in:shape,angle:angle)
}
func sparkle(_ x:CGFloat,_ y:CGFloat,_ radius:CGFloat) -> NSBezierPath {
    let path = NSBezierPath()
    path.move(to:NSPoint(x:0,y:1))
    for (a,b) in [(1.0,0.0),(0.0,-1.0),(-1.0,0.0),(0.0,1.0)] {
        path.curve(to:NSPoint(x:a,y:b),controlPoint1:NSPoint(x:-b*0.24,y:a*0.24),controlPoint2:NSPoint(x:a*0.25,y:b*0.25))
    }
    path.close()
    var t = AffineTransform()
    t.translate(x:x,y:y)
    t.rotate(byDegrees:-13)
    t.scale(radius)
    path.transform(using:t)
    return path
}
for dim in [16,32,128,256,512] {
 for f in 1...2 {
    let size = dim*f
    let bmp=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:size,pixelsHigh:size,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:bmp)
    let trans=NSAffineTransform()
    trans.scale(by:CGFloat(size)/1024)
    trans.concat()
    let rect=NSRect(x:96,y:96,width:832,height:832)
    let bg=NSBezierPath(roundedRect:rect,xRadius:188,yRadius:188)
    NSGraphicsContext.saveGraphicsState()
    let shadow=NSShadow()
    shadow.shadowBlurRadius=26;shadow.shadowOffset=NSSize(width:0,height:-14)
    shadow.shadowColor=NSColor.black.withAlphaComponent(0.38);shadow.set()
    color(0x191936).setFill();bg.fill()
    NSGraphicsContext.restoreGraphicsState()
    gradient([0x101126,0x34304F,0x171629,0x0a0c20],bg,51)
    color(0x696380).setStroke();bg.lineWidth=6;bg.stroke()
    let orbit=NSBezierPath(ovalIn:NSRect(x:140,y:400,width:740,height:218))
    var rotate=AffineTransform()
    rotate.translate(x:512,y:512);rotate.rotate(byDegrees:27);rotate.translate(x:-512,y:-512)
    orbit.transform(using:rotate)
    color(0xe3d8fa).withAlphaComponent(0.8).setStroke();orbit.lineWidth=12;orbit.stroke()
    let primary=sparkle(500,510,340)
    gradient([0xf6dcff,0x9199d2,0xfffaff,0xefa6e4,0xa1a5f0,0xfbfaff],primary,34)
    color(0xfff1ff).setStroke();primary.lineWidth=7;primary.stroke()
    gradient([0xffb3e2,0xfffaff],sparkle(748,775,87),30)
    gradient([0xb7b9ff,0xfffaff],sparkle(267,262,53),15)
    NSGraphicsContext.restoreGraphicsState()
    let file="icon_\(dim)x\(dim)"+(f==2 ? "@2x" : "")+".png"
    try bmp.representation(using:.png,properties:[:])!.write(to:output.appendingPathComponent(file))
 }
}
