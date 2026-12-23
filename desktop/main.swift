import Cocoa
import WebKit
import UniformTypeIdentifiers

final class Workbench: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply {
    private let engine = Process()
    private let outgoing = Pipe(), incoming = Pipe()
    private let queue = DispatchQueue(label: "local.ideaworkbench.rpc")
    private let resources = Bundle.main.resourceURL!
    private var window: NSWindow!
    private var view: WKWebView!
    private var closing = false
    private var ready = false

    func applicationDidFinishLaunching(_ note: Notification) {
        engine.executableURL = resources.appendingPathComponent("engine/idea")
        engine.arguments = ["--desktop-pipe"]
        engine.standardInput = outgoing
        engine.standardOutput = incoming
        engine.standardError = FileHandle.nullDevice
        engine.currentDirectoryURL = resources
        do { try engine.run() } catch {
            NSAlert(error: error).runModal()
            NSApp.terminate(nil)
            return
        }
        let options = WKWebViewConfiguration()
        options.websiteDataStore = .nonPersistent()
        options.userContentController.addScriptMessageHandler(self, contentWorld:.page, name:"workbench")
        view = WKWebView(frame:.zero, configuration:options)
        view.navigationDelegate = self
        view.underPageBackgroundColor = NSColor(calibratedRed:0.05,green:0.05,blue:0.08,alpha:1)
        let screen = NSScreen.main?.visibleFrame.size ?? NSSize(width:1280,height:840)
        let size = NSSize(width:min(1400,screen.width*0.92),height:min(920,screen.height*0.89))
        window = NSWindow(contentRect:NSRect(origin:.zero,size:size),
                          styleMask:[.titled,.resizable,.miniaturizable,.closable],backing:.buffered,defer:false)
        window.minSize = NSSize(width:940,height:680)
        window.appearance = NSAppearance(named:.darkAqua)
        window.title = "灵感工作台"
        window.titlebarSeparatorStyle = .none
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.contentView = view
        window.center()
        window.setFrameAutosaveName("WorkbenchMain")
        setupMenu()
        let file = resources.appendingPathComponent("index.html")
        view.loadFileURL(file, allowingReadAccessTo:file)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
    }

