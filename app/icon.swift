// Draws the app icon: swift icon.swift <out.png>
import AppKit

let size = 1024
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                           samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                           colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
NSColor(red: 0.067, green: 0.082, blue: 0.055, alpha: 1).setFill()
NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185).fill()
NSColor(red: 0.765, green: 0.961, blue: 0.235, alpha: 1).setStroke()
let mark = NSBezierPath()
mark.lineWidth = 84
mark.lineCapStyle = .round
mark.lineJoinStyle = .round
mark.move(to: NSPoint(x: 512, y: 740)); mark.line(to: NSPoint(x: 512, y: 430))
mark.move(to: NSPoint(x: 372, y: 560)); mark.line(to: NSPoint(x: 512, y: 420)); mark.line(to: NSPoint(x: 652, y: 560))
mark.move(to: NSPoint(x: 332, y: 290)); mark.line(to: NSPoint(x: 692, y: 290))
mark.stroke()
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
