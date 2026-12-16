import AppKit
import SwiftUI
import AVKit

struct Track: Decodable {let index:Int, name:String, count:Int}
struct Input: Decodable {let name:String, tracks:[Track], resume:Bool, subtitleBusy:Bool}
struct Source: Decodable {let name:String, path:String, fps:Double, first:Int, stop:Int}
let mint = Color(red:0.36,green:0.86,blue:0.77)
func stamp(_ seconds:Double)->String {
    let n = Int((seconds * 10).rounded())
    return String(format:"%02d:%02d.%d",n/600,n/10%60,n%10)
}
func finish(_ result:[String:Any]? = nil) {
    if let result { FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject:result)) }
    NSApp.terminate(nil)
}
struct Setup:View {
    let data:Input
    @State var track:Int
    @State var script = ""
    @State var task="both"
    @State var resume=true
    var body:some View {
        VStack(alignment:.leading,spacing:18){
            HStack{
                Label("A-ROLL    /    口播工作台   V3",systemImage:"waveform").font(.headline).foregroundStyle(mint)
                Spacer()
                Label("本机离线",systemImage:"lock.fill").font(.caption).foregroundStyle(.secondary)
            }
            Text(data.name).font(.title.bold()).lineLimit(1)
            Picker("工作模式",selection:$task){
                Text("初剪 + 字幕").tag("both"); Text("仅初剪").tag("edit"); Text("仅字幕").tag("subs")
            }.pickerStyle(.segmented)
            if data.resume && task != "subs" {
                Toggle("继续编辑上次保存的初剪文稿",isOn:$resume)
            }
            if task=="subs" || !data.resume || !resume {
            Picker("原片轨道",selection:$track){
                ForEach(data.tracks,id:\.index){t in Text("V\(t.index)    \(t.name)   ·   \(t.count) 段").tag(t.index)}
            }
            }
            if task=="subs" {
                Text(data.subtitleBusy ? "当前已有字幕，保留原字幕并提供 SRT 导出。只识别所选视频轨的机内同期声。" : "只识别所选视频轨中的机内同期声。保留片段间隔，确认后写入当前时间线的空字幕轨。").foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            } else {
            Text("按顺序分析单条视频轨的正常速度原片，合拢空隙。只使用机内同期声，不复制独立录音、调色、变换、转场和其他轨道。").foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            }
            Divider()
            Label("千问转录    →    文稿精剪    →    字幕校对",systemImage:"text.magnifyingglass").bold()
            if task != "subs" && (!data.resume || !resume) {
            Text("自然节奏   ·   首次分析需要几分钟。下一步可在文稿中拖选删除、恢复和试听，确认后才会生成新时间线。").foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            Text("口播稿    ·    选填").bold()
            TextEditor(text:$script).font(.body).scrollContentBackground(.hidden).padding(10)
                .background(.black.opacity(0.22),in:RoundedRectangle(cornerRadius:9))
                .overlay(alignment:.topLeading) {
                    if script.isEmpty { Text("粘贴文稿，辅助对照改词和重录。").foregroundStyle(.secondary).padding(14).allowsHitTesting(false) }
                }
            } else { Spacer(); Text(task=="subs" ? "可以修改字幕和导出 SRT，不会剪切画面。" : "载入保存的剪辑选择，后续在达芬奇中的手动修改不会合并。").foregroundStyle(.secondary); Spacer() }
            HStack{
                if task != "subs" && (!data.resume || !resume) {
                Button("粘贴文稿"){script=NSPasteboard.general.string(forType:.string) ?? script}
                }
                Spacer()
                Button("取消"){finish()}.keyboardShortcut(.cancelAction)
                Button(data.resume && resume && task != "subs" ? "打开工作台" : "开始分析"){finish(["track":track,"script":script,"mode":task,"resume":data.resume && resume && task != "subs"])}.keyboardShortcut(.defaultAction)
            }
        }.padding(26).frame(minWidth:530,minHeight:545)
    }
}
struct ProgressPanel:View {
    let path:String
    @State private var label="正在准备"
    var body:some View {
        VStack(alignment:.leading,spacing:14){
            HStack {ProgressView().controlSize(.small);Text(label).lineLimit(1).truncationMode(.middle)}
            Text("分析时请保持原时间线打开。可以随时停止，不会写入原时间线。").font(.callout).foregroundStyle(.secondary)
            HStack { Spacer();Button("停止分析"){ finish() } }
        }.padding(24).frame(width:460)
            .onReceive(Timer.publish(every:0.25,on:.main,in:.common).autoconnect()){ _ in
                if let s = try? String(contentsOfFile:path,encoding:.utf8), !s.isEmpty {label=s}
            }
    }
}
final class Delegate:NSObject, NSApplicationDelegate, NSWindowDelegate {
    var window:NSWindow!
    var board:Board?
    func applicationDidFinishLaunching(_ notification:Notification) {
        guard CommandLine.arguments.count>1 else {finish();return}
        let mode=CommandLine.arguments[1]
        if mode=="message" {
            let a=NSAlert()
            a.messageText="口播工作台 V3"
            a.informativeText=String(decoding:FileHandle.standardInput.readDataToEndOfFile(),as:UTF8.self)
            a.addButton(withTitle:"好")
            NSApp.activate(ignoringOtherApps:true)
            a.runModal()
            finish()
            return
        }
        let bar=NSMenu()
        let application=NSMenu()
        application.addItem(withTitle:"取消并关闭",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let m=NSMenuItem();bar.addItem(m);m.submenu=application
        let edit=NSMenu(title:"编辑")
        for (label,selector,key) in [("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:label,action:NSSelectorFromString(selector),keyEquivalent:key)
        }
        let e=NSMenuItem();bar.addItem(e);e.submenu=edit
        NSApp.mainMenu=bar
        let view:NSView
        var size=NSSize(width:620,height:700)
        if mode=="progress" {
            view=NSHostingView(rootView:ProgressPanel(path:CommandLine.arguments[2]).preferredColorScheme(.dark).tint(mint))
            size=NSSize(width:460,height:150)
        } else {
            let input=FileHandle.standardInput.readDataToEndOfFile()
            do {
                if mode=="setup" {
                    let d=try JSONDecoder().decode(Input.self,from:input)
                    view=NSHostingView(rootView:Setup(data:d,track:d.tracks[0].index).preferredColorScheme(.dark).tint(mint))
                } else {
                    let panel=try Board(input,test:mode=="test")
                    board=panel;view=panel.stage
                    let f=NSScreen.main!.visibleFrame
                    size=NSSize(width:min(1460,f.width-60),height:min(930,f.height-70))
                }
            } catch { fputs("\(error)\n",stderr);exit(2) }
        }
        window=NSWindow(contentRect:NSRect(origin:.zero,size:size),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.contentView=view
        window.contentMinSize=board==nil ? size : NSSize(width:950,height:670)
        window.title="A-Roll   ·   口播工作台 V3"
        window.appearance=NSAppearance(named:.darkAqua)
        window.setContentSize(size)
        window.center()
        window.delegate=self
        window.isReleasedWhenClosed=false
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
    }
    func windowWillClose(_ notification:Notification) {finish()}
}
@main struct PanelEntry {
    @MainActor static func main(){
        let app=NSApplication.shared
        let delegate=Delegate()
        app.setActivationPolicy(.regular)
        app.delegate=delegate
        withExtendedLifetime(delegate) {app.run()}
    }
}
