import AppKit
import AVKit
import WebKit

struct BoardData:Decodable {
    let sources:[Source],offsets:[Double],fps:Double
}
final class Stage:NSView {
    override var isFlipped:Bool { true }
}
final class Monitor:AVPlayerView {
    var onClick:(()->Void)?
    override func mouseDown(with event:NSEvent){onClick?()}
}

@MainActor final class Board:NSObject,WKScriptMessageHandler {
    let web:WKWebView
    let stage=Stage()
    let player=AVPlayer()
    let view=Monitor()
    let caption=NSTextField(wrappingLabelWithString:"")
    let data:BoardData
    var observer:Any?
    var events=[NSObjectProtocol]()
    var generation=0
    var assets=[Int:AVURLAsset]()
    var active:Int?
    let test:Bool
    init(_ bytes:Data,test:Bool=false)throws {
        self.test=test
        data=try JSONDecoder().decode(BoardData.self,from:bytes)
        let cfg=WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()
        web=WKWebView(frame:.zero,configuration:cfg)
        super.init()
        cfg.userContentController.add(self,name:"host")
        let html=try String(contentsOf:Bundle.main.url(forResource:"board",withExtension:"html")!,encoding:.utf8)
        web.underPageBackgroundColor=NSColor(white:0.1,alpha:1)
        web.translatesAutoresizingMaskIntoConstraints=false
        stage.addSubview(web)
        NSLayoutConstraint.activate([web.leftAnchor.constraint(equalTo:stage.leftAnchor),web.topAnchor.constraint(equalTo:stage.topAnchor),web.rightAnchor.constraint(equalTo:stage.rightAnchor),web.bottomAnchor.constraint(equalTo:stage.bottomAnchor)])
        view.player=player;view.controlsStyle = .none;view.videoGravity = .resizeAspect
        view.onClick = { [weak self] in self?.run("play()") }
        stage.addSubview(view)
        caption.textColor = .white;caption.alignment = .center;caption.maximumNumberOfLines=2
        let shadow=NSShadow();shadow.shadowOffset=NSSize(width:0,height:-1);shadow.shadowBlurRadius=3;shadow.shadowColor = .black
        caption.shadow=shadow;caption.isSelectable=false
        stage.addSubview(caption)
        let expr="JSON.parse(new TextDecoder().decode(Uint8Array.from(atob('\(bytes.base64EncodedString())'),c=>c.charCodeAt(0))))"
        web.loadHTMLString(html.replacingOccurrences(of:"DATASET",with:expr),baseURL:nil)
    }
    func run(_ code:String){
        web.evaluateJavaScript(code){_,e in if let e {fputs("\(e)\n",stderr)} }
    }
    func asset(_ index:Int)->AVURLAsset {
        if let a=assets[index]{return a}
        let av=AVURLAsset(url:URL(fileURLWithPath:data.sources[index].path),options:[AVURLAssetPreferPreciseDurationAndTimingKey:true])
        assets[index]=av;return av
    }
    func pause(){
        player.pause();generation+=1
        if let o=observer{player.removeTimeObserver(o);observer=nil}
        for e in events {NotificationCenter.default.removeObserver(e)}
        events=[]
    }
    func tm(_ seconds:Double)->CMTime { CMTime(seconds:seconds,preferredTimescale:600000) }
    func seek(_ f:Double){
        pause()
        guard let i=data.offsets.dropLast().lastIndex(where:{$0<=f}) else{return}
        let s=data.sources[i]
        if active != i {
            player.replaceCurrentItem(with:AVPlayerItem(asset:asset(i)));active=i
        }
        let start=Double(s.first)/s.fps+(f-data.offsets[i])/data.fps
        player.seek(to:tm(start),toleranceBefore:.zero,toleranceAfter:tm(0.5/s.fps))
        check()
    }
    func check(){
        let gen=generation
        DispatchQueue.main.asyncAfter(deadline:.now()+2){[weak self] in
            guard let self,self.generation==gen else{return}
            if self.player.currentItem?.status == .failed {self.pause();self.run("ended(true)")}
        }
    }
    func play(_ runs:[[Double]])throws{
        pause();active=nil
        let gen=generation,movie=AVMutableComposition()
        var marks=[(Double,Double)]()
        for r in runs {
            guard r.count==3,data.sources.indices.contains(Int(r[0])),r[2]>r[1] else{continue}
            let i=Int(r[0]),s=data.sources[i]
            let start=Double(s.first)/s.fps+(r[1]-data.offsets[i])/data.fps
            let range=CMTimeRange(start:tm(start),duration:tm((r[2]-r[1])/data.fps))
            marks.append((movie.duration.seconds,r[1]))
            try movie.insertTimeRange(range,of:asset(i),at:movie.duration)
        }
        if marks.isEmpty{run("ended(false)");return}
        let points=marks,item=AVPlayerItem(asset:movie)
        player.replaceCurrentItem(with:item)
        observer=player.addPeriodicTimeObserver(forInterval:CMTime(value:1,timescale:24),queue:.main){[weak self] t in
            Task { @MainActor in
                guard let self,self.generation==gen,t.seconds.isFinite,
                    let point=points.last(where:{$0.0<=t.seconds}) else{return}
                let raw=point.1+(t.seconds-point.0)*self.data.fps
                self.run("tick(\(raw))")
            }
        }
        for n in [Notification.Name.AVPlayerItemDidPlayToEndTime,.AVPlayerItemFailedToPlayToEndTime] {
            events.append(NotificationCenter.default.addObserver(forName:n,object:item,queue:.main){[weak self] _ in
                Task { @MainActor in
                    guard let self,self.generation==gen else{return}
                    self.pause();self.run(n == .AVPlayerItemFailedToPlayToEndTime ? "ended(true)" : "ended(false)")
                }
            })
        }
        player.play();check()
    }
    func userContentController(_ c:WKUserContentController,didReceive m:WKScriptMessage){
        guard m.frameInfo.isMainFrame,let d=m.body as? [String:Any],let t=d["type"] as? String else{return}
        switch t {
        case "rect":
            if let a=d["box"] as? [Double],a.count==4{
                view.frame=NSRect(x:a[0],y:a[1],width:a[2],height:a[3])
                caption.font = .systemFont(ofSize:min(22,max(14,a[2]*0.04)),weight:.semibold)
                caption.frame=NSRect(x:a[0]+6,y:a[1]+a[3]*0.73,width:a[2]-12,height:a[3]*0.26)
            }
        case "caption":caption.stringValue=d["text"] as? String ?? ""
        case "mute":player.isMuted=d["muted"] as? Bool ?? false
        case "seek":if let f=d["f"] as? Double{seek(f)}
        case "play":
            if let runs=d["runs"] as? [[Double]]{do{try play(runs)}catch{pause();run("ended(true)")}}
        case "stop":pause()
        case "cancel":pause();finish()
        case "finish":pause();finish(d)
        case "ready":
            #if BOARD_TEST
            if test {run(boardTests)}
            #endif
        case "err":fputs("\(d)\n",stderr)
        default:break
        }
    }
}
