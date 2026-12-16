import Foundation
import AVFoundation
import SoundAnalysis

final class Listener:NSObject,SNResultsObserving {
    var count=0
    func request(_ request:SNRequest, didProduce result:SNResult) {
        guard let result=result as? SNClassificationResult else {return}
        let speech=result.classifications.filter{["speech","narration_monologue","conversation","whispering"].contains($0.identifier)}.map{$0.confidence}.max() ?? 0
        let top=result.classifications.first
        let entry:[String:Any]=["t":result.timeRange.start.seconds+result.timeRange.duration.seconds/2,"speech":speech,"top":top?.identifier ?? "","confidence":top?.confidence ?? 0]
        if var output=try? JSONSerialization.data(withJSONObject:entry) {
            output.append(10)
            FileHandle.standardOutput.write(output)
            count+=1
        }
    }
}
guard CommandLine.arguments.count==2 else {exit(2)}
do {
    let observer=Listener()
    let request=try SNClassifySoundRequest(classifierIdentifier:.version1)
    request.overlapFactor=0.5
    let analyzer=try SNAudioFileAnalyzer(url:URL(fileURLWithPath:CommandLine.arguments[1]))
    try analyzer.add(request,withObserver:observer)
    analyzer.analyze()
    if observer.count==0 {exit(3)}
} catch {exit(4)}
