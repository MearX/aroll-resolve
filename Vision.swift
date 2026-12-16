import Foundation
import Vision
import AVFoundation
import ImageIO
import UniformTypeIdentifiers

// Read only frames in the requested source interval. Faces are never identified.
struct Observation: Encodable {
    let time:Double
    let yaw:Double?
    let pitch:Double?
    let roll:Double?
    let face:Double
    let centers:[Double]
    let frame:Int?
}
let args=CommandLine.arguments
guard args.count == 5, let start=Double(args[2]), let end=Double(args[3]), end>start else {exit(2)}
let asset=AVURLAsset(url:URL(fileURLWithPath:args[1]))
let decoder=AVAssetImageGenerator(asset:asset)
decoder.appliesPreferredTrackTransform=true
decoder.maximumSize=CGSize(width:640,height:640)
decoder.requestedTimeToleranceBefore=CMTime(seconds:0.18,preferredTimescale:600)
decoder.requestedTimeToleranceAfter=decoder.requestedTimeToleranceBefore
let directory=args[4]
let encoder=JSONEncoder()
func angle(_ n:NSNumber?)->Double? {
    guard let x=n?.doubleValue, x.isFinite else {return nil}
    return x*180/Double.pi
}
var success=0
for idx in 0..<max(1,Int(ceil((end-start)*2))) {
    autoreleasepool {
        let second = min(start+Double(idx)*0.5+0.24, end-0.01)
        var actual = CMTime.zero
        guard let image=try? decoder.copyCGImage(at:CMTime(seconds:second,preferredTimescale:60000),actualTime:&actual),
              actual.seconds>=start-0.002 && actual.seconds<end else {return}
        let request=VNDetectFaceLandmarksRequest()
        let handler=VNImageRequestHandler(cgImage:image,options:[:])
        guard (try? handler.perform([request])) != nil else {return}
        let face=request.results?.max(by:{$0.boundingBox.width<$1.boundingBox.width})
        var saved:Int?
        if directory != "-" && idx%3==0 {
            let path=URL(fileURLWithPath:directory).appendingPathComponent("\(idx).jpg")
            if let dest=CGImageDestinationCreateWithURL(path as CFURL,UTType.jpeg.identifier as CFString,1,nil) {
                CGImageDestinationAddImage(dest,image,[kCGImageDestinationLossyCompressionQuality:0.66] as CFDictionary)
                if CGImageDestinationFinalize(dest){saved=idx}
            }
        }
        let rect=face?.boundingBox ?? .zero
        let obs=Observation(time:actual.seconds,yaw:angle(face?.yaw),pitch:angle(face?.pitch),roll:angle(face?.roll),face:rect.height,centers:[rect.midX,rect.midY],frame:saved)
        guard var data=try? encoder.encode(obs) else {return}
        data.append(10)
        FileHandle.standardOutput.write(data)
        success+=1
    }
}
if success==0 {exit(3)}