    func setupMenu() {
        let bar = NSMenu()
        func menu(_ name:String) -> NSMenu {
            let m = NSMenu(title:name)
            let entry = NSMenuItem()
            bar.addItem(entry)
            entry.submenu = m
            return m
        }
        let app = menu("灵感工作台")
        app.addItem(withTitle:"关于灵感工作台",action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        app.addItem(withTitle:"设置…",action:#selector(settings),keyEquivalent:",").target = self
        app.addItem(.separator())
        app.addItem(withTitle:"隐藏灵感工作台",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"退出灵感工作台",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file = menu("工作台")
        file.addItem(withTitle:"新建草稿",action:#selector(newDraft),keyEquivalent:"n").target = self
        file.addItem(withTitle:"本机档案",action:#selector(history),keyEquivalent:"l").target = self
        file.addItem(withTitle:"关闭窗口",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        let guide = file.addItem(withTitle:"Agent 与 CLI 接入文档…",action:#selector(agentGuide),keyEquivalent:"a")
        guide.target = self
        guide.keyEquivalentModifierMask = [.command, .shift]
        let edit = menu("编辑")
        for (label,selector,key) in [("撤销","undo:","z"),("重做","redo:","Z"),("剪切","cut:","x"),("拷贝","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:label,action:NSSelectorFromString(selector),keyEquivalent:key)
        }
        let windows = menu("窗口")
        windows.addItem(withTitle:"最小化",action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        windows.addItem(withTitle:"缩放",action:#selector(NSWindow.performZoom(_:)),keyEquivalent:"")
        NSApp.windowsMenu = windows
        NSApp.mainMenu = bar
    }
    @objc private func agentGuide() { view.evaluateJavaScript("actions.agentGuide();void 0") }
    @objc private func settings() { view.evaluateJavaScript("actions.settings();void 0") }
    @objc private func history() { view.evaluateJavaScript("actions.catalog();void 0") }
    @objc private func newDraft() { view.evaluateJavaScript("macNew();void 0") }
    func applicationShouldHandleReopen(_ app:NSApplication,hasVisibleWindows flag:Bool) -> Bool {
        window.makeKeyAndOrderFront(nil)
        view.evaluateJavaScript("macTick();void 0")
        return true
    }
    func windowShouldClose(_ sender:NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }
    func applicationShouldTerminate(_ sender:NSApplication) -> NSApplication.TerminateReply {
        if !ready || !engine.isRunning {return .terminateNow}
        if closing {return .terminateCancel}
        closing = true
        view.callAsyncJavaScript("return await macFlush()",arguments:[:],in:nil,in:.page) { result in
            self.closing = false
            if case .success(let ok) = result, ok as? Bool == true {
                sender.reply(toApplicationShouldTerminate:true)
            } else {
                let alert = NSAlert()
                alert.messageText = "有修改尚未保存"
                alert.informativeText = "返回工作台保留当前内容，或放弃未保存的修改。"
                alert.addButton(withTitle:"返回工作台")
                alert.addButton(withTitle:"仍然退出")
                sender.reply(toApplicationShouldTerminate:alert.runModal() == .alertSecondButtonReturn)
            }
        }
        return .terminateLater
    }
    func applicationWillTerminate(_ note:Notification) {
        try? outgoing.fileHandleForWriting.close()
        if engine.isRunning {engine.terminate()}
    }
    func webView(_ webView:WKWebView,didFinish navigation:WKNavigation!) {ready = true}
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        guard let url = action.request.url else {decisionHandler(.cancel);return}
        if url.isFileURL && url.standardizedFileURL == resources.appendingPathComponent("index.html").standardizedFileURL {
            decisionHandler(.allow)
            return
        }
        if action.navigationType == .linkActivated && url.scheme == "https" {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func userContentController(_ controller: WKUserContentController,didReceive message: WKScriptMessage,
                               replyHandler:@escaping (Any?,String?)->Void) {
        guard message.frameInfo.isMainFrame, message.webView === view, let data = message.body as? [String:Any],
              let method = data["op"] as? String, let encoded = try? JSONSerialization.data(withJSONObject:data)
        else {replyHandler(nil,"无效请求");return}
        if method == "copyAgentGuide", let text = data["text"] as? String {
            NSPasteboard.general.clearContents()
            replyHandler(NSPasteboard.general.setString(text, forType: .string),nil)
            return
        }
        if method == "export", let text = data["text"] as? String {
            let save = NSSavePanel()
            save.nameFieldStringValue = "灵感工作台.json"
            save.allowedContentTypes = [.json]
            save.beginSheetModal(for:window) { answer in
                if answer == .OK, let url = save.url {
                    do {try text.write(to:url,atomically:true,encoding:.utf8)}
                    catch {replyHandler(nil,"导出失败");return}
                }
                replyHandler(true,nil)
            }
            return
        }
        queue.async {
            do {
                guard self.engine.isRunning else {throw CocoaError(.fileReadUnknown)}
                try self.outgoing.fileHandleForWriting.write(contentsOf:encoded + Data([10]))
                var answer = Data()
                repeat {
                    let part = self.incoming.fileHandleForReading.availableData
                    if part.isEmpty {throw CocoaError(.fileReadUnknown)}
                    answer.append(part)
                } while answer.last != 10
                let response = try JSONSerialization.jsonObject(with:answer)
                DispatchQueue.main.async {replyHandler(response,nil)}
            } catch {
                DispatchQueue.main.async {replyHandler(nil,"本地引擎没有响应，请重新打开应用。")}
            }
        }
    }
}
let app = NSApplication.shared
let delegate = Workbench()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
